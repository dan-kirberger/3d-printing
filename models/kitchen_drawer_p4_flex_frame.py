"""Kitchen Drawer Organizer — Plate P4: Mid-Right Modular Flex Frame.

Outer footprint : 111.0 x 143.0 x 52.0 mm (fits both X2D single & dual nozzle volumes)
Interior bay    : 106.2 x 138.2 mm open frame.
                  - Holds 2x swappable drop-in half-bins (`kitchen_drawer_p4_flex_bin.py`) for small
                    gadgets (bottle opener, wine stopper, bag clips), OR pull both bins out anytime
                    to drop in bulky items like nested measuring cups (~100 mm dia).
Mating seams    : Left wall (-X) clips to P2; Front wall (-Y) clips to P3.
"""

from __future__ import annotations

from build123d import Location, Part

from models.lib.kitchen_drawer import (
    SPEC,
    cut_rim_clip_notches,
    make_outer_shell,
    make_scooped_pocket,
)

WIDTH = SPEC.right_w     # 111.0 mm
DEPTH = SPEC.mid_d       # 143.0 mm
HEIGHT = SPEC.tray_h     # 52.0 mm


def build() -> Part:
    """Build Plate P4 (Mid-Right Modular Flex Frame) resting flat on Z = 0."""
    w_out = SPEC.outer_wall
    tray = make_outer_shell(WIDTH, DEPTH, HEIGHT)

    # Flat inner floor corners (small R2.2 vertical) so drop-in half-bins sit dead flat
    pocket = make_scooped_pocket(
        w_out,
        w_out,
        WIDTH - w_out,
        DEPTH - w_out,
        z_floor=SPEC.floor_thick,
        z_top=HEIGHT,
        corner_r=SPEC.inner_corner_r,
        scoop_front=False,
        scoop_back=False,
        scoop_r=0.0,
    )
    tray = tray - pocket

    tray = cut_rim_clip_notches(
        tray,
        WIDTH,
        DEPTH,
        HEIGHT,
        left_ys=SPEC.seam_p2_p4_y,
        front_xs=SPEC.seam_p3_p4_x,
    )

    return tray.move(Location((0, 0, -tray.bounding_box().min.Z)))
