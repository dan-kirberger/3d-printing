"""Shared dimensions, clearances, and mating rail helpers for the BattleTech
MechBay Gantry Dice Tower + Nested Hex Landing-Pad Tray (Concept A).

Coordinate system (Z-up, print bed at Z = 0):
    X : Left (-X) to Right (+X)
    Y : Front (-Y, exit chute / docked tray side) to Back (+Y)
    Z : Bottom (0) to Top (+Z)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import (
    Align,
    BuildPart,
    BuildSketch,
    Color,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    extrude,
)

# Visual colors for STEP/3MF multi-body assignment in Bambu Studio
COLOR_MATTE_BLACK = Color(0.14, 0.15, 0.17)
COLOR_GUNMETAL = Color(0.45, 0.48, 0.52)


@dataclass(frozen=True)
class GantrySpec:
    # --- Tower Core & Exo-Frame ---
    core_w: float = 76.0          # Main armored tower width (X)
    core_d: float = 76.0          # Main armored tower depth (Y)
    col_protrude: float = 4.0     # Corner column step proud of core -> 84 mm across columns
    hopper_outer_w: float = 86.0  # Flared top drop-hopper outer footprint (X & Y)
    tower_h: float = 156.0        # Total tower height (Z)
    chute_w: float = 56.0         # Internal dice shaft width (X)
    chute_d: float = 58.0         # Internal dice shaft depth (Y)

    # --- Front MechBay Exit Hood ---
    hood_outer_w: float = 58.0    # Outer width of protruding exit hood
    hood_wall: float = 4.0        # Side wall thickness -> 50 mm inner opening
    hood_protrude: float = 22.0   # Projection forward (-Y) past core front face (Y=-38 -> Y=-60)
    hood_ramp_exit_z: float = 5.6 # Ramp floor height at exit mouth (just above 5.0 mm tray deck)
    hood_side_h: float = 22.0     # Vertical side height of octagonal exit mouth
    hood_top_z: float = 44.0      # Peak of hood where sloped roof meets core front face

    # --- Vertical Slide-Fit Docking Rails (Tower front <-> Tray rear) ---
    # Positioned symmetrically on the front faces of the left/right corner columns
    dock_x_center: float = 34.8   # X center of each vertical rail (well inside [29.5, 42.0])
    dock_h: float = 32.0          # Height of vertical dovetail rails (Z = 0..32 mm)
    dock_neck_w: float = 4.4      # Outer throat width of female slot
    dock_head_w: float = 7.0      # Inner wide dovetail width
    dock_depth: float = 3.0       # Depth of dovetail engagement along Y
    dock_clearance: float = 0.25  # Per-side slip-fit clearance (verified on X2D)

    # --- Nested Hex Landing-Pad Tray ---
    # Inner cavity comfortably cradles the tower lying flat on its back (+Y face down):
    #   Tower X (86.0 mm) -> Tray inner X (89.6 mm)  [1.8 mm clearance per side]
    #   Tower Z (156.0 mm) -> Tray inner Y (160.0 mm) [2.0 mm clearance per end]
    tray_inner_w: float = 89.6
    tray_inner_l: float = 160.0
    tray_wall: float = 6.2        # Base wall thickness -> 102.0 mm outer W, 172.4 mm outer L
    tray_rib_protrude: float = 1.6  # External vertical armor ribs on tray sides/front
    tray_h: float = 34.0          # Outer wall height
    tray_floor_base_h: float = 3.6  # Solid Matte Black structural tray floor
    tray_hex_h: float = 1.4       # Raised Gunmetal hex-tile landing pad -> deck top at Z = 5.0 mm
    tray_notch_clearance: float = 0.45  # Per-side clearance around Tower's 58 mm Exit Hood

    @property
    def col_outer_w(self) -> float:
        return self.core_w + 2.0 * self.col_protrude  # 84.0 mm

    @property
    def col_outer_d(self) -> float:
        return self.core_d + 2.0 * self.col_protrude  # 84.0 mm

    @property
    def tray_deck_z(self) -> float:
        return self.tray_floor_base_h + self.tray_hex_h  # 5.0 mm

    @property
    def tray_outer_w(self) -> float:
        return self.tray_inner_w + 2.0 * self.tray_wall  # 102.0 mm

    @property
    def tray_outer_l(self) -> float:
        return self.tray_inner_l + 2.0 * self.tray_wall  # 172.4 mm

    @property
    def tray_notch_w(self) -> float:
        return self.hood_outer_w + 2.0 * self.tray_notch_clearance  # 58.9 mm


SPEC = GantrySpec()


def make_dock_rail_profile(
    spec: GantrySpec = SPEC,
    *,
    is_male: bool,
    height: float | None = None,
    root_embed: float = 0.0,
) -> Part:
    """Create a vertical trapezoidal dovetail prism along Z in [0, height].

    Local coordinates:
        Y = 0 is the mating datum plane between the tower front column face
        and the tray rear wall face.
        +Y points INTO the tower front column (depth = spec.dock_depth).
        -Y points INTO the tray rear wall (root_embed extends into -Y for clean union).

    Female slot uses nominal (neck_w, head_w, depth).
    Male rail shrinks inward perpendicular to each flank by `spec.dock_clearance`
    and shortens tip by `0.35 mm` so it slides cleanly with zero binding.
    """
    h = spec.dock_h if height is None else height
    nw = spec.dock_neck_w
    hw = spec.dock_head_w
    d = spec.dock_depth

    if is_male:
        # Flank angle relative to Y axis
        half_diff = 0.5 * (hw - nw)
        flank_len = math.hypot(half_diff, d)
        # Horizontal shrink in X corresponding to perpendicular clearance
        dx = spec.dock_clearance * (flank_len / d)
        tip_clear = 0.35
        nw_m = nw - 2.0 * dx
        d_m = d - tip_clear
        # Interpolate head width at shortened tip depth d_m
        slope = half_diff / d
        hw_m = nw_m + 2.0 * slope * d_m

        pts = [
            (-nw_m / 2.0, -root_embed),
            (nw_m / 2.0, -root_embed),
            (nw_m / 2.0, 0.0),
            (hw_m / 2.0, d_m),
            (-hw_m / 2.0, d_m),
            (-nw_m / 2.0, 0.0),
        ]
    else:
        # Female pocket cuts slightly past Y=0 (-root_embed) to ensure clean boolean breakout
        pts = [
            (-nw / 2.0, -root_embed),
            (nw / 2.0, -root_embed),
            (nw / 2.0, 0.0),
            (hw / 2.0, d),
            (-hw / 2.0, d),
            (-nw / 2.0, 0.0),
        ]

    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            Polygon(*pts)
        extrude(amount=h)
    return bp.part
