"""BattleTech Magnet-Free Dovetail Sleeve Case — Wrap-Around Dovetail Sleeve Lid.

Mates with `models/bt_dice_case_base.py`:
  - Double-45° internal dovetail grooves along both wrap-around side skirts
    (0.25 mm slip clearance; seals all open side dice/triangle slots when shut).
  - Closed rear (+Y) armored backstop cap.
  - Front (-Y) locking cross-bar (1.35 mm positive vertical engagement with the
    TrayBase's recessed thumb button, 0.5 mm 45° closing lead-in) + open
    thumb-press window completely clear of the BattleTech Chevron artwork.
  - Exact 1:1 BattleTech Chevron + Hazard Stripes artwork recessed 0.6 mm (3x
    0.20 mm layers) on the outer face.

Print orientation: FACE-DOWN on Z = 0 (outer BattleTech Chevron resting flat on
the build plate). All dovetail side-groove bevels are 45° — zero supports needed!
"""

from __future__ import annotations

from build123d import (
    Box,
    BuildPart,
    BuildSketch,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    chamfer,
    extrude,
)

from models.lib.bt_dice_case import SPEC, BtDiceCaseSpec, make_chevron_artwork_cutters


def build_assembled(spec: BtDiceCaseSpec = SPEC) -> Part:
    """Build the Sleeve Lid in ASSEMBLED coordinates (resting on TrayBase at Z = 0.40..18.25)."""
    y_min = spec.lid_y_min             # -46.50
    y_back_in = spec.lid_back_inner_y  # +43.25
    y_max = spec.lid_y_max             # +45.50
    slide_len = y_back_in - y_min      # 89.75

    hw_in = spec.half_w + spec.slide_clear_xy  # 31.75 (hugs ±31.50 tray walls)
    gx = spec.lid_groove_x                     # 33.55 (clears ±33.30 rail nose)
    ow = spec.lid_outer_half_w                 # 35.80 (71.60 mm outer width)

    z_bot = spec.lid_skirt_bottom_z            # 0.40
    z_top = spec.lid_top_z                     # 18.25
    z_under = spec.lid_under_z                 # 15.25

    # Mating double-45° internal groove Z-coordinates (0.25 mm clearance)
    gz0 = spec.rail_z0 - spec.slide_clear_xy   # 2.15
    gz1 = spec.rail_z1 - spec.slide_clear_xy   # 3.95
    gz2 = spec.rail_z2 + spec.slide_clear_xy   # 6.05
    gz3 = spec.rail_z3 + spec.slide_clear_xy   # 7.85

    top_bev = 0.8

    # 1. Wrap-around C-channel dovetail sleeve extruded from y_back_in to y_min
    sleeve_xz = [
        (-ow, z_bot),
        (-ow, z_top - top_bev),
        (-ow + top_bev, z_top),
        (ow - top_bev, z_top),
        (ow, z_top - top_bev),
        (ow, z_bot),
        (hw_in, z_bot),
        (hw_in, gz0),
        (gx, gz1),
        (gx, gz2),
        (hw_in, gz3),
        (hw_in, z_under),
        (-hw_in, z_under),
        (-hw_in, gz3),
        (-gx, gz2),
        (-gx, gz1),
        (-hw_in, gz0),
        (-hw_in, z_bot),
    ]
    with BuildPart() as sleeve_bp:
        # Start slightly behind y_back_in (+0.2) into the back wall so union is watertight,
        # while the backstop's inner face stays at exact Y = y_back_in (+43.25)
        with BuildSketch(Plane.XZ.offset(-(y_back_in + 0.2))):
            Polygon(*sleeve_xz)
        extrude(amount=slide_len + 0.2)
    part: Part = sleeve_bp.part

    # 2. Solid closed rear (+Y) backstop cap from exact y_back_in (+43.25) to y_max (+45.50)
    back_xz = [
        (-ow, z_bot),
        (-ow, z_top - top_bev),
        (-ow + top_bev, z_top),
        (ow - top_bev, z_top),
        (ow, z_top - top_bev),
        (ow, z_bot),
    ]
    with BuildPart() as back_bp:
        with BuildSketch(Plane.XZ.offset(-y_max)):
            Polygon(*back_xz)
        extrude(amount=spec.lid_back_wall_t)
    part = part + back_bp.part

    # 3. Front (-Y) Thumb-Press Window & Stepped Locking Cross-Bar
    win_y0 = spec.lid_bar_y1    # -44.30
    win_y1 = spec.lid_win_y1    # -38.45
    win_len = win_y1 - win_y0   # 5.85 mm
    with BuildPart() as win_cut_bp:
        with Locations((0.0, 0.5 * (win_y0 + win_y1), 0.5 * (z_under + z_top))):
            Box(spec.lid_win_w, win_len, spec.lid_deck_t + 2.0)
    part = part - win_cut_bp.part

    # Step underside of front locking cross-bar up to Z = lid_bar_bot_z (16.55 mm)
    # with a 0.5 mm 45° lead-in bevel on the leading (-Y) bottom edge so closing glides smoothly
    # over the TrayBase's 45° auto-close ramp (zero overhangs when printed face-down!).
    bar_cut_yz = [
        (y_min - 0.5, z_under - 0.5),
        (spec.lid_bar_y1 + 0.05, z_under - 0.5),
        (spec.lid_bar_y1 + 0.05, spec.lid_bar_bot_z),
        (y_min + 0.5, spec.lid_bar_bot_z),
        (y_min, spec.lid_bar_bot_z + 0.5),
        (y_min - 0.5, spec.lid_bar_bot_z + 0.5),
    ]
    with BuildPart() as bar_under_bp:
        with BuildSketch(Plane.YZ.offset(-spec.lid_win_w / 2.0)):
            Polygon(*bar_cut_yz)
        extrude(amount=spec.lid_win_w)
    part = part - bar_under_bp.part

    # 4. Subtract exact 1:1 BattleTech Chevron + Hazard Stripes artwork (0.6 mm deboss)
    chevron_cut = make_chevron_artwork_cutters(spec, z_top=z_top, depth=spec.chevron_depth)
    part = part - chevron_cut

    # 5. Matching 0.8 mm 45° outer top bevels on rear (+Y) and front (-Y) edges
    end_top_edges = part.edges().filter_by(
        lambda e: (abs(e.center().Y - y_max) < 0.05 or abs(e.center().Y - y_min) < 0.05)
        and abs(e.center().Z - z_top) < 0.05
    )
    if end_top_edges:
        part = chamfer(end_top_edges, length=top_bev)

    return part


def build(spec: BtDiceCaseSpec = SPEC) -> Part:
    """Return the Sleeve Lid oriented FACE-DOWN on Z = 0 for support-free X2D printing."""
    part = build_assembled(spec)
    # Rotate 180° around X-axis (proper rigid rotation -> NO mirroring of chevron!)
    part = part.moved(Location((0, 0, 0), (180, 0, 0)))
    bb = part.bounding_box()
    part = part.moved(Location((0, 0, -bb.min.Z)))
    return part


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"SleeveLid (print orient): {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
