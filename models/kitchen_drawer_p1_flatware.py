"""Kitchen Drawer Organizer — Plate P1: Front-Left 4-Bay Flatware Tray.

Outer footprint : 242.0 x 238.0 x 52.0 mm (fits Bambu Lab X2D single-nozzle bed with 14 mm margin)
Internal bays   : 4 equal columns x (57.8 mm wide x 233.2 mm long)
                  - Easily fits <= 9" (228.6 mm) butter knives and 40 mm wide spoon/fork heads
                  - Smooth R8 scooped front & rear floor transitions for easy grab & crumb cleaning
Mating seams    : Right wall (+X) clips to P3; Rear wall (+Y) clips to P2.
"""

from __future__ import annotations

from build123d import Location, Part

from models.lib.kitchen_drawer import (
    SPEC,
    cut_rim_clip_notches,
    make_outer_shell,
    make_scooped_pocket,
)

WIDTH = SPEC.left_w       # 242.0 mm
DEPTH = SPEC.front_d      # 238.0 mm
HEIGHT = SPEC.tray_h      # 52.0 mm
NUM_BAYS = 4


def build() -> Part:
    """Build Plate P1 (Front-Left 4-Bay Flatware Tray) resting flat on Z = 0."""
    tray = make_outer_shell(WIDTH, DEPTH, HEIGHT)

    w_out = SPEC.outer_wall
    w_div = SPEC.divider_wall
    inner_span_x = WIDTH - 2.0 * w_out - (NUM_BAYS - 1) * w_div
    bay_w = inner_span_x / NUM_BAYS  # 57.8 mm

    y0 = w_out
    y1 = DEPTH - w_out

    for i in range(NUM_BAYS):
        x0 = w_out + i * (bay_w + w_div)
        x1 = x0 + bay_w
        pocket = make_scooped_pocket(
            x0,
            y0,
            x1,
            y1,
            z_floor=SPEC.floor_thick,
            z_top=HEIGHT,
            scoop_front=True,
            scoop_back=True,
            scoop_r=SPEC.scoop_r,
        )
        tray = tray - pocket

    tray = cut_rim_clip_notches(
        tray,
        WIDTH,
        DEPTH,
        HEIGHT,
        right_ys=SPEC.seam_p1_p3_y,
        rear_xs=SPEC.seam_p1_p2_x,
    )

    return tray.move(Location((0, 0, -tray.bounding_box().min.Z)))
