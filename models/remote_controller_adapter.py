"""90° Right-Angle Single-Controller Side-Wing Adapter for `models/remote_keyboard_stand.py`.

Connects to the right-side `DOVETAIL_STD` channel of `models/remote_keyboard_stand.py` via ONE
drop-in double-male bowtie key (`models/controller_stand_connector.py`) and rotates the cradle
bay 90° so any existing `DOVETAIL_STD` controller cradle (`models/controller_cradle_modern.py`,
or a future Steam Controller cradle) faces FORWARD (-Y) beside the 3 remotes — completely clear
of the overhanging Logitech K400 Plus keyboard behind it.

Design highlights (100% support-free flat print on Z = 0, ~65–80 g PLA):
- Left mating face (X = 0): flush female `DOVETAIL_STD` slot aligned to `remote_keyboard_stand.py`
  (`Y = 34.5 mm`, `Z = 8.0 mm` closed stop) — locks cleanly with 1 standard bowtie key.
- Front cradle bay (facing -Y, centered X = 82.0 mm): exact same `DOVETAIL_STD` bay dimensions
  as `models/controller_stand_base.py` (`10.0 mm` deck, `38.0 mm` tall dovetail wall, `76.0 mm`
  bay depth) for plug-and-play reuse of your already-printed modern cradles.
- Sleek `10°` slanted rear wall matching `remote_keyboard_stand.py` while staying strictly in front
  of the keyboard trough (~20 mm air gap between reclined controller top and K400 Plus keycaps).
- 4 recessed `10.5 mm` corner rubber foot pockets on Z = 0 + 45° bed perimeter chamfer.

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/remote_controller_adapter.py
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
    chamfer,
    extrude,
    fillet,
    make_face,
)
from models.controller_cradle_modern import CRADLE_D, OUTER_W as CRADLE_W
from models.controller_stand_base import (
    CRADLE_DOVETAIL_H,
    FRONT_DECK_Z,
    FRONT_WALL_TOP_Z,
)
from models.lib.dovetail import DOVETAIL_STD
from models.remote_keyboard_stand import (
    DOVETAIL_CENTER_Y as STAND_DT_Y,
    DOVETAIL_STOP_Z as STAND_DT_STOP_Z,
    TILT_DEG as STAND_TILT_DEG,
)

# ==============================================================================
# Key Parameters (all dimensions in mm — shared assembly frame where X=0 is stand right wall)
# ==============================================================================

# --- X-Axis Layout (X = 0 mates flush against remote_keyboard_stand.py right wall) ---
LEFT_BOSS_W = 18.0             # Solid left mating boss (6 mm dovetail + 12 mm bridge shoulder)
CRADLE_CX = 82.0               # Center of controller cradle (+5 mm gap for 154 mm controller vs stand wall)
DECK_SIDE_MARGIN = 5.0         # Clean 5 mm architectural deck reveal left & right of 58 mm cradle
DECK_X_START = CRADLE_CX - CRADLE_W / 2.0 - DECK_SIDE_MARGIN   # 48.0 mm
ADAPTER_W = CRADLE_CX + CRADLE_W / 2.0 + DECK_SIDE_MARGIN      # 116.0 mm

# --- Y-Axis Layout (Y = 0 is remote_keyboard_stand.py front bottom edge) ---
# Left mating boss spans Y_BOSS_FRONT..Y_REAR_BASE to wrap the Y=34.5 mm dovetail (Y=23.5..45.5 inner)
Y_BOSS_FRONT = 18.0            # 5.5 mm solid front cheek ahead of left dovetail; clears 10° stand front
Y_CRADLE_WALL = 34.0           # Front-facing cradle backrest mating plane (~20 mm clear of K400+ at Z=114)
Y_REAR_BASE = 46.8             # Rear outer edge at Z=0 (stays 0.5 mm ahead of stand KB trough at every Z!)
DECK_FRONT_MARGIN = 4.0        # Clean 4 mm front deck lip ahead of 72 mm cradle
Y_DECK_FRONT = Y_CRADLE_WALL - CRADLE_D - DECK_FRONT_MARGIN    # -42.0 mm (76.0 mm bay depth)

# --- Z-Axis Heights (exact match to controller_stand_base.py front bay & remote stand stop) ---
DECK_Z = FRONT_DECK_Z          # 10.0 mm elevated cradle deck (clears Elite 2 grips & rear paddles)
WALL_TOP_Z = FRONT_WALL_TOP_Z  # 48.0 mm top of backrest wall (10.0 + 38.0 mm dovetail engagement)

# --- Bottom Rubber Foot Recesses & Edge Finishing ---
FOOT_DIAMETER = 10.5           # Matches remote stand & controller stand 10 mm stick-on pads
FOOT_DEPTH = 1.2
EDGE_FILLET = 2.0              # Soft exterior vertical corner rounding
BED_CHAMFER = 0.8              # 45° bottom perimeter chamfer (elephant's-foot compensation)
TOP_CHAMFER = 0.6              # Subtle top rim bevel


def build() -> Part:
    """Build the 90° right-angle single-controller side-wing adapter seated flat on Z = 0."""
    tan_t = math.tan(math.radians(STAND_TILT_DEG))

    def y_rear_outer(z: float) -> float:
        return Y_REAR_BASE + z * tan_t

    y_rear_top = y_rear_outer(WALL_TOP_Z)  # ~55.26 mm at Z = 48.0 mm

    with BuildPart() as bp:
        # ----------------------------------------------------------------------
        # 1. Rear Backrest Bridge Wall (X = 0..ADAPTER_W, Z = 0..WALL_TOP_Z)
        #    Front face vertical at Y_CRADLE_WALL (34.0 mm) for vertical cradle docking;
        #    rear face leans backward at 10° matching remote_keyboard_stand.py while staying
        #    strictly ahead of the open-ended keyboard trough!
        # ----------------------------------------------------------------------
        wall_profile_yz = [
            (Y_CRADLE_WALL, 0.0),
            (Y_REAR_BASE, 0.0),
            (y_rear_top, WALL_TOP_Z),
            (Y_CRADLE_WALL, WALL_TOP_Z),
        ]
        with BuildSketch(Plane.YZ):
            with BuildLine():
                Polyline(*wall_profile_yz, close=True)
            make_face()
        extrude(amount=ADAPTER_W)

        # ----------------------------------------------------------------------
        # 2. Left Mating Dovetail Boss Extension (X = 0..LEFT_BOSS_W, Y = Y_BOSS_FRONT..Y_CRADLE_WALL)
        #    Extends forward to Y = 18.0 mm so the left-side female DOVETAIL_STD slot at Y = 34.5 mm
        #    has a solid 5.5 mm front cheek, with a sleek 45° chamfer blending into the bridge wall!
        # ----------------------------------------------------------------------
        boss_blend_x = LEFT_BOSS_W + (Y_CRADLE_WALL - Y_BOSS_FRONT) * 0.65  # ~28.4 mm
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(
                    (0.0, Y_BOSS_FRONT),
                    (LEFT_BOSS_W, Y_BOSS_FRONT),
                    (boss_blend_x, Y_CRADLE_WALL + 1.0),
                    (0.0, Y_CRADLE_WALL + 1.0),
                    close=True,
                )
            make_face()
        extrude(amount=WALL_TOP_Z)

        # ----------------------------------------------------------------------
        # 3. Elevated Forward Cradle Deck + Torsional Gusset Apron (Z = 0..DECK_Z)
        #    Provides a flat 68 x 76 mm deck at Z = 10.0 mm directly under the cradle,
        #    tied smoothly back to the left mating boss with a rigid 45° corner gusset.
        # ----------------------------------------------------------------------
        # Smooth angled gusset bridging left boss (LEFT_BOSS_W, Y_BOSS_FRONT) to cradle deck front
        gusset_join_y = max(Y_DECK_FRONT + 12.0, Y_BOSS_FRONT - (DECK_X_START - LEFT_BOSS_W))  # -12.0 mm
        deck_outline_xy = [
            (0.0, Y_BOSS_FRONT),
            (LEFT_BOSS_W, Y_BOSS_FRONT),
            (DECK_X_START, gusset_join_y),
            (DECK_X_START, Y_DECK_FRONT),
            (ADAPTER_W, Y_DECK_FRONT),
            (ADAPTER_W, Y_CRADLE_WALL + 1.0),
            (0.0, Y_CRADLE_WALL + 1.0),
        ]
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(*deck_outline_xy, close=True)
            make_face()
        extrude(amount=DECK_Z)

        # ----------------------------------------------------------------------
        # 4. Left-Side Female DOVETAIL_STD Channel (X = 0, Y = 34.5 mm, Z = 8.0..48.0 mm)
        #    Accepts 1 standard drop-in bowtie key (`models/controller_stand_connector.py`)
        #    to lock flush against `models/remote_keyboard_stand.py`'s right-side dovetail.
        # ----------------------------------------------------------------------
        left_dt_xy = DOVETAIL_STD.female_profile_2d(
            face_coord=0.0,
            center_coord=STAND_DT_Y,
            inward_sign=1.0,
            overshoot=1.5,
        )
        with BuildSketch(Plane.XY.offset(STAND_DT_STOP_Z)):
            with BuildLine():
                Polyline(*left_dt_xy, close=True)
            make_face()
        extrude(amount=(WALL_TOP_Z - STAND_DT_STOP_Z) + 4.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 5. Front-Facing Female DOVETAIL_STD Cradle Bay (X = CRADLE_CX, Y = Y_CRADLE_WALL)
        #    Exact match to `models/controller_stand_base.py` (Z = 10.0..48.0 mm).
        # ----------------------------------------------------------------------
        cradle_dt_dw = DOVETAIL_STD.female_profile_2d(
            face_coord=Y_CRADLE_WALL,
            center_coord=CRADLE_CX,
            inward_sign=1.0,
            overshoot=1.5,
        )
        cradle_dt_xy = [(w, d) for d, w in cradle_dt_dw]
        with BuildSketch(Plane.XY.offset(DECK_Z)):
            with BuildLine():
                Polyline(*cradle_dt_xy, close=True)
            make_face()
        extrude(amount=CRADLE_DOVETAIL_H + 4.0, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 6. Four Recessed Rubber Bumper Foot Pockets on Z = 0
        # ----------------------------------------------------------------------
        foot_centers = [
            (13.0, 32.0),                     # Rear-left (under left boss)
            (ADAPTER_W - 13.0, 34.0),         # Rear-right (under backrest right end)
            (DECK_X_START + 12.0, Y_DECK_FRONT + 12.0),  # Front-left of cradle deck
            (ADAPTER_W - 12.0, Y_DECK_FRONT + 12.0),     # Front-right of cradle deck
        ]
        with BuildSketch(Plane.XY):
            with Locations(*foot_centers):
                Circle(FOOT_DIAMETER / 2.0)
        extrude(amount=FOOT_DEPTH, mode=Mode.SUBTRACT)

        # ----------------------------------------------------------------------
        # 7. Clean Edge Finishing (Outer Vertical Fillets + 45° Bed Chamfer + Top Bevel)
        # ----------------------------------------------------------------------
        # Soft rounding on front deck corners (leave left X=0 mating wall crisp and flat!)
        front_vert_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().max.X - e.bounding_box().min.X) < 0.05
            and abs(e.bounding_box().max.Y - e.bounding_box().min.Y) < 0.05
            and abs(e.bounding_box().min.Y - Y_DECK_FRONT) < 0.1
            and (e.bounding_box().max.Z - e.bounding_box().min.Z) > 5.0
        ]
        if front_vert_edges:
            try:
                fillet(front_vert_edges, radius=EDGE_FILLET)
            except Exception as exc:
                print(f"[warn] front deck fillet skipped: {exc}")

        # 45° bottom perimeter chamfer (exclude rubber foot circles!)
        bed_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().min.Z) < 0.05
            and abs(e.bounding_box().max.Z) < 0.05
            and e.length > 4.0
            and not any(
                math.hypot(e.center().X - fx, e.center().Y - fy) < FOOT_DIAMETER
                for fx, fy in foot_centers
            )
        ]
        if bed_edges:
            try:
                chamfer(bed_edges, length=BED_CHAMFER)
            except Exception as exc:
                print(f"[warn] bottom chamfer skipped: {exc}")

        # Subtle bevel along the flat top of the backrest wall (Z = WALL_TOP_Z)
        top_wall_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().min.Z - WALL_TOP_Z) < 0.05
            and abs(e.bounding_box().max.Z - WALL_TOP_Z) < 0.05
            and e.length > 8.0
        ]
        if top_wall_edges:
            try:
                chamfer(top_wall_edges, length=TOP_CHAMFER)
            except Exception as exc:
                print(f"[warn] top wall chamfer skipped: {exc}")

    part = bp.part
    # Seat cleanly at Z = 0 and center in X/Y for single-part export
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
    bb = p.bounding_box()
    print(f"Right-angle adapter size: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
