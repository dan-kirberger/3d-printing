"""Swept insertion kinematics, 6-DOF retention probes, and actuation travel solver.

Pluggable runner module loaded by `tools/simulate_assembly.py`:
    - `run_kinematics(spec, report)`: Swept multi-step insertion solver with AABB
      pre-filtering, exact OCCT boolean intersection volumes, and `FlexZone`
      partitioning for snap-detent detection.
    - `run_retention(spec, report)`: 6-DOF post-assembly escape and detent retention
      probes (`assert_blocked`, `assert_detent`, `allow_free`).
    - `run_actuation(spec, report)`: Functional motion travel checks (`linear` stroke
      + bottoming clearance, `rotary` sweep, and external `plug_sweep`).
"""

from __future__ import annotations

import math
import weakref
from dataclasses import dataclass
from typing import Any

from build123d import Axis, Box, Compound, Location

from models.lib.assembly_spec import (
    ActuationCheck,
    AssemblySpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
    RetentionCheck,
    Vec3,
    parse_port_ref,
)
from models.lib.vendor_parts import build_proxy_solid
from tools.sim.report import (
    CheckResult,
    CheckStatus,
    PartTrajectory,
    SimulationReport,
    TrajectorySample,
)

# ---------------------------------------------------------------------------
# Engineering thresholds
# ---------------------------------------------------------------------------

RIGID_CLASH_THRESHOLD_MM3: float = 0.1
SEATED_CLASH_THRESHOLD_MM3: float = 0.05
DETENT_MIN_DEFAULT_MM3: float = 0.05
RETENTION_BLOCK_THRESHOLD_MM3: float = 0.05
PLAY_STEP_MM: float = 0.1
BBOX_OVERLAP_EPS: float = 1e-7
_BROAD_PHASE_MIN_SOLIDS = 4  # Boards with at least this many candidate solids get a box pre-check
_ZERO_VEC3: Vec3 = (0.0, 0.0, 0.0)

# Per-report shape cache keyed by id(report) with weakref.finalize cleanup so
# run_kinematics / run_retention / run_actuation reuse built OCCT solids within
# a single simulate_assembly() run without leaking memory or requiring hashable reports.
_REPORT_SHAPE_CACHE: dict[
    int, tuple[weakref.ref[SimulationReport], AssemblySpec, dict[str, Any], dict[str, _IndexedShape]]
] = {}


# ---------------------------------------------------------------------------
# Geometry & vector utilities
# ---------------------------------------------------------------------------


def _vec_norm(v: Vec3) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize_vec3(v: Vec3) -> Vec3:
    mag = _vec_norm(v)
    if mag <= 1e-12:
        raise ValueError(f"Expected non-zero 3D vector, got {v!r}")
    return (float(v[0]) / mag, float(v[1]) / mag, float(v[2]) / mag)


def _format_axis(u: Vec3) -> str:
    """Format a unit axis vector concisely (e.g. '+X', '-Y', or '(0.71,0.71,0.00)')."""
    cardinal = (
        ((1.0, 0.0, 0.0), "+X"),
        ((-1.0, 0.0, 0.0), "-X"),
        ((0.0, 1.0, 0.0), "+Y"),
        ((0.0, -1.0, 0.0), "-Y"),
        ((0.0, 0.0, 1.0), "+Z"),
        ((0.0, 0.0, -1.0), "-Z"),
    )
    for ref, label in cardinal:
        if (
            abs(u[0] - ref[0]) < 1e-6
            and abs(u[1] - ref[1]) < 1e-6
            and abs(u[2] - ref[2]) < 1e-6
        ):
            return label
    return f"({u[0]:+.2f},{u[1]:+.2f},{u[2]:+.2f})"


@dataclass(frozen=True)
class _AABB:
    """Lightweight immutable 3D axis-aligned bounding box for fast pre-filtering."""

    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float

    @classmethod
    def from_shape(cls, shape: Any) -> _AABB:
        bb = shape.bounding_box()
        return cls(
            min_x=float(bb.min.X),
            min_y=float(bb.min.Y),
            min_z=float(bb.min.Z),
            max_x=float(bb.max.X),
            max_y=float(bb.max.Y),
            max_z=float(bb.max.Z),
        )

    def translated(self, offset: Vec3) -> _AABB:
        dx, dy, dz = offset
        return _AABB(
            min_x=self.min_x + dx,
            min_y=self.min_y + dy,
            min_z=self.min_z + dz,
            max_x=self.max_x + dx,
            max_y=self.max_y + dy,
            max_z=self.max_z + dz,
        )

    def overlaps(self, other: _AABB, eps: float = BBOX_OVERLAP_EPS) -> bool:
        return (
            self.max_x > other.min_x + eps
            and other.max_x > self.min_x + eps
            and self.max_y > other.min_y + eps
            and other.max_y > self.min_y + eps
            and self.max_z > other.min_z + eps
            and other.max_z > self.min_z + eps
        )

    def min_distance_to(self, other: _AABB) -> float:
        dx = max(0.0, self.min_x - other.max_x, other.min_x - self.max_x)
        dy = max(0.0, self.min_y - other.max_y, other.min_y - self.max_y)
        dz = max(0.0, self.min_z - other.max_z, other.min_z - self.max_z)
        return math.sqrt(dx * dx + dy * dy + dz * dz)


@dataclass(frozen=True)
class _IndexedShape:
    """Cached shape with outer AABB and per-solid AABBs for fast pair filtering."""

    shape: Any
    aabb: _AABB
    solids: tuple[Any, ...]
    solid_aabbs: tuple[_AABB, ...]

    @classmethod
    def from_shape(cls, shape: Any) -> _IndexedShape:
        raw_solids = tuple(shape.solids()) if hasattr(shape, "solids") else (shape,)
        if not raw_solids:
            raw_solids = (shape,)
        solid_aabbs = tuple(_AABB.from_shape(s) for s in raw_solids)
        outer = _AABB(
            min_x=min(b.min_x for b in solid_aabbs),
            min_y=min(b.min_y for b in solid_aabbs),
            min_z=min(b.min_z for b in solid_aabbs),
            max_x=max(b.max_x for b in solid_aabbs),
            max_y=max(b.max_y for b in solid_aabbs),
            max_z=max(b.max_z for b in solid_aabbs),
        )
        return cls(shape=shape, aabb=outer, solids=raw_solids, solid_aabbs=solid_aabbs)

    def translated(self, offset: Vec3) -> _IndexedShape:
        if offset == _ZERO_VEC3:
            return self
        loc = Location(offset)
        moved_solids = tuple(s.moved(loc) for s in self.solids)
        moved_shape = moved_solids[0] if len(moved_solids) == 1 else self.shape.moved(loc)
        return _IndexedShape(
            shape=moved_shape,
            aabb=self.aabb.translated(offset),
            solids=moved_solids,
            solid_aabbs=tuple(b.translated(offset) for b in self.solid_aabbs),
        )


def place_shape(
    shape: Any,
    location: Vec3 = _ZERO_VEC3,
    rotation_deg: Vec3 = _ZERO_VEC3,
) -> Any:
    """Place a build123d shape into world coordinates via intrinsic XYZ Euler `Location`."""
    if shape is None:
        raise ValueError("Cannot place a None shape.")
    if location == _ZERO_VEC3 and rotation_deg == _ZERO_VEC3:
        return shape
    return shape.moved(Location(location, rotation_deg))


