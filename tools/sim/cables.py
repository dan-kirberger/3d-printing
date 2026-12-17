"""Port plug keep-out & interior collision-free 3D cable slack validator.

Implements the `tools.sim.cables` runner expected by `tools/simulate_assembly.py`:
- `build_port_keepout_solid`: constructs a 3D `build123d` clearance solid along a
  port's outward exit vector.
- `check_port_keepouts`: checks every active hardware port's plug keep-out volume
  against all printed parts and other hardware bodies via exact CAD boolean
  intersection.
- `route_cable_3d`: computes a collision-free 3D interior cable path using a
  wire-radius-inflated 3D occupancy grid, 26-connected A* with turning penalty,
  line-of-sight shortcutting, and `min_bend_radius_mm` circular corner rounding.
- `compute_cable_length_and_bend_allowance`: computes exact polyline arc length
  and discretization-invariant bend allowance from cumulative turning angle.
- `run_cables`: top-level simulation runner appending port keep-out checks,
  routed `CableRouteResult` records, and slack classification checks to a
  `SimulationReport`.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
from scipy import ndimage

from models.lib.assembly_spec import AssemblySpec, CableSpec, HardwareRef, Vec3, parse_port_ref
from models.lib.vendor_parts import (
    PortMeta,
    VendorPartMeta,
    build_proxy_solid,
    compute_port_world_pose,
    get_vendor_part,
)
from tools.sim.report import CableRouteResult, CheckResult, CheckStatus, SimulationReport

__all__ = [
    "build_port_keepout_solid",
    "check_port_keepouts",
    "compute_cable_length_and_bend_allowance",
    "route_cable_3d",
    "run_cables",
]

_DEFAULT_STANDOFF_MM = 0.5
_DEFAULT_CLASH_THRESHOLD_MM3 = 0.1
_DEFAULT_LEAD_OUT_MM = 6.0
_MAX_GRID_VOXELS = 400_000
_BEND_ALLOWANCE_FACTOR = 0.25


# ---------------------------------------------------------------------------
# Internal vector & CAD geometry helpers
# ---------------------------------------------------------------------------


def _normalize(v: Vec3) -> tuple[float, float, float]:
    mag = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if mag <= 1e-12:
        raise ValueError(f"Direction vector must be non-zero, got {v!r}")
    return (v[0] / mag, v[1] / mag, v[2] / mag)


def _cross(a: Vec3, b: Vec3) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _place_shape(shape: Any, location: Vec3, rotation_deg: Vec3) -> Any:
    """Move a build123d shape into world pose matching `Location(location, rotation_deg)`."""
    from build123d import Location

    if location == (0.0, 0.0, 0.0) and rotation_deg == (0.0, 0.0, 0.0):
        return shape
    return shape.moved(Location(location, rotation_deg))


def _bboxes_overlap(shape_a: Any, shape_b: Any, eps: float = 1e-6) -> bool:
    """Fast axis-aligned bounding-box overlap pre-filter for two build123d shapes."""
    bb_a = shape_a.bounding_box()
    bb_b = shape_b.bounding_box()
    return (
        bb_a.max.X >= bb_b.min.X - eps
        and bb_a.min.X <= bb_b.max.X + eps
        and bb_a.max.Y >= bb_b.min.Y - eps
        and bb_a.min.Y <= bb_b.max.Y + eps
        and bb_a.max.Z >= bb_b.min.Z - eps
        and bb_a.min.Z <= bb_b.max.Z + eps
    )


def _intersection_volume_mm3(shape_a: Any, shape_b: Any) -> float:
    """Return exact OCCT boolean intersection volume (mm^3) between two build123d shapes."""
    from build123d import ShapeList

    if not _bboxes_overlap(shape_a, shape_b):
        return 0.0

    inter = shape_a & shape_b
    if inter is None:
        return 0.0
    if isinstance(inter, ShapeList):
        return sum(max(0.0, float(s.volume)) for s in inter.solids())
    solids = inter.solids() if hasattr(inter, "solids") else []
    if solids:
        return sum(max(0.0, float(s.volume)) for s in solids)
    return max(0.0, float(getattr(inter, "volume", 0.0)))


def _shape_to_trimeshes(shape: Any, tolerance: float = 0.2) -> list[trimesh.Trimesh]:
    """Tessellate a build123d Part/Solid/Compound directly into trimesh objects in memory."""
    solids = list(shape.solids()) if hasattr(shape, "solids") else [shape]
    if not solids:
        solids = [shape]

    meshes: list[trimesh.Trimesh] = []
    for solid in solids:
        verts, tris = solid.tessellate(tolerance)
        if not verts or not tris:
            continue
        v_arr = np.array([(v.X, v.Y, v.Z) for v in verts], dtype=np.float64)
        f_arr = np.array(tris, dtype=np.int64)
        mesh = trimesh.Trimesh(vertices=v_arr, faces=f_arr, process=True)
        if len(mesh.faces) > 0:
            meshes.append(mesh)
    return meshes


def _collect_active_ports(spec: AssemblySpec) -> dict[str, list[str]]:
    """Collect ordered unique active port names for each HardwareRef in `spec`."""
    active: dict[str, list[str]] = {hw.id: list(dict.fromkeys(hw.active_ports)) for hw in spec.hardware}
    for cable in spec.cables:
        for raw_ref in (cable.port_a, cable.port_b):
            try:
                hw_id, port_name = parse_port_ref(raw_ref)
            except ValueError:
                continue
            if hw_id in active and port_name not in active[hw_id]:
                active[hw_id].append(port_name)
    return active


def _build_all_body_shapes(
    spec: AssemblySpec,
    *,
    registry_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Instantiate and world-place all printed parts and hardware solids."""
    part_shapes: dict[str, Any] = {}
    for part in spec.parts:
        raw = part.builder()
        part_shapes[part.id] = _place_shape(raw, part.final_location, part.final_rotation_deg)

    hw_shapes: dict[str, Any] = {}
    for hw in spec.hardware:
        raw_hw = (
            hw.builder()
            if hw.builder is not None
            else build_proxy_solid(hw.vendor_part_id, path=registry_path)
        )
        hw_shapes[hw.id] = _place_shape(raw_hw, hw.location, hw.rotation_deg)

    return part_shapes, hw_shapes


# ---------------------------------------------------------------------------
# 1. Port Plug Keep-Out Solid & Clash Checker
# ---------------------------------------------------------------------------


