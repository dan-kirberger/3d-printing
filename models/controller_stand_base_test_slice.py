"""Lean Full-Depth 1x2 Base Plate Test Strip for Hands-On Ergonomics & Fit Verification.

Narrowed to 56 mm wide (vs. 164 mm full plate) to cut filament ~66% while preserving 100% of
the real front-to-back dimensions, stadium step, and dovetail interfaces from
`models/controller_stand_base.py`:
- Exact 196 mm front-to-back depth & +32 mm elevated rear stadium step.
- Both Front & Rear vertical `DOVETAIL_STD` cradle bays (seat two real Xbox 360 controllers at once!).
- Both Right-side `DOVETAIL_STD` bowtie linking slots (test side-key fit & feel).
- Exact <40°-gabled under-deck hidden cable tunnel, rear cable gutter, pass-through chute,
  and a parked USB-C notch (test routing a real USB-C cord!).
- 0.0% steep overhangs (100% support-free flat print on Z = 0).

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/controller_stand_base_test_slice.py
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
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polyline,
    Rectangle,
    chamfer,
    extrude,
    make_face,
)
import models.controller_stand_base as base
from models.lib.dovetail import DOVETAIL_STD

# ==============================================================================
# Test Strip Parameters (inherits exact Y & Z geometry from controller_stand_base.py)
# ==============================================================================

SLICE_W = 56.0                 # Wide enough for stable 2-controller testing + right-side dovetail slots
# Center X = 28.0: cradle dovetail spans X=17..39; right-side dovetail spans X=50..56 (11 mm solid wall)


def build() -> Part:
    """Build the lean 56 mm wide full-depth 1x2 base plate test strip resting flat on Z = 0."""
    center_x = SLICE_W / 2.0

    with BuildPart() as bp:
        # 1. Exact stepped YZ profile from controller_stand_base.py extruded across SLICE_W
        profile_yz = [
            (0.0, 0.0),
            (base.PLATE_D, 0.0),
            (base.PLATE_D, base.GUTTER_LIP_Z),
            (base.Y_GUTTER_END, base.GUTTER_LIP_Z),
            (base.Y_GUTTER_END, base.GUTTER_FLOOR_Z),
            (base.Y_GUTTER_START, base.GUTTER_FLOOR_Z),
            (base.Y_GUTTER_START, base.REAR_WALL_TOP_Z),
            (base.Y_REAR_WALL, base.REAR_WALL_TOP_Z),
            (base.Y_REAR_WALL, base.REAR_DECK_Z),
            (base.Y_REAR_DECK_START, base.REAR_DECK_Z),
            (base.Y_REAR_DECK_START, base.FRONT_WALL_TOP_Z),
            (base.Y_FRONT_WALL, base.FRONT_WALL_TOP_Z),
            (base.Y_FRONT_WALL, base.FRONT_DECK_Z),
            (0.0, base.FRONT_DECK_Z),
        ]
        with BuildSketch(Plane.YZ):
            with BuildLine():
                Polyline(*profile_yz, close=True)
            make_face()
        extrude(amount=SLICE_W)

        # 2. Exact <40°-gabled hidden under-deck cable tunnel running along X
        tunnel_mid_y = 0.5 * (base.TUNNEL_Y_START + base.TUNNEL_Y_END)
        tunnel_peak_z = base.TUNNEL_WALL_Z + base.TUNNEL_GABLE_RISE
        tunnel_pts = [
            (base.TUNNEL_Y_START, -1.0),
            (base.TUNNEL_Y_END, -1.0),
            (base.TUNNEL_Y_END, base.TUNNEL_WALL_Z),
            (tunnel_mid_y, tunnel_peak_z),
            (base.TUNNEL_Y_START, base.TUNNEL_WALL_Z),
        ]
        with BuildSketch(Plane.YZ.offset(-1.0)):
            with BuildLine():
                Polyline(*tunnel_pts, close=True)
            make_face()
        extrude(amount=SLICE_W + 2.0, mode=Mode.SUBTRACT)

        # 3. Rear center pass-through tunnel + gutter drop chute + one parked USB-C notch
        drop_half = base.CABLE_DROP_W / 2.0
        drop_wall_z = 15.0
        drop_peak_z = drop_wall_z + drop_half * 1.25
        with BuildSketch(Plane.XZ.offset(-base.Y_GUTTER_END)):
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
        extrude(amount=(base.Y_GUTTER_END - base.TUNNEL_Y_END) + 6.0, mode=Mode.SUBTRACT)

        with BuildSketch(Plane.XY.offset(base.GUTTER_FLOOR_Z - 12.0)):
            with Locations((center_x, 0.5 * (base.Y_GUTTER_START + base.Y_GUTTER_END))):
                Rectangle(base.CABLE_DROP_W, base.GUTTER_INNER_D - 1.0)
        extrude(amount=18.0, mode=Mode.SUBTRACT)

        # Single USB-C parked-plug test notch on the rear gutter lip (offset left of center)
        with BuildSketch(Plane.XY.offset(base.GUTTER_LIP_Z - 10.0)):
            with Locations((12.0, base.Y_GUTTER_END + base.GUTTER_BACK_WALL / 2.0)):
                Rectangle(base.USB_NOTCH_W, base.GUTTER_BACK_WALL + 4.0)
        extrude(amount=14.0, mode=Mode.SUBTRACT)

        # 4. Front & Rear Bay Cradle DOVETAIL_STD Female Channels
        for wall_y, deck_z in (
            (base.Y_FRONT_WALL, base.FRONT_DECK_Z),
            (base.Y_REAR_WALL, base.REAR_DECK_Z),
        ):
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
            extrude(amount=base.CRADLE_DOVETAIL_H + 4.0, mode=Mode.SUBTRACT)

        # 5. Right-Side DOVETAIL_STD Bowtie Slots (test side-link key fit!)
        for cy in (base.SIDE_DT_Y1, base.SIDE_DT_Y2):
            side_dt_xy = DOVETAIL_STD.female_profile_2d(
                face_coord=SLICE_W,
                center_coord=cy,
                inward_sign=-1.0,
                overshoot=1.5,
            )
            with BuildSketch(Plane.XY.offset(base.SIDE_DT_STOP_Z)):
                with BuildLine():
                    Polyline(*side_dt_xy, close=True)
                make_face()
            extrude(amount=(base.FRONT_WALL_TOP_Z - base.SIDE_DT_STOP_Z) + 4.0, mode=Mode.SUBTRACT)

        # 6. Bottom front/rear bed chamfer
        bed_edges = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().min.Z - 0.0) < 0.05
            and abs(e.bounding_box().max.Z - 0.0) < 0.05
            and (
                abs(e.bounding_box().min.Y - 0.0) < 0.05
                or abs(e.bounding_box().max.Y - base.PLATE_D) < 0.05
            )
        ]
        if bed_edges:
            chamfer(bed_edges, length=base.BED_CHAMFER)

    part = bp.part
    part = part.move(Location((0, 0, -part.bounding_box().min.Z)))
    return part


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"Base test slice size: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