def build_world_shapes(spec: AssemblySpec) -> dict[str, Any]:
    """Build and place all `PartSpec` and `HardwareRef` shapes in world coordinates.

    Uses `build123d.Location(location, rotation_deg)` matching the intrinsic XYZ
    Euler convention of `models.lib.vendor_parts`. For `HardwareRef` entries with
    `builder=None`, falls back to `build_proxy_solid(hw.vendor_part_id)`.
    """
    shapes: dict[str, Any] = {}

    for part in spec.parts:
        raw = part.builder()
        if raw is None:
            raise ValueError(f"Builder for part '{part.id}' returned None.")
        shapes[part.id] = place_shape(raw, part.final_location, part.final_rotation_deg)

    for hw in spec.hardware:
        raw = hw.builder() if hw.builder is not None else build_proxy_solid(hw.vendor_part_id)
        if raw is None:
            raise ValueError(f"Builder for hardware '{hw.id}' returned None.")
        shapes[hw.id] = place_shape(raw, hw.location, hw.rotation_deg)

    return shapes


def _evict_report_cache(report_key: int, report_ref: weakref.ref[SimulationReport]) -> None:
    entry = _REPORT_SHAPE_CACHE.get(report_key)
    if entry is not None and entry[0] is report_ref:
        _REPORT_SHAPE_CACHE.pop(report_key, None)


def _get_cached_shapes(
    spec: AssemblySpec,
    report: SimulationReport,
) -> tuple[dict[str, Any], dict[str, _IndexedShape]]:
    """Return cached `(world_shapes, indexed_shapes)` for `(spec, report)`."""
    report_key = id(report)
    cached = _REPORT_SHAPE_CACHE.get(report_key)
    if cached is not None and cached[0]() is report and cached[1] is spec:
        return cached[2], cached[3]
    shapes = build_world_shapes(spec)
    indexed = {body_id: _IndexedShape.from_shape(shape) for body_id, shape in shapes.items()}
    report_ref = weakref.ref(report)
    _REPORT_SHAPE_CACHE[report_key] = (report_ref, spec, shapes, indexed)
    weakref.finalize(report, _evict_report_cache, report_key, report_ref)
    return shapes, indexed


def _safe_boolean_intersect(shape_a: Any, shape_b: Any) -> Any | None:
    """Compute exact OCCT boolean intersection, returning `None` when empty."""
    try:
        inter = shape_a & shape_b
    except Exception:
        return None
    if inter is None:
        return None
    vol = float(getattr(inter, "volume", 0.0) or 0.0)
    if not math.isfinite(vol) or vol <= 0.0:
        return None
    return inter


def _aabb_box(aabb: _AABB, pad: float = 0.05) -> Any:
    """Return a solid box covering `aabb` with a small margin."""
    lo = (aabb.min_x - pad, aabb.min_y - pad, aabb.min_z - pad)
    hi = (aabb.max_x + pad, aabb.max_y + pad, aabb.max_z + pad)
    center = tuple((a + b) / 2.0 for a, b in zip(lo, hi, strict=True))
    return Box(*(b - a for a, b in zip(lo, hi, strict=True))).moved(Location(center))


def _solids_near(many: _IndexedShape, other: _IndexedShape) -> set[int]:
    """Indices of `many.solids` whose bounding box contains any material of `other`.

    Vendor boards carry dozens of detailed component solids. Testing their plain boxes against
    the local region of the enclosure is far cheaper than detailed booleans, and conservative:
    a component whose box is empty cannot clash.
    """
    local = _safe_boolean_intersect(other.shape, _aabb_box(many.aabb))
    if local is None:
        return set()
    local_idx = _IndexedShape.from_shape(local)
    return {
        i
        for i, aabb in enumerate(many.solid_aabbs)
        if any(
            aabb.overlaps(b) and _safe_boolean_intersect(solid, _aabb_box(aabb)) is not None
            for solid, b in zip(local_idx.solids, local_idx.solid_aabbs, strict=True)
        )
    }


def intersect_indexed(a: _IndexedShape, b: _IndexedShape) -> tuple[float, Any | None]:
    """Fast AABB-filtered exact intersection returning `(volume_mm3, inter_shape | None)`."""
    if not a.aabb.overlaps(b.aabb):
        return 0.0, None

    if len(a.solids) == 1 and len(b.solids) == 1:
        inter = _safe_boolean_intersect(a.solids[0], b.solids[0])
        if inter is None:
            return 0.0, None
        return max(0.0, float(inter.volume)), inter

    hit_a_indices: set[int] = set()
    hit_b_indices: set[int] = set()
    for ia, ba in enumerate(a.solid_aabbs):
        for ib, bb in enumerate(b.solid_aabbs):
            if ba.overlaps(bb):
                hit_a_indices.add(ia)
                hit_b_indices.add(ib)

    if len(hit_a_indices) >= _BROAD_PHASE_MIN_SOLIDS:
        hit_a_indices &= _solids_near(a, b)
    if len(hit_b_indices) >= _BROAD_PHASE_MIN_SOLIDS:
        hit_b_indices &= _solids_near(b, a)

    if not hit_a_indices or not hit_b_indices:
        return 0.0, None

    sub_a = (
        a.solids[next(iter(hit_a_indices))]
        if len(hit_a_indices) == 1
        else Compound(children=[a.solids[i] for i in sorted(hit_a_indices)])
    )
    sub_b = (
        b.solids[next(iter(hit_b_indices))]
        if len(hit_b_indices) == 1
        else Compound(children=[b.solids[i] for i in sorted(hit_b_indices)])
    )

    inter = _safe_boolean_intersect(sub_a, sub_b)
    if inter is None:
        return 0.0, None
    return max(0.0, float(inter.volume)), inter


def intersection_volume(shape_a: Any, shape_b: Any) -> float:
    """Return exact intersection volume (mm^3) between two shapes with AABB pre-filtering."""
    idx_a = _IndexedShape.from_shape(shape_a)
    idx_b = _IndexedShape.from_shape(shape_b)
    vol, _ = intersect_indexed(idx_a, idx_b)
    return vol


def _flex_zone_box(fz: FlexZone) -> _IndexedShape:
    dx = float(fz.bounds_max[0] - fz.bounds_min[0])
    dy = float(fz.bounds_max[1] - fz.bounds_min[1])
    dz = float(fz.bounds_max[2] - fz.bounds_min[2])
    cx = 0.5 * float(fz.bounds_min[0] + fz.bounds_max[0])
    cy = 0.5 * float(fz.bounds_min[1] + fz.bounds_max[1])
    cz = 0.5 * float(fz.bounds_min[2] + fz.bounds_max[2])
    box = Box(dx, dy, dz).moved(Location((cx, cy, cz)))
    return _IndexedShape.from_shape(box)


def _build_flex_zone_geometry(
    flex_zones: tuple[FlexZone, ...],
) -> tuple[list[tuple[FlexZone, _IndexedShape]], _IndexedShape | None]:
    """Build per-zone AABB boxes and their fused union for overlap partitioning."""
    if not flex_zones:
        return [], None
    per_zone = [(fz, _flex_zone_box(fz)) for fz in flex_zones]
    if len(per_zone) == 1:
        return per_zone, per_zone[0][1]
    union_shape = per_zone[0][1].shape
    for _, box_idx in per_zone[1:]:
        union_shape = union_shape + box_idx.shape
    return per_zone, _IndexedShape.from_shape(union_shape)


