"""Kitchen Drawer Organizer — Complete Linking Hardware Plate (8x Rim Clips + 2x Vault Keys).

Prints all 10 connectors flat on Z = 0 in ~15 minutes with 0.0% overhangs:
- 8x Flush Top-Rim Bridge Clips (printed on their side so filament loops wrap continuously
  around the U-bend for high spring strength; seats flush in the 2.0 mm top-rim notches along
  the P1<->P3, P1<->P2, P2<->P4, and P3<->P4 seams — 2 clips per seam).
- 2x Vertical Drop-In Bowtie Splice Keys (locks P5 & P6 open-center rear vault halves flush
  at both front and rear walls; 0.20 mm X2D-calibrated clearance).
"""

from __future__ import annotations

from build123d import (
    BuildPart,
    BuildSketch,
    Compound,
    Location,
    Part,
    Plane,
    Polygon,
    extrude,
)

from models.lib.kitchen_drawer import SPEC


def make_rim_bridge_clip() -> Part:
    """Build a single U-shaped flush top-rim bridge clip resting on its side (Z = 0..19.6 mm)."""
    # Internal slot fits 2 adjacent outer walls (2 * 2.4 = 4.8 mm) + 0.4 mm total clearance = 5.2 mm
    inner_half = SPEC.outer_wall + SPEC.clip_clearance          # 2.6 mm
    outer_half = inner_half + SPEC.clip_leg_thick               # 4.4 mm
    leg_h = SPEC.clip_leg_drop                                  # 8.0 mm
    top_h = leg_h + SPEC.clip_notch_depth                       # 10.0 mm
    clip_len = SPEC.clip_notch_len - 2.0 * SPEC.clip_clearance  # 19.6 mm
    lead = 0.5                                                  # Subtle 45° lead-in chamfer at leg tips

    # U-profile in XY, extruded along Z = clip_len -> 0% overhangs & continuous perimeter strength
    pts = [
        (-outer_half, 0.0),
        (-outer_half, top_h),
        (outer_half, top_h),
        (outer_half, 0.0),
        (inner_half + lead, 0.0),
        (inner_half, lead),
        (inner_half, leg_h),
        (-inner_half, leg_h),
        (-inner_half, lead),
        (-(inner_half + lead), 0.0),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            Polygon(*pts, align=None)
        extrude(amount=clip_len)
    return bp.part.move(Location((outer_half, 0.0, 0.0)))


def make_vault_bowtie_key() -> Part:
    """Build a single vertical drop-in bowtie splice key for the P5/P6 rear vault join."""
    c = SPEC.clip_clearance
    neck = SPEC.splice_key_neck_half - c         # 1.4 mm half-width (2.8 mm waist)
    head = SPEC.splice_key_head_half - c         # 2.6 mm half-width (5.2 mm flared ends)
    reach = SPEC.splice_key_reach - 1.5 * c      # 4.7 mm per side (9.4 mm total span)
    key_h = SPEC.splice_key_h - 0.4              # 25.6 mm tall (seats cleanly flush in 26 mm pocket)

    pts = [
        (-reach, -head),
        (0.0, -neck),
        (reach, -head),
        (reach, head),
        (0.0, neck),
        (-reach, head),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            Polygon(*pts, align=None)
        extrude(amount=key_h)
    return bp.part.move(Location((reach, head, 0.0)))


def build() -> Compound:
    """Build the complete hardware plate (8 rim bridge clips + 2 vault bowtie keys) flat on Z = 0."""
    parts: list[Part] = []

    # 2 rows x 4 columns of flush rim bridge clips (8 total)
    pitch_x = 16.0
    pitch_y = 17.0
    for row in range(2):
        for col in range(4):
            parts.append(make_rim_bridge_clip().move(Location((col * pitch_x, row * pitch_y, 0.0))))

    # 2 vertical bowtie keys placed cleanly beside the clips
    key_x = 4 * pitch_x + 4.0
    parts.append(make_vault_bowtie_key().move(Location((key_x, 2.0, 0.0))))
    parts.append(make_vault_bowtie_key().move(Location((key_x, 19.0, 0.0))))

    comp = Compound(children=parts)
    return comp.move(Location((0, 0, -comp.bounding_box().min.Z)))
