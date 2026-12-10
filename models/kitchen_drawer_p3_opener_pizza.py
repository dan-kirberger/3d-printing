"""Kitchen Drawer Organizer — Plate P3 (v2): Front-Right Can Opener + Verified Pizza Wheel Cradle.

Outer footprint : 111.0 x 238.0 x 52.0 mm uniform height (fits both X2D single & dual nozzle)
Left lane       : 64.0 x 233.2 mm internal bay sized for OXO can opener (203.2 x 57.2 mm)
                  with smooth scooped crumb-free floor.
Right lane      : 40.2 x 233.2 mm internal bay using the test-verified forgiving pizza-wheel cradle:
                  - Rear ~2" (Y = 184..233 mm, Z = 43 mm) slim twin-wall blade pinch with a
                    forgiving 7.0 mm central slot + 45° V-funnel (accommodates asymmetric shrouds
                    and future replacement pizza wheels; stops 2.6 mm short of rear wall & below
                    Z = 44 mm so the rear rim bridge clip has full clearance).
                  - Wide-open 5.2" middle bay (Y = 52..184 mm) for bulky plastic wheel shrouds.
                  - Slim front contoured handle saddle (Y = 40..52 mm, 34 mm U-cradle at Z = 24 mm).
Mating seams    : Left wall (-X) clips to P1; Rear wall (+Y) clips to P4.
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

from models.lib.kitchen_drawer import (
    SPEC,
    cut_rim_clip_notches,
    make_outer_shell,
    make_scooped_pocket,
)

WIDTH = SPEC.right_w        # 111.0 mm
DEPTH = SPEC.front_d        # 238.0 mm
HEIGHT = SPEC.tray_h        # 52.0 mm uniform outer height

# Verified rear ~2" twin-wall blade pinch (matches kitchen_drawer_p3_pizza_test.py)
BLADE_Y0 = 184.0
BLADE_Y1 = 233.0            # 2.6 mm clear of rear inner wall (Y=235.6) for rear rim clip leg
BLADE_H = 43.0              # Clears rear rim clip bottom (Z=44.0) by 1.0 mm
BLADE_SLOT_W = 7.0          # Forgiving width for asymmetric shroud offsets & replacement cutters
BLADE_WALL_T = 4.5
BLADE_FLARE = 4.5           # 45° V-funnel entry lip (16 mm top mouth -> 7.0 mm slot)

# Verified front handle saddle (matches kitchen_drawer_p3_pizza_test.py)
HANDLE_Y0 = 40.0
HANDLE_Y1 = 52.0
HANDLE_H = 40.0
HANDLE_CRADLE_W = 34.0      # 30 mm OXO handle + 4 mm forgiving clearance
HANDLE_FLOOR_Z = 24.0


def _blade_pinch_wall(xc: float, side_sign: float, y0: float, y1: float) -> Part:
    """Build one slim vertical blade-pinch wall with a 45° top V-funnel flare (0% overhangs)."""
    x_in = xc + side_sign * (BLADE_SLOT_W / 2.0)
    x_out = xc + side_sign * (BLADE_SLOT_W / 2.0 + BLADE_WALL_T + BLADE_FLARE)
    x_lip = xc + side_sign * (BLADE_SLOT_W / 2.0 + BLADE_FLARE)
    z_bot = SPEC.floor_thick - 0.4
    z_flare_bot = BLADE_H - BLADE_FLARE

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
    """Build Plate P3 v2 (Front-Right Can Opener + Verified Pizza Wheel Cradle) flat on Z = 0."""
    w_out = SPEC.outer_wall
    w_div = SPEC.divider_wall
    tray = make_outer_shell(WIDTH, DEPTH, HEIGHT)

    # Lane boundaries along X
    can_x0 = w_out                             # 2.4 mm
    can_x1 = can_x0 + SPEC.can_opener_lane_w   # 66.4 mm (64.0 mm internal width)
    wheel_x0 = can_x1 + w_div                  # 68.4 mm
    wheel_x1 = WIDTH - w_out                   # 108.6 mm (40.2 mm internal width)
    wheel_xc = 0.5 * (wheel_x0 + wheel_x1)     # 88.5 mm

    y0 = w_out
    y1 = DEPTH - w_out

    # 1. Hollow out the Can Opener lane (scooped front & rear floor)
    can_pocket = make_scooped_pocket(
        can_x0,
        y0,
        can_x1,
        y1,
        z_floor=SPEC.floor_thick,
        z_top=HEIGHT,
        scoop_front=True,
        scoop_back=True,
        scoop_r=SPEC.scoop_r,
    )
    tray = tray - can_pocket

    # 2. Hollow out the Pizza Wheel lane (flat floor so blade & twin pinch walls seat cleanly)
    wheel_pocket = make_scooped_pocket(
        wheel_x0,
        y0,
        wheel_x1,
        y1,
        z_floor=SPEC.floor_thick,
        z_top=HEIGHT,
        corner_r=SPEC.inner_corner_r,
        scoop_front=False,
        scoop_back=False,
        scoop_r=0.0,
    )
    tray = tray - wheel_pocket

    # 3. Add slim rear ~2" twin-wall blade pinch (wide open middle shroud zone Y = 52..184 mm!)
    tray = tray + _blade_pinch_wall(wheel_xc, -1.0, BLADE_Y0, BLADE_Y1)
    tray = tray + _blade_pinch_wall(wheel_xc, +1.0, BLADE_Y0, BLADE_Y1)

    # 4. Add slim front handle saddle rib bridging the lane (embeds 0.4 mm into divider & right wall)
    gx0 = wheel_x0 - 0.4
    gx1 = wheel_x1 + 0.4
    with BuildPart() as post_bp:
        with Locations(((gx0 + gx1) / 2.0, 0.5 * (HANDLE_Y0 + HANDLE_Y1), SPEC.floor_thick - 0.4)):
            Box(
                gx1 - gx0,
                HANDLE_Y1 - HANDLE_Y0,
                HANDLE_H - (SPEC.floor_thick - 0.4),
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
    tray = tray + post_bp.part
    tray = tray - _handle_cradle_cutter(wheel_xc, HANDLE_Y0 - 1.0, HANDLE_Y1 + 1.0)

    # 5. Cut flush top-rim bridge clip notches
    tray = cut_rim_clip_notches(
        tray,
        WIDTH,
        DEPTH,
        HEIGHT,
        left_ys=SPEC.seam_p1_p3_y,
        rear_xs=SPEC.seam_p3_p4_x,
    )

    return tray.move(Location((0, 0, -tray.bounding_box().min.Z)))