def _min_distance_to_obstacles(
    target: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
) -> float | None:
    """Compute exact minimum Euclidean clearance (mm) from `target` to `obstacles`.

    Returns `None` when `obstacles` is empty, and `0.0` when touching or overlapping.
    """
    if not obstacles:
        return None
    best = float("inf")
    for obs in obstacles.values():
        lb = target.aabb.min_distance_to(obs.aabb)
        if lb >= best:
            continue
        vol, _ = intersect_indexed(target, obs)
        if vol > 1e-6:
            return 0.0
        dist = float(target.shape.distance_to(obs.shape))
        if dist < best:
            best = dist
            if best <= 1e-9:
                return 0.0
    return 0.0 if best <= 1e-9 else best


# ---------------------------------------------------------------------------
# 1. Swept Insertion Path Solver
# ---------------------------------------------------------------------------


def _sample_insertion_path(
    path: tuple[InsertionStep, ...],
) -> list[tuple[float, float, Vec3]]:
    """Expand a multi-step `insertion_path` into `(t, travel_mm, offset_mm)` tuples.

    Steps play sequentially toward the final seated pose (`t = 1.0 -> 0.0`).
    During step `i`, all later steps' deltas remain offset so the trajectory is
    continuous across segment boundaries and terminates at `offset = (0, 0, 0)`.
    """
    total_travel = sum(step.travel_mm for step in path)
    if total_travel <= 1e-12:
        return [(0.0, 0.0, _ZERO_VEC3)]

    samples: list[tuple[float, float, Vec3]] = []
    cum_travel = 0.0
    num_steps = len(path)

    for seg_idx, step in enumerate(path):
        rem_dx = sum(path[j].delta[0] for j in range(seg_idx + 1, num_steps))
        rem_dy = sum(path[j].delta[1] for j in range(seg_idx + 1, num_steps))
        rem_dz = sum(path[j].delta[2] for j in range(seg_idx + 1, num_steps))
        seg_travel = step.travel_mm

        # Skip k=0 on subsequent segments to avoid duplicating the shared waypoint
        start_k = 0 if seg_idx == 0 else 1
        for k in range(start_k, step.steps + 1):
            t_local = 1.0 - (k / step.steps)
            if k == step.steps:
                t_local = 0.0
            dx = -(t_local * step.delta[0] + rem_dx)
            dy = -(t_local * step.delta[1] + rem_dy)
            dz = -(t_local * step.delta[2] + rem_dz)
            if seg_idx == num_steps - 1 and k == step.steps:
                dx, dy, dz = 0.0, 0.0, 0.0
            travel_mm = cum_travel + (1.0 - t_local) * seg_travel
            t_global = max(0.0, min(1.0, 1.0 - (travel_mm / total_travel)))
            if seg_idx == num_steps - 1 and k == step.steps:
                t_global = 0.0
                travel_mm = total_travel
            samples.append((t_global, travel_mm, (dx, dy, dz)))

        cum_travel += seg_travel

    return samples


def _sample_insertion_rotations(path: tuple[InsertionStep, ...]) -> list[float]:
    """Return the remaining twist angle (deg) for each `_sample_insertion_path` sample."""
    angles: list[float] = []
    for seg_idx, step in enumerate(path):
        remaining = sum(later.rotation_deg for later in path[seg_idx + 1 :])
        for k in range(0 if seg_idx == 0 else 1, step.steps + 1):
            angles.append(-((1.0 - k / step.steps) * step.rotation_deg + remaining))
    return angles


def _pose_on_path(
    body_idx: _IndexedShape,
    path: tuple[InsertionStep, ...],
    offset: Vec3,
    angle_deg: float,
) -> _IndexedShape:
    """Pose a seated body at one insertion sample (twist about the seated axis, then translate)."""
    if abs(angle_deg) > 1e-9:
        rotary = next(step for step in path if step.rotation_deg)
        axis = Axis(rotary.rotation_origin, rotary.rotation_axis)
        body_idx = _IndexedShape.from_shape(body_idx.shape.rotate(axis, angle_deg))
    return body_idx.translated(offset)


def _measure_overlap_with_flex(
    candidate: _IndexedShape,
    installed: dict[str, _IndexedShape],
    per_zone: list[tuple[FlexZone, _IndexedShape]],
    flex_union: _IndexedShape | None,
) -> tuple[float, float, float, dict[str, float], set[str]]:
    """Measure `(total, flex, rigid, per_zone_mm3, clashing_ids)` against installed bodies."""
    total_mm3 = 0.0
    flex_mm3 = 0.0
    zone_mm3: dict[str, float] = {fz.name: 0.0 for fz, _ in per_zone}
    clashing_ids: set[str] = set()

    for obs_id, obs in installed.items():
        vol, inter = intersect_indexed(candidate, obs)
        if vol <= 0.0 or inter is None:
            continue
        total_mm3 += vol
        clashing_ids.add(obs_id)

        if flex_union is not None:
            inter_idx = _IndexedShape.from_shape(inter)
            u_vol, _ = intersect_indexed(inter_idx, flex_union)
            flex_mm3 += min(vol, u_vol)
            for fz, fz_box in per_zone:
                z_vol, _ = intersect_indexed(inter_idx, fz_box)
                zone_mm3[fz.name] += min(vol, z_vol)

    rigid_mm3 = max(0.0, total_mm3 - flex_mm3)
    return total_mm3, flex_mm3, rigid_mm3, zone_mm3, clashing_ids


