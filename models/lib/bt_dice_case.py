"""Shared parametric specifications and geometry builders for the Magnet-Free
BattleTech Dovetail Sleeve Dice & Marker Case.

Reconstructs the exact internal pocket geometry of `TrayBase.stl.stl` and the
BattleTech Chevron + Hazard Stripes lid artwork of `BTChevronLid.stl`, replacing
all 8 magnets with:
  - Lengthwise wrap-around double-45° dovetail sleeve rails (0% rail overhangs,
    seals all open side finger-cutouts when closed).
  - Integrated front-center press-to-release compliant thumb latch (positive
    vertical lock tooth, built-in over-travel stop, auto-click closing ramp).

Assembled Coordinate System (mm, Z-up, TrayBase resting on Z = 0):
    X : Left (-X, dice slot mouths) to Right (+X, triangle slot mouths),
        centered on original TrayBase centerline (X_orig = X + 31.5).
    Y : Front (-Y, thumb-release latch end) to Back (+Y, closed lid backstop),
        centered on original TrayBase centerline (Y_orig = Y + 43.0).
    Z : Bottom of TrayBase (0.0) to Top of SleeveLid (18.25).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import (
    Align,
    BuildPart,
    BuildSketch,
    Circle,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    Rectangle,
    extrude,
)


@dataclass(frozen=True)
class BtDiceCaseSpec:
    # --- Original TrayBase Core Envelope (exact 1:1 match) ---
    core_w: float = 63.0           # X in [-31.5, +31.5]
    core_l: float = 86.0           # Original Y in [-43.0, +43.0]
    core_h: float = 15.0           # Z in [0.0, 15.0]
    floor_h: float = 2.0           # Pocket floor Z = 2.0 -> 13.0 mm pocket depth
    front_wall_ext: float = 3.5    # Front (-Y) extension for latch -> Y_min = -46.5 (89.5 mm tray)

    # --- Exact Pocket Coordinates (in original TrayBase frame, X_orig in [0,63], Y_orig in [0,86]) ---
    # 4 rectangular dice slots on left
    dice_x0: float = 2.0
    dice_x1: float = 42.5          # 40.5 mm slot length
    dice_slot_w: float = 16.5
    dice_divider: float = 2.0
    dice_y0_list: tuple[float, ...] = (7.0, 25.5, 44.0, 62.5)
    dice_ear_r: float = 1.0        # Rounded retention nubs at X_orig in [0, 2]

    # 3 equilateral 60° triangle slots on right
    tri_x0: float = 44.5
    tri_base_x1: float = 62.5
    tri_apex_x: float = 54.75      # Exact apex/bulb center X_orig
    tri_bulb_r: float = 2.0        # Apex circular relief bulb radius
    tri_y0_list: tuple[float, ...] = (7.0, 32.3333, 57.6667)  # pitch = 76/3 mm
    tri_apex_dy: float = 17.75     # Apex bulb center Y offset above tri_y0
    tri_right_nose_x: float = 62.0
    tri_right_nose_dy: float = 7.20
    tri_right_nose_r: float = 1.0

    # --- Double-45° External Dovetail Side Rails (on TrayBase, X = ±31.5) ---
    # Continuous low-mid armor rail keeps upper Z=7.6..15.0 finger cutouts accessible
    # while letting the SleeveLid wrap all the way down to Z=0.40 mm to seal the sides.
    rail_z0: float = 2.4           # Bottom of 45° outward flare
    rail_depth: float = 1.8        # Protrusion outward from ±31.5 -> ±33.30 mm
    rail_flat_h: float = 1.6       # Vertical outer nose Z = 4.2..5.8 mm
    rail_side_curb_z: float = 5.8  # Continuous curb backing the rail across open side mouths
    rail_curb_t: float = 1.4       # Backing thickness inside side openings (leaves 9.2 mm upper open)

    # --- Clearances & Sleeve Lid Dimensions (X2D PLA/PETG calibrated) ---
    slide_clear_xy: float = 0.25   # Per-side slip clearance on dovetail rails & flanks
    slide_clear_z: float = 0.25    # Clearance between TrayBase top (15.0) and Lid underside (15.25)
    lid_deck_t: float = 3.0        # Lid top deck thickness (Z = 15.25..18.25)
    lid_skirt_wall: float = 2.25   # Rigid outer skirt wall outside dovetail groove
    lid_skirt_bottom_z: float = 0.40  # Bottom of lid skirts (0.4 mm off table so base sits flat)
    lid_back_wall_t: float = 2.25  # Closed +Y end-stop wall thickness
    lid_back_clear: float = 0.25   # Clearance between tray +Y (43.0) and lid backstop (+43.25)
    chevron_depth: float = 0.6     # 3x 0.20 mm layers face-down deboss

    # --- Integrated Front-Center Press-to-Release Thumb Latch (in TrayBase -Y wall) ---
    latch_span_x: float = 44.0     # Doubly-clamped flex bridge span X in [-22, +22]
    latch_slot_z0: float = 8.8     # Over-travel stop floor Z (2.6 mm flex travel clearance)
    latch_beam_z0: float = 11.4    # Bottom of flex beam
    latch_beam_t: float = 1.2      # Beam thickness Z = 11.4..12.6 (6x 0.20 mm layers; ~1.1% strain)
    latch_beam_y0: float = -43.4   # Front edge of flex beam
    latch_beam_y1: float = -39.4   # Rear edge of flex beam (4.0 mm depth, 1.4 mm clear of inner wall)
    latch_inner_wall_y0: float = -38.0  # Solid 2.0 mm wall sealing pockets (Y = -38.0..-36.0)

    # Button head & locking hook (centered on flex beam, X in [-7.5, +7.5])
    btn_w: float = 15.0            # X in [-7.5, +7.5]
    btn_lock_y: float = -44.0      # Crisp 90° vertical locking front face
    btn_flat_y1: float = -40.6     # Rear of flat thumb pad (3.4 mm flat pad + 1.8 mm 45° ramp)
    btn_ramp_y1: float = -38.8     # Rear tip of 45° auto-close ramp (0.8 mm clear of inner wall)
    btn_top_z: float = 17.90       # Recessed 0.35 mm below lid top (18.25) against bag presses

    # Lid front locking cross-bar & thumb window
    lid_bar_y1: float = -44.30     # Rear locking face of lid cross-bar (0.30 mm ahead of btn_lock_y)
    lid_bar_bot_z: float = 16.55   # Bottom of cross-bar -> 1.35 mm vertical positive catch overlap!
    lid_win_w: float = 16.2        # X in [-8.1, +8.1] (0.60 mm per-side clearance around button)
    lid_win_y1: float = -38.45     # Rear edge of thumb window (0.35 mm behind btn_ramp_y1)

    @property
    def half_w(self) -> float:
        return self.core_w / 2.0  # 31.5

    @property
    def tray_y_min(self) -> float:
        return -self.core_l / 2.0 - self.front_wall_ext  # -46.5

    @property
    def tray_y_max(self) -> float:
        return self.core_l / 2.0  # +43.0

    @property
    def rail_z1(self) -> float:
        return self.rail_z0 + self.rail_depth  # 4.2

    @property
    def rail_z2(self) -> float:
        return self.rail_z1 + self.rail_flat_h  # 5.8

    @property
    def rail_z3(self) -> float:
        return self.rail_z2 + self.rail_depth  # 7.6

    @property
    def rail_outer_x(self) -> float:
        return self.half_w + self.rail_depth  # 33.30

    @property
    def lid_under_z(self) -> float:
        return self.core_h + self.slide_clear_z  # 15.25

    @property
    def lid_top_z(self) -> float:
        return self.lid_under_z + self.lid_deck_t  # 18.25

    @property
    def lid_groove_x(self) -> float:
        return self.rail_outer_x + self.slide_clear_xy  # 33.55

    @property
    def lid_outer_half_w(self) -> float:
        return self.lid_groove_x + self.lid_skirt_wall  # 35.80 -> 71.6 mm total width

    @property
    def lid_y_min(self) -> float:
        return self.tray_y_min  # -46.5 (flush front!)

    @property
    def lid_back_inner_y(self) -> float:
        return self.tray_y_max + self.lid_back_clear  # +43.25

    @property
    def lid_y_max(self) -> float:
        return self.lid_back_inner_y + self.lid_back_wall_t  # +45.50 -> 92.0 mm total length


SPEC = BtDiceCaseSpec()


def orig_to_xy(x_orig: float, y_orig: float, spec: BtDiceCaseSpec = SPEC) -> tuple[float, float]:
    """Convert original STL (min-corner origin) coordinates to centered assembled XY."""
    return (x_orig - spec.core_w / 2.0, y_orig - spec.core_l / 2.0)


def make_tray_pocket_cutters(spec: BtDiceCaseSpec = SPEC) -> Part:
    """Build exact 1:1 3D solid cutters for the 4 dice bays and 3 triangle bays
    (Z from spec.floor_h up to spec.core_h + 2.0 for clean boolean subtraction).
    """
    cut_h = spec.core_h - spec.floor_h + 2.0
    cx = spec.core_w / 2.0
    cy = spec.core_l / 2.0

    with BuildPart() as bp:
        # 1. Four rectangular dice slots + left mouth cutout (preserving the R=1.0 retention ears)
        for y0_o in spec.dice_y0_list:
            y1_o = y0_o + spec.dice_slot_w
            yc = 0.5 * (y0_o + y1_o) - cy
            # Main rectangular bay: X_orig in [2.0, 42.5]
            x_mid = 0.5 * (spec.dice_x0 + spec.dice_x1) - cx
            w_bay = spec.dice_x1 - spec.dice_x0
            with BuildSketch(Plane.XY.offset(spec.floor_h)):
                with Locations((x_mid, yc)):
                    Rectangle(w_bay, spec.dice_slot_w)
            extrude(amount=cut_h)

            # Left finger-mouth opening between the two R=1.0 retention ears:
            # Ears have centers at (1.0, y0_o + 1.0) and (1.0, y1_o - 1.0) with R=1.0,
            # leaving a 12.5 mm open mouth from y0_o + 2.0 to y1_o - 2.0 (plus curved entry).
            # Subtract full mouth box X_orig in [-1.0, 2.5], Y_orig in [y0_o, y1_o] MINUS the two R=1 ears!
            with BuildSketch(Plane.XY.offset(spec.floor_h)):
                with Locations(((spec.dice_x0 - 1.0) / 2.0 - cx + 0.25, yc)):
                    Rectangle(spec.dice_x0 + 1.5, spec.dice_slot_w)
                # Keep the two semicircular retention ears (subtract from cutter!)
                with Locations(
                    (1.0 - cx, y0_o + spec.dice_ear_r - cy),
                    (1.0 - cx, y1_o - spec.dice_ear_r - cy),
                ):
                    Circle(spec.dice_ear_r, mode=Mode.SUBTRACT)
                # Also keep the rectangular root of each ear from X_orig in [0, 2]
                with Locations(
                    (1.0 - cx, y0_o + 0.5 * spec.dice_ear_r - cy),
                    (1.0 - cx, y1_o - 0.5 * spec.dice_ear_r - cy),
                ):
                    Rectangle(2.0, spec.dice_ear_r, mode=Mode.SUBTRACT)
            extrude(amount=cut_h)

        # 2. Three 60° equilateral triangle slots with apex relief bulb & right exit mouth
        for y0_o in spec.tri_y0_list:
            # Exact vertices matching TrayBase.stl.stl:
            #   Bottom-left: (44.50, y0_o)
            #   Bottom-right exit: extends out past X_orig = 63.0
            #   Apex bulb center: (54.75, y0_o + 17.75), R = 2.0
            #   Right-edge exit nose: (62.0, y0_o + 7.20), R = 1.0
            # Construct exact 60° triangle polygon + apex bulb + right mouth notch
            p_bl = (spec.tri_x0 - cx, y0_o - cy)
            p_br = (spec.tri_base_x1 + 2.0 - cx, y0_o - cy)
            # Slanted right wall runs tangent to right-nose circle (62.0, y0 + 7.2) -> top at apex
            # Exact apex of 60° equilateral triangle from base (44.50..65.00): (54.75, y0 + 17.7535)
            p_apex = (spec.tri_apex_x - cx, y0_o + spec.tri_apex_dy - cy)
            # Right slanted line from (56.80, y0+14.25) to (61.13, y0+6.70) matches 60° line through (65.0, y0)
            p_br_ext = (65.0 - cx, y0_o - cy)
            with BuildSketch(Plane.XY.offset(spec.floor_h)):
                # Main 60° triangle body
                Polygon(p_bl, p_br_ext, p_apex)
                # Circular relief bulb at apex (R=2.0)
                with Locations(p_apex):
                    Circle(spec.tri_bulb_r)
                # Clean right-edge exit opening from y0_o to y0_o + 6.20 (below the right nose)
                with Locations((62.5 - cx, y0_o + 3.10 - cy)):
                    Rectangle(4.0, 6.20)
                # Preserve the R=1.0 rounded right-edge nose at (62.0, y0_o + 7.20)
                with Locations((spec.tri_right_nose_x - cx, y0_o + spec.tri_right_nose_dy - cy)):
                    Circle(spec.tri_right_nose_r, mode=Mode.SUBTRACT)
                # Keep the solid corner above the nose out to X_orig = 65
                with Locations((63.5 - cx, y0_o + spec.tri_right_nose_dy + 1.5 - cy)):
                    Rectangle(3.0, 3.0, mode=Mode.SUBTRACT)
            extrude(amount=cut_h)

    return bp.part


def make_chevron_artwork_cutters(
    spec: BtDiceCaseSpec = SPEC,
    *,
    z_top: float | None = None,
    depth: float | None = None,
) -> Part:
    """Build the exact 1:1 BattleTech Chevron + Hazard Stripes recessed cutters
    in ASSEMBLED coordinates (cutting downward from `z_top` by `depth`).

    Matches `BTChevronLid.stl` geometry verbatim:
      - Recessed Chevron V (6-vertex polygon)
      - Recessed Trapezoid bar above V (4-vertex polygon)
      - Recessed Hazard Banner box with 4 raised flush diagonal hazard bars
    """
    zt = spec.lid_top_z if z_top is None else z_top
    d = spec.chevron_depth if depth is None else depth

    def pts(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [orig_to_xy(x, y, spec) for x, y in coords]

    # Exact coordinates extracted from BTChevronLid.stl
    trapezoid = pts([
        (18.82, 45.31),
        (12.85, 55.98),
        (50.15, 55.98),
        (44.18, 45.31),
    ])
    chevron_v = pts([
        (11.85, 42.43),
        (25.04, 42.43),
        (31.50, 30.89),
        (37.96, 42.43),
        (51.15, 42.43),
        (31.50, 7.34),
    ])
    hazard_box = pts([
        (1.00, 62.03),
        (62.00, 62.03),
        (62.00, 77.03),
        (1.00, 77.03),
    ])
    # Raised flush diagonal hazard islands (SUBTRACTED from the hazard box recess!)
    stripe_1 = pts([
        (2.00, 63.03),
        (5.00, 63.03),
        (18.00, 76.03),
        (8.00, 76.03),
        (2.00, 70.03),
    ])
    stripe_2 = pts([
        (15.00, 63.03),
        (25.00, 63.03),
        (38.00, 76.03),
        (28.00, 76.03),
    ])
    stripe_3 = pts([
        (35.00, 63.03),
        (45.00, 63.03),
        (58.00, 76.03),
        (48.00, 76.03),
    ])
    stripe_4 = pts([
        (55.00, 63.03),
        (61.00, 63.03),
        (61.00, 69.03),
    ])

    # Cut from zt - d up to zt + 0.5 so top surface cleanly breaks out
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(zt - d)):
            Polygon(*trapezoid)
            Polygon(*chevron_v)
            Polygon(*hazard_box)
            Polygon(*stripe_1, mode=Mode.SUBTRACT)
            Polygon(*stripe_2, mode=Mode.SUBTRACT)
            Polygon(*stripe_3, mode=Mode.SUBTRACT)
            Polygon(*stripe_4, mode=Mode.SUBTRACT)
        extrude(amount=d + 0.5)

    return bp.part