def build_port_keepout_solid(
    world_origin: Vec3,
    world_exit_dir: Vec3,
    keepout_box: tuple[float, float, float],
    *,
    standoff_mm: float = _DEFAULT_STANDOFF_MM,
) -> Any:
    """Build a `build123d.Part` plug keep-out box oriented along `world_exit_dir`.

    The box starts `standoff_mm` (default `0.5 mm`) clear of `world_origin` along
    `world_exit_dir` so it does not self-intersect the connector or PCB face,
    extends `depth_mm` along `world_exit_dir`, and has cross-section
    `width_mm x height_mm` (with `height_mm` aligned to world `+Z` when `world_exit_dir`
    is horizontal).

    Args:
        world_origin: Port datum `(x, y, z)` in world coordinates (mm).
        world_exit_dir: Outward plug/cable exit direction vector (normalized internally).
        keepout_box: `(width_mm, height_mm, depth_mm)` positive clearance dimensions.
        standoff_mm: Axial offset from `world_origin` along `world_exit_dir` (mm).

    Returns:
        A watertight `build123d.Part` representing the plug keep-out volume.
    """
    from build123d import Align, Box, BuildPart, Locations, Plane

    width_mm, height_mm, depth_mm = (float(keepout_box[0]), float(keepout_box[1]), float(keepout_box[2]))
    if width_mm <= 0.0 or height_mm <= 0.0 or depth_mm <= 0.0:
        raise ValueError(f"keepout_box dimensions must all be > 0, got {keepout_box!r}")

    z_axis = _normalize(world_exit_dir)
    up_hint: Vec3 = (0.0, 0.0, 1.0) if abs(_dot(z_axis, (0.0, 0.0, 1.0))) < 0.99 else (0.0, 1.0, 0.0)
    x_axis = _normalize(_cross(up_hint, z_axis))

    start_origin: Vec3 = (
        float(world_origin[0]) + standoff_mm * z_axis[0],
        float(world_origin[1]) + standoff_mm * z_axis[1],
        float(world_origin[2]) + standoff_mm * z_axis[2],
    )
    plane = Plane(origin=start_origin, x_dir=x_axis, z_dir=z_axis)

    with BuildPart() as keepout_part:
        with Locations(plane):
            Box(width_mm, height_mm, depth_mm, align=(Align.CENTER, Align.CENTER, Align.MIN))

    return keepout_part.part


def check_port_keepouts(
    spec: AssemblySpec,
    *,
    clash_threshold_mm3: float = _DEFAULT_CLASH_THRESHOLD_MM3,
    standoff_mm: float = _DEFAULT_STANDOFF_MM,
    registry_path: Path | None = None,
    _body_shapes: dict[str, Any] | None = None,
) -> list[CheckResult]:
    """Validate plug keep-out clearance for every active hardware port in `spec`.

    Active ports are the union of each `HardwareRef.active_ports` and any ports
    referenced in `spec.cables` for that hardware ID. Each port's keep-out solid is
    intersected against all printed `spec.parts` and all OTHER hardware bodies
    (excluding the port's own hardware body).
    """
    active_by_hw = _collect_active_ports(spec)
    if not any(active_by_hw.values()):
        return []

    if _body_shapes is None:
        part_shapes, hw_shapes = _build_all_body_shapes(spec, registry_path=registry_path)
        body_shapes: dict[str, Any] = {**part_shapes, **hw_shapes}
    else:
        body_shapes = _body_shapes

    results: list[CheckResult] = []
    for hw in spec.hardware:
        port_names = active_by_hw.get(hw.id, [])
        if not port_names:
            continue

        try:
            meta = get_vendor_part(hw.vendor_part_id, path=registry_path)
        except KeyError as exc:
            results.append(
                CheckResult(
                    category="cables",
                    name=f"port_keepout:{hw.id}",
                    status=CheckStatus.FAIL,
                    message=str(exc),
                    metrics={"hardware_id": hw.id, "vendor_part_id": hw.vendor_part_id},
                )
            )
            continue

        for port_name in port_names:
            port_fqn = f"{hw.id}.{port_name}"
            port_meta = meta.ports.get(port_name)
            if port_meta is None:
                known = ", ".join(sorted(meta.ports))
                results.append(
                    CheckResult(
                        category="cables",
                        name=f"port_keepout:{port_fqn}",
                        status=CheckStatus.FAIL,
                        message=(
                            f"Port '{port_fqn}' not defined on vendor part '{hw.vendor_part_id}' "
                            f"(available ports: {known or 'none'})."
                        ),
                        metrics={
                            "port": port_fqn,
                            "hardware_id": hw.id,
                            "port_name": port_name,
                            "vendor_part_id": hw.vendor_part_id,
                        },
                    )
                )
                continue

            world_origin, world_exit_dir = compute_port_world_pose(
                port_meta, hw.location, hw.rotation_deg
            )
            keepout_solid = build_port_keepout_solid(
                world_origin,
                world_exit_dir,
                port_meta.plug_keepout_box,
                standoff_mm=standoff_mm,
            )

            offending: dict[str, float] = {}
            total_clash = 0.0
            for obs_id, obs_shape in body_shapes.items():
                if obs_id == hw.id:
                    continue
                vol = _intersection_volume_mm3(keepout_solid, obs_shape)
                if vol > 1e-6:
                    total_clash += vol
                    offending[obs_id] = vol

            if total_clash > clash_threshold_mm3:
                offending_sorted = dict(
                    sorted(offending.items(), key=lambda item: item[1], reverse=True)
                )
                clash_summary = ", ".join(
                    f"{oid} ({vol:.2f} mm³)" for oid, vol in offending_sorted.items()
                )
                results.append(
                    CheckResult(
                        category="cables",
                        name=f"port_keepout:{port_fqn}",
                        status=CheckStatus.FAIL,
                        message=(
                            f"Port '{port_fqn}' ({port_meta.connector_type}) plug keep-out "
                            f"clashes ({total_clash:.2f} mm³) with {clash_summary}."
                        ),
                        metrics={
                            "port": port_fqn,
                            "hardware_id": hw.id,
                            "port_name": port_name,
                            "connector_type": port_meta.connector_type,
                            "clash_mm3": round(total_clash, 4),
                            "offending_obstacles": {
                                oid: round(vol, 4) for oid, vol in offending_sorted.items()
                            },
                            "world_origin": [round(c, 3) for c in world_origin],
                            "world_exit_dir": [round(c, 4) for c in world_exit_dir],
                            "keepout_box_mm": [float(c) for c in port_meta.plug_keepout_box],
                        },
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="cables",
                        name=f"port_keepout:{port_fqn}",
                        status=CheckStatus.PASS,
                        message=(
                            f"Port '{port_fqn}' ({port_meta.connector_type}) plug keep-out "
                            f"clear (0.00 mm³ clash)."
                        ),
                        metrics={
                            "port": port_fqn,
                            "hardware_id": hw.id,
                            "port_name": port_name,
                            "connector_type": port_meta.connector_type,
                            "clash_mm3": 0.0,
                            "offending_obstacles": {},
                            "world_origin": [round(c, 3) for c in world_origin],
                            "world_exit_dir": [round(c, 4) for c in world_exit_dir],
                            "keepout_box_mm": [float(c) for c in port_meta.plug_keepout_box],
                        },
                    )
                )

    return results


# ---------------------------------------------------------------------------
# 2. Pure-NumPy Collision Primitives (No rtree/embree Dependency)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ObstacleTriData:
    """Concatenated obstacle triangle arrays & per-triangle AABBs for fast collision tests."""

    v0: np.ndarray  # (K, 3)
    v1: np.ndarray  # (K, 3)
    v2: np.ndarray  # (K, 3)
    tri_min: np.ndarray  # (K, 3)
    tri_max: np.ndarray  # (K, 3)
    per_mesh_tris: tuple[np.ndarray, ...]  # Each (M_i, 3, 3) for parity containment

    @property
    def is_empty(self) -> bool:
        return len(self.v0) == 0


