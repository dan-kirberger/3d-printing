"""BattleTech Magnet-Free Dovetail Sleeve Case — Tray Base.

Preserves the exact internal pocket layout of `import/battletech case/TrayBase.stl.stl`
(4 dice bays with retention ears + 3 equilateral 60° triangle marker bays, 13.0 mm
deep on a 2.0 mm floor) while removing all 8 magnet holes and adding:
  - Continuous double-45° external dovetail rails along the left & right sides
    (0% rail overhangs; upper 9.2 mm of side finger-openings stay accessible
    when open, and are fully sealed by the sleeve lid skirts when closed).
  - Integrated front-center press-to-release compliant thumb latch (doubly-clamped
    44 x 4.0 x 1.2 mm horizontal flex bridge, ~1.1% peak strain, ~6 N thumb press,
    90° positive vertical lock face, 45° auto-close ramp, and 2.6 mm hard
    over-travel stop).

Print orientation: Right-side up, flat on Z = 0. Zero supports required.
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

from models.lib.bt_dice_case import SPEC, BtDiceCaseSpec, make_tray_pocket_cutters


def build(spec: BtDiceCaseSpec = SPEC) -> Part:
    y_min = spec.tray_y_min      # -46.5
    y_max = spec.tray_y_max      # +43.0
    tray_len = y_max - y_min     # 89.5
    y_mid = 0.5 * (y_min + y_max)

    hw = spec.half_w             # 31.5
    rx = spec.rail_outer_x       # 33.30

    # 1. Main body with continuous double-45° side dovetail rails extruded along Y
    # Plane.XZ has normal -Y; offset(-y_max) sits at Y=+y_max, extrude(+tray_len) goes to y_min.
    profile_xz = [
        (-hw, 0.0),
        (hw, 0.0),
        (hw, spec.rail_z0),
        (rx, spec.rail_z1),
        (rx, spec.rail_z2),
        (hw, spec.rail_z3),
        (hw, spec.core_h),
        (-hw, spec.core_h),
        (-hw, spec.rail_z3),
        (-rx, spec.rail_z2),
        (-rx, spec.rail_z1),
        (-hw, spec.rail_z0),
    ]
    with BuildPart() as body_bp:
        with BuildSketch(Plane.XZ.offset(-y_max)):
            Polygon(*profile_xz)
        extrude(amount=tray_len)
    part: Part = body_bp.part

    # 2. Subtract exact 1:1 dice & triangle pockets, keeping a continuous low side curb
    #    (Z = 2.0..5.8 mm) inside the open side mouths so the side dovetail rails stay unbroken
    #    while leaving the upper Z = 5.8..15.0 mm (9.2 mm tall) finger-slide openings open.
    pockets = make_tray_pocket_cutters(spec)
    with BuildPart() as curb_keep_bp:
        # Left curb inside ear zone (X in [-31.5, -30.1] -> X_orig in [0, 1.4], clear of dice bays at X_orig>=2.0)
        with Locations((-hw + 0.5 * spec.rail_curb_t, y_mid, 0.5 * (spec.floor_h + spec.rail_side_curb_z))):
            Box(spec.rail_curb_t, tray_len + 2.0, spec.rail_side_curb_z - spec.floor_h)
        # Right curb inside narrow triangle mouth (X in [+30.4, +31.5] -> X_orig in [61.9, 63.0])
        with Locations((hw - 0.55, y_mid, 0.5 * (spec.floor_h + spec.rail_side_curb_z))):
            Box(1.1, tray_len + 2.0, spec.rail_side_curb_z - spec.floor_h)
    part = part - (pockets - curb_keep_bp.part)

    # 3. Front-Center Press-to-Release Compliant Thumb Latch (in -Y wall: Y in [-46.5, -38.0])
    slot_w = spec.latch_span_x
    slot_y0 = y_min - 1.0
    slot_y1 = spec.latch_inner_wall_y0  # -38.0 (leaves solid 2.0 mm inner wall Y=-38..-36)
    slot_d = slot_y1 - slot_y0
    slot_h = spec.core_h - spec.latch_slot_z0 + 1.0
    with BuildPart() as latch_pocket_bp:
        with Locations((0.0, 0.5 * (slot_y0 + slot_y1), spec.latch_slot_z0 + 0.5 * slot_h)):
            Box(slot_w, slot_d, slot_h)
    part = part - latch_pocket_bp.part

    # 3b. Doubly-clamped horizontal flex beam anchored cleanly into both solid ends
    beam_d = spec.latch_beam_y1 - spec.latch_beam_y0
    beam_yc = 0.5 * (spec.latch_beam_y0 + spec.latch_beam_y1)
    beam_zc = spec.latch_beam_z0 + 0.5 * spec.latch_beam_t
    with BuildPart() as flex_beam_bp:
        with Locations((0.0, beam_yc, beam_zc)):
            Box(slot_w + 2.4, beam_d, spec.latch_beam_t)
    part = part + flex_beam_bp.part

    # 3c. Center Thumb-Press Button + 90° Vertical Lock Face + 45° Auto-Close Ramp
    # Plane.YZ has normal +X; local X = +Y, local Y = +Z
    btn_profile_yz = [
        (spec.latch_beam_y0, spec.latch_beam_z0 + 0.4),
        (spec.latch_beam_y1, spec.latch_beam_z0 + 0.4),
        (spec.latch_beam_y1, spec.latch_beam_z0 + spec.latch_beam_t),
        (spec.btn_ramp_y1, spec.latch_beam_z0 + spec.latch_beam_t + 0.6),
        (spec.btn_ramp_y1, spec.btn_top_z - (spec.btn_ramp_y1 - spec.btn_flat_y1)),
        (spec.btn_flat_y1, spec.btn_top_z),
        (spec.btn_lock_y, spec.btn_top_z),
        (spec.btn_lock_y, spec.latch_beam_z0 + spec.latch_beam_t + 0.6),
        (spec.latch_beam_y0, spec.latch_beam_z0 + spec.latch_beam_t),
    ]
    with BuildPart() as btn_head_bp:
        with BuildSketch(Plane.YZ.offset(-spec.btn_w / 2.0)):
            Polygon(*btn_profile_yz)
        extrude(amount=spec.btn_w)
        # Tactile thumb-grip V-grooves on top of the thumb pad (0.35 mm deep)
        for gy in (-43.0, -41.8):
            with BuildSketch(Plane.YZ.offset(-spec.btn_w / 2.0 + 1.2)):
                Polygon(
                    (gy - 0.4, spec.btn_top_z + 0.1),
                    (gy + 0.4, spec.btn_top_z + 0.1),
                    (gy, spec.btn_top_z - 0.35),
                )
            extrude(amount=spec.btn_w - 2.4, mode=Mode.SUBTRACT)
    part = part + btn_head_bp.part

    # 4. 0.4 mm 45° bottom bed chamfer (compensates for elephant's foot)
    bottom_edges = part.edges().filter_by(lambda e: abs(e.center().Z) < 0.01)
    part = chamfer(bottom_edges, length=0.4)

    # Ensure exact Z = 0 bed seating
    bb = part.bounding_box()
    if abs(bb.min.Z) > 1e-6:
        part = part.moved(Location((0, 0, -bb.min.Z)))
    return part


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"TrayBase: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