def run_kinematics(spec: AssemblySpec, report: SimulationReport) -> None:
    """Evaluate swept insertion trajectories and static seated fits in `insertion_order`."""
    _, indexed_shapes = _get_cached_shapes(spec, report)
    ordered_bodies = spec.ordered_bodies()
    installed: dict[str, _IndexedShape] = {}

    for body in ordered_bodies:
        body_idx = indexed_shapes[body.id]
        per_zone, flex_union = _build_flex_zone_geometry(body.flex_zones)

        path = spec.effective_insertion_path(body)
        if not path:
            total_mm3, flex_mm3, rigid_mm3, _, clashing = _measure_overlap_with_flex(
                body_idx, installed, per_zone, flex_union
            )
            seated_ok = total_mm3 <= SEATED_CLASH_THRESHOLD_MM3
            status = CheckStatus.PASS if seated_ok else CheckStatus.FAIL
            event = "seated" if seated_ok else "hard_clash"

            sample = TrajectorySample(
                t=0.0,
                travel_mm=0.0,
                offset_mm=_ZERO_VEC3,
                clash_mm3=total_mm3,
                in_flex_zone=(flex_mm3 > 1e-6 and rigid_mm3 <= RIGID_CLASH_THRESHOLD_MM3),
                event=event,
            )
            report.trajectories.append(
                PartTrajectory(
                    part_id=body.id,
                    samples=[sample],
                    peak_clash_mm3=total_mm3,
                    detent_click_travel_mm=None,
                    status=status,
                )
            )
            msg = (
                f"Seated static placement clear ({total_mm3:.4f} mm^3 overlap)."
                if seated_ok
                else (
                    f"Seated placement clashes with {', '.join(sorted(clashing))} "
                    f"({total_mm3:.4f} mm^3 > {SEATED_CLASH_THRESHOLD_MM3:.2f} mm^3)."
                )
            )
            report.checks.append(
                CheckResult(
                    category="kinematics",
                    name=f"insert_{body.id}",
                    status=status,
                    message=msg,
                    metrics={
                        "part_id": body.id,
                        "insertion_order": body.insertion_order,
                        "total_travel_mm": 0.0,
                        "samples": 1,
                        "peak_clash_mm3": round(total_mm3, 6),
                        "peak_rigid_clash_mm3": round(rigid_mm3, 6),
                        "peak_flex_overlap_mm3": round(flex_mm3, 6),
                        "seated_clash_mm3": round(total_mm3, 6),
                        "detent_click_travel_mm": None,
                        "clashing_obstacles": sorted(clashing),
                    },
                )
            )
            installed[body.id] = body_idx
            continue

        # Multi-step swept insertion path
        pose_grid = _sample_insertion_path(path)
        rot_grid = _sample_insertion_rotations(path)
        # A rider travels together with its carrier and co-riders, so while moving it can only hit
        # bodies outside that group. Fit against the group itself is checked at the seated pose.
        moving_group = (
            {body.rides_with}
            | {b.id for b in ordered_bodies if b.rides_with == body.rides_with}
            if body.rides_with
            else set()
        )
        stationary = {k: v for k, v in installed.items() if k not in moving_group}
        total_travel = pose_grid[-1][1]
        samples: list[TrajectorySample] = []
        rigid_trace: list[float] = []
        flex_trace: list[float] = []
        max_per_zone: dict[str, float] = {fz.name: 0.0 for fz in body.flex_zones}
        all_clashing: set[str] = set()
        worst_rigid_travel = 0.0
        peak_rigid = 0.0

        for idx_s, (t_val, travel_mm, offset) in enumerate(pose_grid):
            is_final = idx_s == len(pose_grid) - 1
            moved = _pose_on_path(body_idx, path, offset, 0.0 if is_final else rot_grid[idx_s])
            total_mm3, flex_mm3, rigid_mm3, zone_mm3, clashing = _measure_overlap_with_flex(
                moved, installed if is_final else stationary, per_zone, flex_union
            )
            all_clashing.update(clashing)
            rigid_trace.append(rigid_mm3)
            flex_trace.append(flex_mm3)
            for z_name, z_val in zone_mm3.items():
                if z_val > max_per_zone[z_name]:
                    max_per_zone[z_name] = z_val
            if rigid_mm3 > peak_rigid:
                peak_rigid = rigid_mm3
                worst_rigid_travel = travel_mm

            in_flex = (flex_mm3 > 1e-6) and (rigid_mm3 <= RIGID_CLASH_THRESHOLD_MM3)
            if rigid_mm3 > RIGID_CLASH_THRESHOLD_MM3:
                event = "hard_clash"
            elif is_final and total_mm3 <= SEATED_CLASH_THRESHOLD_MM3:
                event = "seated"
            else:
                event = ""

            samples.append(
                TrajectorySample(
                    t=t_val,
                    travel_mm=travel_mm,
                    offset_mm=offset,
                    clash_mm3=total_mm3,
                    in_flex_zone=in_flex,
                    event=event,
                )
            )

        peak_total = max(s.clash_mm3 for s in samples)
        seated_clash = samples[-1].clash_mm3

        # Evaluate flex-zone bounds and localized detent click peak during travel (t > 0)
        flex_exceeded = [
            fz.name
            for fz in body.flex_zones
            if max_per_zone[fz.name] > fz.expected_max_mm3
        ]

        if body.flex_zones:
            positive_mins = [fz.expected_min_mm3 for fz in body.flex_zones if fz.expected_min_mm3 > 0.0]
            detent_min_req = min(positive_mins) if positive_mins else DETENT_MIN_DEFAULT_MM3
        else:
            detent_min_req = DETENT_MIN_DEFAULT_MM3

        travel_end = max(1, len(samples) - 1)
        if body.flex_zones:
            peak_flex_idx = max(range(travel_end), key=lambda i: flex_trace[i])
            peak_flex_travel = flex_trace[peak_flex_idx]
        else:
            # No FlexZone declared: only tiny non-rigid overlap could be considered
            peak_flex_idx = max(range(travel_end), key=lambda i: samples[i].clash_mm3)
            peak_flex_travel = (
                samples[peak_flex_idx].clash_mm3
                if rigid_trace[peak_flex_idx] <= RIGID_CLASH_THRESHOLD_MM3
                else 0.0
            )
        peak_flex = max(flex_trace) if body.flex_zones else peak_flex_travel

        detent_click_travel_mm: float | None = None
        if (
            peak_flex_travel >= detent_min_req
            and peak_rigid <= RIGID_CLASH_THRESHOLD_MM3
            and seated_clash <= SEATED_CLASH_THRESHOLD_MM3
        ):
            detent_click_travel_mm = samples[peak_flex_idx].travel_mm
            if not samples[peak_flex_idx].event:
                samples[peak_flex_idx].event = "detent_click"

        # Determine PASS / WARN / FAIL status
        if peak_rigid > RIGID_CLASH_THRESHOLD_MM3:
            status = CheckStatus.FAIL
            msg = (
                f"Hard clash along insertion path at travel {worst_rigid_travel:.2f} mm: "
                f"peak rigid overlap {peak_rigid:.4f} mm^3 (> {RIGID_CLASH_THRESHOLD_MM3:.2f} mm^3) "
                f"against {', '.join(sorted(all_clashing))}."
            )
        elif seated_clash > SEATED_CLASH_THRESHOLD_MM3:
            status = CheckStatus.FAIL
            msg = (
                f"Seated interference at t=0.0: {seated_clash:.4f} mm^3 "
                f"(> {SEATED_CLASH_THRESHOLD_MM3:.2f} mm^3) against {', '.join(sorted(all_clashing))}."
            )
        elif flex_exceeded:
            status = CheckStatus.FAIL
            details = ", ".join(
                f"{fz.name}={max_per_zone[fz.name]:.3f}>{fz.expected_max_mm3:.3f} mm^3"
                for fz in body.flex_zones
                if fz.name in flex_exceeded
            )
            msg = f"Flex-zone engagement exceeded limit ({details})."
        elif body.expect_detent:
            if detent_click_travel_mm is None or peak_flex_travel < detent_min_req:
                status = CheckStatus.WARN
                msg = (
                    f"Expected snap-detent engagement (>= {detent_min_req:.2f} mm^3) "
                    f"but observed peak flex overlap {peak_flex_travel:.4f} mm^3 along "
                    f"{total_travel:.1f} mm path."
                )
            else:
                status = CheckStatus.PASS
                msg = (
                    f"Insertion clear with snap-detent click at {detent_click_travel_mm:.2f} mm "
                    f"(peak flex {peak_flex_travel:.3f} mm^3, seated {seated_clash:.4f} mm^3)."
                )
        else:
            status = CheckStatus.PASS
            extra = (
                f", flex click @ {detent_click_travel_mm:.2f} mm ({peak_flex_travel:.3f} mm^3)"
                if detent_click_travel_mm is not None
                else ""
            )
            msg = (
                f"Insertion path clear over {total_travel:.1f} mm "
                f"(peak rigid {peak_rigid:.4f} mm^3, seated {seated_clash:.4f} mm^3{extra})."
            )

        report.trajectories.append(
            PartTrajectory(
                part_id=body.id,
                samples=samples,
                peak_clash_mm3=peak_total,
                detent_click_travel_mm=detent_click_travel_mm,
                status=status,
            )
        )
        report.checks.append(
            CheckResult(
                category="kinematics",
                name=f"insert_{body.id}",
                status=status,
                message=msg,
                metrics={
                    "part_id": body.id,
                    "insertion_order": body.insertion_order,
                    "total_travel_mm": round(total_travel, 4),
                    "samples": len(samples),
                    "peak_clash_mm3": round(peak_total, 6),
                    "peak_rigid_clash_mm3": round(peak_rigid, 6),
                    "peak_flex_overlap_mm3": round(peak_flex, 6),
                    "seated_clash_mm3": round(seated_clash, 6),
                    "detent_click_travel_mm": (
                        None
                        if detent_click_travel_mm is None
                        else round(detent_click_travel_mm, 4)
                    ),
                    "clashing_obstacles": sorted(all_clashing),
                },
            )
        )
        installed[body.id] = body_idx