def _compile_obstacle_data(obstacle_meshes: Sequence[trimesh.Trimesh]) -> _ObstacleTriData:
    per_mesh: list[np.ndarray] = []
    for mesh in obstacle_meshes:
        if mesh is None or len(mesh.faces) == 0:
            continue
        tris = np.asarray(mesh.triangles, dtype=np.float64)
        if len(tris) > 0:
            per_mesh.append(tris)

    if not per_mesh:
        empty = np.empty((0, 3), dtype=np.float64)
        return _ObstacleTriData(empty, empty, empty, empty, empty, ())

    all_tris = np.concatenate(per_mesh, axis=0)
    v0 = all_tris[:, 0, :]
    v1 = all_tris[:, 1, :]
    v2 = all_tris[:, 2, :]
    tri_min = np.minimum(np.minimum(v0, v1), v2)
    tri_max = np.maximum(np.maximum(v0, v1), v2)
    return _ObstacleTriData(v0, v1, v2, tri_min, tri_max, tuple(per_mesh))


def _point_to_triangle_distance_sq(
    pts: np.ndarray,
    a: np.ndarray,
    b: np.ndarray,
    c: np.ndarray,
) -> np.ndarray:
    """Exact squared Euclidean distance from points `pts` (N, 3) to triangle `(a, b, c)`."""
    ab = b - a
    ac = c - a
    ap = pts - a

    d1 = ap @ ab
    d2 = ap @ ac

    bp = pts - b
    d3 = bp @ ab
    d4 = bp @ ac

    cp = pts - c
    d5 = cp @ ab
    d6 = cp @ ac

    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4

    # Default: interior face projection
    denom_face = va + vb + vc
    safe_face = np.where(np.abs(denom_face) > 1e-18, denom_face, 1.0)
    v_face = vb / safe_face
    w_face = vc / safe_face
    closest = a[None, :] + v_face[:, None] * ab[None, :] + w_face[:, None] * ac[None, :]

    # Edge BC
    bc_d1 = d4 - d3
    bc_d2 = d5 - d6
    mask_bc = (va <= 0.0) & (bc_d1 >= 0.0) & (bc_d2 >= 0.0)
    if np.any(mask_bc):
        denom_bc = bc_d1[mask_bc] + bc_d2[mask_bc]
        w_bc = np.where(denom_bc > 1e-18, bc_d1[mask_bc] / np.where(denom_bc > 1e-18, denom_bc, 1.0), 0.0)
        closest[mask_bc] = b[None, :] + w_bc[:, None] * (c - b)[None, :]

    # Edge AC
    mask_ac = (vb <= 0.0) & (d2 >= 0.0) & (d6 <= 0.0)
    if np.any(mask_ac):
        denom_ac = d2[mask_ac] - d6[mask_ac]
        w_ac = np.where(denom_ac > 1e-18, d2[mask_ac] / np.where(denom_ac > 1e-18, denom_ac, 1.0), 0.0)
        closest[mask_ac] = a[None, :] + w_ac[:, None] * ac[None, :]

    # Edge AB
    mask_ab = (vc <= 0.0) & (d1 >= 0.0) & (d3 <= 0.0)
    if np.any(mask_ab):
        denom_ab = d1[mask_ab] - d3[mask_ab]
        v_ab = np.where(denom_ab > 1e-18, d1[mask_ab] / np.where(denom_ab > 1e-18, denom_ab, 1.0), 0.0)
        closest[mask_ab] = a[None, :] + v_ab[:, None] * ab[None, :]

    # Vertices A, B, C
    mask_c = (d6 >= 0.0) & (d5 <= d6)
    if np.any(mask_c):
        closest[mask_c] = c

    mask_b = (d3 >= 0.0) & (d4 <= d3)
    if np.any(mask_b):
        closest[mask_b] = b

    mask_a = (d1 <= 0.0) & (d2 <= 0.0)
    if np.any(mask_a):
        closest[mask_a] = a

    diff = pts - closest
    return np.einsum("ij,ij->i", diff, diff)


def _point_is_inside_obstacles(pt: np.ndarray, obs: _ObstacleTriData) -> bool:
    """Exact odd-even Z-ray parity test checking whether `pt` lies inside any obstacle mesh."""
    if obs.is_empty:
        return False
    px = float(pt[0]) + 1.37e-5
    py = float(pt[1]) + 2.71e-5
    pz = float(pt[2])

    for tris in obs.per_mesh_tris:
        v0 = tris[:, 0, :]
        v1 = tris[:, 1, :]
        v2 = tris[:, 2, :]

        # Quick XY AABB filter
        min_x = np.minimum(np.minimum(v0[:, 0], v1[:, 0]), v2[:, 0])
        max_x = np.maximum(np.maximum(v0[:, 0], v1[:, 0]), v2[:, 0])
        min_y = np.minimum(np.minimum(v0[:, 1], v1[:, 1]), v2[:, 1])
        max_y = np.maximum(np.maximum(v0[:, 1], v1[:, 1]), v2[:, 1])
        cand = (min_x <= px) & (max_x >= px) & (min_y <= py) & (max_y >= py)
        if not np.any(cand):
            continue

        a = v0[cand]
        b = v1[cand]
        c = v2[cand]
        det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        non_deg = np.abs(det) > 1e-12
        if not np.any(non_deg):
            continue

        a, b, c, det = a[non_deg], b[non_deg], c[non_deg], det[non_deg]
        alpha = ((b[:, 1] - c[:, 1]) * (px - c[:, 0]) + (c[:, 0] - b[:, 0]) * (py - c[:, 1])) / det
        beta = ((c[:, 1] - a[:, 1]) * (px - c[:, 0]) + (a[:, 0] - c[:, 0]) * (py - c[:, 1])) / det
        gamma = 1.0 - alpha - beta
        hit = (alpha >= 0.0) & (beta >= 0.0) & (gamma >= 0.0)
        if not np.any(hit):
            continue

        z_hit = alpha[hit] * a[hit, 2] + beta[hit] * b[hit, 2] + gamma[hit] * c[hit, 2]
        crossings = int(np.count_nonzero(z_hit > pz))
        if crossings % 2 == 1:
            return True
    return False


def _segment_hits_triangles(p0: np.ndarray, p1: np.ndarray, obs: _ObstacleTriData) -> bool:
    """Vectorized Möller–Trumbore ray-segment vs triangle mesh intersection test."""
    if obs.is_empty:
        return False

    seg_min = np.minimum(p0, p1) - 1e-6
    seg_max = np.maximum(p0, p1) + 1e-6
    cand = np.all((obs.tri_max >= seg_min) & (obs.tri_min <= seg_max), axis=1)
    if not np.any(cand):
        return False

    v0 = obs.v0[cand]
    v1 = obs.v1[cand]
    v2 = obs.v2[cand]

    d = p1 - p0
    e1 = v1 - v0
    e2 = v2 - v0
    h = np.cross(d, e2)
    a = np.einsum("ij,ij->i", e1, h)
    valid = np.abs(a) > 1e-10
    if not np.any(valid):
        return False

    v0 = v0[valid]
    e1 = e1[valid]
    e2 = e2[valid]
    h = h[valid]
    f = 1.0 / a[valid]

    s = p0 - v0
    u = f * np.einsum("ij,ij->i", s, h)
    ok_u = (u >= -1e-6) & (u <= 1.0 + 1e-6)
    if not np.any(ok_u):
        return False

    s_u = s[ok_u]
    e1_u = e1[ok_u]
    e2_u = e2[ok_u]
    f_u = f[ok_u]
    u_u = u[ok_u]

    q = np.cross(s_u, e1_u)
    v = f_u * (q @ d)
    ok_v = (v >= -1e-6) & (u_u + v <= 1.0 + 1e-6)
    if not np.any(ok_v):
        return False

    t = f_u[ok_v] * np.einsum("ij,ij->i", e2_u[ok_v], q[ok_v])
    return bool(np.any((t >= -1e-6) & (t <= 1.0 + 1e-6)))


