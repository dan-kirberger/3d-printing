"""Parametric Living Room Remote & Logitech K400 Plus Stand (Option B — Lean Deep-Pocket v3).

Designed for the Bambu Lab X2D (zero supports required, prints flat on Z = 0):
- Lean, high-speed print geometry: 3.2–4.8 mm perimeter walls and a sleek 10° sloped rear backrest
  with a flared 45° anti-tip stabilizer heel (eliminates bulky rear solid wedge while keeping a wide
  anti-tip footprint).
- Front row (3 deep 10°-tilted remote slots with front U-cutouts — fit-test verified):
  - Slot 1 (left, stepped lower rim + raised floor): Nvidia Shield TV 2019 triangular ("Toblerone")
  - Slots 2 & 3 (center & right, interchangeable): LG OLED Magic Remote (MR20GA) & Marantz Cinema 50
- Rear row: deep, full-width open-ended tilted trough for the Logitech K400 Plus keyboard
  (~105 mm / 4.1" front capture + ~113 mm / 4.5" rear backrest).
- Right side wall (front block): standardized vertical sliding dovetail channel (`DOVETAIL_STD`,
  closed bottom stop, open top) clear of the keyboard overhang for future controller cradles
  (e.g., Steam Controller, Xbox Elite Series 2, or a flush blank cap).
- Bottom face: 4 recessed corner pockets for stick-on rubber/silicone bumper pads + 45° bed chamfer.

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/remote_keyboard_stand.py
"""

import math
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
    RectangleRounded,
    SlotOverall,
    chamfer,
    extrude,
    fillet,
    make_face,
)
from models.lib.dovetail import DOVETAIL_STD

# ==============================================================================
# Key Parameters (all dimensions in mm, degrees)
# ==============================================================================

# --- Ergonomic Lean ---
TILT_DEG = 10.0                # Backward lean of remotes & keyboard (<=15° prints cleanly support-free)

# --- X-Axis Layout (Left -> Right, fit-test verified slot widths) ---
WALL_LEFT = 3.6                # Lean, rigid outer wall (~9 perimeters at 0.4 mm nozzle)
SLOT1_W = 44.0                 # Nvidia Shield 2019 Toblerone (fit-test verified)
DIVIDER_X = 3.2                # Lean wall between remote slots (~8 perimeters)
SLOT2_W = 54.0                 # LG MR20GA / Marantz Cinema 50 interchangeable (fit-test verified)
SLOT3_W = 54.0                 # LG MR20GA / Marantz Cinema 50 interchangeable (fit-test verified)
WALL_RIGHT = 10.0              # Right outer wall: 6.0 mm DOVETAIL_STD depth + 4.0 mm solid backing wall

# --- Y-Axis (Front -> Back, measured perpendicular to 10° tilt, fit-test verified depths) ---
WALL_FRONT = 3.6               # Lean front outer wall (~9 perimeters)
SLOT1_DEPTH = 32.0             # Nvidia Shield Toblerone front-to-back pocket depth (fit-test verified)
SLOT23_DEPTH = 39.0            # LG MR20GA / Marantz Cinema 50 pocket depth (fit-test verified)
WALL_MID = 4.0                 # Structural divider wall between remotes and keyboard (~10 perimeters)
KB_TROUGH_DEPTH = 26.5         # Logitech K400 Plus trough width (fit-test verified)
WALL_BACK = 4.8                # Sleek 10° sloped rear backrest wall (~12 perimeters, stiff & lightweight)
BASE_DEPTH = 104.0             # Wide anti-tip base heel extending past rear keyboard CG
REAR_HEEL_H = 12.0             # Height of vertical rear heel edge before 45° flare up to backrest

# --- Z-Axis Heights (above print bed Z = 0) ---
REMOTE_H = 112.0               # Deep ~4.4" rim (~105 mm / 4.13" sunk pocket for 9" Marantz & 7.25" LG)
SHIELD_STEP_H = 82.0           # Stepped-down ~3.2" rim for shorter Nvidia Shield Toblerone remote
KB_BACK_H = 118.0              # Tall ~4.65" rear backrest supporting ~80% of Logitech K400 Plus height

# Minimum solid floor thickness at the lowest (rear) edge of each tilted pocket (clears 1.2 mm foot pockets)
SLOT23_FLOOR_MIN_Z = 4.0       # -> ~105 mm (~4.13") average pocket depth for LG & Marantz
SLOT1_FLOOR_MIN_Z = 15.0       # -> ~65 mm (~2.55") pocket depth on stepped 82 mm rim (easy Shield grab)
KB_FLOOR_MIN_Z = 4.5           # -> ~105 mm (~4.13") front capture + ~113.5 mm (~4.47") rear backrest

