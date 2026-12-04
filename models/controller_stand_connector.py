"""Double-Male `DOVETAIL_STD` Bowtie Connector Key for Modular Controller Base Plates.

Drops vertically into the paired side `DOVETAIL_STD` female channels of two adjacent
`models/controller_stand_base.py` plates to lock them flush side-by-side (zero tools,
zero supports, prints upright on Z = 0 in ~10 minutes, ~5 g PLA).

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/controller_stand_connector.py
"""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from build123d import (
    BuildLine,
    BuildPart,
    BuildSketch,
    Location,
    Part,
    Plane,
    Polyline,
    chamfer,
    extrude,
    make_face,
)
from models.lib.dovetail import DOVETAIL_STD

# ==============================================================================
# Key Parameters (all dimensions in mm)
# ==============================================================================

KEY_HEIGHT = 33.5              # Matches base plate side dovetail height (42.0 - 8.0 = 34.0 mm, -0.5 flush)
CLEARANCE = 0.20               # Standard DOVETAIL_STD perpendicular flank clearance
LEADIN_CHAMFER = 0.6           # Slight bottom/top chamfer for effortless drop-in insertion


def build() -> Part:
    """Build a symmetrical double-male DOVETAIL_STD bowtie key resting flat on Z = 0."""
    # Right half protrudes toward +X from X = 0; left half protrudes toward -X from X = 0.
    right_half = DOVETAIL_STD.male_profile_2d(
        face_coord=0.0,
        center_coord=0.0,
        protrude_sign=1.0,
        clearance=CLEARANCE,
        root_embed=0.0,
    )
    # Extract outer profile points: (0, -neck), (tip, -tip_h), (tip, +tip_h), (0, +neck)
    neck_neg = right_half[1]   # (0, -neck_half)
    tip_neg = right_half[2]    # (+depth, -tip_half)
    tip_pos = right_half[3]    # (+depth, +tip_half)
    neck_pos = right_half[4]   # (0, +neck_half)

    bowtie_pts = [
        (-tip_neg[0], tip_neg[1]),
        (neck_neg[0], neck_neg[1]),
        (tip_neg[0], tip_neg[1]),
        (tip_pos[0], tip_pos[1]),
        (neck_pos[0], neck_pos[1]),
        (-tip_pos[0], tip_pos[1]),
    ]

    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(*bowtie_pts, close=True)
            make_face()
        extrude(amount=KEY_HEIGHT)

        # Gentle lead-in chamfer on bottom and top faces for smooth sliding
        end_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().max.Z - e.bounding_box().min.Z) < 0.05
        ]
        if end_edges:
            chamfer(end_edges, length=LEADIN_CHAMFER)

    part = bp.part
    part = part.move(Location((0, 0, -part.bounding_box().min.Z)))
    return part


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"Connector bowtie key size: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