def _segment_is_clear(
    p0: np.ndarray,
    p1: np.ndarray,
    obs: _ObstacleTriData,
    wire_radius: float,
) -> bool:
    """Return True if segment `p0 -> p1` avoids obstacles with full `wire_radius` clearance."""
    if obs.is_empty:
        return True
    if _segment_hits_triangles(p0, p1, obs):
        return False
    if wire_radius <= 1e-6:
        return True

    seg_min = np.minimum(p0, p1) - wire_radius
    seg_max = np.maximum(p0, p1) + wire_radius
    cand = np.all((obs.tri_max >= seg_min) & (obs.tri_min <= seg_max), axis=1)
    if not np.any(cand):
        return True

    seg_len = float(np.linalg.norm(p1 - p0))
    step = max(0.5, min(wire_radius, 1.5))
    n_samples = max(2, int(math.ceil(seg_len / step)) + 1)
    ts = np.linspace(0.0, 1.0, n_samples)
    samples = p0[None, :] + ts[:, None] * (p1 - p0)[None, :]

    r_sq = max(0.0, wire_radius - 1e-3) ** 2
    cand_indices = np.flatnonzero(cand)
    for idx in cand_indices:
        d_sq = _point_to_triangle_distance_sq(samples, obs.v0[idx], obs.v1[idx], obs.v2[idx])
        if np.any(d_sq < r_sq):
            return False
    return True


