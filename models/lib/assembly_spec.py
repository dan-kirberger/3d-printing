"""Declarative assembly simulation specification schema (`ASSEMBLY_SPEC`).

Defines frozen dataclasses and validation helpers describing multi-part mechanical
assemblies, insertion trajectories, retention probes, functional actuation sweeps,
off-the-shelf hardware references, point-to-point internal cables, and analytical
cantilever snap-fit beams.

Consumed by `tools/simulate_assembly.py` and pluggable runners in `tools/sim/`.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

Vec3 = tuple[float, float, float]
RetentionMode = Literal["assert_blocked", "assert_detent", "allow_free"]
ActuationKind = Literal["linear", "rotary", "plug_sweep"]

DEFAULT_CARDINAL_AXES: tuple[Vec3, ...] = (
    (1.0, 0.0, 0.0),
    (-1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, -1.0, 0.0),
    (0.0, 0.0, 1.0),
    (0.0, 0.0, -1.0),
)

_VALID_RETENTION_MODES = frozenset({"assert_blocked", "assert_detent", "allow_free"})
_VALID_ACTUATION_KINDS = frozenset({"linear", "rotary", "plug_sweep"})
_AXIS_EPS = 1e-9


def _is_finite_vec3(v: Any) -> bool:
    """Return True if `v` is a 3-sequence of finite real numbers."""
    if not isinstance(v, (tuple, list)) or len(v) != 3:
        return False
    return all(
        isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(float(c))
        for c in v
    )


def _vec_norm(v: Vec3) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vec_cross_norm(a: Vec3, b: Vec3) -> float:
    cx = a[1] * b[2] - a[2] * b[1]
    cy = a[2] * b[0] - a[0] * b[2]
    cz = a[0] * b[1] - a[1] * b[0]
    return math.sqrt(cx * cx + cy * cy + cz * cz)


def parse_port_ref(port_ref: str) -> tuple[str, str]:
    """Parse a `"<hardware_id>.<port_name>"` port reference into `(hardware_id, port_name)`.

    Raises `ValueError` if the reference is malformed.
    """
    if not isinstance(port_ref, str) or "." not in port_ref:
        raise ValueError(
            f"Port reference {port_ref!r} must use '<hardware_id>.<port_name>' format."
        )
    parts = port_ref.split(".")
    if len(parts) != 2:
        raise ValueError(
            f"Port reference {port_ref!r} must contain exactly one '.' separator."
        )
    hw_id, port_name = parts
    if not hw_id or not port_name or hw_id != hw_id.strip() or port_name != port_name.strip():
        raise ValueError(
            f"Port reference {port_ref!r} has empty or whitespace-padded hardware/port name."
        )
    return hw_id, port_name


@dataclass(frozen=True)
class FlexZone:
    """Axis-aligned 3D bounding box where intentional elastic interference is allowed.

    Used for snap-fit detents, compliant tabs, and PCB retention clips where a brief
    localized overlap (`expected_min_mm3 .. expected_max_mm3`) is physically expected
    during insertion or pull-out probing.
    """

    name: str
    bounds_min: Vec3
    bounds_max: Vec3
    expected_min_mm3: float = 0.05
    expected_max_mm3: float = 10.0

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "bounds_min": [float(c) for c in self.bounds_min],
            "bounds_max": [float(c) for c in self.bounds_max],
            "expected_min_mm3": float(self.expected_min_mm3),
            "expected_max_mm3": float(self.expected_max_mm3),
        }


@dataclass(frozen=True)
class InsertionStep:
    """Single linear motion segment in a part's insertion trajectory.

    Motion convention:
        `delta` is the insertion motion vector from entry toward the final seated pose.
        At normalized progress `t` in `[1.0 -> 0.0]`, the part offset relative to its
        final seated pose is `-t * delta`.

        Example: `InsertionStep(delta=(0.0, 0.0, -40.0), steps=12)` begins 40 mm above
        the final seated pose at `t = 1.0` (`offset = (0, 0, +40)`) and slides downward
        along `-Z` to `offset = (0, 0, 0)` at `t = 0.0`.
    """

    delta: Vec3
    steps: int = 12
    label: str = ""
    # Optional twist (bayonet / quarter-turn locks): right-handed rotation applied while
    # inserting, about `rotation_axis` through `rotation_origin` in seated world coordinates.
    # At most one rotary step is supported per insertion path.
    rotation_deg: float = 0.0
    rotation_axis: Vec3 = (0.0, 0.0, 1.0)
    rotation_origin: Vec3 = (0.0, 0.0, 0.0)
    rotation_radius_mm: float = 10.0  # Only used to express twist progress as arc travel

    @property
    def travel_mm(self) -> float:
        """Travel of this segment in millimeters (linear distance plus twist arc length)."""
        return _vec_norm(self.delta) + abs(math.radians(self.rotation_deg)) * self.rotation_radius_mm

    def offset_at(self, t: float) -> Vec3:
        """Return part offset `(dx, dy, dz)` from final pose at progress `t` in `[1.0 -> 0.0]`."""
        return (-t * self.delta[0], -t * self.delta[1], -t * self.delta[2])

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "delta": [float(c) for c in self.delta],
            "steps": int(self.steps),
            "label": self.label,
            "rotation_deg": float(self.rotation_deg),
            "rotation_axis": [float(c) for c in self.rotation_axis],
            "rotation_origin": [float(c) for c in self.rotation_origin],
        }


@dataclass(frozen=True)
class PartSpec:
    """Declarative specification for a rigid body in an assembly."""

    id: str
    builder: Callable[[], Any]
    final_location: Vec3 = (0.0, 0.0, 0.0)
    final_rotation_deg: Vec3 = (0.0, 0.0, 0.0)
    color: tuple[float, float, float] = (0.24, 0.72, 0.56)
    insertion_order: int = 0
    insertion_path: tuple[InsertionStep, ...] = ()
    flex_zones: tuple[FlexZone, ...] = ()
    expect_detent: bool = False
    is_outer_shell: bool = False
    role: str = "printed"
    rides_with: str = ""  # Body this one is mounted to; inherits its insertion path

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "final_location": [float(c) for c in self.final_location],
            "final_rotation_deg": [float(c) for c in self.final_rotation_deg],
            "color": [float(c) for c in self.color],
            "insertion_order": int(self.insertion_order),
            "insertion_path": [step.to_metadata_dict() for step in self.insertion_path],
            "flex_zones": [fz.to_metadata_dict() for fz in self.flex_zones],
            "expect_detent": bool(self.expect_detent),
            "is_outer_shell": bool(self.is_outer_shell),
            "role": self.role,
            "rides_with": self.rides_with,
        }


@dataclass(frozen=True)
class RetentionCheck:
    """Post-assembly retention probe along one or more pull/push directions."""

    part_id: str
    axes: tuple[Vec3, ...] = DEFAULT_CARDINAL_AXES
    probe_distances_mm: tuple[float, ...] = (1.0, 5.0, 20.0)
    mode: RetentionMode = "assert_blocked"
    after_parts: tuple[str, ...] = ()
    label: str = ""
    # assert_blocked only: fail if the part can travel further than this. Opposite axes in the
    # same check are added together, because that total is the wobble a hand feels.
    max_play_mm: float | None = None

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "axes": [[float(c) for c in ax] for ax in self.axes],
            "probe_distances_mm": [float(d) for d in self.probe_distances_mm],
            "mode": self.mode,
            "after_parts": list(self.after_parts),
            "label": self.label,
            "max_play_mm": self.max_play_mm,
        }


@dataclass(frozen=True)
class ActuationCheck:
    """Functional motion sweep (linear button travel, rotary hinge, or external plug sweep)."""

    id: str
    part_id: str
    kind: ActuationKind
    axis: Vec3
    origin: Vec3 = (0.0, 0.0, 0.0)
    stroke_mm: float = 0.0
    angle_deg: float = 0.0
    steps: int = 10
    min_clearance_mm: float = 0.0
    max_clash_mm3: float = 0.05
    tool_builder: Callable[[], Any] | None = None
    ignore_parts: tuple[str, ...] = ()
    label: str = ""

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "part_id": self.part_id,
            "kind": self.kind,
            "axis": [float(c) for c in self.axis],
            "origin": [float(c) for c in self.origin],
            "stroke_mm": float(self.stroke_mm),
            "angle_deg": float(self.angle_deg),
            "steps": int(self.steps),
            "min_clearance_mm": float(self.min_clearance_mm),
            "max_clash_mm3": float(self.max_clash_mm3),
            "has_tool_builder": self.tool_builder is not None,
            "ignore_parts": list(self.ignore_parts),
            "label": self.label,
        }


@dataclass(frozen=True)
class HardwareRef:
    """Reference to an off-the-shelf vendor hardware component (PCB, switch, connector)."""

    id: str
    vendor_part_id: str
    location: Vec3 = (0.0, 0.0, 0.0)
    rotation_deg: Vec3 = (0.0, 0.0, 0.0)
    active_ports: tuple[str, ...] = ()
    insertion_order: int = 0
    insertion_path: tuple[InsertionStep, ...] = ()
    flex_zones: tuple[FlexZone, ...] = ()
    expect_detent: bool = False
    builder: Callable[[], Any] | None = None
    rides_with: str = ""  # Body this one is mounted to; inherits its insertion path

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "vendor_part_id": self.vendor_part_id,
            "location": [float(c) for c in self.location],
            "rotation_deg": [float(c) for c in self.rotation_deg],
            "active_ports": list(self.active_ports),
            "insertion_order": int(self.insertion_order),
            "insertion_path": [step.to_metadata_dict() for step in self.insertion_path],
            "flex_zones": [fz.to_metadata_dict() for fz in self.flex_zones],
            "expect_detent": bool(self.expect_detent),
            "has_builder": self.builder is not None,
            "rides_with": self.rides_with,
        }


@dataclass(frozen=True)
class CableSpec:
    """Point-to-point internal wiring specification between two hardware ports.

    Port references must follow the `"<hardware_id>.<port_name>"` convention.
    """

    id: str
    port_a: str
    port_b: str
    length_mm: float
    min_slack_mm: float = 5.0
    min_bend_radius_mm: float = 6.0
    wire_diameter_mm: float = 2.0
    label: str = ""
    # Offset of port_a's board from its seated pose while the cable is being connected with the
    # enclosure open. Verifies the cable still reaches (service loop).
    service_offset: Vec3 | None = None

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "port_a": self.port_a,
            "port_b": self.port_b,
            "length_mm": float(self.length_mm),
            "min_slack_mm": float(self.min_slack_mm),
            "min_bend_radius_mm": float(self.min_bend_radius_mm),
            "wire_diameter_mm": float(self.wire_diameter_mm),
            "label": self.label,
            "service_offset": (
                None if self.service_offset is None else [float(c) for c in self.service_offset]
            ),
        }


@dataclass(frozen=True)
class SnapFitRef:
    """Analytical cantilever snap-fit beam specification linked to a printed part."""

    id: str
    part_id: str
    beam_length_mm: float
    root_thickness_mm: float
    beam_width_mm: float
    deflection_mm: float
    ramp_angle_deg: float = 30.0
    return_angle_deg: float = 45.0
    taper_ratio: float = 1.0
    material: str = "PLA"
    beam_axis: Vec3 = (0.0, 1.0, 0.0)
    deflection_axis: Vec3 = (1.0, 0.0, 0.0)
    print_z_axis: Vec3 = (0.0, 0.0, 1.0)
    label: str = ""
    # Link to the real CAD: world position of the beam root at mid-thickness and mid-width, with
    # `beam_axis` pointing root -> free tip. When set, the simulator verifies the built part really
    # contains this beam and that it is free on both faces and past its tip.
    root_center: Vec3 | None = None
    free_length_mm: float | None = None  # Root -> physical free end (default: beam_length_mm)
    probe_span: tuple[float, float] = (0.1, 0.7)  # Fraction of beam_length; keep clear of the barb
    min_fill: float = 0.85  # Lower only for beams with a non-rectangular cross-section

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "part_id": self.part_id,
            "beam_length_mm": float(self.beam_length_mm),
            "root_thickness_mm": float(self.root_thickness_mm),
            "beam_width_mm": float(self.beam_width_mm),
            "deflection_mm": float(self.deflection_mm),
            "ramp_angle_deg": float(self.ramp_angle_deg),
            "return_angle_deg": float(self.return_angle_deg),
            "taper_ratio": float(self.taper_ratio),
            "material": self.material,
            "beam_axis": [float(c) for c in self.beam_axis],
            "deflection_axis": [float(c) for c in self.deflection_axis],
            "print_z_axis": [float(c) for c in self.print_z_axis],
            "label": self.label,
            "root_center": (
                None if self.root_center is None else [float(c) for c in self.root_center]
            ),
            "free_length_mm": self.free_length_mm,
            "probe_span": [float(c) for c in self.probe_span],
            "min_fill": float(self.min_fill),
        }


def _validate_insertion_path(
    owner_label: str, path: tuple[InsertionStep, ...], errors: list[str]
) -> None:
    for idx, step in enumerate(path):
        prefix = f"{owner_label}.insertion_path[{idx}]"
        if not _is_finite_vec3(step.delta):
            errors.append(f"{prefix}.delta must be a finite 3-tuple of floats.")
        elif _vec_norm(step.delta) <= _AXIS_EPS and abs(step.rotation_deg) <= _AXIS_EPS:
            errors.append(f"{prefix}.delta must be a non-zero motion vector.")
        if not math.isfinite(step.rotation_deg):
            errors.append(f"{prefix}.rotation_deg must be finite.")
        if not _is_finite_vec3(step.rotation_axis) or _vec_norm(step.rotation_axis) <= _AXIS_EPS:
            errors.append(f"{prefix}.rotation_axis must be a non-zero finite 3-tuple.")
        if not _is_finite_vec3(step.rotation_origin):
            errors.append(f"{prefix}.rotation_origin must be a finite 3-tuple.")
        if not math.isfinite(step.rotation_radius_mm) or step.rotation_radius_mm <= 0.0:
            errors.append(f"{prefix}.rotation_radius_mm must be > 0.0.")
        if step.steps < 1:
            errors.append(f"{prefix}.steps must be >= 1 (got {step.steps}).")
    if sum(1 for step in path if step.rotation_deg) > 1:
        errors.append(f"{owner_label}.insertion_path supports at most one rotary step.")


def _validate_flex_zones(
    owner_label: str, flex_zones: tuple[FlexZone, ...], errors: list[str]
) -> None:
    seen_names: set[str] = set()
    for idx, fz in enumerate(flex_zones):
        prefix = f"{owner_label}.flex_zones[{idx}]"
        if not isinstance(fz.name, str) or not fz.name.strip():
            errors.append(f"{prefix}.name must be a non-empty string.")
        elif fz.name in seen_names:
            errors.append(f"{owner_label} defines duplicate flex_zone name {fz.name!r}.")
        else:
            seen_names.add(fz.name)

        if not _is_finite_vec3(fz.bounds_min) or not _is_finite_vec3(fz.bounds_max):
            errors.append(f"{prefix} bounds_min/bounds_max must be finite 3-tuples.")
        else:
            for axis_name, lo, hi in zip(("X", "Y", "Z"), fz.bounds_min, fz.bounds_max, strict=True):
                if lo >= hi:
                    errors.append(
                        f"{prefix} bounds_min.{axis_name} ({lo}) must be < bounds_max.{axis_name} ({hi})."
                    )

        if fz.expected_min_mm3 < 0.0:
            errors.append(
                f"{prefix}.expected_min_mm3 must be >= 0.0 (got {fz.expected_min_mm3})."
            )
        if fz.expected_max_mm3 <= 0.0 or fz.expected_max_mm3 < fz.expected_min_mm3:
            errors.append(
                f"{prefix}.expected_max_mm3 ({fz.expected_max_mm3}) must be > 0 and >= "
                f"expected_min_mm3 ({fz.expected_min_mm3})."
            )


@dataclass(frozen=True)
class AssemblySpec:
    """Top-level declarative specification of a multi-part mechanical assembly."""

    name: str
    parts: tuple[PartSpec, ...]
    retention_checks: tuple[RetentionCheck, ...] = ()
    actuation_checks: tuple[ActuationCheck, ...] = ()
    hardware: tuple[HardwareRef, ...] = ()
    cables: tuple[CableSpec, ...] = ()
    snap_fits: tuple[SnapFitRef, ...] = ()
    description: str = ""
    camera_views: tuple[str, ...] = ()

    def part_map(self) -> dict[str, PartSpec]:
        """Return a mapping of `part.id -> PartSpec`."""
        return {part.id: part for part in self.parts}

    def hardware_map(self) -> dict[str, HardwareRef]:
        """Return a mapping of `hw.id -> HardwareRef`."""
        return {hw.id: hw for hw in self.hardware}

    def effective_insertion_path(self, body: PartSpec | HardwareRef) -> tuple[InsertionStep, ...]:
        """Return the body's own insertion path, or its carrier's when it `rides_with` one."""
        if body.insertion_path or not body.rides_with:
            return body.insertion_path
        carrier = self.part_map().get(body.rides_with) or self.hardware_map().get(body.rides_with)
        return carrier.insertion_path if carrier is not None else ()

    def ordered_bodies(self) -> list[PartSpec | HardwareRef]:
        """Return all parts and hardware sorted by `insertion_order` (stable on ties)."""
        combined: list[PartSpec | HardwareRef] = [*self.parts, *self.hardware]
        return sorted(combined, key=lambda body: body.insertion_order)

    def validate(self) -> list[str]:
        """Validate schema invariants and cross-references.

        Returns a list of human-readable error strings (empty list means valid).
        """
        errors: list[str] = []

        if not isinstance(self.name, str) or not self.name.strip():
            errors.append("AssemblySpec.name must be a non-empty string.")

        if not self.parts:
            errors.append("AssemblySpec.parts must contain at least one PartSpec.")

        # 1. Validate Parts & unique part IDs
        part_ids: set[str] = set()
        for idx, part in enumerate(self.parts):
            owner = f"parts[{idx}]"
            if not isinstance(part.id, str) or not part.id.strip():
                errors.append(f"{owner}.id must be a non-empty string.")
            elif part.id in part_ids:
                errors.append(f"Duplicate part id {part.id!r}.")
            else:
                part_ids.add(part.id)
                owner = f"part {part.id!r}"

            if not callable(part.builder):
                errors.append(f"{owner}.builder must be callable.")
            if not _is_finite_vec3(part.final_location):
                errors.append(f"{owner}.final_location must be a finite 3-tuple.")
            if not _is_finite_vec3(part.final_rotation_deg):
                errors.append(f"{owner}.final_rotation_deg must be a finite 3-tuple.")
            if not _is_finite_vec3(part.color) or not all(
                0.0 <= float(c) <= 1.0 for c in part.color
            ):
                errors.append(f"{owner}.color must be an RGB 3-tuple with channels in [0.0, 1.0].")

            _validate_insertion_path(owner, part.insertion_path, errors)
            _validate_flex_zones(owner, part.flex_zones, errors)

        # 2. Validate Hardware & unique hardware IDs (disjoint from part IDs)
        hardware_by_id: dict[str, HardwareRef] = {}
        for idx, hw in enumerate(self.hardware):
            owner = f"hardware[{idx}]"
            if not isinstance(hw.id, str) or not hw.id.strip():
                errors.append(f"{owner}.id must be a non-empty string.")
            elif hw.id in hardware_by_id:
                errors.append(f"Duplicate hardware id {hw.id!r}.")
            elif hw.id in part_ids:
                errors.append(f"Hardware id {hw.id!r} collides with an existing part id.")
            else:
                hardware_by_id[hw.id] = hw
                owner = f"hardware {hw.id!r}"

            if not isinstance(hw.vendor_part_id, str) or not hw.vendor_part_id.strip():
                errors.append(f"{owner}.vendor_part_id must be a non-empty string.")
            if hw.builder is not None and not callable(hw.builder):
                errors.append(f"{owner}.builder must be callable when provided.")
            if not _is_finite_vec3(hw.location):
                errors.append(f"{owner}.location must be a finite 3-tuple.")
            if not _is_finite_vec3(hw.rotation_deg):
                errors.append(f"{owner}.rotation_deg must be a finite 3-tuple.")

            seen_ports: set[str] = set()
            for port_name in hw.active_ports:
                if (
                    not isinstance(port_name, str)
                    or not port_name.strip()
                    or "." in port_name
                    or port_name != port_name.strip()
                ):
                    errors.append(
                        f"{owner} has invalid active_ports entry {port_name!r} "
                        "(must be non-empty without '.' or surrounding whitespace)."
                    )
                elif port_name in seen_ports:
                    errors.append(f"{owner} defines duplicate active_port {port_name!r}.")
                else:
                    seen_ports.add(port_name)

            _validate_insertion_path(owner, hw.insertion_path, errors)
            _validate_flex_zones(owner, hw.flex_zones, errors)

        all_body_ids = part_ids | set(hardware_by_id.keys())

        bodies_by_id: dict[str, PartSpec | HardwareRef] = {b.id: b for b in (*self.parts, *self.hardware)}
        for body in bodies_by_id.values():
            if not body.rides_with:
                continue
            carrier = bodies_by_id.get(body.rides_with)
            if carrier is None or carrier is body:
                errors.append(f"{body.id!r}.rides_with {body.rides_with!r} must name another body.")
                continue
            if carrier.rides_with:
                errors.append(f"{body.id!r}.rides_with must name the top carrier, not a rider.")
            if carrier.insertion_order > body.insertion_order:
                errors.append(
                    f"{body.id!r}.insertion_order must not precede its carrier {carrier.id!r}."
                )
            if body.insertion_path:
                errors.append(f"{body.id!r} must not set both insertion_path and rides_with.")

        # 3. Validate RetentionChecks
        for idx, check in enumerate(self.retention_checks):
            owner = f"retention_checks[{idx}]"
            if check.part_id not in all_body_ids:
                errors.append(
                    f"{owner}.part_id {check.part_id!r} does not reference any declared part or hardware."
                )
            if check.mode not in _VALID_RETENTION_MODES:
                errors.append(
                    f"{owner}.mode {check.mode!r} must be one of {sorted(_VALID_RETENTION_MODES)}."
                )
            if not check.axes:
                errors.append(f"{owner}.axes must contain at least one direction vector.")
            for ax_idx, ax in enumerate(check.axes):
                if not _is_finite_vec3(ax) or _vec_norm(ax) <= _AXIS_EPS:
                    errors.append(f"{owner}.axes[{ax_idx}] must be a non-zero finite 3-tuple.")
            if not check.probe_distances_mm:
                errors.append(f"{owner}.probe_distances_mm must contain at least one distance.")
            for dist_idx, dist in enumerate(check.probe_distances_mm):
                if not math.isfinite(float(dist)) or float(dist) <= 0.0:
                    errors.append(
                        f"{owner}.probe_distances_mm[{dist_idx}] must be > 0.0 (got {dist})."
                    )
            for dep_id in check.after_parts:
                if dep_id not in all_body_ids:
                    errors.append(
                        f"{owner}.after_parts references unknown part/hardware id {dep_id!r}."
                    )

        # 4. Validate ActuationChecks
        actuation_ids: set[str] = set()
        for idx, act in enumerate(self.actuation_checks):
            owner = f"actuation_checks[{idx}]"
            if not isinstance(act.id, str) or not act.id.strip():
                errors.append(f"{owner}.id must be a non-empty string.")
            elif act.id in actuation_ids:
                errors.append(f"Duplicate actuation check id {act.id!r}.")
            else:
                actuation_ids.add(act.id)
                owner = f"actuation_check {act.id!r}"

            if act.kind not in _VALID_ACTUATION_KINDS:
                errors.append(
                    f"{owner}.kind {act.kind!r} must be one of {sorted(_VALID_ACTUATION_KINDS)}."
                )

            if act.tool_builder is not None:
                if not callable(act.tool_builder):
                    errors.append(f"{owner}.tool_builder must be callable when provided.")
                if not isinstance(act.part_id, str) or not act.part_id.strip():
                    errors.append(f"{owner}.part_id must be a non-empty string.")
            elif act.part_id not in all_body_ids:
                errors.append(
                    f"{owner}.part_id {act.part_id!r} does not reference any declared part or hardware."
                )

            if not _is_finite_vec3(act.axis) or _vec_norm(act.axis) <= _AXIS_EPS:
                errors.append(f"{owner}.axis must be a non-zero finite 3-tuple.")
            if not _is_finite_vec3(act.origin):
                errors.append(f"{owner}.origin must be a finite 3-tuple.")
            if act.steps < 1:
                errors.append(f"{owner}.steps must be >= 1 (got {act.steps}).")
            if act.kind in ("linear", "plug_sweep") and abs(act.stroke_mm) <= _AXIS_EPS:
                errors.append(f"{owner}.stroke_mm must be non-zero for {act.kind!r} actuation.")
            if act.kind == "rotary" and abs(act.angle_deg) <= _AXIS_EPS:
                errors.append(f"{owner}.angle_deg must be non-zero for 'rotary' actuation.")
            if act.min_clearance_mm < 0.0:
                errors.append(
                    f"{owner}.min_clearance_mm must be >= 0.0 (got {act.min_clearance_mm})."
                )
            if act.max_clash_mm3 < 0.0:
                errors.append(
                    f"{owner}.max_clash_mm3 must be >= 0.0 (got {act.max_clash_mm3})."
                )
            for ignored in act.ignore_parts:
                if ignored not in all_body_ids:
                    errors.append(
                        f"{owner}.ignore_parts references unknown part/hardware id {ignored!r}."
                    )

        # 5. Validate Cables & port references ("<hardware_id>.<port_name>")
        cable_ids: set[str] = set()
        for idx, cable in enumerate(self.cables):
            owner = f"cables[{idx}]"
            if not isinstance(cable.id, str) or not cable.id.strip():
                errors.append(f"{owner}.id must be a non-empty string.")
            elif cable.id in cable_ids:
                errors.append(f"Duplicate cable id {cable.id!r}.")
            else:
                cable_ids.add(cable.id)
                owner = f"cable {cable.id!r}"

            parsed_ports: list[tuple[str, str]] = []
            for field_name, raw_ref in (("port_a", cable.port_a), ("port_b", cable.port_b)):
                try:
                    hw_id, port_name = parse_port_ref(raw_ref)
                except ValueError as exc:
                    errors.append(f"{owner}.{field_name}: {exc}")
                    continue
                parsed_ports.append((hw_id, port_name))
                hw = hardware_by_id.get(hw_id)
                if hw is None:
                    errors.append(
                        f"{owner}.{field_name} references unknown hardware id {hw_id!r}."
                    )
                elif hw.active_ports and port_name not in hw.active_ports:
                    errors.append(
                        f"{owner}.{field_name} references port {port_name!r} not listed in "
                        f"hardware {hw_id!r} active_ports {hw.active_ports!r}."
                    )

            if len(parsed_ports) == 2 and parsed_ports[0] == parsed_ports[1]:
                errors.append(f"{owner} connects port {cable.port_a!r} to itself.")

            if cable.length_mm <= 0.0:
                errors.append(f"{owner}.length_mm must be > 0.0 (got {cable.length_mm}).")
            if cable.min_slack_mm < 0.0:
                errors.append(f"{owner}.min_slack_mm must be >= 0.0 (got {cable.min_slack_mm}).")
            if cable.min_bend_radius_mm <= 0.0:
                errors.append(
                    f"{owner}.min_bend_radius_mm must be > 0.0 (got {cable.min_bend_radius_mm})."
                )
            if cable.service_offset is not None and not _is_finite_vec3(cable.service_offset):
                errors.append(f"{owner}.service_offset must be a finite 3-tuple.")
            if cable.wire_diameter_mm <= 0.0:
                errors.append(
                    f"{owner}.wire_diameter_mm must be > 0.0 (got {cable.wire_diameter_mm})."
                )

        # 6. Validate SnapFitRefs
        snap_ids: set[str] = set()
        for idx, sf in enumerate(self.snap_fits):
            owner = f"snap_fits[{idx}]"
            if not isinstance(sf.id, str) or not sf.id.strip():
                errors.append(f"{owner}.id must be a non-empty string.")
            elif sf.id in snap_ids:
                errors.append(f"Duplicate snap_fit id {sf.id!r}.")
            else:
                snap_ids.add(sf.id)
                owner = f"snap_fit {sf.id!r}"

            if sf.part_id not in part_ids:
                errors.append(
                    f"{owner}.part_id {sf.part_id!r} does not reference any declared PartSpec."
                )
            for dim_name, val in (
                ("beam_length_mm", sf.beam_length_mm),
                ("root_thickness_mm", sf.root_thickness_mm),
                ("beam_width_mm", sf.beam_width_mm),
                ("deflection_mm", sf.deflection_mm),
                ("taper_ratio", sf.taper_ratio),
            ):
                if not math.isfinite(float(val)) or float(val) <= 0.0:
                    errors.append(f"{owner}.{dim_name} must be > 0.0 (got {val}).")
            if not (0.0 < sf.ramp_angle_deg < 90.0):
                errors.append(
                    f"{owner}.ramp_angle_deg must be in (0, 90) (got {sf.ramp_angle_deg})."
                )
            if not (0.0 < sf.return_angle_deg <= 90.0):
                errors.append(
                    f"{owner}.return_angle_deg must be in (0, 90] (got {sf.return_angle_deg})."
                )
            if not isinstance(sf.material, str) or not sf.material.strip():
                errors.append(f"{owner}.material must be a non-empty string.")

            if sf.root_center is not None and not _is_finite_vec3(sf.root_center):
                errors.append(f"{owner}.root_center must be a finite 3-tuple.")
            if sf.free_length_mm is not None and sf.free_length_mm < sf.beam_length_mm:
                errors.append(f"{owner}.free_length_mm must be >= beam_length_mm.")
            if len(sf.probe_span) != 2 or not 0.0 <= sf.probe_span[0] < sf.probe_span[1] <= 1.0:
                errors.append(f"{owner}.probe_span must satisfy 0 <= start < end <= 1.")
            if not 0.0 < sf.min_fill <= 1.0:
                errors.append(f"{owner}.min_fill must be in (0, 1].")

            axis_valid: dict[str, bool] = {}
            for ax_name, ax_val in (
                ("beam_axis", sf.beam_axis),
                ("deflection_axis", sf.deflection_axis),
                ("print_z_axis", sf.print_z_axis),
            ):
                ok = _is_finite_vec3(ax_val) and _vec_norm(ax_val) > _AXIS_EPS
                axis_valid[ax_name] = ok
                if not ok:
                    errors.append(f"{owner}.{ax_name} must be a non-zero finite 3-tuple.")
            if (
                axis_valid["beam_axis"]
                and axis_valid["deflection_axis"]
                and _vec_cross_norm(sf.beam_axis, sf.deflection_axis) <= _AXIS_EPS
            ):
                errors.append(
                    f"{owner}.beam_axis and deflection_axis must not be collinear."
                )

        return errors

    def to_metadata_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable metadata snapshot (excluding non-serializable callables)."""
        return {
            "name": self.name,
            "description": self.description,
            "camera_views": list(self.camera_views),
            "parts": [part.to_metadata_dict() for part in self.parts],
            "retention_checks": [chk.to_metadata_dict() for chk in self.retention_checks],
            "actuation_checks": [act.to_metadata_dict() for act in self.actuation_checks],
            "hardware": [hw.to_metadata_dict() for hw in self.hardware],
            "cables": [cable.to_metadata_dict() for cable in self.cables],
            "snap_fits": [sf.to_metadata_dict() for sf in self.snap_fits],
        }
