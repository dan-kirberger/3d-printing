"""Digital assembly verification & preview generator for the BattleTech Dovetail
Sleeve Case (Tray Base + Sleeve Lid).

Usage:
    uv run python tools/inspect_part.py models/bt_dice_case_assembly.py --no-export
"""

from __future__ import annotations

from build123d import Color, Compound, Location

from models.bt_dice_case_base import build as build_base
from models.bt_dice_case_lid import build_assembled as build_lid_assembled
from models.lib.bt_dice_case import SPEC


def build() -> Compound:
    """Return closed + half-slid side-by-side comparison assembly for visual verification."""
    # Left: Fully closed & latched case (0.000 mm^3 interference)
    base_closed = build_base(SPEC)
    base_closed.color = Color(0.18, 0.20, 0.23)  # Matte Black tray
    lid_closed = build_lid_assembled(SPEC)
    lid_closed.color = Color(0.46, 0.50, 0.56)   # Gunmetal Gray lid (visual contrast)

    # Right: Half-open sliding demonstration (+32 mm slide along +Y)
    dx = 95.0
    base_open = build_base(SPEC).moved(Location((dx, 0, 0)))
    base_open.color = Color(0.18, 0.20, 0.23)
    lid_open = build_lid_assembled(SPEC).moved(Location((dx, 32.0, 0)))
    lid_open.color = Color(0.46, 0.50, 0.56)

    return Compound(children=[base_closed, lid_closed, base_open, lid_open])
