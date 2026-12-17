"""Reusable Wall Control dovetail mounting system (`WALL_CONTROL_STD`).

Reverse-engineered from `exports/Wall_Control_-_All(2).3mf` (MakerWorld Wall Control
modular holder set) so any custom shelf, bin, or tool holder built in this workspace
mates cleanly with the same 3-piece Wall Control base plate + flat-printed hooks.

System overview:
1. Two `WallControlHooks` (printed flat on their side for max strength along the hook
   curve: 34.9 x 12.8 x 3.9 mm, 2.0 mm blade + 1.10 x 1.90 mm flush retaining flange).
2. Male `Base Plate` (39.5 x 35.0 x 3.0 mm, printed flat on Z = 0):
   - Two stepped hook slots spaced 25.25 mm center-to-center (1" Wall Control slot pitch)
     with 4.00 x 1.25 mm front counterbore pockets so hook flanges sit flush.
   - 33.69 deg outward-flaring dovetail sides (35.50 mm back -> 39.50 mm front).
3. Female `Attachment Pocket` (identical across all 10 reference holders):
   - Cut into the back wall (+Y face) of any upright attachment from Z = 0 to Z = 35.0 mm
     with a flat bridged top stop (prints upright with zero supports).
   - 36.00 mm outer throat -> 40.00 mm inner width x 3.00 mm depth (0.25 mm clearance/side).
   - Sliding the attachment down onto the Base Plate physically traps both hooks.

Reinforcement tips for shelves & deep bins (100% compatible with the same Base Plate):
- Use `num_mounts >= 2` spaced on exact multiples of `slot_pitch` (25.4 mm / 1").
- Widen cheeks from 44 mm (2.0 mm cheek neck) to 48-50 mm (4.0-5.0 mm cheek neck).
- Add a lower standoff bumper below the dovetail so tipping torque pushes into the steel
  board rather than prying open the top of the dovetail cheeks.
- Print in PETG (or ASA for hot garages) with 3-4 wall loops and 20-25% gyroid infill.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import (
    Align,
    BuildLine,
    BuildPart,
    BuildSketch,
    Compound,
    Locations,
    Mode,
    Plane,
    Polyline,
    Rectangle,
    Spline,
    extrude,
    make_face,
)


@dataclass(frozen=True)
class WallControlMountSpec:
    """Exact reverse-engineered dimensions of the Wall Control dovetail system (mm)."""

    # Wall Control steel pegboard slot grid (1 inch nominal)
    slot_pitch: float = 25.40

    # Male Base Plate (39.50 x 35.00 x 3.00 mm, volume = 3490.625 mm^3)
    plate_back_w: float = 35.50       # Width on wall-facing back (Z = 0 when printed flat)
    plate_front_w: float = 39.50      # Width on front dovetail face (Z = 3.0)
    plate_h: float = 35.00            # Vertical height
    plate_depth: float = 3.00         # Thickness (Z when printed flat)

    # Base Plate stepped hook slots (symmetric around X = 0)
    slot_len: float = 25.00           # Vertical slot length (leaves 5.0 mm top/bottom rim)
    slot_outer_x: float = 13.75       # Outer edge of both through-slot and counterbore
    slot_through_inner_x: float = 11.50  # Through-slot width = 2.25 mm (fits 2.0 mm hook blade)
    slot_pocket_inner_x: float = 9.75    # Front pocket width = 4.00 mm (fits 3.9 mm hook flange)
    slot_pocket_floor_z: float = 1.75    # Counterbore depth = 1.25 mm from front Z = 3.0

    # Reference WallControlHooks dimensions (printed flat on bed)
    hook_len: float = 34.90
    hook_depth: float = 12.80
    hook_blade_t: float = 2.00
    hook_total_t: float = 3.90
    hook_flange_w: float = 1.10

    # Female attachment dovetail pocket (reference values)
    default_clearance: float = 0.25   # Horizontal clearance per side (36.0/40.0 vs 35.5/39.5)
    pocket_depth: float = 3.00        # Depth into back of attachment
    pocket_stop_z: float = 35.00      # Flat roof stop height from Z = 0
    std_backplate_w: float = 44.00    # Standard light-duty attachment width (2.0 mm cheek neck)
    heavy_backplate_w: float = 50.00  # Reinforced shelf/bin backplate width (5.0 mm cheek neck)
    std_backplate_t: float = 6.00     # Standard total backplate thickness (3.0 mm behind pocket)
    std_backplate_h: float = 40.00    # Standard attachment height (5.0 mm solid cap above stop)

    @property
    def slot_center_spacing(self) -> float:
        """Center-to-center spacing of the two through-slots on the Base Plate."""
        return self.slot_outer_x + self.slot_through_inner_x  # 25.25 mm

    @property
    def flank_angle_deg(self) -> float:
        """Dovetail flank angle relative to the depth normal (33.69 deg)."""
        half_flare = (self.plate_front_w - self.plate_back_w) / 2.0
        return math.degrees(math.atan2(half_flare, self.plate_depth))

    def female_pocket_profile_2d(
        self,
        back_y: float,
        center_x: float = 0.0,
        clearance: float | None = None,
        depth_clearance: float = 0.0,
        overshoot: float = 1.0,
    ) -> list[tuple[float, float]]:
        """Return 2D (x, y) trapezoid vertices for cutting a female dovetail into +Y back wall.

        The attachment is assumed to be oriented upright for printing (Z = 0 on bed,
        wall-facing back at Y = `back_y`, tool protruding toward -Y).

        Args:
            back_y: Y coordinate of the flat wall-facing back plane.
            center_x: X center of the dovetail pocket (space multiple mounts by `n * 25.4`).
            clearance: Per-side X clearance in mm (default 0.25 mm -> 36.0 / 40.0 mm).
            depth_clearance: Optional extra pocket depth in mm (default 0.0 mm = exact 3.0 mm).
            overshoot: Extra cut past `back_y` toward +Y for clean boolean subtraction.
        """
        c = self.default_clearance if clearance is None else clearance
        depth = self.pocket_depth + depth_clearance

        outer_half = self.plate_back_w / 2.0 + c
        inner_half = self.plate_front_w / 2.0 + c
        slope = (inner_half - outer_half) / depth

        y_inner = back_y - depth
        y_outer = back_y + overshoot
        outer_half_ext = max(1.0, outer_half - slope * overshoot)

        return [
            (center_x - outer_half_ext, y_outer),
            (center_x - inner_half, y_inner),
            (center_x + inner_half, y_inner),
            (center_x + outer_half_ext, y_outer),
        ]

    def mount_x_centers(self, num_mounts: int, pitch_slots: int = 2) -> list[float]:
        """Return symmetric X centers for `num_mounts` base plates on the 1" Wall Control grid.

        Note: A single base plate is 39.5 mm wide (and spans 2 adjacent slots), so
        adjacent base plates must be spaced by at least `pitch_slots = 2` (50.8 mm).
        """
        if num_mounts <= 1:
            return [0.0]
        if pitch_slots < 2:
            raise ValueError("pitch_slots must be >= 2 (50.8 mm) so 39.5 mm base plates do not collide")
        spacing = pitch_slots * self.slot_pitch
        start = -spacing * (num_mounts - 1) / 2.0
        return [start + i * spacing for i in range(num_mounts)]

    def build_base_plate(self):
        """Build the exact reference male Base Plate oriented flat on Z = 0 (zero overhangs)."""
        half_back = self.plate_back_w / 2.0
        half_front = self.plate_front_w / 2.0

        with BuildPart() as bp:
            # Trapezoidal dovetail cross-section in XZ, extruded symmetrically along Y
            with BuildSketch(Plane.XZ):
                with BuildLine():
                    Polyline(
                        (-half_back, 0.0),
                        (half_back, 0.0),
                        (half_front, self.plate_depth),
                        (-half_front, self.plate_depth),
                        close=True,
                    )
                make_face()
            extrude(amount=self.plate_h / 2.0, both=True)

            # Subtract left and right through-slots (2.25 x 25.0 mm)
            through_w = self.slot_outer_x - self.slot_through_inner_x
            through_cx = (self.slot_outer_x + self.slot_through_inner_x) / 2.0
            with BuildSketch(Plane.XY):
                with Locations((-through_cx, 0.0), (through_cx, 0.0)):
                    Rectangle(through_w, self.slot_len)
            extrude(amount=self.plate_depth + 1.0, mode=Mode.SUBTRACT)

            # Subtract front counterbore pockets (4.00 x 25.0 x 1.25 mm deep from Z = 3.0)
            pocket_w = self.slot_outer_x - self.slot_pocket_inner_x
            pocket_cx = (self.slot_outer_x + self.slot_pocket_inner_x) / 2.0
            with BuildSketch(Plane.XY.offset(self.slot_pocket_floor_z)):
                with Locations((-pocket_cx, 0.0), (pocket_cx, 0.0)):
                    Rectangle(pocket_w, self.slot_len)
            extrude(amount=(self.plate_depth - self.slot_pocket_floor_z) + 1.0, mode=Mode.SUBTRACT)

        return bp.part

    def build_hook_single(self, mirror_x: bool = False):
        """Build one exact reference Wall Control hook oriented flat on Z = 0 (3.90 mm tall).

        Matches `WallControlHooks.stl` from `exports/Wall_Control_-_All(2).3mf`:
        - 2.00 mm flat hook blade (Z = 0.00..2.00) with exact slot-lock geometry
        - 1.90 mm stepped front retaining flange (Z = 2.00..3.90, 1.10 x 24.70 mm)
          that seats flush inside the Base Plate's 4.00 x 1.25 mm counterbore pocket.
        """
        sx = -1.0 if mirror_x else 1.0

        def pt(x: float, y: float) -> tuple[float, float]:
            return (sx * x, y)

        seg_top_cut = [
            pt(12.845, 7.255),
            pt(12.086, 7.287),
            pt(11.352, 7.364),
            pt(10.644, 7.486),
            pt(10.095, 7.617),
        ]
        seg_hook_inner = [
            pt(10.095, 7.617),
            pt(11.022, 11.102),
            pt(11.275, 12.319),
            pt(11.446, 13.546),
            pt(11.536, 14.784),
            pt(11.552, 15.532),
        ]
        seg_top_arc = [
            pt(7.414, 17.450),
            pt(6.645, 17.441),
            pt(5.922, 17.365),
            pt(4.986, 17.100),
            pt(4.019, 16.467),
            pt(3.372, 15.515),
            pt(3.045, 14.242),
            pt(3.000, 13.485),
        ]
        seg_mid_arc = [
            pt(3.000, 3.250),
            pt(3.045, 2.029),
            pt(3.220, 0.556),
            pt(3.527, -0.898),
            pt(3.737, -1.639),
        ]
        seg_bot_arc = [
            pt(7.340, -13.297),
            pt(7.835, -14.389),
            pt(8.512, -15.334),
            pt(9.369, -16.131),
            pt(11.471, -17.379),
            pt(11.600, -17.450),
        ]

        with BuildPart() as bp:
            # 2.00 mm main hook blade (Z = 0.00 .. 2.00)
            with BuildSketch(Plane.XY):
                with BuildLine():
                    Polyline(pt(15.800, 7.254), pt(12.845, 7.255))
                    Spline(*seg_top_cut)
                    Spline(*seg_hook_inner)
                    Polyline(
                        pt(11.552, 15.532),
                        pt(11.552, 17.450),
                        pt(7.414, 17.450),
                    )
                    Spline(*seg_top_arc)
                    Polyline(pt(3.000, 13.485), pt(3.000, 3.250))
                    Spline(*seg_mid_arc)
                    Polyline(pt(3.737, -1.639), pt(7.340, -13.297))
                    Spline(*seg_bot_arc)
                    Polyline(
                        pt(11.600, -17.450),
                        pt(11.600, -14.450),
                        pt(13.000, -14.450),
                        pt(13.000, -17.450),
                        pt(15.800, -17.450),
                        pt(15.800, 7.254),
                    )
                make_face()
            extrude(amount=self.hook_blade_t)

            # 1.90 mm stepped front retaining flange (Z = 2.00 .. 3.90)
            flange_cx = sx * 15.250
            flange_cy = (-17.450 + 7.254) / 2.0
            flange_len = 7.254 - (-17.450)
            with BuildSketch(Plane.XY.offset(self.hook_blade_t)):
                with Locations((flange_cx, flange_cy)):
                    Rectangle(self.hook_flange_w, flange_len)
            extrude(amount=self.hook_total_t - self.hook_blade_t)

        return bp.part

    def build_hooks_pair(self):
        """Build a matched Left + Right pair of Wall Control hooks flat on Z = 0.

        Exact print-bed layout matching `WallControlHooks.stl` (31.60 x 34.90 x 3.90 mm).
        One pair secures one Base Plate (print 2 pairs = 4 hooks for a dual-mount bin).
        """
        right_hook = self.build_hook_single(mirror_x=False)
        left_hook = self.build_hook_single(mirror_x=True)
        return Compound(children=[left_hook, right_hook])

    def cut_female_mounts(
        self,
        body,
        back_y: float,
        centers_x: list[float] | tuple[float, ...] = (0.0,),
        clearance: float | None = None,
        depth_clearance: float = 0.0,
        z_bottom: float = 0.0,
    ):
        """Subtract one or more Wall Control female dovetail pockets from `body`'s +Y back wall."""
        with BuildPart() as cut_solids:
            with BuildSketch(Plane.XY.offset(z_bottom - 0.5)):
                for cx in centers_x:
                    pts = self.female_pocket_profile_2d(
                        back_y=back_y,
                        center_x=cx,
                        clearance=clearance,
                        depth_clearance=depth_clearance,
                    )
                    with BuildLine():
                        Polyline(*pts, close=True)
                    make_face()
            extrude(amount=self.pocket_stop_z + 0.5)

        return body - cut_solids.part

    def build_mount_backplate(
        self,
        width: float | None = None,
        height: float | None = None,
        thickness: float | None = None,
        num_mounts: int = 1,
        pitch_slots: int = 2,
        clearance: float | None = None,
        heavy: bool = False,
    ):
        """Build a ready-to-use upright mounting backplate with female dovetail pocket(s).

        Oriented for printing on Z = 0, centered in X, with wall-facing back at Y = 0
        and solid front face at Y = -thickness (so tools/bins extend toward -Y).
        """
        centers = self.mount_x_centers(num_mounts=num_mounts, pitch_slots=pitch_slots)
        min_w = (self.heavy_backplate_w if heavy else self.std_backplate_w)
        if num_mounts > 1:
            span = centers[-1] - centers[0]
            auto_w = span + min_w
        else:
            auto_w = min_w

        w = auto_w if width is None else width
        h = self.std_backplate_h if height is None else height
        t = (7.0 if heavy else self.std_backplate_t) if thickness is None else thickness

        with BuildPart() as bp:
            with BuildSketch(Plane.XY):
                Rectangle(w, t, align=(Align.CENTER, Align.MAX))
            extrude(amount=h)

        return self.cut_female_mounts(
            bp.part,
            back_y=0.0,
            centers_x=centers,
            clearance=clearance,
        )


# Workspace-wide standard Wall Control mount specification
WALL_CONTROL_STD = WallControlMountSpec()