def _build_occupancy_grid(
    obs: _ObstacleTriData,
    key_points: Sequence[np.ndarray],
    wire_radius: float,
    voxel_pitch_mm: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build `(xs, ys, zs, occupied, near_obstacle)` 3D grids for collision-free A*."""
    pts_arr = np.vstack(key_points)
    if not obs.is_empty:
        lo = np.minimum(obs.tri_min.min(axis=0), pts_arr.min(axis=0))
        hi = np.maximum(obs.tri_max.max(axis=0), pts_arr.max(axis=0))
    else:
        lo = pts_arr.min(axis=0)
        hi = pts_arr.max(axis=0)

    margin = max(12.0, 3.0 * voxel_pitch_mm + wire_radius)
    lo = lo - margin
    hi = hi + margin

    pitch = float(voxel_pitch_mm)
    spans = hi - lo
    counts = np.maximum(2, np.ceil(spans / pitch).astype(int) + 1)
    total = int(counts[0]) * int(counts[1]) * int(counts[2])
    if total > _MAX_GRID_VOXELS:
        scale = (total / _MAX_GRID_VOXELS) ** (1.0 / 3.0)
        pitch *= scale
        counts = np.maximum(2, np.ceil(spans / pitch).astype(int) + 1)

    xs = lo[0] + np.arange(int(counts[0]), dtype=np.float64) * pitch
    ys = lo[1] + np.arange(int(counts[1]), dtype=np.float64) * pitch
    zs = lo[2] + np.arange(int(counts[2]), dtype=np.float64) * pitch
    nx, ny, nz = len(xs), len(ys), len(zs)

    occupied = np.zeros((nx, ny, nz), dtype=bool)
    near_surface = np.zeros((nx, ny, nz), dtype=bool)

    if obs.is_empty:
        return xs, ys, zs, occupied, near_surface

    # 1. Exact interior occupancy via Z-scanline odd-even parity per obstacle mesh
    jitter_x = 1.37e-5
    jitter_y = 2.71e-5
    x_min_g, y_min_g, z_min_g = float(xs[0]), float(ys[0]), float(zs[0])

    for tris in obs.per_mesh_tris:
        parity = np.zeros((nx, ny, nz), dtype=np.uint8)
        for tri in tris:
            a, b, c = tri[0], tri[1], tri[2]
            det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(det) < 1e-12:
                continue

            tx_lo = min(a[0], b[0], c[0])
            tx_hi = max(a[0], b[0], c[0])
            ty_lo = min(a[1], b[1], c[1])
            ty_hi = max(a[1], b[1], c[1])

            ix0 = max(0, int(math.floor((tx_lo - x_min_g) / pitch)))
            ix1 = min(nx - 1, int(math.ceil((tx_hi - x_min_g) / pitch)))
            iy0 = max(0, int(math.floor((ty_lo - y_min_g) / pitch)))
            iy1 = min(ny - 1, int(math.ceil((ty_hi - y_min_g) / pitch)))
            if ix0 > ix1 or iy0 > iy1:
                continue

            sub_x = xs[ix0 : ix1 + 1] + jitter_x
            sub_y = ys[iy0 : iy1 + 1] + jitter_y
            gx, gy = np.meshgrid(sub_x, sub_y, indexing="ij")

            alpha = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / det
            beta = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / det
            gamma = 1.0 - alpha - beta
            hit = (alpha >= 0.0) & (beta >= 0.0) & (gamma >= 0.0)
            if not np.any(hit):
                continue

            rel_ix, rel_iy = np.nonzero(hit)
            z_hits = alpha[hit] * a[2] + beta[hit] * b[2] + gamma[hit] * c[2]
            iz_arr = np.searchsorted(zs, z_hits, side="left")
            valid_z = iz_arr < nz
            if np.any(valid_z):
                np.bitwise_xor.at(
                    parity,
                    (ix0 + rel_ix[valid_z], iy0 + rel_iy[valid_z], iz_arr[valid_z]),
                    1,
                )

        inside = np.bitwise_xor.accumulate(parity, axis=2).astype(bool)
        occupied |= inside

    # 2. Exact surface proximity inflation by wire_radius + near-surface tagging for thin-wall protection
    r_sq = wire_radius * wire_radius
    near_pad = pitch + wire_radius
    for idx in range(len(obs.v0)):
        t_lo = obs.tri_min[idx]
        t_hi = obs.tri_max[idx]

        # Tag voxels in triangle's expanded AABB for thin-wall edge verification in A*
        nx0 = max(0, int(math.floor((t_lo[0] - near_pad - x_min_g) / pitch)))
        nx1 = min(nx - 1, int(math.ceil((t_hi[0] + near_pad - x_min_g) / pitch)))
        ny0 = max(0, int(math.floor((t_lo[1] - near_pad - y_min_g) / pitch)))
        ny1 = min(ny - 1, int(math.ceil((t_hi[1] + near_pad - y_min_g) / pitch)))
        nz0 = max(0, int(math.floor((t_lo[2] - near_pad - z_min_g) / pitch)))
        nz1 = min(nz - 1, int(math.ceil((t_hi[2] + near_pad - z_min_g) / pitch)))
        if nx0 <= nx1 and ny0 <= ny1 and nz0 <= nz1:
            near_surface[nx0 : nx1 + 1, ny0 : ny1 + 1, nz0 : nz1 + 1] = True

        if wire_radius <= 1e-6:
            continue

        ix0 = max(0, int(math.floor((t_lo[0] - wire_radius - x_min_g) / pitch)))
        ix1 = min(nx - 1, int(math.ceil((t_hi[0] + wire_radius - x_min_g) / pitch)))
        iy0 = max(0, int(math.floor((t_lo[1] - wire_radius - y_min_g) / pitch)))
        iy1 = min(ny - 1, int(math.ceil((t_hi[1] + wire_radius - y_min_g) / pitch)))
        iz0 = max(0, int(math.floor((t_lo[2] - wire_radius - z_min_g) / pitch)))
        iz1 = min(nz - 1, int(math.ceil((t_hi[2] + wire_radius - z_min_g) / pitch)))
        if ix0 > ix1 or iy0 > iy1 or iz0 > iz1:
            continue

        sub_occ = occupied[ix0 : ix1 + 1, iy0 : iy1 + 1, iz0 : iz1 + 1]
        if np.all(sub_occ):
            continue

        free_rel = np.argwhere(~sub_occ)
        pts = np.column_stack(
            (
                xs[ix0 + free_rel[:, 0]],
                ys[iy0 + free_rel[:, 1]],
                zs[iz0 + free_rel[:, 2]],
            )
        )
        d_sq = _point_to_triangle_distance_sq(pts, obs.v0[idx], obs.v1[idx], obs.v2[idx])
        hit_rel = free_rel[d_sq <= r_sq]
        if len(hit_rel) > 0:
            occupied[ix0 + hit_rel[:, 0], iy0 + hit_rel[:, 1], iz0 + hit_rel[:, 2]] = True

    near_obstacle = near_surface | ndimage.binary_dilation(occupied, structure=np.ones((3, 3, 3)))
    return xs, ys, zs, occupied, near_obstacle


# ---------------------------------------------------------------------------
# 3. 3D A* Pathfinder, Shortcutting, Corner Rounding & Length/Bend Metrics
# ---------------------------------------------------------------------------

_NEIGHBORS_26: tuple[tuple[int, int, int, float], ...] = tuple(
    (dx, dy, dz, math.sqrt(dx * dx + dy * dy + dz * dz))
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if not (dx == 0 and dy == 0 and dz == 0)
)


def _snap_to_free_voxel(
    pt: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    zs: np.ndarray,
    occupied: np.ndarray,
    obs: _ObstacleTriData,
    wire_radius: float,
) -> tuple[int, int, int] | None:
    """Map a world point to the nearest reachable free voxel index."""
    nx, ny, nz = occupied.shape
    ix = int(np.clip(np.argmin(np.abs(xs - pt[0])), 0, nx - 1))
    iy = int(np.clip(np.argmin(np.abs(ys - pt[1])), 0, ny - 1))
    iz = int(np.clip(np.argmin(np.abs(zs - pt[2])), 0, nz - 1))

    if not occupied[ix, iy, iz]:
        cand_pt = np.array([xs[ix], ys[iy], zs[iz]], dtype=np.float64)
        if not _segment_hits_triangles(pt, cand_pt, obs):
            return (ix, iy, iz)

    # Search nearby 1- and 2-voxel shells for a free voxel with clear sightline from `pt`
    best: tuple[float, tuple[int, int, int]] | None = None
    for radius in (1, 2):
        for dx in range(-radius, radius + 1):
            cx = ix + dx
            if not (0 <= cx < nx):
                continue
            for dy in range(-radius, radius + 1):
                cy = iy + dy
                if not (0 <= cy < ny):
                    continue
                for dz in range(-radius, radius + 1):
                    cz = iz + dz
                    if not (0 <= cz < nz) or occupied[cx, cy, cz]:
                        continue
                    cand_pt = np.array([xs[cx], ys[cy], zs[cz]], dtype=np.float64)
                    dist = float(np.linalg.norm(cand_pt - pt))
                    if best is not None and dist >= best[0]:
                        continue
                    if _segment_is_clear(pt, cand_pt, obs, min(wire_radius, 0.5)):
                        best = (dist, (cx, cy, cz))
        if best is not None:
            return best[1]
    return None


def _astar_3d(
    start_ijk: tuple[int, int, int],
    goal_ijk: tuple[int, int, int],
    start_dir: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    zs: np.ndarray,
    occupied: np.ndarray,
    near_obstacle: np.ndarray,
    obs: _ObstacleTriData,
) -> list[np.ndarray] | None:
    """26-connected 3D A* with gentle turning penalty and exact thin-wall edge guard."""
    nx, ny, nz = occupied.shape
    pitch = float(xs[1] - xs[0]) if nx > 1 else 1.0
    turn_weight = 0.15 * pitch

    stride_x = ny * nz
    stride_y = nz

    def to_flat(i: int, j: int, k: int) -> int:
        return i * stride_x + j * stride_y + k

    def to_ijk(flat: int) -> tuple[int, int, int]:
        i, rem = divmod(flat, stride_x)
        j, k = divmod(rem, stride_y)
        return i, j, k

    start_flat = to_flat(*start_ijk)
    goal_flat = to_flat(*goal_ijk)
    gx, gy, gz = xs[goal_ijk[0]], ys[goal_ijk[1]], zs[goal_ijk[2]]

    n_total = nx * ny * nz
    g_score = np.full(n_total, np.inf, dtype=np.float64)
    came_from = np.full(n_total, -1, dtype=np.int32)
    closed = np.zeros(n_total, dtype=bool)

    g_score[start_flat] = 0.0
    sx, sy, sz = xs[start_ijk[0]], ys[start_ijk[1]], zs[start_ijk[2]]
    h0 = math.sqrt((gx - sx) ** 2 + (gy - sy) ** 2 + (gz - sz) ** 2)
    open_heap: list[tuple[float, int]] = [(h0, start_flat)]

    while open_heap:
        _, cur = heapq.heappop(open_heap)
        if closed[cur]:
            continue
        if cur == goal_flat:
            # Reconstruct voxel path
            chain: list[np.ndarray] = []
            node = cur
            while node != -1:
                ci, cj, ck = to_ijk(node)
                chain.append(np.array([xs[ci], ys[cj], zs[ck]], dtype=np.float64))
                node = int(came_from[node])
            chain.reverse()
            return chain

        closed[cur] = True
        ci, cj, ck = to_ijk(cur)
        cur_g = float(g_score[cur])
        cur_near = bool(near_obstacle[ci, cj, ck])
        cur_pt = np.array([xs[ci], ys[cj], zs[ck]], dtype=np.float64)

        parent = int(came_from[cur])
        if parent != -1:
            pi, pj, pk = to_ijk(parent)
            pdx, pdy, pdz = ci - pi, cj - pj, ck - pk
            pmag = math.sqrt(pdx * pdx + pdy * pdy + pdz * pdz)
            prev_u = (pdx / pmag, pdy / pmag, pdz / pmag)
        else:
            prev_u = (float(start_dir[0]), float(start_dir[1]), float(start_dir[2]))

        for dx, dy, dz, norm_step in _NEIGHBORS_26:
            ni, nj, nk = ci + dx, cj + dy, ck + dz
            if not (0 <= ni < nx and 0 <= nj < ny and 0 <= nk < nz):
                continue
            if occupied[ni, nj, nk]:
                continue
            n_flat = to_flat(ni, nj, nk)
            if closed[n_flat]:
                continue

            # Prevent cutting diagonally through solid corners
            if (dx != 0) + (dy != 0) + (dz != 0) >= 2:
                blocked_axes = 0
                if dx != 0 and occupied[ni, cj, ck]:
                    blocked_axes += 1
                if dy != 0 and occupied[ci, nj, ck]:
                    blocked_axes += 1
                if dz != 0 and occupied[ci, cj, nk]:
                    blocked_axes += 1
                if blocked_axes >= 2:
                    continue

            # Exact thin-wall segment check only when adjacent to obstacles
            if cur_near and near_obstacle[ni, nj, nk]:
                nxt_pt = np.array([xs[ni], ys[nj], zs[nk]], dtype=np.float64)
                if _segment_hits_triangles(cur_pt, nxt_pt, obs):
                    continue

            step_u = (dx / norm_step, dy / norm_step, dz / norm_step)
            cos_turn = max(-1.0, min(1.0, prev_u[0] * step_u[0] + prev_u[1] * step_u[1] + prev_u[2] * step_u[2]))
            turn_pen = turn_weight * (1.0 - cos_turn)
            tentative_g = cur_g + norm_step * pitch + turn_pen

            if tentative_g < g_score[n_flat]:
                g_score[n_flat] = tentative_g
                came_from[n_flat] = cur
                nx_p, ny_p, nz_p = xs[ni], ys[nj], zs[nk]
                h = math.sqrt((gx - nx_p) ** 2 + (gy - ny_p) ** 2 + (gz - nz_p) ** 2)
                heapq.heappush(open_heap, (tentative_g + h, n_flat))

    return None


def _shortcut_polyline(
    pts: list[np.ndarray],
    obs: _ObstacleTriData,
    wire_radius: float,
) -> list[np.ndarray]:
    """Greedy line-of-sight string-pulling keeping endpoints fixed."""
    if len(pts) <= 2:
        return list(pts)

    result: list[np.ndarray] = [pts[0]]
    i = 0
    n = len(pts)
    while i < n - 1:
        best_j = i + 1
        for j in range(n - 1, i + 1, -1):
            if _segment_is_clear(pts[i], pts[j], obs, wire_radius):
                best_j = j
                break
        result.append(pts[best_j])
        i = best_j
    return result


def _round_polyline_corners(
    pts: list[np.ndarray],
    min_bend_radius_mm: float,
    obs: _ObstacleTriData,
    wire_radius: float,
    arc_samples: int = 5,
) -> list[np.ndarray]:
    """Round sharp interior bends using circular arcs respecting `min_bend_radius_mm`."""
    if len(pts) <= 2 or min_bend_radius_mm <= 0.0:
        return list(pts)

    rounded: list[np.ndarray] = [pts[0]]
    n = len(pts)
    for i in range(1, n - 1):
        p_prev = rounded[-1]
        p_cur = pts[i]
        p_next = pts[i + 1]

        v_in = p_cur - p_prev
        v_out = p_next - p_cur
        len_in = float(np.linalg.norm(v_in))
        len_out = float(np.linalg.norm(v_out))
        if len_in < 1e-4 or len_out < 1e-4:
            continue

        u_in = v_in / len_in
        u_out = v_out / len_out
        cos_th = float(np.clip(np.dot(u_in, u_out), -1.0, 1.0))
        theta = math.acos(cos_th)

        if theta <= 0.15 or theta >= math.pi - 0.05:
            rounded.append(p_cur)
            continue

        tan_half = math.tan(0.5 * theta)
        t_max = min(0.45 * len_in, 0.45 * len_out)
        t_ideal = min(min_bend_radius_mm * tan_half, t_max)

        placed_arc = False
        for scale in (1.0, 0.5):
            t_dist = t_ideal * scale
            if t_dist < 0.25:
                break
            r_eff = t_dist / tan_half
            t1 = p_cur - t_dist * u_in
            n_perp = u_out - cos_th * u_in
            n_mag = float(np.linalg.norm(n_perp))
            if n_mag < 1e-9:
                break
            n_perp /= n_mag

            center = t1 + r_eff * n_perp
            r_start = -r_eff * n_perp
            r_ortho = r_eff * u_in

            angles = np.linspace(0.0, theta, arc_samples)
            arc_pts = [
                center + math.cos(float(a)) * r_start + math.sin(float(a)) * r_ortho
                for a in angles
            ]

            # Verify every chord of the rounded corner remains collision-free
            # (skip clearance check on segments touching port faces at index 1 / n-2 if needed)
            arc_clear = all(
                _segment_is_clear(arc_pts[k], arc_pts[k + 1], obs, wire_radius)
                for k in range(len(arc_pts) - 1)
            )
            if arc_clear:
                rounded.extend(arc_pts)
                placed_arc = True
                break

        if not placed_arc:
            rounded.append(p_cur)

    rounded.append(pts[-1])

    # Deduplicate near-coincident consecutive points while keeping exact start/end
    deduped: list[np.ndarray] = [rounded[0]]
    for pt in rounded[1:-1]:
        if float(np.linalg.norm(pt - deduped[-1])) > 1e-3:
            deduped.append(pt)
    if float(np.linalg.norm(rounded[-1] - deduped[-1])) > 1e-6:
        deduped.append(rounded[-1])
    elif len(deduped) == 1:
        deduped.append(rounded[-1])
    else:
        deduped[-1] = rounded[-1]
    return deduped


def route_cable_3d(
    start_pt: Vec3,
    start_dir: Vec3,
    end_pt: Vec3,
    end_dir: Vec3,
    obstacle_meshes: Sequence[trimesh.Trimesh],
    *,
    wire_diameter_mm: float = 2.0,
    min_bend_radius_mm: float = 6.0,
    voxel_pitch_mm: float = 3.0,
    lead_out_mm: float = _DEFAULT_LEAD_OUT_MM,
) -> list[tuple[float, float, float]] | None:
    """Compute a collision-free 3D interior cable route between two connector ports.

    Exits straight along `start_dir` by `lead_out_mm`, searches a wire-radius-inflated
    3D voxel occupancy grid with 26-connected A* (including a gentle turning penalty),
    shortcuts with exact line-of-sight clearance checks, rounds interior bends to
    respect `min_bend_radius_mm`, and enters `end_pt` along `end_dir`.

    Returns:
        Ordered list of `(x, y, z)` 3D waypoints starting at `start_pt` and ending
        at `end_pt`, or `None` if no collision-free path exists.
    """
    if wire_diameter_mm <= 0.0:
        raise ValueError(f"wire_diameter_mm must be > 0, got {wire_diameter_mm}")
    if voxel_pitch_mm <= 0.0:
        raise ValueError(f"voxel_pitch_mm must be > 0, got {voxel_pitch_mm}")

    p_start = np.array(start_pt, dtype=np.float64)
    p_end = np.array(end_pt, dtype=np.float64)
    s_dir = np.array(_normalize(start_dir), dtype=np.float64)
    e_dir = np.array(_normalize(end_dir), dtype=np.float64)
    wire_radius = 0.5 * float(wire_diameter_mm)

    # Scale lead-out slightly only when opposing ports face each other very closely
    direct_vec = p_end - p_start
    direct_dist = float(np.linalg.norm(direct_vec))
    eff_lead = float(lead_out_mm)
    if direct_dist > 1e-6 and direct_dist < 2.0 * eff_lead:
        u_direct = direct_vec / direct_dist
        if float(np.dot(u_direct, s_dir)) > 0.5 and float(np.dot(-u_direct, e_dir)) > 0.5:
            eff_lead = max(1.5, 0.35 * direct_dist)

    lead_a = p_start + eff_lead * s_dir
    lead_b = p_end + eff_lead * e_dir

    obs = _compile_obstacle_data(obstacle_meshes)

    # Verify port lead-out boots are not blocked by solid obstacles
    standoff = min(0.5, 0.25 * eff_lead)
    boot_a_start = p_start + standoff * s_dir
    boot_b_start = p_end + standoff * e_dir
    if _segment_hits_triangles(boot_a_start, lead_a, obs) or _point_is_inside_obstacles(lead_a, obs):
        return None
    if _segment_hits_triangles(boot_b_start, lead_b, obs) or _point_is_inside_obstacles(lead_b, obs):
        return None

    # Fast exact path if lead_a -> lead_b already has completely clear line-of-sight
    if _segment_is_clear(lead_a, lead_b, obs, wire_radius):
        interior = [lead_a, lead_b]
    else:
        xs, ys, zs, occupied, near_obstacle = _build_occupancy_grid(
            obs,
            key_points=(p_start, lead_a, lead_b, p_end),
            wire_radius=wire_radius,
            voxel_pitch_mm=voxel_pitch_mm,
        )
        start_ijk = _snap_to_free_voxel(lead_a, xs, ys, zs, occupied, obs, wire_radius)
        goal_ijk = _snap_to_free_voxel(lead_b, xs, ys, zs, occupied, obs, wire_radius)
        if start_ijk is None or goal_ijk is None:
            return None

        raw_voxel_path = _astar_3d(
            start_ijk,
            goal_ijk,
            s_dir,
            xs,
            ys,
            zs,
            occupied,
            near_obstacle,
            obs,
        )
        if raw_voxel_path is None:
            return None

        candidate_interior = [lead_a, *raw_voxel_path, lead_b]
        interior = _shortcut_polyline(candidate_interior, obs, wire_radius)

    full_chain = [p_start, *interior, p_end]
    smoothed = _round_polyline_corners(
        full_chain,
        min_bend_radius_mm=float(min_bend_radius_mm),
        obs=obs,
        wire_radius=wire_radius,
    )
    return [(float(pt[0]), float(pt[1]), float(pt[2])) for pt in smoothed]


def compute_cable_length_and_bend_allowance(
    waypoints_3d: Sequence[Vec3],
    min_bend_radius_mm: float,
) -> tuple[float, float]:
    """Compute polyline arc length and cumulative bend allowance (mm).

    The bend allowance scales linearly with `min_bend_radius_mm` and total cumulative
    turning angle along the polyline (`0.25 * min_bend_radius_mm * total_turn_rad`),
    making it zero for straight runs, monotonically increasing with bend severity,
    and invariant to circular arc discretization.
    """
    if len(waypoints_3d) < 2:
        return (0.0, 0.0)

    pts = [np.array(wp, dtype=np.float64) for wp in waypoints_3d]
    seg_dirs: list[np.ndarray] = []
    routed_length = 0.0

    for idx in range(len(pts) - 1):
        delta = pts[idx + 1] - pts[idx]
        seg_len = float(np.linalg.norm(delta))
        if seg_len <= 1e-9:
            continue
        routed_length += seg_len
        seg_dirs.append(delta / seg_len)

    total_turn_rad = 0.0
    for idx in range(len(seg_dirs) - 1):
        cos_angle = float(np.clip(np.dot(seg_dirs[idx], seg_dirs[idx + 1]), -1.0, 1.0))
        total_turn_rad += math.acos(cos_angle)

    bend_allowance = _BEND_ALLOWANCE_FACTOR * max(0.0, float(min_bend_radius_mm)) * total_turn_rad
    return (routed_length, bend_allowance)


# ---------------------------------------------------------------------------
# 4. Top-Level Assembly Simulation Runner (`tools.sim.cables.run_cables`)
# ---------------------------------------------------------------------------


def _carve_own_port_corridors(
    hw: HardwareRef,
    hw_shape: Any,
    meta: VendorPartMeta,
    active_ports: Sequence[str],
) -> Any:
    """Subtract a hardware board's own active plug keep-outs from its routing proxy.

    Coarse bounding-box proxies (such as a tall terminal block setting `total_height_mm`
    across the whole PCB) can otherwise cover top-mounted connectors like
    `adafruit_5768.stemma`. Carving only the hardware's own active port corridors
    preserves all enclosure walls and other boards while letting wires exit cleanly.
    """
    carved = hw_shape
    for port_name in active_ports:
        port_meta = meta.ports.get(port_name)
        if port_meta is None:
            continue
        world_origin, world_exit_dir = compute_port_world_pose(
            port_meta, hw.location, hw.rotation_deg
        )
        # Start slightly behind port datum so top-mounted connector pockets clear cleanly
        corridor = build_port_keepout_solid(
            world_origin,
            world_exit_dir,
            (
                port_meta.plug_keepout_box[0] + 1.0,
                port_meta.plug_keepout_box[1] + 1.0,
                port_meta.plug_keepout_box[2] + 2.0,
            ),
            standoff_mm=-0.5,
        )
        if _bboxes_overlap(carved, corridor):
            try:
                cut = carved - corridor
                if cut is not None:
                    carved = cut
            except Exception:
                # Fall back to original shape if OCCT boolean subtraction is degenerate
                pass
    return carved


def _record_cable_failure(
    report: SimulationReport,
    cable: CableSpec,
    message: str,
) -> None:
    report.cable_routes.append(
        CableRouteResult(
            cable_id=cable.id,
            port_a=cable.port_a,
            port_b=cable.port_b,
            waypoints_3d=[],
            routed_length_mm=0.0,
            bend_allowance_mm=0.0,
            cable_length_mm=float(cable.length_mm),
            slack_mm=-float(cable.length_mm),
            status=CheckStatus.FAIL,
            message=message,
        )
    )
    report.checks.append(
        CheckResult(
            category="cables",
            name=f"cable:{cable.id}",
            status=CheckStatus.FAIL,
            message=message,
            metrics={
                "cable_id": cable.id,
                "port_a": cable.port_a,
                "port_b": cable.port_b,
                "cable_length_mm": float(cable.length_mm),
                "min_slack_mm": float(cable.min_slack_mm),
                "routed_length_mm": 0.0,
                "bend_allowance_mm": 0.0,
                "slack_mm": -float(cable.length_mm),
                "path_found": False,
            },
        )
    )


def run_cables(
    spec: AssemblySpec,
    report: SimulationReport,
    *,
    registry_path: Path | None = None,
) -> None:
    """Run port plug keep-out checks and 3D collision-free cable slack validation."""
    active_by_hw = _collect_active_ports(spec)
    has_active_ports = any(active_by_hw.values())

    if not has_active_ports and not spec.cables:
        report.checks.append(
            CheckResult(
                category="cables",
                name="cable_routing",
                status=CheckStatus.SKIP,
                message="No active hardware ports or cables declared.",
            )
        )
        return

    # 1. Build placed CAD solids once for both keep-out checks and cable routing
    part_shapes, hw_shapes = _build_all_body_shapes(spec, registry_path=registry_path)
    all_body_shapes: dict[str, Any] = {**part_shapes, **hw_shapes}

    # 2. Port plug keep-out clash verification
    keepout_checks = check_port_keepouts(
        spec,
        registry_path=registry_path,
        _body_shapes=all_body_shapes,
    )
    report.checks.extend(keepout_checks)

    if not spec.cables:
        return

    # 3. Tessellate obstacle meshes once for all cables
    hw_map = spec.hardware_map()
    vendor_meta_cache: dict[str, VendorPartMeta] = {}
    for hw in spec.hardware:
        try:
            vendor_meta_cache[hw.id] = get_vendor_part(hw.vendor_part_id, path=registry_path)
        except KeyError:
            continue

    obstacle_meshes: list[trimesh.Trimesh] = []
    for part_shape in part_shapes.values():
        obstacle_meshes.extend(_shape_to_trimeshes(part_shape))

    for hw in spec.hardware:
        hw_shape = hw_shapes[hw.id]
        meta = vendor_meta_cache.get(hw.id)
        ports = active_by_hw.get(hw.id, [])
        if meta is not None and ports:
            hw_shape = _carve_own_port_corridors(hw, hw_shape, meta, ports)
        obstacle_meshes.extend(_shape_to_trimeshes(hw_shape))

    # 4. Route each declared cable and evaluate slack
    for cable in spec.cables:
        try:
            hw_a_id, port_a_name = parse_port_ref(cable.port_a)
            hw_b_id, port_b_name = parse_port_ref(cable.port_b)
        except ValueError as exc:
            _record_cable_failure(report, cable, f"Invalid port reference: {exc}")
            continue

        hw_a = hw_map.get(hw_a_id)
        hw_b = hw_map.get(hw_b_id)
        if hw_a is None or hw_b is None:
            missing = hw_a_id if hw_a is None else hw_b_id
            _record_cable_failure(
                report,
                cable,
                f"Cable '{cable.id}' references unknown hardware id '{missing}'.",
            )
            continue

        meta_a = vendor_meta_cache.get(hw_a_id)
        meta_b = vendor_meta_cache.get(hw_b_id)
        if meta_a is None or meta_b is None:
            missing_vp = hw_a.vendor_part_id if meta_a is None else hw_b.vendor_part_id
            _record_cable_failure(
                report,
                cable,
                f"Cable '{cable.id}' references unknown vendor part '{missing_vp}'.",
            )
            continue

        port_a_meta: PortMeta | None = meta_a.ports.get(port_a_name)
        port_b_meta: PortMeta | None = meta_b.ports.get(port_b_name)
        if port_a_meta is None or port_b_meta is None:
            missing_port = cable.port_a if port_a_meta is None else cable.port_b
            _record_cable_failure(
                report,
                cable,
                f"Cable '{cable.id}' references unknown port '{missing_port}'.",
            )
            continue

        start_pt, start_dir = compute_port_world_pose(port_a_meta, hw_a.location, hw_a.rotation_deg)
        end_pt, end_dir = compute_port_world_pose(port_b_meta, hw_b.location, hw_b.rotation_deg)

        if cable.service_offset is not None:
            open_pt = tuple(s + o for s, o in zip(start_pt, cable.service_offset, strict=True))
            needed = math.dist(open_pt, end_pt) + float(cable.min_slack_mm)
            reaches = needed <= float(cable.length_mm)
            report.checks.append(
                CheckResult(
                    category="cables",
                    name=f"service_loop:{cable.id}",
                    status=CheckStatus.PASS if reaches else CheckStatus.FAIL,
                    message=(
                        f"Cable '{cable.id}' {'reaches' if reaches else 'is too short to connect'} "
                        f"with the enclosure open: needs {needed:.1f} mm including "
                        f"{cable.min_slack_mm:.1f} mm slack, has {cable.length_mm:.1f} mm."
                    ),
                    metrics={
                        "cable_id": cable.id,
                        "required_length_mm": round(needed, 3),
                        "cable_length_mm": float(cable.length_mm),
                    },
                )
            )

        waypoints = route_cable_3d(
            start_pt,
            start_dir,
            end_pt,
            end_dir,
            obstacle_meshes,
            wire_diameter_mm=cable.wire_diameter_mm,
            min_bend_radius_mm=cable.min_bend_radius_mm,
        )
        if waypoints is None:
            _record_cable_failure(
                report,
                cable,
                f"No collision-free 3D path found for cable '{cable.id}' ({cable.port_a} -> {cable.port_b}).",
            )
            continue

        routed_len, bend_allow = compute_cable_length_and_bend_allowance(
            waypoints,
            cable.min_bend_radius_mm,
        )
        required_len = routed_len + bend_allow
        slack_mm = float(cable.length_mm) - required_len

        if slack_mm < 0.0:
            status = CheckStatus.FAIL
            msg = (
                f"Cable '{cable.id}' ({cable.port_a} -> {cable.port_b}) is too short: "
                f"routed {routed_len:.1f} mm + bend {bend_allow:.1f} mm = {required_len:.1f} mm "
                f"> {cable.length_mm:.1f} mm (slack {slack_mm:+.1f} mm)."
            )
        elif slack_mm < float(cable.min_slack_mm):
            status = CheckStatus.WARN
            msg = (
                f"Cable '{cable.id}' ({cable.port_a} -> {cable.port_b}) has tight slack: "
                f"{slack_mm:+.1f} mm < min_slack {cable.min_slack_mm:.1f} mm "
                f"(routed {routed_len:.1f} mm + bend {bend_allow:.1f} mm / {cable.length_mm:.1f} mm)."
            )
        else:
            status = CheckStatus.PASS
            msg = (
                f"Cable '{cable.id}' ({cable.port_a} -> {cable.port_b}) routed cleanly: "
                f"{routed_len:.1f} mm + bend {bend_allow:.1f} mm / {cable.length_mm:.1f} mm "
                f"(slack {slack_mm:+.1f} mm >= {cable.min_slack_mm:.1f} mm)."
            )

        report.cable_routes.append(
            CableRouteResult(
                cable_id=cable.id,
                port_a=cable.port_a,
                port_b=cable.port_b,
                waypoints_3d=waypoints,
                routed_length_mm=round(routed_len, 3),
                bend_allowance_mm=round(bend_allow, 3),
                cable_length_mm=float(cable.length_mm),
                slack_mm=round(slack_mm, 3),
                status=status,
                message=msg,
            )
        )
        report.checks.append(
            CheckResult(
                category="cables",
                name=f"cable:{cable.id}",
                status=status,
                message=msg,
                metrics={
                    "cable_id": cable.id,
                    "port_a": cable.port_a,
                    "port_b": cable.port_b,
                    "cable_length_mm": float(cable.length_mm),
                    "min_slack_mm": float(cable.min_slack_mm),
                    "routed_length_mm": round(routed_len, 3),
                    "bend_allowance_mm": round(bend_allow, 3),
                    "slack_mm": round(slack_mm, 3),
                    "waypoint_count": len(waypoints),
                    "path_found": True,
                },
            )
        )
