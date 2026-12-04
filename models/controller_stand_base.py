"""Parametric Universal 2-Row Modular Game Controller Base Plate (1x2 Stepped Stadium v2 — Lean Production).

Designed for the Bambu Lab X2D (zero structural overhangs, prints flat on Z = 0):
- Holds 2 swappable `DOVETAIL_STD` controller cradles (1 front bay + 1 elevated rear bay),
  verified with `models/controller_cradle_modern.py` (Xbox Elite Series 2 + Switch Pro).
- Expandable horizontally in pairs (2 -> 4 -> 6 -> 8...) using flush left/right `DOVETAIL_STD`
  slots and printed double-male bowtie keys (`models/controller_stand_connector.py`).
- Elevated rear deck (+32 mm stadium step) gives comfortable finger reach over the front
  controller AND creates a <40°-gabled, support-free hidden cable tunnel running left-to-right
  underneath all linked plates.
- Lean v2 optimizations (saves ~100+ g PLA vs. v1 solid blockout while staying rock-solid):
  - 4 support-free <40°-gabled underside lightening bays under the left/right rear terrace wings
    (keeping the center dovetail spine and side dovetail walls 100% solid).
  - Sleek 4.8 mm full-width rear privacy wall flanking the 12 mm center dovetail boss,
    widening the hidden rear USB-C cable gutter for effortless cord tucking.
- Bottom face includes 4 recessed 10.5 mm rubber bumper pockets + 45° bed perimeter chamfer.

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/controller_stand_base.py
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
    Circle,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polyline,
    Rectangle,
    chamfer,
    extrude,
    fillet,
    make_face,
)
from models.lib.dovetail import DOVETAIL_STD

# ==============================================================================
# Key Parameters (all dimensions in mm)
# ==============================================================================

# --- Overall 1x2 Plate Footprint (verified on hands-on base test strip) ---
PLATE_W = 164.0                # 154 mm controller width + 10 mm column gap (2 cols = 328 mm / 12.9")
BAY_DECK_DEPTH = 78.0          # Identical flat deck depth for BOTH front and rear cradles
RISER_WALL_T = 12.0            # 6.0 mm DOVETAIL_STD depth + 6.0 mm solid backing wall
REAR_WALL_T = 12.0             # Center dovetail boss thickness (flanked by sleek 4.8 mm privacy wings)
REAR_WING_WALL_T = 4.8         # Sleek outer rear privacy wall (leaves wider rear cable gutter!)
REAR_BOSS_W = 36.0             # Solid center rear dovetail boss width (X = center +/- 18 mm)
GUTTER_INNER_D = 12.0          # Center rear cable gutter width behind boss (19.2 mm wide on wings!)
GUTTER_BACK_WALL = 4.0         # Rear outer retaining lip thickness
# Total Y depth = 78 + 12 + 78 + 12 + 12 + 4 = 196.0 mm

# Derived Y landmarks
Y_FRONT_WALL = BAY_DECK_DEPTH                                  # 78.0 (front bay backrest mating face)
Y_REAR_DECK_START = Y_FRONT_WALL + RISER_WALL_T                # 90.0
Y_REAR_WALL = Y_REAR_DECK_START + BAY_DECK_DEPTH               # 168.0 (rear bay backrest mating face)
Y_GUTTER_START = Y_REAR_WALL + REAR_WALL_T                     # 180.0
Y_GUTTER_END = Y_GUTTER_START + GUTTER_INNER_D                 # 192.0
PLATE_D = Y_GUTTER_END + GUTTER_BACK_WALL                      # 196.0

# --- Z-Axis Heights (above Z = 0 print bed) ---
FRONT_DECK_Z = 10.0            # Front bay deck floor height
STADIUM_STEP_Z = 32.0          # Vertical elevation gain for rear bay (verified grab reach)
REAR_DECK_Z = FRONT_DECK_Z + STADIUM_STEP_Z                    # 42.0 mm
CRADLE_DOVETAIL_H = 38.0       # Vertical engagement height for both front & rear DOVETAIL_STD slots
FRONT_WALL_TOP_Z = FRONT_DECK_Z + CRADLE_DOVETAIL_H            # 48.0 mm (+6 mm subtle divider lip)
REAR_WALL_TOP_Z = REAR_DECK_Z + CRADLE_DOVETAIL_H              # 80.0 mm
GUTTER_FLOOR_Z = 24.0          # Rear cable gutter floor (drops below rear deck for hidden USB-C storage)
GUTTER_LIP_Z = 48.0            # Rear lip height (hides cables cleanly from side/front)

# --- Hidden <40° Support-Free Under-Deck Cable Tunnel (runs full width along X) ---
TUNNEL_Y_START = 116.0         # Leaves 6 mm solid wall behind front side-link dovetail (Y1=99 -> max 110)
TUNNEL_Y_END = 142.0           # 26.0 mm wide tunnel; leaves 4+ mm solid wall before rear side dovetail
TUNNEL_WALL_Z = 15.0           # Vertical side height before <40° gable roof converges
TUNNEL_GABLE_RISE = 16.0       # 16 mm rise over 13 mm half-width -> 39.1° overhang (100% support-free!)

# --- Lean v2 Underside Lightening Bays (4 parallel <40°-gabled pockets under rear terrace wings) ---
# Keeps side dovetail walls (X < 15, X > 149) and center spine (X = 65..99) 100% solid!
LIGHT_BAY_Y1 = 92.0            # Clears front dovetail backing wall (Y = 84) by 8 mm
LIGHT_BAY_Y2 = 164.0           # Clears rear wall (Y = 168) by 4 mm
LIGHT_BAY_X_RANGES = [
    (16.0, 38.0),              # Left outer bay (22 mm wide)
    (43.0, 65.0),              # Left inner bay (22 mm wide; 5 mm rib between bays)
    (99.0, 121.0),             # Right inner bay (22 mm wide; 34 mm solid center spine)
    (126.0, 148.0),            # Right outer bay (22 mm wide; 5 mm rib between bays)
]
LIGHT_BAY_WALL_Z = 22.0        # Vertical wall height before <39° gable roof
LIGHT_BAY_GABLE_RISE = 14.0    # 14 mm rise over 11 mm half-width -> 38.2° overhang; peak Z=36 (6 mm deck!)

# --- Side-Linking Dovetail Positions (Left X=0 & Right X=PLATE_W) ---
SIDE_DT_Y1 = 99.0              # Front side bowtie key center Y (Y = 88..110)
SIDE_DT_Y2 = 157.0             # Rear side bowtie key center Y (Y = 146..168, clears tall rear wall!)
SIDE_DT_STOP_Z = DOVETAIL_STD.stop_z                           # 8.0 mm closed floor stop

# --- Rear Cable Pass-Through & Parked USB-C Plug Clips ---
CABLE_DROP_W = 14.0            # Center rear pass-through slot connecting tunnel -> rear gutter
USB_NOTCH_W = 8.5              # Clearance notch for parking a USB-C plug/neck behind rear wall
USB_NOTCH_OFFSET_X = 48.0      # Two symmetric parked-plug notches at X = center +/- 48 mm

# --- Edge Finishing & Bottom Rubber Foot Recesses ---
EDGE_FILLET = 2.0              # Subtle outer vertical corner rounding
BED_CHAMFER = 0.8              # 45° bottom chamfer (elephant's-foot compensation)
FOOT_DIAMETER = 10.5           # Standard 10 mm stick-on rubber bumper pads
FOOT_DEPTH = 1.2
FOOT_INSET_X = 14.0
FOOT_INSET_Y = 14.0


def build() -> Part:
    """Build the lean v2 universal 1x2 stepped modular controller base plate resting flat on Z = 0."""
    center_x = PLATE_W / 2.0

    with BuildPart() as bp:
        # 1. Main stepped YZ side profile extruded across PLATE_W (along +X)
        profile_yz = [
            (0.0, 0.0),
            (PLATE_D, 0.0),
            (PLATE_D, GUTTER_LIP_Z),
            (Y_GUTTER_END, GUTTER_LIP_Z),
            (Y_GUTTER_END, GUTTER_FLOOR_Z),
            (Y_GUTTER_START, GUTTER_FLOOR_Z),
            (Y_GUTTER_START, REAR_WALL_TOP_Z),
            (Y_REAR_WALL, REAR_WALL_TOP_Z),
            (Y_REAR_WALL, REAR_DECK_Z),
            (Y_REAR_DECK_START, REAR_DECK_Z),
            (Y_REAR_DECK_START, FRONT_WALL_TOP_Z),
            (Y_FRONT_WALL, FRONT_WALL_TOP_Z),
            (Y_FRONT_WALL, FRONT_DECK_Z),
            (0.0, FRONT_DECK_Z),
        ]
        with BuildSketch(Plane.YZ):
            with BuildLine():
                Polyline(*profile_yz, close=True)
            make_face()
        extrude(amount=PLATE_W)

        # 2. Lean v2 rear-wall relief: thin the left/right wings of the tall rear wall from 12 mm -> 4.8 mm
        #    (keeps the 36 mm center dovetail boss full 12 mm thick and widens the hidden rear cable gutter!)
        wing_cut_y_start = Y_REAR_WALL + REAR_WING_WALL_T              # 172.8 mm
        wing_cut_y_end = Y_GUTTER_START + 1.0                          # 181.0 mm (merges cleanly into gutter)
        wing_cut_d = wing_cut_y_end - wing_cut_y_start
        boss_left = center_x - REAR_BOSS_W / 2.0                       # 64.0 mm
        boss_right = center_x + REAR_BOSS_W / 2.0                      # 100.0 mm
        for x0, x1 in ((-1.0, boss_left), (boss_right, PLATE_W + 1.0)):
            with BuildSketch(Plane.XY.offset(GUTTER_FLOOR_Z)):
                with Locations((0.5 * (x0 + x1), 0.5 * (wing_cut_y_start + wing_cut_y_end))):
                    Rectangle(x1 - x0, wing_cut_d)
            extrude(amount=(REAR_WALL_TOP_Z - GUTTER_FLOOR_Z) + 4.0, mode=Mode.SUBTRACT)

        # 3. Cut <40°-gabled hidden cable tunnel running full width along X (zero supports!)
        tunnel_mid_y = 0.5 * (TUNNEL_Y_START + TUNNEL_Y_END)
        tunnel_peak_z = TUNNEL_WALL_Z + TUNNEL_GABLE_RISE
        tunnel_pts = [
            (TUNNEL_Y_START, -1.0),
            (TUNNEL_Y_END, -1.0),
            (TUNNEL_Y_END, TUNNEL_WALL_Z),
            (tunnel_mid_y, tunnel_peak_z),
            (TUNNEL_Y_START, TUNNEL_WALL_Z),
        ]
        with BuildSketch(Plane.YZ.offset(-1.0)):
            with BuildLine():
                Polyline(*tunnel_pts, close=True)
            make_face()
        extrude(amount=PLATE_W + 2.0, mode=Mode.SUBTRACT)

        # 4. Cut 4 lean v2 <39°-gabled underside lightening bays running along Y under rear terrace wings
        #    Plane.XZ has normal -Y -> offset(-LIGHT_BAY_Y2) starts at Y = LIGHT_BAY_Y2 and extrudes toward -Y!
        bay_len_y = LIGHT_BAY_Y2 - LIGHT_BAY_Y1
        for x0, x1 in LIGHT_BAY_X_RANGES:
            mid_x = 0.5 * (x0 + x1)
            peak_z = LIGHT_BAY_WALL_Z + LIGHT_BAY_GABLE_RISE
            with BuildSketch(Plane.XZ.offset(-LIGHT_BAY_Y2)):
                with BuildLine():
                    Polyline(
                        (x0, -1.0),
                        (x1, -1.0),
                        (x1, LIGHT_BAY_WALL_Z),
                        (mid_x, peak_z),
                        (x0, LIGHT_BAY_WALL_Z),
                        close=True,
                    )
                make_face()
            extrude(amount=bay_len_y, mode=Mode.SUBTRACT)

        # 5. Cut rear center pass-through tunnel connecting under-deck tunnel -> rear cable gutter
        drop_half = CABLE_DROP_W / 2.0
        drop_wall_z = 15.0
        drop_peak_z = drop_wall_z + drop_half * 1.25  # 38.7° overhang -> 100% support-free!
        with BuildSketch(Plane.XZ.offset(-Y_GUTTER_END)):
            with BuildLine():
                Polyline(
                    (center_x - drop_half, -1.0),
                    (center_x + drop_half, -1.0),
                    (center_x + drop_half, drop_wall_z),
                    (center_x, drop_peak_z),
                    (center_x - drop_half, drop_wall_z),
                    close=True,
                )
            make_face()
        extrude(amount=(Y_GUTTER_END - TUNNEL_Y_END) + 6.0, mode=Mode.SUBTRACT)

        # Open vertical drop chute inside the rear gutter so cords pass cleanly up from the tunnel
        with BuildSketch(Plane.XY.offset(GUTTER_FLOOR_Z - 12.0)):
            with Locations((center_x, 0.5 * (Y_GUTTER_START + Y_GUTTER_END))):
                Rectangle(CABLE_DROP_W, GUTTER_INNER_D - 1.0)
        extrude(amount=18.0, mode=Mode.SUBTRACT)

        # Two small USB-C parked-plug notches on the rear outer gutter lip (hidden behind rear bay)
        for sign in (-1.0, 1.0):
            nx = center_x + sign * USB_NOTCH_OFFSET_X
            with BuildSketch(Plane.XY.offset(GUTTER_LIP_Z - 10.0)):
                with Locations((nx, Y_GUTTER_END + GUTTER_BACK_WALL / 2.0)):
                    Rectangle(USB_NOTCH_W, GUTTER_BACK_WALL + 4.0)
            extrude(amount=14.0, mode=Mode.SUBTRACT)

        # 6. Cut Front & Rear Bay Cradle DOVETAIL_STD Female Channels (vertical along Z)
        for wall_y, deck_z in ((Y_FRONT_WALL, FRONT_DECK_Z), (Y_REAR_WALL, REAR_DECK_Z)):
            dt_dw = DOVETAIL_STD.female_profile_2d(
                face_coord=wall_y,
                center_coord=center_x,
                inward_sign=1.0,
                overshoot=1.5,
            )
            dt_xy = [(w, d) for d, w in dt_dw]
            with BuildSketch(Plane.XY.offset(deck_z)):
                with BuildLine():
                    Polyline(*dt_xy, close=True)
                make_face()
            extrude(amount=CRADLE_DOVETAIL_H + 4.0, mode=Mode.SUBTRACT)

        # 7. Cut Side-Linking DOVETAIL_STD Female Channels (Left X=0 & Right X=PLATE_W)
        for face_x, inward in ((0.0, 1.0), (PLATE_W, -1.0)):
            for cy in (SIDE_DT_Y1, SIDE_DT_Y2):
                side_dt_xy = DOVETAIL_STD.female_profile_2d(
                    face_coord=face_x,
                    center_coord=cy,
                    inward_sign=inward,
                    overshoot=1.5,
                )
                with BuildSketch(Plane.XY.offset(SIDE_DT_STOP_Z)):
                    with BuildLine():
                        Polyline(*side_dt_xy, close=True)
                    make_face()
                extrude(amount=(FRONT_WALL_TOP_Z - SIDE_DT_STOP_Z) + 4.0, mode=Mode.SUBTRACT)

        # 8. Bottom 45° bed chamfers + soft outer corner vertical fillets
        bed_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().min.Z - 0.0) < 0.05
            and abs(e.bounding_box().max.Z - 0.0) < 0.05
            and (
                abs(e.bounding_box().min.Y - 0.0) < 0.05
                or abs(e.bounding_box().max.Y - PLATE_D) < 0.05
            )
        ]
        if bed_edges:
            chamfer(bed_edges, length=BED_CHAMFER)

        outer_vert_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().max.X - e.bounding_box().min.X) < 0.05
            and abs(e.bounding_box().max.Y - e.bounding_box().min.Y) < 0.05
            and (e.bounding_box().min.X < 0.1 or e.bounding_box().max.X > PLATE_W - 0.1)
            and (e.bounding_box().min.Y < 0.1 or e.bounding_box().max.Y > PLATE_D - 0.1)
            and (e.bounding_box().max.Z - e.bounding_box().min.Z) > 5.0
        ]
        if outer_vert_edges:
            fillet(outer_vert_edges, radius=EDGE_FILLET)

        # 9. Four recessed rubber bumper foot pockets on Z = 0
        foot_centers = [
            (FOOT_INSET_X, FOOT_INSET_Y),
            (PLATE_W - FOOT_INSET_X, FOOT_INSET_Y),
            (FOOT_INSET_X, PLATE_D - FOOT_INSET_Y),
            (PLATE_W - FOOT_INSET_X, PLATE_D - FOOT_INSET_Y),
        ]
        with BuildSketch(Plane.XY):
            with Locations(*foot_centers):
                Circle(FOOT_DIAMETER / 2.0)
        extrude(amount=FOOT_DEPTH, mode=Mode.SUBTRACT)

    part = bp.part
    part = part.move(Location((0, 0, -part.bounding_box().min.Z)))
    return part


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"Lean v2 Base plate size: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