# --- Front U-Shaped Finger Cutouts ---
CUTOUT1_W = 22.0               # Width of Shield slot front U-cutout
CUTOUT1_BOTTOM_Z = 54.0        # Bottom of U-cutout (leaves ~39 mm full-wrap lower front pocket)
CUTOUT23_W = 28.0              # Width of LG/Marantz slot front U-cutouts
CUTOUT23_BOTTOM_Z = 76.0       # Bottom of U-cutout (leaves ~69 mm / 2.7" full-wrap lower front pocket)

# --- Modular Sliding Dovetail Channel (Right Wall, Front Block) ---
# Uses standardized workspace dovetail (`models/lib/dovetail.py` -> DOVETAIL_STD)
DOVETAIL_CENTER_Y = 34.5       # Centered strictly inside front block Y-band (clear of keyboard trough)
DOVETAIL_STOP_Z = DOVETAIL_STD.stop_z  # Closed bottom floor stop inside dovetail channel (8.0 mm)

# --- Bottom Rubber Foot Recesses ---
FOOT_DIAMETER = 10.5           # Fits standard 10 mm (3/8") stick-on rubber/silicone bumper pads
FOOT_DEPTH = 1.2               # Recess depth (seats pad cleanly while leaving bumper proud)
FOOT_INSET_X = 14.0            # Distance from left/right outer edges to foot center
FOOT_INSET_Y = 14.0            # Distance from front/back outer edges to foot center

# --- Edge Finishing ---
POCKET_CORNER_R = 4.0          # Rounded vertical corners inside remote slots
BED_CHAMFER = 1.2              # 45° bottom perimeter chamfer (prevents elephant's foot)
OUTER_FILLET = 2.0             # Soft exterior edge rounding
TOP_CHAMFER = 0.8              # Subtle lead-in chamfer on top rims