# ---------------------------------------------------------------------------
# 2. 6-DOF Retention / Escape Probes
# ---------------------------------------------------------------------------


def _select_retention_obstacles(
    spec: AssemblySpec,
    check: RetentionCheck,
    indexed_shapes: dict[str, _IndexedShape],
) -> dict[str, _IndexedShape]:
    """Select obstacle bodies active during a `RetentionCheck`."""
    all_bodies: list[PartSpec | HardwareRef] = [*spec.parts, *spec.hardware]
    order_by_id = {b.id: b.insertion_order for b in all_bodies}

    if not check.after_parts:
        return {
            body_id: shape
            for body_id, shape in indexed_shapes.items()
            if body_id != check.part_id
        }

    after_set = set(check.after_parts)
    max_order = max(order_by_id[dep] for dep in after_set)
    return {
        b.id: indexed_shapes[b.id]
        for b in all_bodies
        if b.id != check.part_id and (b.insertion_order <= max_order or b.id in after_set)
    }


def _probe_axis_overlap(
    part_idx: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
    unit_axis: Vec3,
    distance_mm: float,
) -> float:
    offset: Vec3 = (
        distance_mm * unit_axis[0],
        distance_mm * unit_axis[1],
        distance_mm * unit_axis[2],
    )
    moved = part_idx.translated(offset)
    total = 0.0
    for obs in obstacles.values():
        vol, _ = intersect_indexed(moved, obs)
        total += vol
    return total


def _free_travel(
    part_idx: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
    unit_axis: Vec3,
    limit_mm: float,
) -> float:
    """Distance the part can move before touching something (PLAY_STEP_MM resolution)."""
    for k in range(1, math.ceil(limit_mm / PLAY_STEP_MM - 1e-9) + 1):
        overlap = _probe_axis_overlap(part_idx, obstacles, unit_axis, k * PLAY_STEP_MM)
        if overlap > RETENTION_BLOCK_THRESHOLD_MM3:
            return round((k - 1) * PLAY_STEP_MM, 4)
    return limit_mm


def _measure_play(
    check: RetentionCheck,
    part_idx: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
) -> dict[str, float]:
    """Free travel per axis, with opposite directions summed into one `a/b` entry."""
    limit = max(check.probe_distances_mm)
    travel = [
        (u, _free_travel(part_idx, obstacles, u, limit))
        for u in (_normalize_vec3(a) for a in check.axes)
    ]
    play: dict[str, float] = {}
    used: set[int] = set()
    for i, (u, dist) in enumerate(travel):
        if i in used:
            continue
        label, total = _format_axis(u), dist
        for j in range(i + 1, len(travel)):
            v, other = travel[j]
            if j not in used and sum(a * b for a, b in zip(u, v, strict=True)) < -0.9999:
                used.add(j)
                label, total = f"{label}/{_format_axis(v)}", dist + other
                break
        play[label] = round(total, 3)
    return play


def _detent_fine_probe_distances(probe_distances: list[float]) -> list[float]:
    """Generate intermediate probe distances to avoid stepping over narrow snap detents."""
    max_d = max(probe_distances)
    existing = set(probe_distances)
    candidates: list[float] = []

    # Dense near-field probes (every 0.5 mm up to min(max_d, 10 mm))
    near_limit = min(max_d, 10.0)
    step = 0.5
    d = step
    while d < near_limit - 1e-6:
        if all(abs(d - e) > 1e-4 for e in existing):
            candidates.append(round(d, 4))
        d += step

    # Uniform sweep across the remaining range up to max_d
    n_uniform = 16
    for k in range(1, n_uniform):
        u_d = round((k / n_uniform) * max_d, 4)
        if all(abs(u_d - e) > 1e-4 for e in existing) and all(
            abs(u_d - c) > 1e-4 for c in candidates
        ):
            candidates.append(u_d)

    return sorted(candidates)


def run_retention(spec: AssemblySpec, report: SimulationReport) -> None:
    """Probe post-assembly retention along declared axes (`assert_blocked`/`assert_detent`/`allow_free`)."""
    if not spec.retention_checks:
        report.checks.append(
            CheckResult(
                category="retention",
                name="retention_probes",
                status=CheckStatus.SKIP,
                message="No retention checks declared in AssemblySpec.",
            )
        )
        return

    _, indexed_shapes = _get_cached_shapes(spec, report)

    # Count (part_id, mode) pairs so duplicate combinations get disambiguating indices
    pair_totals: dict[tuple[str, str], int] = {}
    for chk in spec.retention_checks:
        key = (chk.part_id, chk.mode)
        pair_totals[key] = pair_totals.get(key, 0) + 1
    pair_seen: dict[tuple[str, str], int] = {}

    for check in spec.retention_checks:
        key = (check.part_id, check.mode)
        pair_seen[key] = pair_seen.get(key, 0) + 1
        suffix = f"_{pair_seen[key]}" if pair_totals[key] > 1 else ""
        check_name = f"retention_{check.part_id}_{check.mode}{suffix}"

        part_idx = indexed_shapes[check.part_id]
        obstacles = _select_retention_obstacles(spec, check, indexed_shapes)
        base_distances = sorted({float(d) for d in check.probe_distances_mm})

        axis_results: dict[str, dict[str, Any]] = {}
        failed_axes: list[str] = []

        for raw_axis in check.axes:
            u = _normalize_vec3(raw_axis)
            ax_label = _format_axis(u)

            probes: dict[str, float] = {}
            peak_vol = 0.0
            peak_dist = base_distances[0]

            for d in base_distances:
                vol = _probe_axis_overlap(part_idx, obstacles, u, d)
                probes[f"{d:g}"] = round(vol, 6)
                if vol > peak_vol:
                    peak_vol = vol
                    peak_dist = d

            # For assert_detent, if coarse probes missed a narrow bump, sweep finely
            # and track the local peak rather than stopping on the first leading edge.
            if check.mode == "assert_detent" and peak_vol <= RETENTION_BLOCK_THRESHOLD_MM3:
                found_spike = False
                for d in _detent_fine_probe_distances(base_distances):
                    vol = _probe_axis_overlap(part_idx, obstacles, u, d)
                    if vol > peak_vol:
                        peak_vol = vol
                        peak_dist = d
                        probes[f"{d:g}"] = round(vol, 6)
                        if peak_vol > RETENTION_BLOCK_THRESHOLD_MM3:
                            found_spike = True
                    elif found_spike and vol < peak_vol - 1e-6:
                        break

            if check.mode == "assert_blocked":
                passed = peak_vol > RETENTION_BLOCK_THRESHOLD_MM3
            elif check.mode == "assert_detent":
                passed = peak_vol > RETENTION_BLOCK_THRESHOLD_MM3
            else:  # allow_free
                passed = peak_vol <= RETENTION_BLOCK_THRESHOLD_MM3

            if not passed:
                failed_axes.append(ax_label)

            axis_results[ax_label] = {
                "axis": [round(c, 6) for c in u],
                "peak_clash_mm3": round(peak_vol, 6),
                "peak_distance_mm": round(peak_dist, 4),
                "passed": passed,
                "probes_mm3": probes,
            }

        all_passed = not failed_axes
        play: dict[str, float] = {}
        if all_passed and check.mode == "assert_blocked" and check.max_play_mm is not None:
            play = _measure_play(check, part_idx, obstacles)
        loose = {ax: d for ax, d in play.items() if d > check.max_play_mm + 1e-6}
        status = CheckStatus.PASS if all_passed and not loose else CheckStatus.FAIL
        label_prefix = f"{check.label}: " if check.label else ""

        if check.mode == "assert_blocked":
            if all_passed:
                min_block = min(r["peak_clash_mm3"] for r in axis_results.values())
                msg = (
                    f"{label_prefix}'{check.part_id}' blocked on all {len(axis_results)} axis/axes "
                    f"(min blocking overlap {min_block:.3f} mm^3)."
                )
            else:
                details = ", ".join(
                    f"{ax}={axis_results[ax]['peak_clash_mm3']:.4f} mm^3" for ax in failed_axes
                )
                msg = (
                    f"{label_prefix}'{check.part_id}' escaped freely along {details} "
                    f"(<= {RETENTION_BLOCK_THRESHOLD_MM3:.2f} mm^3)."
                )
        elif check.mode == "assert_detent":
            if all_passed:
                details = ", ".join(
                    f"{ax}={r['peak_clash_mm3']:.3f} mm^3 @ {r['peak_distance_mm']:.1f} mm"
                    for ax, r in axis_results.items()
                )
                msg = f"{label_prefix}'{check.part_id}' detent retention confirmed ({details})."
            else:
                details = ", ".join(
                    f"{ax}={axis_results[ax]['peak_clash_mm3']:.4f} mm^3" for ax in failed_axes
                )
                msg = (
                    f"{label_prefix}'{check.part_id}' has zero snap-detent resistance along "
                    f"{details} (<= {RETENTION_BLOCK_THRESHOLD_MM3:.2f} mm^3)."
                )
        else:  # allow_free
            if all_passed:
                max_free = max(r["peak_clash_mm3"] for r in axis_results.values())
                msg = (
                    f"{label_prefix}'{check.part_id}' releases freely along "
                    f"{', '.join(axis_results.keys())} (max overlap {max_free:.4f} mm^3)."
                )
            else:
                details = ", ".join(
                    f"{ax}={axis_results[ax]['peak_clash_mm3']:.3f} mm^3 @ "
                    f"{axis_results[ax]['peak_distance_mm']:.1f} mm"
                    for ax in failed_axes
                )
                msg = (
                    f"{label_prefix}'{check.part_id}' unexpectedly blocked along {details} "
                    f"(expected free release)."
                )

        if play:
            msg += " Play: " + ", ".join(f"{ax} {d:.1f} mm" for ax, d in play.items()) + "."
            if loose:
                msg += f" Too loose along {', '.join(loose)} (limit {check.max_play_mm:g} mm)."

        report.checks.append(
            CheckResult(
                category="retention",
                name=check_name,
                status=status,
                message=msg,
                metrics={
                    "part_id": check.part_id,
                    "mode": check.mode,
                    "label": check.label,
                    "obstacles": sorted(obstacles.keys()),
                    "axes": axis_results,
                    "failed_axes": failed_axes,
                    "play_mm": play,
                },
            )
        )


