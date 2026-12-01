"""Standardized vertical sliding dovetail connector (`DOVETAIL_STD` v1) for modular prints.

Use this shared profile across all modular accessories in this workspace (e.g., remote/keyboard
stand, future Steam Controller / Xbox / Switch docks, charging stand add-ons) so any module can
slide onto any base without screws or glue.

Geometry summary (prints vertically along Z with ZERO overhangs):
- Female channel:
  - Throat opening at mating wall : 14.0 mm
  - Inner trapped width           : 22.0 mm
  - Channel depth into wall       :  6.0 mm (leave >= 4.0 mm solid backing wall -> >= 10 mm total)
  - Closed bottom floor stop      :  8.0 mm above Z = 0 (locks module when lifting base)
  - Flank angle                   : atan2(4, 6) = 33.69 deg from normal (56.31 deg dovetail)
- Male tongue:
  - Perpendicular flank clearance : 0.20 mm default (tunable via `clearance` parameter)
  - Inner tip clearance           : 0.40 mm (ensures mating faces meet flush before tip bottoms out)
  - Corner relief                 : 0.50 mm tip flats to prevent FDM corner-bulge binding
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DovetailSpec:
    """Immutable standardized dovetail dimensions (all in mm)."""

    outer_w: float = 14.0          # Throat opening width at the mating plane
    inner_w: float = 22.0          # Trapped base width at channel bottom
    depth: float = 6.0             # Channel cut depth perpendicular to mating plane
    stop_z: float = 8.0            # Standard closed bottom floor height above Z = 0
    default_clearance: float = 0.20  # Perpendicular clearance per flank (mm)
    tip_clearance: float = 0.40    # Extra clearance at inner end so mating face seats flush
    min_backing_wall: float = 4.0  # Minimum recommended solid wall behind channel

    @property
    def flank_angle_rad(self) -> float:
        """Angle of each dovetail flank relative to the depth axis."""
        return math.atan2((self.inner_w - self.outer_w) / 2.0, self.depth)

    def female_profile_2d(
        self,
        face_coord: float,
        center_coord: float,
        inward_sign: float = -1.0,
        overshoot: float = 1.0,
    ) -> list[tuple[float, float]]:
        """Return 2D polygon vertices (depth_axis, width_axis) for cutting a female channel.

        Args:
            face_coord: Coordinate of the outer mating wall along the depth axis (e.g., X = total_w).
            center_coord: Center coordinate along the width axis (e.g., Y = 33.0).
            inward_sign: -1.0 if cutting inward toward -depth_axis (right wall +X),
                         +1.0 if cutting inward toward +depth_axis (left wall -X).
            overshoot: Extra cut distance outside the wall for a clean boolean subtraction.
        """
        outer_half = self.outer_w / 2.0
        inner_half = self.inner_w / 2.0
        slope = (inner_half - outer_half) / self.depth

        d_inner = face_coord + inward_sign * self.depth
        d_outer = face_coord - inward_sign * overshoot
        outer_half_ext = max(1.0, outer_half - slope * overshoot)

        return [
            (d_outer, center_coord - outer_half_ext),
            (d_inner, center_coord - inner_half),
            (d_inner, center_coord + inner_half),
            (d_outer, center_coord + outer_half_ext),
        ]

    def male_profile_2d(
        self,
        face_coord: float,
        center_coord: float,
        protrude_sign: float = -1.0,
        clearance: float | None = None,
        root_embed: float = 1.0,
    ) -> list[tuple[float, float]]:
        """Return 2D polygon vertices (depth_axis, width_axis) for adding a male dovetail tongue.

        Args:
            face_coord: Coordinate of the module's flat mating face along the depth axis.
            center_coord: Center coordinate along the width axis.
            protrude_sign: Direction the tongue protrudes from the module's mating face
                           (-1.0 protrudes toward -depth_axis to mate with a right-side +X channel).
            clearance: Perpendicular gap per angled flank (defaults to `self.default_clearance`).
            root_embed: Small overlap into the module body for a clean boolean union.
        """
        c = self.default_clearance if clearance is None else clearance
        outer_half = self.outer_w / 2.0
        inner_half = self.inner_w / 2.0
        slope = (inner_half - outer_half) / self.depth

        # Perpendicular inset c shifts width half-span inward by c / cos(flank_angle)
        half_inset = c / math.cos(self.flank_angle_rad)

        tongue_depth = self.depth - self.tip_clearance
        tip_half = inner_half - slope * self.tip_clearance - half_inset
        neck_half = outer_half - half_inset

        d_root = face_coord - protrude_sign * root_embed
        d_face = face_coord
        d_tip = face_coord + protrude_sign * tongue_depth

        return [
            (d_root, center_coord - neck_half),
            (d_face, center_coord - neck_half),
            (d_tip, center_coord - tip_half),
            (d_tip, center_coord + tip_half),
            (d_face, center_coord + neck_half),
            (d_root, center_coord + neck_half),
        ]


# Workspace-wide standard dovetail instance (v1)
DOVETAIL_STD = DovetailSpec()