def build() -> Part:
    """Build the lean deep-pocket remote & Logitech K400 Plus stand seated flat at Z = 0."""
    tilt_rad = math.radians(TILT_DEG)
    sin_t = math.sin(tilt_rad)
    cos_t = math.cos(tilt_rad)
    tan_t = math.tan(tilt_rad)

    total_w = WALL_LEFT + SLOT1_W + DIVIDER_X + SLOT2_W + DIVIDER_X + SLOT3_W + WALL_RIGHT

    # Horizontal Y positions at Z = 0 along the 10°-tilted coordinate lines
    y_rem_front_0 = WALL_FRONT / cos_t
    y_rem_back_0 = (WALL_FRONT + SLOT23_DEPTH) / cos_t
    y_kb_front_0 = (WALL_FRONT + SLOT23_DEPTH + WALL_MID) / cos_t

    def y_front_outer(z: float) -> float:
        return z * tan_t

    def y_kb_front(z: float) -> float:
        return y_kb_front_0 + z * tan_t

    # Exact keyboard trough floor endpoints (perpendicular to the 10°-tilted trough walls)
    kb_floor_front_z = KB_FLOOR_MIN_Z + KB_TROUGH_DEPTH * sin_t
    kb_floor_front_y = y_kb_front(kb_floor_front_z)
    kb_floor_back_y = kb_floor_front_y + KB_TROUGH_DEPTH * cos_t
    kb_floor_back_z = KB_FLOOR_MIN_Z

    # Rear inner wall of keyboard trough rises at 10° tilt to KB_BACK_H
    kb_top_back_y = kb_floor_back_y + (KB_BACK_H - kb_floor_back_z) * tan_t

    # Sleek 10° sloped rear outer backrest wall (thickness WALL_BACK perpendicular to tilt)
    back_outer_y_0 = (kb_floor_back_y - kb_floor_back_z * tan_t) + WALL_BACK / cos_t

    def y_back_outer(z: float) -> float:
        return back_outer_y_0 + z * tan_t

    kb_top_outer_y = y_back_outer(KB_BACK_H)

    # Anti-tip rear stabilizer heel: extends to BASE_DEPTH up to REAR_HEEL_H, then flares
    # inward at 45° (Y = BASE_DEPTH - (Z - REAR_HEEL_H)) until meeting the 10° sloped backrest!
    # Solve: BASE_DEPTH - (z_join - REAR_HEEL_H) = back_outer_y_0 + z_join * tan_t
    heel_join_z = (BASE_DEPTH + REAR_HEEL_H - back_outer_y_0) / (1.0 + tan_t)
    heel_join_y = y_back_outer(heel_join_z)

    assert heel_join_z > REAR_HEEL_H + 2.0 and heel_join_z < KB_BACK_H - 10.0, (
        f"Rear anti-tip heel geometry out of bounds (join Z = {heel_join_z:.1f} mm)"
    )

    # X-centers of the three remote slots
    slot1_x0 = WALL_LEFT
    slot1_cx = slot1_x0 + SLOT1_W / 2.0
    slot2_x0 = slot1_x0 + SLOT1_W + DIVIDER_X
    slot2_cx = slot2_x0 + SLOT2_W / 2.0
    slot3_x0 = slot2_x0 + SLOT2_W + DIVIDER_X
    slot3_cx = slot3_x0 + SLOT3_W / 2.0

    with BuildPart() as stand:
        # ----------------------------------------------------------------------
        # 1. Lean Main Body + 10° Open-Ended Keyboard Trough + Anti-Tip Rear Heel
        #    Sketched in Plane.YZ (local X = world Y, local Y = world Z), extruded +X
        # ----------------------------------------------------------------------
        body_profile_yz = [
            (0.0, 0.0),
            (BASE_DEPTH, 0.0),
            (BASE_DEPTH, REAR_HEEL_H),
            (heel_join_y, heel_join_z),
            (kb_top_outer_y, KB_BACK_H),
            (kb_top_back_y, KB_BACK_H),
            (kb_floor_back_y, kb_floor_back_z),
            (kb_floor_front_y, kb_floor_front_z),
            (y_kb_front(REMOTE_H), REMOTE_H),
            (y_front_outer(REMOTE_H), REMOTE_H),
        ]
        with BuildSketch(Plane.YZ):
            with BuildLine():
                Polyline(*body_profile_yz, close=True)
            make_face()
        extrude(amount=total_w)

        # ----------------------------------------------------------------------
        # 2. Step-Down Rim for Slot 1 (Nvidia Shield Toblerone)
        #    Horizontal step down to SHIELD_STEP_H on the left side, bounded at the
        #    rear by the exact 10°-tilted divider wall and stopping cleanly at the
        #    center of Divider 1-2 so Slot 2 and the keyboard trough stay full height.
        # ----------------------------------------------------------------------
        step_x_end = slot1_x0 + SLOT1_W + DIVIDER_X * 0.5
        with BuildSketch(Plane.YZ.offset(-1.0)):
            with BuildLine():
                Polyline(
                    (-5.0, SHIELD_STEP_H),
                    (y_rem_back_0 + SHIELD_STEP_H * tan_t, SHIELD_STEP_H),
                    (y_rem_back_0 + (REMOTE_H + 2.0) * tan_t, REMOTE_H + 2.0),
                    (-5.0, REMOTE_H + 2.0),
                    close=True,
                )
            make_face()
        extrude(amount=step_x_end + 1.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 3. Cut the 3 Tilted Remote Pockets (10° backward lean, flat tilted floors)
        # ----------------------------------------------------------------------
        pocket_specs = [
            (slot1_cx, SLOT1_W, SLOT1_DEPTH, SLOT1_FLOOR_MIN_Z),     # Shield Toblerone
            (slot2_cx, SLOT2_W, SLOT23_DEPTH, SLOT23_FLOOR_MIN_Z),   # LG / Marantz
            (slot3_cx, SLOT3_W, SLOT23_DEPTH, SLOT23_FLOOR_MIN_Z),   # LG / Marantz
        ]
        for cx, w, depth, floor_min_z in pocket_specs:
            floor_front_z = floor_min_z + depth * sin_t
            floor_front_y = y_rem_front_0 + floor_front_z * tan_t
            cy_world = floor_front_y + (depth / 2.0) * cos_t
            cz_world = floor_front_z - (depth / 2.0) * sin_t
            pocket_plane = Plane(
                origin=(cx, cy_world, cz_world),
                x_dir=(1.0, 0.0, 0.0),
                z_dir=(0.0, sin_t, cos_t),
            )
            with BuildSketch(pocket_plane):
                RectangleRounded(w, depth, radius=POCKET_CORNER_R)
            extrude(amount=REMOTE_H + 30.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 4. Front U-Shaped Finger Cutouts (centered on each slot's front wall)
        # ----------------------------------------------------------------------
        cutout_specs = [
            (slot1_cx, CUTOUT1_W, CUTOUT1_BOTTOM_Z, SHIELD_STEP_H),
            (slot2_cx, CUTOUT23_W, CUTOUT23_BOTTOM_Z, REMOTE_H),
            (slot3_cx, CUTOUT23_W, CUTOUT23_BOTTOM_Z, REMOTE_H),
        ]
        for cx, cut_w, bottom_z, top_z in cutout_specs:
            slot_h = (top_z - bottom_z) + 30.0
            center_z = bottom_z + slot_h / 2.0
            cut_y_start = y_rem_front_0 + top_z * tan_t + 6.0
            with BuildSketch(Plane.XZ.offset(-cut_y_start)):
                with Locations((cx, center_z)):
                    SlotOverall(slot_h, cut_w, rotation=90)
            extrude(amount=cut_y_start + 10.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 5. Modular Vertical Sliding Dovetail Channel (Right Outer Wall, Front Block)
        #    Standardized DOVETAIL_STD profile -> pure vertical Z extrusion (zero overhangs)
        # ----------------------------------------------------------------------
        dt_pts = DOVETAIL_STD.female_profile_2d(
            face_coord=total_w,
            center_coord=DOVETAIL_CENTER_Y,
            inward_sign=-1.0,
        )
        with BuildSketch(Plane.XY.offset(DOVETAIL_STOP_Z)):
            with BuildLine():
                Polyline(*dt_pts, close=True)
            make_face()
        extrude(amount=REMOTE_H - DOVETAIL_STOP_Z + 10.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 6. Bottom Rubber Foot Recesses (4 corners on Z = 0)
        # ----------------------------------------------------------------------
        foot_positions = [
            (FOOT_INSET_X, FOOT_INSET_Y),
            (total_w - FOOT_INSET_X, FOOT_INSET_Y),
            (FOOT_INSET_X, BASE_DEPTH - FOOT_INSET_Y),
            (total_w - FOOT_INSET_X, BASE_DEPTH - FOOT_INSET_Y),
        ]
        with BuildSketch(Plane.XY):
            with Locations(foot_positions):
                Circle(FOOT_DIAMETER / 2.0)
        extrude(amount=FOOT_DEPTH, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 7. Clean Edge Finishing (Bed 45° Chamfer + Exterior Rounding)
        # ----------------------------------------------------------------------
        bottom_outer_edges = [
            e
            for e in stand.edges()
            if abs(e.bounding_box().min.Z) < 0.05
            and abs(e.bounding_box().max.Z) < 0.05
            and (
                abs(e.center().X) < 0.5
                or abs(e.center().X - total_w) < 0.5
                or abs(e.center().Y) < 0.5
                or abs(e.center().Y - BASE_DEPTH) < 0.5
            )
        ]
        if bottom_outer_edges:
            try:
                chamfer(bottom_outer_edges, length=BED_CHAMFER)
            except Exception as exc:
                print(f"[warn] bottom chamfer skipped: {exc}")

        # Gentle rounding on main outer corner edges
        outer_corner_edges = [
            e
            for e in stand.edges()
            if (e.bounding_box().max.Z - e.bounding_box().min.Z) > 30.0
            and (abs(e.center().X) < 0.5 or abs(e.center().X - total_w) < 0.5)
            and (
                abs(e.center().Y - e.center().Z * tan_t) < 1.0
                or abs(e.center().Y - y_back_outer(e.center().Z)) < 1.0
            )
        ]
        if outer_corner_edges:
            try:
                fillet(outer_corner_edges, radius=OUTER_FILLET)
            except Exception as exc:
                print(f"[warn] outer corner fillet skipped: {exc}")

        # Subtle lead-in chamfer on top horizontal edges of the tall keyboard backrest
        top_kb_edges = [
            e
            for e in stand.edges()
            if abs(e.bounding_box().min.Z - KB_BACK_H) < 0.05
            and abs(e.bounding_box().max.Z - KB_BACK_H) < 0.05
        ]
        if top_kb_edges:
            try:
                chamfer(top_kb_edges, length=TOP_CHAMFER)
            except Exception as exc:
                print(f"[warn] top backrest chamfer skipped: {exc}")

        # Gentle chamfer on the flat top rim of the keyboard trough front lip (Z = REMOTE_H)
        top_rem_edges = [
            e
            for e in stand.edges()
            if abs(e.bounding_box().min.Z - REMOTE_H) < 0.05
            and abs(e.bounding_box().max.Z - REMOTE_H) < 0.05
            and e.length > 10.0
        ]
        if top_rem_edges:
            try:
                chamfer(top_rem_edges, length=0.5)
            except Exception as exc:
                print(f"[warn] top rim chamfer skipped: {exc}")

    part = stand.part
    # Seat cleanly at Z = 0 and center in X/Y
    bb = part.bounding_box()
    part = part.move(
        Location(
            (
                -(bb.min.X + bb.max.X) / 2.0,
                -(bb.min.Y + bb.max.Y) / 2.0,
                -bb.min.Z,
            )
        )
    )
    return part


if __name__ == "__main__":
    p = build()
    print("Bounding box:", p.bounding_box())