# ---------------------------------------------------------------------------
# 3. Functional Actuation Travel Checks
# ---------------------------------------------------------------------------


def _eval_linear_actuation(
    check: ActuationCheck,
    moving: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
    unit_axis: Vec3,
) -> CheckResult:
    initial_clearance = _min_distance_to_obstacles(moving, obstacles)
    max_clash = 0.0
    worst_disp = 0.0
    clashing_obs: set[str] = set()
    final_moved = moving

    for k in range(check.steps + 1):
        disp = (k / check.steps) * check.stroke_mm
        offset: Vec3 = (disp * unit_axis[0], disp * unit_axis[1], disp * unit_axis[2])
        moved = moving.translated(offset)
        if k == check.steps:
            final_moved = moved

        step_clash = 0.0
        for obs_id, obs in obstacles.items():
            vol, _ = intersect_indexed(moved, obs)
            if vol > 0.0:
                step_clash += vol
                clashing_obs.add(obs_id)

        if step_clash > max_clash:
            max_clash = step_clash
            worst_disp = disp

    final_clearance = _min_distance_to_obstacles(final_moved, obstacles)

    clash_fail = max_clash > check.max_clash_mm3
    clearance_fail = (
        final_clearance is not None and final_clearance < check.min_clearance_mm - 1e-6
    )
    status = CheckStatus.FAIL if (clash_fail or clearance_fail) else CheckStatus.PASS

    label_prefix = f"{check.label}: " if check.label else ""
    if status == CheckStatus.PASS:
        clr_txt = "n/a" if final_clearance is None else f"{final_clearance:.2f} mm"
        init_txt = "n/a" if initial_clearance is None else f"{initial_clearance:.2f} mm"
        msg = (
            f"{label_prefix}Linear stroke {check.stroke_mm:.2f} mm along {_format_axis(unit_axis)} "
            f"clear (max clash {max_clash:.4f} mm^3, gap {init_txt} -> {clr_txt}, "
            f"min req {check.min_clearance_mm:.2f} mm)."
        )
    else:
        reasons: list[str] = []
        if clash_fail:
            reasons.append(
                f"clash {max_clash:.4f} mm^3 (> {check.max_clash_mm3:.2f} mm^3) at "
                f"stroke {worst_disp:.2f} mm against {', '.join(sorted(clashing_obs))}"
            )
        if clearance_fail and final_clearance is not None:
            reasons.append(
                f"remaining clearance {final_clearance:.2f} mm < required "
                f"{check.min_clearance_mm:.2f} mm"
            )
        msg = f"{label_prefix}Linear actuation failed: {'; '.join(reasons)}."

    return CheckResult(
        category="actuation",
        name=check.id,
        status=status,
        message=msg,
        metrics={
            "part_id": check.part_id,
            "kind": check.kind,
            "axis": [round(c, 6) for c in unit_axis],
            "stroke_mm": float(check.stroke_mm),
            "steps": int(check.steps),
            "max_clash_mm3": round(max_clash, 6),
            "worst_stroke_mm": round(worst_disp, 4),
            "initial_clearance_mm": (
                None if initial_clearance is None else round(initial_clearance, 4)
            ),
            "min_clearance_mm": (
                None if final_clearance is None else round(final_clearance, 4)
            ),
            "required_clearance_mm": float(check.min_clearance_mm),
            "clashing_obstacles": sorted(clashing_obs),
        },
    )


