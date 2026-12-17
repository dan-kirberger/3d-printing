"""Report what an `AssemblySpec` does *not* check, so a green run is not mistaken for proof.

Every gap is a `WARN` (never a `FAIL`): a deliberate omission is fine, a silent one is not.
"""

from __future__ import annotations

import math
from pathlib import Path

from models.lib.assembly_spec import AssemblySpec, Vec3
from tools.sim.report import CheckResult, CheckStatus, SimulationReport

VENDOR_CAD_DIR = Path(__file__).resolve().parents[2] / "import" / "vendor_cad"

_CARDINALS: dict[str, Vec3] = {
    "+X": (1.0, 0.0, 0.0),
    "-X": (-1.0, 0.0, 0.0),
    "+Y": (0.0, 1.0, 0.0),
    "-Y": (0.0, -1.0, 0.0),
    "+Z": (0.0, 0.0, 1.0),
    "-Z": (0.0, 0.0, -1.0),
}
_ALIGNED_COS = 0.7  # A probe within ~45 deg of a cardinal direction covers it


def unprobed_directions(spec: AssemblySpec) -> dict[str, list[str]]:
    """Map each non-shell body to the cardinal escape directions no RetentionCheck covers."""
    gaps: dict[str, list[str]] = {}
    for body in (*spec.parts, *spec.hardware):
        if getattr(body, "is_outer_shell", False):
            continue
        axes = [ax for chk in spec.retention_checks if chk.part_id == body.id for ax in chk.axes]
        missing = [
            name
            for name, card in _CARDINALS.items()
            if not any(
                sum(a * c for a, c in zip(ax, card, strict=True)) >= _ALIGNED_COS * math.hypot(*ax)
                for ax in axes
            )
        ]
        if missing:
            gaps[body.id] = missing
    return gaps


def run_coverage(
    spec: AssemblySpec, report: SimulationReport, *, vendor_cad_dir: Path = VENDOR_CAD_DIR
) -> None:
    """Append one coverage check per category of gap."""

    def record(name: str, gaps: list[str], warning: str, ok: str) -> None:
        report.checks.append(
            CheckResult(
                category="coverage",
                name=name,
                status=CheckStatus.WARN if gaps else CheckStatus.PASS,
                message=f"{warning}: {', '.join(gaps)}." if gaps else ok,
                metrics={"gaps": gaps},
            )
        )

    record(
        "retention",
        [
            f"{body_id} ({'all' if len(dirs) == 6 else ' '.join(dirs)})"
            for body_id, dirs in unprobed_directions(spec).items()
        ],
        "Escape directions never probed",
        "Every loose body is probed in all 6 directions.",
    )

    bodies = spec.ordered_bodies()
    first = min((b.insertion_order for b in bodies), default=0)
    record(
        "insertion",
        [b.id for b in bodies if b.insertion_order > first and not spec.effective_insertion_path(b)],
        "Only checked in the seated pose (no insertion_path or rides_with)",
        "Every added body is swept along an insertion path.",
    )
    record(
        "snap_geometry",
        [sf.id for sf in spec.snap_fits if sf.root_center is None],
        "Snap-fit dimensions are typed in and not verified against CAD (no root_center)",
        "Every declared snap-fit beam is verified against the CAD.",
    )

    # A part without a published STEP has no better geometry to fetch, so it is not a gap here.
    from models.lib.vendor_parts import load_vendor_registry

    registry = load_vendor_registry()
    missing_cad = sorted(
        {
            hw.vendor_part_id
            for hw in spec.hardware
            if hw.vendor_part_id in registry
            and registry[hw.vendor_part_id].step_url
            and not (vendor_cad_dir / f"{hw.vendor_part_id}.step").is_file()
        }
    )
    record(
        "vendor_cad",
        missing_cad,
        "Vendor STEP not cached, results may use coarse proxy blocks "
        "(run tools/fetch_cad_part.py <id>)",
        "Vendor STEP files are cached for all hardware that has one.",
    )
