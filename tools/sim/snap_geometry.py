"""Verify that declared `SnapFitRef` beams exist, and can flex, in the built CAD.

`models/lib/snap_fit.py` evaluates beam formulas from typed-in dimensions. That says nothing about
whether the printed part really has a free cantilever there. For every `SnapFitRef` with a
`root_center`, this module probes the placed part and fails when:
    - the declared beam volume is not actually filled with material,
    - either face is fused to (or closer than `deflection_mm` from) neighboring material,
    - the free end is still attached, i.e. the beam is anchored at both ends.
"""

from __future__ import annotations

from typing import Any

from build123d import Box, Location, Plane, Vector

from models.lib.assembly_spec import AssemblySpec, SnapFitRef
from tools.sim.kinematics import intersection_volume, place_shape
from tools.sim.report import CheckResult, CheckStatus, SimulationReport

_SKIN_MM = 0.02  # Keeps probe boxes off coincident faces
_MAX_OBSTRUCTION = 0.02  # Fraction of a clearance probe allowed to contain material


def _probe_fraction(
    part: Any, frame: Plane, center: tuple[float, float, float], size: tuple[float, float, float]
) -> float:
    """Return the fraction of a beam-frame box (along, deflection, width) filled by `part`."""
    probe = Box(*size).moved(frame.location * Location(center))
    return intersection_volume(part, probe) / (size[0] * size[1] * size[2])


def verify_snap_beam(ref: SnapFitRef, part: Any) -> CheckResult:
    """Probe the world-placed `part` around one declared cantilever beam."""
    if ref.root_center is None:
        raise ValueError(f"SnapFitRef {ref.id!r} has no root_center.")
    along = Vector(*ref.beam_axis).normalized()
    width_dir = along.cross(Vector(*ref.deflection_axis)).normalized()
    frame = Plane(origin=ref.root_center, x_dir=along, z_dir=width_dir)

    thickness = ref.root_thickness_mm
    width = ref.beam_width_mm
    gap = ref.deflection_mm
    start, end = (f * ref.beam_length_mm for f in ref.probe_span)
    mid, span = (start + end) / 2.0, end - start

    fill = _probe_fraction(part, frame, (mid, 0.0, 0.0), (span, thickness * 0.98, width * 0.98))
    offset = thickness / 2.0 + _SKIN_MM + gap / 2.0
    sides = [
        _probe_fraction(part, frame, (mid, sign * offset, 0.0), (span, gap, width * 0.98))
        for sign in (1.0, -1.0)
    ]
    free_length = ref.free_length_mm or ref.beam_length_mm
    tip = _probe_fraction(
        part,
        frame,
        (free_length + _SKIN_MM + gap / 2.0, 0.0, 0.0),
        (gap, thickness * 0.98, width * 0.98),
    )

    problems: list[str] = []
    if fill < ref.min_fill:
        problems.append(
            f"declared beam is only {fill:.0%} solid in CAD (need {ref.min_fill:.0%}); "
            "check root_center and dimensions"
        )
    for name, value in zip(("+", "-"), sides, strict=True):
        if value > _MAX_OBSTRUCTION:
            problems.append(
                f"{name}deflection face is {value:.0%} blocked within {gap:.2f} mm "
                "(fused or too little room to flex)"
            )
    if tip > _MAX_OBSTRUCTION:
        problems.append(f"free end is {tip:.0%} attached (not a cantilever)")

    return CheckResult(
        category="snap_fits",
        name=f"{ref.id}:geometry",
        status=CheckStatus.FAIL if problems else CheckStatus.PASS,
        message=(
            f"Beam on '{ref.part_id}' cannot flex as declared: " + "; ".join(problems) + "."
            if problems
            else f"Beam on '{ref.part_id}' is solid in CAD and free on both faces and at its tip."
        ),
        metrics={
            "part_id": ref.part_id,
            "beam_fill": round(fill, 4),
            "side_obstruction": [round(v, 4) for v in sides],
            "tip_obstruction": round(tip, 4),
        },
    )


def run_snap_geometry(spec: AssemblySpec, report: SimulationReport) -> None:
    """Append a geometry check for every `SnapFitRef` linked to the CAD via `root_center`."""
    parts = spec.part_map()
    placed: dict[str, Any] = {}
    for ref in spec.snap_fits:
        if ref.root_center is None:
            continue
        if ref.part_id not in placed:
            part = parts[ref.part_id]
            placed[ref.part_id] = place_shape(
                part.builder(), part.final_location, part.final_rotation_deg
            )
        report.checks.append(verify_snap_beam(ref, placed[ref.part_id]))