def _eval_rotary_actuation(
    check: ActuationCheck,
    moving_shape: Any,
    obstacles: dict[str, _IndexedShape],
    unit_axis: Vec3,
) -> CheckResult:
    rot_axis = Axis(check.origin, unit_axis)
    max_clash = 0.0
    worst_angle = 0.0
    clashing_obs: set[str] = set()
    min_clearance: float | None = None

    for k in range(check.steps + 1):
        angle = (k / check.steps) * check.angle_deg
        rotated_shape = moving_shape if abs(angle) <= 1e-9 else moving_shape.rotate(rot_axis, angle)
        rotated_idx = _IndexedShape.from_shape(rotated_shape)

        step_clash = 0.0
        for obs_id, obs in obstacles.items():
            vol, _ = intersect_indexed(rotated_idx, obs)
            if vol > 0.0:
                step_clash += vol
                clashing_obs.add(obs_id)

        if step_clash > max_clash:
            max_clash = step_clash
            worst_angle = angle

        if obstacles and (check.min_clearance_mm > 0.0 or k == 0):
            clr = _min_distance_to_obstacles(rotated_idx, obstacles)
            if clr is not None and (min_clearance is None or clr < min_clearance):
                min_clearance = clr

    if max_clash > 1e-6:
        min_clearance = 0.0

    clash_fail = max_clash > check.max_clash_mm3
    clearance_fail = (
        check.min_clearance_mm > 0.0
        and min_clearance is not None
        and min_clearance < check.min_clearance_mm - 1e-6
    )
    status = CheckStatus.FAIL if (clash_fail or clearance_fail) else CheckStatus.PASS

    label_prefix = f"{check.label}: " if check.label else ""
    if status == CheckStatus.PASS:
        clr_txt = "n/a" if min_clearance is None else f"{min_clearance:.2f} mm"
        msg = (
            f"{label_prefix}Rotary sweep {check.angle_deg:.1f} deg about {_format_axis(unit_axis)} "
            f"clear (max clash {max_clash:.4f} mm^3, min clearance {clr_txt})."
        )
    else:
        reasons: list[str] = []
        if clash_fail:
            reasons.append(
                f"clash {max_clash:.4f} mm^3 (> {check.max_clash_mm3:.2f} mm^3) at "
                f"{worst_angle:.1f} deg against {', '.join(sorted(clashing_obs))}"
            )
        if clearance_fail and min_clearance is not None:
            reasons.append(
                f"min clearance {min_clearance:.2f} mm < required {check.min_clearance_mm:.2f} mm"
            )
        msg = f"{label_prefix}Rotary actuation failed: {'; '.join(reasons)}."

    return CheckResult(
        category="actuation",
        name=check.id,
        status=status,
        message=msg,
        metrics={
            "part_id": check.part_id,
            "kind": check.kind,
            "axis": [round(c, 6) for c in unit_axis],
            "origin": [float(c) for c in check.origin],
            "angle_deg": float(check.angle_deg),
            "steps": int(check.steps),
            "max_clash_mm3": round(max_clash, 6),
            "worst_angle_deg": round(worst_angle, 4),
            "min_clearance_mm": None if min_clearance is None else round(min_clearance, 4),
            "required_clearance_mm": float(check.min_clearance_mm),
            "clashing_obstacles": sorted(clashing_obs),
        },
    )


def _eval_plug_sweep_actuation(
    check: ActuationCheck,
    tool_idx: _IndexedShape,
    obstacles: dict[str, _IndexedShape],
    unit_axis: Vec3,
) -> CheckResult:
    max_clash = 0.0
    worst_disp = 0.0
    clashing_obs: set[str] = set()
    min_clearance: float | None = None

    for k in range(check.steps + 1):
        disp = (k / check.steps) * check.stroke_mm
        offset: Vec3 = (disp * unit_axis[0], disp * unit_axis[1], disp * unit_axis[2])
        moved = tool_idx.translated(offset)

        step_clash = 0.0
        for obs_id, obs in obstacles.items():
            vol, _ = intersect_indexed(moved, obs)
            if vol > 0.0:
                step_clash += vol
                clashing_obs.add(obs_id)

        if step_clash > max_clash:
            max_clash = step_clash
            worst_disp = disp

        if obstacles and (check.min_clearance_mm > 0.0 or k == check.steps):
            clr = _min_distance_to_obstacles(moved, obstacles)
            if clr is not None and (min_clearance is None or clr < min_clearance):
                min_clearance = clr

    if max_clash > 1e-6:
        min_clearance = 0.0

    clash_fail = max_clash > check.max_clash_mm3
    clearance_fail = (
        check.min_clearance_mm > 0.0
        and min_clearance is not None
        and min_clearance < check.min_clearance_mm - 1e-6
    )
    status = CheckStatus.FAIL if (clash_fail or clearance_fail) else CheckStatus.PASS

    label_prefix = f"{check.label}: " if check.label else ""
    if status == CheckStatus.PASS:
        clr_txt = "n/a" if min_clearance is None else f"{min_clearance:.2f} mm"
        msg = (
            f"{label_prefix}Plug sweep {check.stroke_mm:.2f} mm along {_format_axis(unit_axis)} "
            f"clear (max clash {max_clash:.4f} mm^3, min clearance {clr_txt})."
        )
    else:
        reasons: list[str] = []
        if clash_fail:
            reasons.append(
                f"clash {max_clash:.4f} mm^3 (> {check.max_clash_mm3:.2f} mm^3) at "
                f"travel {worst_disp:.2f} mm against {', '.join(sorted(clashing_obs))}"
            )
        if clearance_fail and min_clearance is not None:
            reasons.append(
                f"min clearance {min_clearance:.2f} mm < required {check.min_clearance_mm:.2f} mm"
            )
        msg = f"{label_prefix}Plug sweep failed: {'; '.join(reasons)}."

    return CheckResult(
        category="actuation",
        name=check.id,
        status=status,
        message=msg,
        metrics={
            "part_id": check.part_id,
            "kind": check.kind,
            "axis": [round(c, 6) for c in unit_axis],
            "origin": [float(c) for c in check.origin],
            "stroke_mm": float(check.stroke_mm),
            "steps": int(check.steps),
            "max_clash_mm3": round(max_clash, 6),
            "worst_stroke_mm": round(worst_disp, 4),
            "min_clearance_mm": None if min_clearance is None else round(min_clearance, 4),
            "required_clearance_mm": float(check.min_clearance_mm),
            "clashing_obstacles": sorted(clashing_obs),
        },
    )


def run_actuation(spec: AssemblySpec, report: SimulationReport) -> None:
    """Evaluate functional actuation sweeps (`linear`, `rotary`, `plug_sweep`)."""
    if not spec.actuation_checks:
        report.checks.append(
            CheckResult(
                category="actuation",
                name="actuation_sweeps",
                status=CheckStatus.SKIP,
                message="No actuation checks declared in AssemblySpec.",
            )
        )
        return

    world_shapes, indexed_shapes = _get_cached_shapes(spec, report)

    for check in spec.actuation_checks:
        excluded = {check.part_id, *check.ignore_parts}
        obstacles = {
            body_id: shape
            for body_id, shape in indexed_shapes.items()
            if body_id not in excluded
        }
        unit_axis = _normalize_vec3(check.axis)

        if check.kind == "linear":
            result = _eval_linear_actuation(
                check, indexed_shapes[check.part_id], obstacles, unit_axis
            )
        elif check.kind == "rotary":
            result = _eval_rotary_actuation(
                check, world_shapes[check.part_id], obstacles, unit_axis
            )
        elif check.kind == "plug_sweep":
            if check.tool_builder is not None:
                raw_tool = check.tool_builder()
                if raw_tool is None:
                    raise ValueError(
                        f"tool_builder for actuation check '{check.id}' returned None."
                    )
                placed_tool = place_shape(raw_tool, location=check.origin)
                tool_idx = _IndexedShape.from_shape(placed_tool)
            else:
                tool_idx = indexed_shapes[check.part_id]
            result = _eval_plug_sweep_actuation(check, tool_idx, obstacles, unit_axis)
        else:
            raise ValueError(f"Unsupported actuation kind: {check.kind!r}")

        report.checks.append(result)


