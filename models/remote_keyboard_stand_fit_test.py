"""Ultra-fast flat sanity fit-test plate for the Remote & Logitech K400 Plus Stand + Standardized Dovetail.

Prints flat in ~15-20 minutes (~10-12g PLA) on the Bambu Lab X2D to physically verify:
1. Nvidia Shield 2019 Toblerone remote slot (left cutout: 44.0 x 32.0 mm)
2. LG OLED Magic Remote (MR20GA) & Marantz Cinema 50 (RC049SR) slot (center cutout: 54.0 x 39.0 mm)
3. Logitech K400 Plus open-ended keyboard trough thickness (right notch: 26.5 mm)
4. Standardized workspace dovetail (`models/lib/dovetail.py` -> DOVETAIL_STD) with two
   separate slide-in male test tabs printed on the same plate:
   - 1 round hole  = 0.20 mm perpendicular flank clearance
   - 2 round holes = 0.25 mm perpendicular flank clearance

Build, verify printability, and render 6-view inspection sheet:
    uv run python tools/inspect_part.py models/remote_keyboard_stand_fit_test.py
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
    Compound,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polyline,
    RectangleRounded,
    chamfer,
    extrude,
    make_face,
)
from models.lib.dovetail import DOVETAIL_STD
from models.remote_keyboard_stand import (
    KB_TROUGH_DEPTH,
    POCKET_CORNER_R,
    SLOT1_DEPTH,
    SLOT1_W,
    SLOT23_DEPTH,
    SLOT2_W,
)

# --- Lean Fit-Test Parameters (mm) ---
TEST_HEIGHT = 4.0              # Fast ~16-20 layers while rigid enough to judge remote & dovetail fit
MARGIN_LEFT = 4.5
GAP_X = 4.5
RIGHT_WALL_X = 11.0            # 6.0 mm dovetail depth + 5.0 mm solid backing wall
PLATE_DEPTH_Y = 48.0           # Slim 4.5 mm front/back rims around largest 39 mm LG/Marantz slot
KB_NOTCH_LEN = 34.0            # Depth of open-ended keyboard thickness check notch
OUTER_FILLET = 2.5
BED_CHAMFER = 0.5              # Eliminates first-layer elephant's foot for accurate fit testing

# --- Male Dovetail Test Tabs (printed beside gauge plate on same bed) ---
TAB_CLEARANCES = [0.20, 0.25]  # 1 hole = 0.20 mm, 2 holes = 0.25 mm
TAB_HANDLE_W = 14.0            # Compact finger grip width (+X)
TAB_HANDLE_Y = 20.0            # Compact finger grip length along Y
TAB_GAP_X = 12.0               # Spacing between gauge plate and male test tabs
TAB_GAP_Y = 6.0                # Spacing between the two male test tabs
DOT_HOLE_R = 1.6               # Clean through-hole identification pips (zero slow text moves)


def _build_gauge_plate() -> Part:
    """Build the lean flat gauge plate with all 3 device cutouts + female DOVETAIL_STD channel."""
    plate_w = (
        MARGIN_LEFT
        + SLOT1_W
        + GAP_X
        + SLOT2_W
        + GAP_X
        + KB_TROUGH_DEPTH
        + RIGHT_WALL_X
    )

    s1_cx = MARGIN_LEFT + SLOT1_W / 2.0
    s2_cx = MARGIN_LEFT + SLOT1_W + GAP_X + SLOT2_W / 2.0
    kb_cx = MARGIN_LEFT + SLOT1_W + GAP_X + SLOT2_W + GAP_X + KB_TROUGH_DEPTH / 2.0
    cy = PLATE_DEPTH_Y / 2.0

    with BuildPart() as gauge:
        # 1. Base plate with rounded outer corners
        with BuildSketch(Plane.XY):
            with Locations((plate_w / 2.0, cy)):
                RectangleRounded(plate_w, PLATE_DEPTH_Y, radius=OUTER_FILLET)
        extrude(amount=TEST_HEIGHT)

        # 2. Through-hole cutouts for Shield, LG/Marantz, and open-ended K400 Plus notch
        with BuildSketch(Plane.XY):
            with Locations((s1_cx, cy)):
                RectangleRounded(SLOT1_W, SLOT1_DEPTH, radius=POCKET_CORNER_R)
            with Locations((s2_cx, cy)):
                RectangleRounded(SLOT2_W, SLOT23_DEPTH, radius=POCKET_CORNER_R)
            kb_cut_h = KB_NOTCH_LEN + 6.0
            kb_cut_cy = PLATE_DEPTH_Y - KB_NOTCH_LEN + kb_cut_h / 2.0
            with Locations((kb_cx, kb_cut_cy)):
                RectangleRounded(KB_TROUGH_DEPTH, kb_cut_h, radius=2.0)
        extrude(amount=TEST_HEIGHT + 2.0, mode=Mode.SUBTRACT)

        # 3. Standardized Female Dovetail Channel on right edge (+X)
        dt_pts = DOVETAIL_STD.female_profile_2d(
            face_coord=plate_w,
            center_coord=cy,
            inward_sign=-1.0,
        )
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(*dt_pts, close=True)
            make_face()
        extrude(amount=TEST_HEIGHT + 2.0, mode=Mode.SUBTRACT)

        # 4. Bottom 45° bed chamfer on all Z = 0 edges
        bottom_edges = [
            e
            for e in gauge.edges()
            if abs(e.bounding_box().min.Z) < 0.05 and abs(e.bounding_box().max.Z) < 0.05
        ]
        if bottom_edges:
            try:
                chamfer(bottom_edges, length=BED_CHAMFER)
            except Exception as exc:
                print(f"[warn] gauge bottom chamfer skipped: {exc}")

    return gauge.part


def _build_male_dovetail_tab(
    clearance: float, num_dots: int, origin_x: float, center_y: float
) -> Part:
    """Build a compact finger-pull test tab with a DOVETAIL_STD male tongue and dot-hole ID."""
    with BuildPart() as tab:
        # 1. Finger-grip handle extending +X from mating face `origin_x`
        with BuildSketch(Plane.XY):
            with Locations((origin_x + TAB_HANDLE_W / 2.0, center_y)):
                RectangleRounded(TAB_HANDLE_W, TAB_HANDLE_Y, radius=2.0)
        extrude(amount=TEST_HEIGHT)

        # 2. Standardized male dovetail tongue protruding -X from `origin_x`
        tongue_pts = DOVETAIL_STD.male_profile_2d(
            face_coord=origin_x,
            center_coord=center_y,
            protrude_sign=-1.0,
            clearance=clearance,
        )
        with BuildSketch(Plane.XY):
            with BuildLine():
                Polyline(*tongue_pts, close=True)
            make_face()
        extrude(amount=TEST_HEIGHT)

        # 3. Identification through-holes (1 hole = 0.20 mm, 2 holes = 0.25 mm)
        dot_cx = origin_x + TAB_HANDLE_W / 2.0
        if num_dots == 1:
            dot_pts = [(dot_cx, center_y)]
        else:
            dot_pts = [(dot_cx, center_y - 3.8), (dot_cx, center_y + 3.8)]
        with BuildSketch(Plane.XY):
            with Locations(dot_pts):
                Circle(DOT_HOLE_R)
        extrude(amount=TEST_HEIGHT + 2.0, mode=Mode.SUBTRACT)

        # 4. Bottom 45° bed chamfer
        bottom_edges = [
            e
            for e in tab.edges()
            if abs(e.bounding_box().min.Z) < 0.05 and abs(e.bounding_box().max.Z) < 0.05
        ]
        if bottom_edges:
            try:
                chamfer(bottom_edges, length=BED_CHAMFER)
            except Exception as exc:
                print(f"[warn] tab {clearance:.2f} bottom chamfer skipped: {exc}")

    return tab.part


def build() -> Compound:
    """Build the complete single-plate sanity fit test (gauge plate + 2 dovetail tabs)."""
    gauge = _build_gauge_plate()
    g_bb = gauge.bounding_box()

    tab_origin_x = g_bb.max.X + TAB_GAP_X + DOVETAIL_STD.depth
    total_tabs_y = len(TAB_CLEARANCES) * TAB_HANDLE_Y + (len(TAB_CLEARANCES) - 1) * TAB_GAP_Y
    start_y = (PLATE_DEPTH_Y - total_tabs_y) / 2.0 + TAB_HANDLE_Y / 2.0

    parts: list[Part] = [gauge]
    for i, clr in enumerate(TAB_CLEARANCES):
        cy = start_y + i * (TAB_HANDLE_Y + TAB_GAP_Y)
        parts.append(_build_male_dovetail_tab(clr, i + 1, tab_origin_x, cy))

    assembly = Compound(children=parts)
    bb = assembly.bounding_box()
    assembly = assembly.move(
        Location(
            (
                -(bb.min.X + bb.max.X) / 2.0,
                -(bb.min.Y + bb.max.Y) / 2.0,
                -bb.min.Z,
            )
        )
    )
    return assembly


if __name__ == "__main__":
    p = build()
    print("Bounding box:", p.bounding_box())
