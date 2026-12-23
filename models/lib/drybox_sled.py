"""Shared parametric configuration for the 4L filament drybox hygrometer sled (v2).

All dimensions in millimeters (mm), Z-up with the print bed at Z = 0.
Coordinate convention:
    X: narrow container width (centered at 0)
    Y: front-to-back container length (-Y = front / hygrometer, +Y = rear / desiccant)
    Z: vertical height above the container inner floor

v2 lessons incorporated from v1 physical fit-test print:
- Container has deep inward side finger-grip indents near the front third: narrowed
  the middle ladder spine to 44 mm (from 66 mm) and removed the raised side spool ramps
  so the sled drops straight past the grip indents and sits between Bambu spool flanges.
- Narrowed front & rear floor contact footprint to 46 mm (with 45-deg bottom-side
  chamfers flaring up to 54 mm upper width) so both ends clear the curved bottom-side
  container corners and sit dead-flat on the floor trough.
- Increased front hygrometer bezel retention (39 mm window, 4 mm bottom lip, 34 mm
  rear cutout, 48.4 x 14.8 mm pocket) so the hygrometer feels securely cradled.
- Made the rear leaf spring narrower (46 mm span, 0.9 mm thick, 1.56% strain @ 5.5 mm)
  and flat on Z = 0 with no bottom chamfer so Layer 1 adheres cleanly with zero wisps.
"""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class DryboxSledConfig:
    # --- Measured 4L cereal drybox exterior & derived interior ---
    # Measured: 74.3 mm bottom W, ~8.0" (203.2 mm) bottom L, 98.0 mm top W,
    # ~9.0" (228.6 mm) top L, 1.3 mm top rim wall thickness.
    box_bottom_outer_w: float = 74.3
    box_bottom_outer_l: float = 203.2
    box_top_outer_w: float = 98.0
    box_top_outer_l: float = 228.6
    box_body_h: float = 230.0
    box_wall_t: float = 1.5         # Conservative bottom wall thickness (rim measured 1.3 mm)
    wall_tilt_deg: float = 3.0      # Outward draft on front/rear/side walls (~3.0 deg measured)

    # --- Measured rectangular mini hygrometer (secure top-loading fit) ---
    # Measured: ~47 x 27 mm front bezel, ~44 x 25 mm body + crush ribs/side clips, 13.7 mm depth.
    hygro_bezel_w: float = 47.0
    hygro_bezel_h: float = 27.0
    hygro_depth: float = 13.7
    pocket_inner_w: float = 48.4    # +1.4 mm drop-in clearance for ribs & side clips
    pocket_inner_d: float = 14.8    # +1.1 mm drop-in depth clearance (less play than v1)
    pocket_inner_h: float = 28.5    # Slight headroom above 27 mm bezel
    pocket_floor_z: float = 3.5     # Lifts LCD above container bottom fillet
    pocket_front_wall: float = 1.6  # Thin front face keeps LCD crisp against box wall
    pocket_side_wall: float = 2.8   # Gives 54.0 mm outer width cleanly (48.4 + 2*2.8)
    pocket_rear_wall: float = 2.2
    pocket_window_w: float = 39.0   # Holds 47 mm bezel by 4.0 mm/side, clears ~35 mm LCD glass
    pocket_bottom_lip_h: float = 4.0  # Deeper bottom bezel grab (v1 2.5 mm felt minimal)
    pocket_rear_open_w: float = 34.0  # 7.2 mm rear retaining lip/side + huge open back for vents

    # --- Bambu Lab 1 kg reusable spool envelope ---
    spool_od: float = 200.0
    spool_w: float = 66.8
    spool_flange_inner_w: float = 61.0  # Inner spacing between Bambu spool side flanges
    spool_clearance_r: float = 102.0

    # --- Sled footprint & narrow flat middle ladder (clears finger-grip indents!) ---
    ladder_w: float = 44.0          # Clears inward grip indents & sits between spool flanges
    sled_rigid_l: float = 190.0     # Y = -95.0 (front) to +95.0 (rear) at Z = 0
    rail_w: float = 7.0             # Twin flat spine rails (X = +/-15..+/-22 mm)
    rail_h: float = 2.4
    cross_brace_w: float = 6.0
    bottom_fillet_relief: float = 3.0       # 45-deg front/rear bottom curve relief
    bottom_side_relief: float = 4.0         # 45-deg bottom-side chamfer (54 mm -> 46 mm at Z=0)

    # --- Rear vented desiccant packet bay (opposite end from hygrometer) ---
    bay_outer_w: float = 54.0       # Matches front pocket; 50.0 mm internal fits 5g/10g packets
    bay_wall_t: float = 2.0
    bay_floor_y_front: float = 54.0 # Front inner ramp start at Z = rail_h
    bay_front_top_y: float = 76.0   # Slopes at ~35 deg (support-free) clearing spool arc
    bay_front_top_z: float = 34.0
    bay_rear_top_z: float = 40.0    # Taller rear backstop wall

    # --- Integrated compliant rear leaf spring (flat on Z=0, narrow 46 mm span) ---
    spring_h: float = 14.0          # Extruded vertically on Z=0 for XY-perimeter flex
    spring_t: float = 0.9           # 2x clean perimeters (~1.56% peak strain @ 5.5 mm travel)
    spring_post_w: float = 5.0
    spring_post_d: float = 2.2
    spring_arm_span_x: float = 23.0 # 46.0 mm total span clears curved rear container corners
    spring_uncompressed_reach: float = 7.5  # Extends Y=+95.0 -> +102.5 (197.5 mm total)

    @property
    def y_front(self) -> float:
        return -self.sled_rigid_l / 2.0

    @property
    def y_rear(self) -> float:
        return self.sled_rigid_l / 2.0

    @property
    def pocket_outer_w(self) -> float:
        return self.pocket_inner_w + 2.0 * self.pocket_side_wall

    @property
    def pocket_outer_d(self) -> float:
        return self.pocket_front_wall + self.pocket_inner_d + self.pocket_rear_wall

    @property
    def pocket_top_z(self) -> float:
        return self.pocket_floor_z + self.pocket_inner_h

    @property
    def spool_center_z(self) -> float:
        """Spool center Z when spool flanges rest directly on the container floor (Z = 0)."""
        return self.spool_od / 2.0

    @property
    def wall_tilt_rad(self) -> float:
        return math.radians(self.wall_tilt_deg)


CFG = DryboxSledConfig()