def export_assembly_keyframes(
    spec: AssemblySpec,
    report: SimulationReport | None = None,
) -> dict[str, Any]:
    """Serialize `spec` insertion trajectories and phases into viewer keyframe JSON.

    Produces a normalized timeline (`t` in `[0.0, 1.0]`, where `0.0` is the
    starting fixture and `1.0` is fully assembled) plus per-part insertion steps
    (`delta`, `rotation_deg`, `rotation_axis`, `rotation_origin`), `rides_with`
    links, `expect_detent` / detent click timing, and cable endpoint links.
    """
    traj_by_id: dict[str, PartTrajectory] = {}
    if report is not None:
        for traj in report.trajectories:
            traj_by_id[traj.part_id] = traj

    part_ids = {p.id for p in spec.parts}
    all_bodies: list[PartSpec | HardwareRef] = spec.ordered_bodies()

    # Map carrier_id -> riders that travel with it
    riders_by_carrier: dict[str, list[str]] = {}
    for body in all_bodies:
        if body.rides_with:
            riders_by_carrier.setdefault(body.rides_with, []).append(body.id)

    def _serialize_steps(path: tuple[InsertionStep, ...]) -> tuple[list[dict[str, Any]], float]:
        if not path:
            return [], 0.0
        raw_travels = [max(step.travel_mm, 1e-6) for step in path]
        total_travel = sum(step.travel_mm for step in path)
        # Give short rotary steps a visual floor of 25% of the phase so twists read clearly
        weights = [max(tr, 0.25 * sum(raw_travels) / len(raw_travels)) for tr in raw_travels]
        w_sum = sum(weights)
        out: list[dict[str, Any]] = []
        cursor = 0.0
        for step, w in zip(path, weights, strict=True):
            t0 = cursor / w_sum
            cursor += w
            t1 = cursor / w_sum
            out.append(
                {
                    "label": step.label,
                    "delta": [round(float(c), 4) for c in step.delta],
                    "rotation_deg": round(float(step.rotation_deg), 4),
                    "rotation_axis": [round(float(c), 6) for c in step.rotation_axis],
                    "rotation_origin": [round(float(c), 4) for c in step.rotation_origin],
                    "travel_mm": round(float(step.travel_mm), 3),
                    "t_start": round(t0, 6),
                    "t_end": round(t1, 6),
                }
            )
        return out, total_travel

    parts_out: dict[str, dict[str, Any]] = {}
    for body in all_bodies:
        eff_path = spec.effective_insertion_path(body)
        steps_out, total_travel = _serialize_steps(eff_path)
        traj = traj_by_id.get(body.id)
        detent_mm = traj.detent_click_travel_mm if traj is not None else None
        detent_frac: float | None = None
        if detent_mm is not None and total_travel > 1e-9:
            detent_frac = max(0.0, min(1.0, float(detent_mm) / total_travel))
        elif body.expect_detent and total_travel > 1e-9:
            detent_frac = 0.9

        parts_out[body.id] = {
            "id": body.id,
            "kind": "printed" if body.id in part_ids else "electronics",
            "insertion_order": int(body.insertion_order),
            "rides_with": body.rides_with,
            "riders": riders_by_carrier.get(body.id, []),
            "expect_detent": bool(body.expect_detent),
            "total_travel_mm": round(float(total_travel), 3),
            "detent_travel_mm": None if detent_mm is None else round(float(detent_mm), 3),
            "detent_fraction": None if detent_frac is None else round(float(detent_frac), 4),
            "flex_zones": [fz.to_metadata_dict() for fz in body.flex_zones],
            "steps": steps_out,
        }

    # Build ordered phases from moving carriers grouped by insertion_order
    carriers_by_order: dict[int, list[PartSpec | HardwareRef]] = {}
    for body in all_bodies:
        if body.rides_with or not body.insertion_path:
            continue
        carriers_by_order.setdefault(body.insertion_order, []).append(body)

    raw_phases: list[dict[str, Any]] = []
    for order in sorted(carriers_by_order):
        carriers = carriers_by_order[order]
        primary = carriers[0]
        phase_part_ids: list[str] = []
        for c in carriers:
            phase_part_ids.append(c.id)
            phase_part_ids.extend(riders_by_carrier.get(c.id, []))
        primary_steps = parts_out[primary.id]["steps"]
        # Weight each phase by number of substeps so multi-step phases (drop + twist) breathe
        weight = max(1.0, float(len(primary_steps)))
        expect_detent = any(c.expect_detent for c in carriers)
        detent_fracs = [
            parts_out[c.id]["detent_fraction"]
            for c in carriers
            if parts_out[c.id]["detent_fraction"] is not None
        ]
        raw_phases.append(
            {
                "order": int(order),
                "label": primary_steps[0]["label"] if primary_steps else f"Install {primary.id}",
                "carrier_ids": [c.id for c in carriers],
                "part_ids": phase_part_ids,
                "expect_detent": expect_detent,
                "detent_local_frac": max(detent_fracs) if detent_fracs else None,
                "primary_steps": primary_steps,
                "weight": weight,
            }
        )

    total_weight = sum(p["weight"] for p in raw_phases) or 1.0
    phases_out: list[dict[str, Any]] = []
    seated_t_by_part: dict[str, float] = {
        bid: 0.0 for bid, pdata in parts_out.items() if not pdata["steps"]
    }
    cursor = 0.0
    for idx, rp in enumerate(raw_phases):
        t0 = cursor / total_weight
        cursor += rp["weight"]
        t1 = cursor / total_weight
        span = t1 - t0
        substeps = [
            {
                "label": st["label"] or rp["label"],
                "t_start": round(t0 + st["t_start"] * span, 6),
                "t_end": round(t0 + st["t_end"] * span, 6),
            }
            for st in rp["primary_steps"]
        ]
        detent_t = (
            round(t0 + rp["detent_local_frac"] * span, 6)
            if rp["detent_local_frac"] is not None
            else None
        )
        for pid in rp["part_ids"]:
            seated_t_by_part[pid] = t1
        phases_out.append(
            {
                "index": idx,
                "order": rp["order"],
                "label": rp["label"],
                "carrier_ids": rp["carrier_ids"],
                "part_ids": rp["part_ids"],
                "expect_detent": rp["expect_detent"],
                "detent_t": detent_t,
                "t_start": round(t0, 6),
                "t_end": round(t1, 6),
                "substeps": substeps,
            }
        )

    cables_out: list[dict[str, Any]] = []
    for cable in spec.cables:
        endpoints: list[str] = []
        for raw_ref in (cable.port_a, cable.port_b):
            try:
                hw_id, _ = parse_port_ref(raw_ref)
                endpoints.append(hw_id)
            except ValueError:
                pass
        visible_t = max((seated_t_by_part.get(ep, 1.0) for ep in endpoints), default=1.0)
        cables_out.append(
            {
                "id": cable.id,
                "endpoints": endpoints,
                "visible_from_t": round(float(visible_t), 6),
            }
        )

    duration_s = round(max(3.5, sum(p["weight"] for p in raw_phases) * 1.8), 2)
    return {
        "version": 1,
        "name": spec.name,
        "duration_s": duration_s,
        "parts": parts_out,
        "phases": phases_out,
        "cables": cables_out,
    }


__all__ = [
    "BBOX_OVERLAP_EPS",
    "DETENT_MIN_DEFAULT_MM3",
    "RETENTION_BLOCK_THRESHOLD_MM3",
    "RIGID_CLASH_THRESHOLD_MM3",
    "SEATED_CLASH_THRESHOLD_MM3",
    "build_world_shapes",
    "export_assembly_keyframes",
    "intersection_volume",
    "place_shape",
    "run_actuation",
    "run_kinematics",
    "run_retention",
]
