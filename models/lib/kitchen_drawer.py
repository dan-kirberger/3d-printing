"""Shared parametric dimensions & reusable geometry helpers for the Kitchen Drawer Organizer.

Target Drawer (verified from measurement spreadsheet):
- Interior Width   : 14.0" (355.6 mm) front & back -> organizer total W = 353.0 mm (1.3 mm/side fit)
- Interior Depth   : 21.0" (533.4 mm) total        -> organizer total D = 530.0 mm
- Accessible Depth : 15.0" (381.0 mm)              -> Front (238.0) + Mid (143.0) = 381.0 mm
- Obscured Depth   :  6.0" (152.4 mm)              -> Rear Deep Vault = 149.0 mm
- Clearance Height :  4.0" (101.6 mm) uniform      -> Trays = 52.0 mm, Vault = 62.0 mm,
                                                      Pizza wheel upright = 92.4 mm (< 101.6 mm)

Layout (Option C v2 — Refined Modular Flex, 6 X2D plates + 1 clip plate):
- P1 (242.0 x 238.0 x 52.0 mm): Front-left 4-bay flatware (small spoons, forks, butter knives, big spoons)
- P2 (242.0 x 143.0 x 52.0 mm): Mid-left 6-slot horizontal 9" steak knife rack + slim spoon/peeler strip
- P3 (111.0 x 238.0 x 52.0/64.0 mm): Front-right OXO can opener bay + vertical plug-in pizza wheel cradle
- P4 (111.0 x 143.0 x 52.0 mm): Mid-right modular flex frame + 2x swappable drop-in half-bins
- P5 (176.5 x 149.0 x 62.0 mm): Rear-left half of open-center 14" whisk & measuring-cup vault
- P6 (176.5 x 149.0 x 62.0 mm): Rear-right half of open-center 14" whisk & measuring-cup vault
- Clips: 8x flush top-rim bridge clips (P1/P2/P3/P4 seams) + 2x vertical drop-in bowtie keys (P5/P6)

Coordinate convention for every tray:
- X: 0 (left) -> width (right)
- Y: 0 (front, closest to drawer handle) -> depth (back, toward rear wall)
- Z: 0 (print bed / drawer floor) -> height (top rim)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Locations,
    Part,
    Plane,
    RectangleRounded,
    chamfer,
    extrude,
    fillet,
)


@dataclass(frozen=True)
class DrawerSpec:
    """Single source of truth for all Option C v2 kitchen drawer organizer dimensions (mm)."""

    # Master organizer footprint inside ~355.6 x 533.4 x 101.6 mm drawer
    total_w: float = 353.0
    total_d: float = 516.0            # v2: 14 mm tape-measure depth buffer (238 + 143 + 135)
    left_w: float = 242.0
    right_w: float = 111.0
    front_d: float = 238.0
    mid_d: float = 143.0
    rear_d: float = 135.0             # v2: shortened 14 mm (was 149.0 mm) to clear rear drawer wall cleanly

    # Heights
    tray_h: float = 52.0
    vault_h: float = 62.0

    # Structural FDM walls (0.4 mm nozzle)
    outer_wall: float = 2.4
    divider_wall: float = 2.0
    floor_thick: float = 2.4
    bottom_chamfer: float = 0.8
    outer_corner_r: float = 2.4
    inner_corner_r: float = 2.2
    scoop_r: float = 8.0

    # Flush top-rim bridge clip system (joins adjacent 52 mm trays cleanly)
    clip_notch_len: float = 20.0
    clip_notch_depth: float = 2.0     # Recessed flush into top rim
    clip_leg_drop: float = 8.0        # Leg drop down inside each mating wall (Z=44..52)
    clip_leg_thick: float = 1.8       # Thickness of each clip leg
    clip_clearance: float = 0.20      # X2D-calibrated sliding fit clearance

    # P1/P2/P3/P4 shared seam clip coordinates (verified clear of all internal dividers)
    seam_p1_p3_y: tuple[float, float] = (60.0, 178.0)   # Along X=242 (P1 right / P3 left)
    seam_p1_p2_x: tuple[float, float] = (31.3, 210.7)   # Along Y=238 (P1 rear / P2 front)
    seam_p2_p4_y: tuple[float, float] = (36.0, 115.0)   # Along X=242 (P2 right / P4 left)
    seam_p3_p4_x: tuple[float, float] = (34.0, 88.5)    # Along Y=238 (P3 rear / P4 front)

    # P5 + P6 open-center rear vault bowtie splice (front & rear walls at X = 176.5)
    vault_half_w: float = 176.5
    splice_pad_w: float = 12.0        # Pad width on each half (24 mm total across seam)
    splice_pad_t: float = 9.6         # Total wall thickness at splice (leaves >= 2.0 mm solid backing)
    splice_key_center_inset: float = 5.0  # Distance from outer wall face to bowtie centerline
    splice_key_h: float = 26.0        # Vertical drop-in key height from top rim
    splice_key_neck_half: float = 1.6  # Half-width at waist (3.2 mm total waist)
    splice_key_head_half: float = 2.8  # Half-width at flared end (5.6 mm total head)
    splice_key_reach: float = 5.0      # Reach from mating plane into each half (10 mm span)

    # Key measured utensil specs (from Google Sheet)
    can_opener_lane_w: float = 64.0   # Fits 57.2 mm wide OXO opener cleanly
    pizza_wheel_dia: float = 90.0
    pizza_handle_w: float = 30.0
    steak_knife_slots: int = 6
    steak_slot_w: float = 3.2
    steak_slot_pitch: float = 13.8
    steak_zone_d: float = 88.0        # Front of P2 (Y = 0..88 mm outer -> 85.6 mm inner)


SPEC = DrawerSpec()


def make_outer_shell(
    width: float,
    depth: float,
    height: float,
    corner_r: float = SPEC.outer_corner_r,
    bottom_chamfer_size: float = SPEC.bottom_chamfer,
) -> Part:
    """Create a solid rounded-corner rectangular prism seated flat on Z = 0 with 45° bottom chamfer."""
    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            with Locations((width / 2.0, depth / 2.0)):
                RectangleRounded(width, depth, corner_r)
        extrude(amount=height)
        if bottom_chamfer_size > 0:
            bottom_edges = bp.edges().filter_by(lambda e: abs(e.center().Z) < 1e-4)
            chamfer(bottom_edges, length=bottom_chamfer_size)
    return bp.part


def make_scooped_pocket(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    z_floor: float,
    z_top: float,
    corner_r: float = SPEC.inner_corner_r,
    scoop_front: bool = True,
    scoop_back: bool = True,
    scoop_r: float = SPEC.scoop_r,
) -> Part:
    """Build a positive pocket solid (to be subtracted from a tray shell) with smooth bowl fillets.

    The pocket extends slightly above `z_top` (+2 mm) for a clean boolean cut.
    When floor scooping is enabled (`scoop_front` or `scoop_back`), the entire bottom loop is
    filleted cleanly with `floor_r < vertical_r` so OCCT generates a 100% watertight manifold
    bowl with smooth crumb-free edges and zero overhangs.
    """
    w = x1 - x0
    d = y1 - y0
    h = (z_top + 2.0) - z_floor
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)

    use_scoop = scoop_r > 0 and (scoop_front or scoop_back)
    max_xy_r = min(w * 0.28, d * 0.28)
    if use_scoop:
        floor_r = min(scoop_r, max_xy_r - 1.2, h * 0.35)
        vert_r = min(max(corner_r, floor_r + 1.2), max_xy_r)
    else:
        floor_r = 0.0
        vert_r = min(corner_r, max_xy_r)

    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((cx, cy)):
                RectangleRounded(w, d, vert_r)
        extrude(amount=h)

        if floor_r > 0.2:
            bot_edges = bp.edges().filter_by(
                lambda e: abs(e.bounding_box().min.Z - z_floor) < 1e-3
                and abs(e.bounding_box().max.Z - z_floor) < 1e-3
            )
            if bot_edges:
                fillet(bot_edges, radius=floor_r)
    return bp.part


def cut_rim_clip_notches(
    part: Part,
    width: float,
    depth: float,
    height: float,
    *,
    left_ys: Iterable[float] = (),
    right_ys: Iterable[float] = (),
    front_xs: Iterable[float] = (),
    rear_xs: Iterable[float] = (),
    wall: float = SPEC.outer_wall,
    notch_len: float = SPEC.clip_notch_len,
    notch_depth: float = SPEC.clip_notch_depth,
) -> Part:
    """Cut shallow flush top-rim notches along mating outer walls for snap-on rim bridge clips."""
    cutters: list[Part] = []
    cut_t = wall + 2.0  # Overshoot both sides of the thin outer wall cleanly
    cut_h = notch_depth + 1.0
    z_start = height - notch_depth

    for y in left_ys:
        with BuildPart() as c:
            with Locations((wall / 2.0, y, z_start)):
                Box(cut_t, notch_len, cut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        cutters.append(c.part)

    for y in right_ys:
        with BuildPart() as c:
            with Locations((width - wall / 2.0, y, z_start)):
                Box(cut_t, notch_len, cut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        cutters.append(c.part)

    for x in front_xs:
        with BuildPart() as c:
            with Locations((x, wall / 2.0, z_start)):
                Box(notch_len, cut_t, cut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        cutters.append(c.part)

    for x in rear_xs:
        with BuildPart() as c:
            with Locations((x, depth - wall / 2.0, z_start)):
                Box(notch_len, cut_t, cut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        cutters.append(c.part)

    result = part
    for cutter in cutters:
        result = result - cutter
    return result


def vault_half_bowtie_pts(
    seam_x: float,
    center_y: float,
    inward_sign: float,
    *,
    clearance: float = 0.0,
    overshoot: float = 0.8,
) -> list[tuple[float, float]]:
    """Return 2D (X, Y) polygon for one half of the P5/P6 rear-vault vertical bowtie splice.

    - For female pocket cutouts: `clearance = 0.0`, `overshoot = 0.8`
    - For male bowtie key half: `clearance = SPEC.clip_clearance` (insets polygon slightly)
    """
    neck = SPEC.splice_key_neck_half - clearance
    head = SPEC.splice_key_head_half - clearance
    reach = SPEC.splice_key_reach - (clearance * 1.5 if clearance > 0 else 0.0)

    x_out = seam_x - inward_sign * overshoot
    x_in = seam_x + inward_sign * reach

    return [
        (x_out, center_y - neck),
        (seam_x, center_y - neck),
        (x_in, center_y - head),
        (x_in, center_y + head),
        (seam_x, center_y + neck),
        (x_out, center_y + neck),
    ]
