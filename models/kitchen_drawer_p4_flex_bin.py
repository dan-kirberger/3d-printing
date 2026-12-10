"""Kitchen Drawer Organizer — Swappable Drop-In Flex Half-Bin for Plate P4 (Print 2x).

Outer footprint : 105.0 x 68.2 x 41.0 mm (drops smoothly inside P4's 106.2 x 138.2 mm frame)
Clearance       : 0.6 mm per side in X, ~0.9 mm total split clearance in Y for effortless lift-out.
Height          : 41.0 mm (top rim sits at Z = 43.4 mm inside P4, clearing P4's rim bridge clips
                  at Z = 44..52 mm with zero interference).
Features        : Scooped bottom floor + subtle front finger-lift thumb notch on the top rim.
"""

from __future__ import annotations

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Location,
    Locations,
    Part,
    Plane,
    Polygon,
    extrude,
)

from models.lib.kitchen_drawer import SPEC, make_outer_shell, make_scooped_pocket

# Sized to drop cleanly 2-up inside P4's 106.2 x 138.2 mm interior
WIDTH = 105.0
DEPTH = 68.2
HEIGHT = 41.0
WALL = 1.8
FLOOR = 1.8

# Front finger-lift notch so you can pluck a bin out with one finger (45° sloped sides -> 0% overhang)
NOTCH_W_BOT = 24.0
NOTCH_DEPTH = 6.0


def build() -> Part:
    """Build one swappable drop-in half-bin for Plate P4 resting flat on Z = 0."""
    bin_part = make_outer_shell(
        WIDTH,
        DEPTH,
        HEIGHT,
        corner_r=2.0,
        bottom_chamfer_size=0.6,
    )

    pocket = make_scooped_pocket(
        WALL,
        WALL,
        WIDTH - WALL,
        DEPTH - WALL,
        z_floor=FLOOR,
        z_top=HEIGHT,
        corner_r=1.8,
        scoop_front=True,
        scoop_back=True,
        scoop_r=5.5,
    )
    bin_part = bin_part - pocket

    # Cut a sleek 45°-flared finger-lift dip on the front rim (Y = 0 wall)
    cx = WIDTH / 2.0
    hw_bot = NOTCH_W_BOT / 2.0
    hw_top = hw_bot + NOTCH_DEPTH  # 45° bevels
    z_bot = HEIGHT - NOTCH_DEPTH
    z_top = HEIGHT + 2.0
    pts = [
        (cx - hw_bot, z_bot),
        (cx + hw_bot, z_bot),
        (cx + hw_top, HEIGHT),
        (cx + hw_top, z_top),
        (cx - hw_top, z_top),
        (cx - hw_top, HEIGHT),
    ]
    with BuildPart() as notch_bp:
        with BuildSketch(Plane.XZ.offset(1.0)):  # Y = -1.0
            Polygon(*pts, align=None)
        extrude(amount=-(WALL + 3.0))  # Extrude toward +Y through the front wall
    bin_part = bin_part - notch_bp.part

    return bin_part.move(Location((0, 0, -bin_part.bounding_box().min.Z)))
