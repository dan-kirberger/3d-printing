"""Kitchen Drawer Organizer — Plate P2 (v2): Mid-Left 6-Slot 9" Steak Knife Block + Slim Tool Strip.

Outer footprint : 242.0 x 143.0 x 52.0 mm (fits both X2D single & dual nozzle volumes)
Front zone      : 6-slot horizontal blade-down steak knife rack (237.2 mm internal width -> fits 9" knives)
                  - Left side (X = 2.4..106 mm): shortened blade comb (Z = 34 mm, 101.6 mm blade
                    slots starting at X = 4.4 mm) with 3.2 mm grooves + 45° V-flared entry ramps
                  - Bolster shelf (X = 106..118 mm): notched saddle elevating handles above the floor
                  - Right side (X = 118..239.6 mm): generous 121.6 mm open finger-grab bay (133.6 mm
                    total from comb end to right wall) for longer steak knife handles
Rear zone       : 237.2 x 50.6 mm slim horizontal trough for measuring spoons, peelers, thermometer
Mating seams    : Front wall (-Y) clips to P1; Right wall (+X) clips to P4.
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

WIDTH = SPEC.left_w          # 242.0 mm
DEPTH = SPEC.mid_d           # 143.0 mm
HEIGHT = SPEC.tray_h         # 52.0 mm

# Steak knife zone geometry (v2: comb shortened 22 mm for longer steak knife handles)
STEAK_Y_END = SPEC.steak_zone_d  # 88.0 mm (internal Y = 2.4 .. 88.0 -> 85.6 mm)
COMB_X_END = 106.0               # Blade comb runs X = 2.4 .. 106.0 (leaves 133.6 mm / 5.26" to right wall)
COMB_TOP_Z = 34.0                # 31.6 mm tall blade comb (8 mm clear below rim clips at Z=44)
SLOT_FLOOR_Z = 6.0               # Blades rest gently 3.6 mm above tray bottom
SLOT_W = SPEC.steak_slot_w       # 3.2 mm wide blade slots
SLOT_PITCH = SPEC.steak_slot_pitch  # 13.8 mm center-to-center across 6 knives
SLOT_FLARE = 1.6                 # 45° V-funnel entry flare at top of each blade slot
BOLSTER_X_END = 118.0            # 12 mm notched bolster rest rail (leaves 121.6 mm / 4.8" open handle bay)
BOLSTER_TOP_Z = 20.0
BOLSTER_NOTCH_Z = 14.0
BOLSTER_NOTCH_W = 9.0            # Forgiving bolster cradle width for varied handle necks


def _blade_slot_cutter(x0: float, x1: float, y_center: float) -> Part:
    """Create a horizontal blade slot cutter with 45° top V-flare (zero overhangs)."""
    half_w = SLOT_W / 2.0
    flare_w = half_w + SLOT_FLARE
    z_flare_bot = COMB_TOP_Z - SLOT_FLARE
    z_top = COMB_TOP_Z + 4.0

    # Profile in YZ plane, extruded along X
    pts = [
        (y_center - half_w, SLOT_FLOOR_Z),
        (y_center + half_w, SLOT_FLOOR_Z),
        (y_center + half_w, z_flare_bot),
        (y_center + flare_w, COMB_TOP_Z),
        (y_center + flare_w, z_top),
        (y_center - flare_w, z_top),
        (y_center - flare_w, COMB_TOP_Z),
        (y_center - half_w, z_flare_bot),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.YZ.offset(x0)):
            Polygon(*pts, align=None)
        extrude(amount=x1 - x0)
    return bp.part


def _bolster_notch_cutter(x0: float, x1: float, y_center: float) -> Part:
    """Create a wide V-cradle notch across the bolster support rail for the knife handle neck."""
    half_w = BOLSTER_NOTCH_W / 2.0
    flare = 1.9  # 9.0 + 2*1.9 = 12.8 mm < 13.8 mm pitch -> crisp ribs between all 6 notches
    pts = [
        (y_center - half_w, BOLSTER_NOTCH_Z),
        (y_center + half_w, BOLSTER_NOTCH_Z),
        (y_center + half_w + flare, BOLSTER_TOP_Z),
        (y_center + half_w + flare, COMB_TOP_Z + 4.0),
        (y_center - half_w - flare, COMB_TOP_Z + 4.0),
        (y_center - half_w - flare, BOLSTER_TOP_Z),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.YZ.offset(x0)):
            Polygon(*pts, align=None)
        extrude(amount=x1 - x0)
    return bp.part


def build() -> Part:
    """Build Plate P2 (Mid-Left Steak Knife Block + Slim Tool Trough) resting flat on Z = 0."""
    w_out = SPEC.outer_wall
    w_div = SPEC.divider_wall
    tray = make_outer_shell(WIDTH, DEPTH, HEIGHT)

    # 1. Hollow out the front steak-knife bay (full interior down to floor)
    steak_pocket = make_scooped_pocket(
        w_out,
        w_out,
        WIDTH - w_out,
        STEAK_Y_END,
        z_floor=SPEC.floor_thick,
        z_top=HEIGHT,
        scoop_front=False,
        scoop_back=False,
        scoop_r=0.0,
    )
    tray = tray - steak_pocket

    # 2. Hollow out the rear slim measuring-spoon / peeler trough (with scooped floor!)
    slim_y0 = STEAK_Y_END + w_div
    slim_y1 = DEPTH - w_out
    slim_pocket = make_scooped_pocket(
        w_out,
        slim_y0,
        WIDTH - w_out,
        slim_y1,
        z_floor=SPEC.floor_thick,
        z_top=HEIGHT,
        scoop_front=True,
        scoop_back=True,
        scoop_r=7.0,
    )
    tray = tray - slim_pocket

    # 3. Add solid blade comb block on the left half of the steak-knife bay
    comb_x0 = w_out - 0.4  # Slight embed into outer walls for clean manifold union
    comb_y0 = w_out - 0.4
    comb_y1 = STEAK_Y_END + 0.4
    with BuildPart() as comb_bp:
        with Locations(((comb_x0 + COMB_X_END) / 2.0, (comb_y0 + comb_y1) / 2.0, SPEC.floor_thick - 0.4)):
            Box(
                COMB_X_END - comb_x0,
                comb_y1 - comb_y0,
                COMB_TOP_Z - (SPEC.floor_thick - 0.4),
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
    tray = tray + comb_bp.part

    # 4. Add bolster support rail immediately to the right of the blade comb
    with BuildPart() as bolster_bp:
        with Locations(((COMB_X_END - 0.4 + BOLSTER_X_END) / 2.0, (comb_y0 + comb_y1) / 2.0, SPEC.floor_thick - 0.4)):
            Box(
                BOLSTER_X_END - (COMB_X_END - 0.4),
                comb_y1 - comb_y0,
                BOLSTER_TOP_Z - (SPEC.floor_thick - 0.4),
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
    tray = tray + bolster_bp.part

    # 5. Cut the 6 parallel blade slots & bolster notches centered across Y = 2.4 .. 88.0
    y_mid = 0.5 * (w_out + STEAK_Y_END)  # 45.2 mm
    n = SPEC.steak_knife_slots
    first_y = y_mid - 0.5 * (n - 1) * SLOT_PITCH

    for i in range(n):
        yc = first_y + i * SLOT_PITCH
        # Blade slot starts 2 mm clear of left outer wall (101.6 mm slot; tips stay safely shielded)
        tray = tray - _blade_slot_cutter(w_out + 2.0, COMB_X_END + 1.0, yc)
        tray = tray - _bolster_notch_cutter(COMB_X_END, BOLSTER_X_END + 1.0, yc)

    # 6. Cut flush top-rim bridge clip notches
    tray = cut_rim_clip_notches(
        tray,
        WIDTH,
        DEPTH,
        HEIGHT,
        front_xs=SPEC.seam_p1_p2_x,
        right_ys=SPEC.seam_p2_p4_y,
    )

    return tray.move(Location((0, 0, -tray.bounding_box().min.Z)))
