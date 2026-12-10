"""Kitchen Drawer Organizer — Ultra-Fast ~25g Fit-Test Strip for P3 Pizza Wheel Lane.

Purpose:
- Fast (~20 min, ~25g PLA) test gauge to verify the updated OXO pizza wheel cradle before
  reprinting Plate P3.
- Matches P3's exact right-lane interior width (40.2 mm), floor thickness (2.4 mm), and
  full outer length (238.0 mm / 233.2 mm inner) so you can check:
  1. Shroud clearance through the completely open 4.9" middle span (Y = 54..184 mm),
  2. Rear ~2" bare-blade pinch grip (Y = 184..235.6 mm) in either left/right drop orientation,
  3. Overall front-to-back length clearance inside 233.2 mm,
  4. True vertical 4" drawer clearance right inside your kitchen drawer.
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

from models.lib.kitchen_drawer import SPEC

# Exact P3 right-lane inner width (40.2 mm) + thin 2.0 mm side lip guides
LANE_W = SPEC.right_w - 2.0 * SPEC.outer_wall - SPEC.can_opener_lane_w - SPEC.divider_wall  # 40.2 mm
SIDE_MARGIN = 2.0
WIDTH = LANE_W + 2.0 * SIDE_MARGIN  # 44.2 mm
DEPTH = SPEC.front_d                # 238.0 mm (exact P3 length)
WALL_T = SPEC.outer_wall            # 2.4 mm front & rear reference end walls
FLOOR_T = SPEC.floor_thick          # 2.4 mm (exact P3 floor -> true vertical Z test!)
END_WALL_H = 38.0                   # Tall enough to verify overall length cleanly while staying fast

# Rear ~2" slim twin-wall blade pinch (Y = 184.0 .. 235.6 -> 51.6 mm = 2.03")
BLADE_Y0 = 184.0
BLADE_Y1 = DEPTH - WALL_T           # 235.6 mm (runs right to rear wall for max length)
BLADE_H = 44.0                      # Clean height well below 52 mm tray rim
BLADE_SLOT_W = 7.0                  # Forgiving width for slight asymmetric blade offset
BLADE_WALL_T = 4.5                  # Solid 4.5 mm pinch wall on each side of the slot
BLADE_FLARE = 4.5                   # 45° V-funnel entry lip at top (16 mm top mouth -> 7 mm slot)

# Front handle saddle (Y = 40.0 .. 52.0 -> slim 12 mm rib)
HANDLE_Y0 = 40.0
HANDLE_Y1 = 52.0
HANDLE_H = 40.0
HANDLE_CRADLE_W = 34.0              # 30 mm handle + 4 mm comfy drop-in clearance
HANDLE_FLOOR_Z = 24.0


def _blade_pinch_wall(xc: float, side_sign: float, y0: float, y1: float) -> Part:
    """Build one slim vertical blade-pinch wall with a 45° top V-funnel flare (0% overhangs).

    `side_sign = -1` builds the left wall, `+1` builds the right wall.
    """
    x_in = xc + side_sign * (BLADE_SLOT_W / 2.0)
    x_out = xc + side_sign * (BLADE_SLOT_W / 2.0 + BLADE_WALL_T + BLADE_FLARE)
    x_lip = xc + side_sign * (BLADE_SLOT_W / 2.0 + BLADE_FLARE)
    z_bot = FLOOR_T - 0.4
    z_flare_bot = BLADE_H - BLADE_FLARE

    # 45° tapered cross-section in XZ (thick base -> flared V-entry mouth, zero overhangs!)
    pts = [
        (x_in, z_bot),
        (x_out, z_bot),
        (x_out, BLADE_H),
        (x_lip, BLADE_H),
        (x_in, z_flare_bot),
    ]
    if side_sign < 0:
        pts.reverse()

    with BuildPart() as bp:
        with BuildSketch(Plane.XZ.offset(-y0)):
            Polygon(*pts, align=None)
        extrude(amount=-(y1 - y0))
    return bp.part


def _handle_cradle_cutter(xc: float, y0: float, y1: float) -> Part:
    """Cut the 34 mm self-centering handle U-cradle along Y."""
    hw = HANDLE_CRADLE_W / 2.0
    cham = 5.0
    z_top = HANDLE_H + 4.0

    pts = [
        (xc - hw + cham, HANDLE_FLOOR_Z),
        (xc + hw - cham, HANDLE_FLOOR_Z),
        (xc + hw, HANDLE_FLOOR_Z + cham),
        (xc + hw, z_top),
        (xc - hw, z_top),
        (xc - hw, HANDLE_FLOOR_Z + cham),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.XZ.offset(-y0)):
            Polygon(*pts, align=None)
        extrude(amount=-(y1 - y0))
    return bp.part


def build() -> Part:
    """Build the fast ~25g skeletonized pizza-wheel fit-test gauge flat on Z = 0."""
    xc = WIDTH / 2.0

    with BuildPart() as bp:
        # 1. Flat baseplate strip (exact 2.4 mm floor)
        with Locations((xc, DEPTH / 2.0, 0.0)):
            Box(WIDTH, DEPTH, FLOOR_T, align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 2. Front & rear length-reference end walls (exact 233.2 mm interior span)
        with Locations((xc, WALL_T / 2.0, 0.0)):
            Box(WIDTH, WALL_T, END_WALL_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((xc, DEPTH - WALL_T / 2.0, 0.0)):
            Box(WIDTH, WALL_T, END_WALL_H, align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 3. Low 6 mm side edge rails (shows exact 40.2 mm lane width)
        for sx in (SIDE_MARGIN / 2.0, WIDTH - SIDE_MARGIN / 2.0):
            with Locations((sx, DEPTH / 2.0, 0.0)):
                Box(SIDE_MARGIN, DEPTH, 6.0, align=(Align.CENTER, Align.CENTER, Align.MIN))

        # 4. Slim 12 mm front handle saddle rib
        with Locations((xc, 0.5 * (HANDLE_Y0 + HANDLE_Y1), FLOOR_T - 0.4)):
            Box(
                WIDTH,
                HANDLE_Y1 - HANDLE_Y0,
                HANDLE_H - (FLOOR_T - 0.4),
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )

    part = bp.part
    # 5. Add slim twin blade-pinch walls in the rear ~2" zone (far lighter than a solid block!)
    part = part + _blade_pinch_wall(xc, -1.0, BLADE_Y0, BLADE_Y1 + 0.4)
    part = part + _blade_pinch_wall(xc, +1.0, BLADE_Y0, BLADE_Y1 + 0.4)
    # 6. Cut U-cradle into front handle saddle rib
    part = part - _handle_cradle_cutter(xc, HANDLE_Y0 - 1.0, HANDLE_Y1 + 1.0)

    return part.move(Location((0, 0, -part.bounding_box().min.Z)))
