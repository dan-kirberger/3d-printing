"""BattleTech: Alpha Strike — Concept A Heavy Armored MechBay Gantry Dice Tower.

Multi-body 2-color parametric build123d model for the Bambu Lab X2D:
  - Body 1 (`gantry_frame_matte_black`): Structural exo-frame corner columns,
    core tower shell, flared 45° drop hopper, internal 45° tumbling baffles,
    sloped exit ramp, docking slots, and MechBay exit hood base.
  - Body 2 (`gantry_armor_gunmetal`): Recessed side/back/front armored blast
    plates with BattleTech panel seams, 45° louver vents, bolt bosses, lower
    side vent fairings, octagonal exit-door bezel, and inlaid hood V-chevrons.

All internal baffles, hopper walls, vaulted exit tunnel, and exterior details
stay <= 45° overhang so the entire tower prints upright with 0% supports.
"""

from __future__ import annotations

import math

from build123d import (
    Align,
    Axis,
    Box,
    BuildPart,
    BuildSketch,
    Compound,
    Cone,
    Locations,
    Location,
    Mode,
    Part,
    Plane,
    Polygon,
    Rectangle,
    Rotation,
    extrude,
    loft,
)

from models.lib.bt_gantry import (
    COLOR_GUNMETAL,
    COLOR_MATTE_BLACK,
    SPEC,
    GantrySpec,
    make_dock_rail_profile,
)


def _chamfered_rect_pts(w: float, d: float, c: float) -> list[tuple[float, float]]:
    """Return CCW 2D points of a centered rectangle with 45-deg corner chamfers."""
    hw, hd = w / 2.0, d / 2.0
    c = min(c, hw - 0.5, hd - 0.5)
    return [
        (-hw + c, -hd),
        (hw - c, -hd),
        (hw, -hd + c),
        (hw, hd - c),
        (hw - c, hd),
        (-hw + c, hd),
        (-hw, hd - c),
        (-hw, -hd + c),
    ]


def _build_corner_column(spec: GantrySpec) -> Part:
    """Build one beveled vertical exo-frame corner column centered at its corner
    quadrant (+X, +Y), extending Z = 0..136 mm with 45° flared base boot and
    upper shoulder collar (zero overhangs > 45°).
    """
    # Column occupies outer corner box [29.5..42.0] x [29.5..42.0] (12.5 x 12.5 mm)
    # with a crisp 2.5 mm chamfer on the outer corner (+42, +42) -> flat front/side faces
    # span [29.5..39.5], giving 10 mm flat width for the vertical docking channel.
    x0, x1 = 29.5, spec.col_outer_w / 2.0  # 29.5 .. 42.0
    y0, y1 = 29.5, spec.col_outer_d / 2.0  # 29.5 .. 42.0

    def _col_section(expand: float, ch: float) -> list[tuple[float, float]]:
        xa = x0 - expand * 0.4
        xb = x1 + expand
        ya = y0 - expand * 0.4
        yb = y1 + expand
        return [
            (xa, ya),
            (xb, ya),
            (xb, yb - ch),
            (xb - ch, yb),
            (xa, yb),
        ]

    # Z stations: flared armored foot -> main shaft -> upper shoulder -> 45° top bevel
    # Keep outer extent <= 42.0 mm (expand=0 at max) so Travel Mode width stays <= 84 mm!
    # Instead, step the main shaft INWARD by 1.2 mm from 42.0 -> 40.8 mm so the
    # foot (Z=0..16) and upper shoulder (Z=120..132) stand 1.2 mm proud at 42.0 mm!
    stations = [
        (0.0, 0.0, 2.5),      # Foot base at 42.0 mm
        (14.0, 0.0, 2.5),     # Foot top
        (16.0, -1.2, 2.2),    # 45° inward taper into shaft (40.8 mm)
        (118.0, -1.2, 2.2),   # Shaft top
        (120.0, 0.0, 2.5),    # 45° outward flare to upper shoulder (42.0 mm)
        (132.0, 0.0, 2.5),    # Shoulder top
        (137.0, -4.0, 2.0),   # 45° top bevel tucking cleanly into hopper neck (38.0 mm)
    ]

    with BuildPart() as bp:
        for i in range(len(stations) - 1):
            z_a, exp_a, ch_a = stations[i]
            z_b, exp_b, ch_b = stations[i + 1]
            with BuildSketch(Plane.XY.offset(z_a)):
                Polygon(*_col_section(exp_a, ch_a))
            with BuildSketch(Plane.XY.offset(z_b)):
                Polygon(*_col_section(exp_b, ch_b))
            loft()
    return bp.part


def _build_flared_hopper(spec: GantrySpec) -> Part:
    """Build the 45° flared octagonal top drop hopper (Z = 128..156 mm) with
    a smooth 45° inner dice funnel into the 56x58 mm shaft (0% overhangs).
    """
    # Start flush with the 74x74 mm core wall at Z = 128 mm -> 45° outward flare to 86x86 mm!
    core_eff_w = spec.core_w - 2.0  # 74.0 mm
    core_eff_d = spec.core_d - 2.0  # 74.0 mm
    outer_stations = [
        (128.0, core_eff_w, core_eff_d, 6.0),
        (132.0, core_eff_w, core_eff_d, 6.0),
        (138.5, spec.hopper_outer_w, spec.hopper_outer_w, 9.0),  # <=45° outward flare to 86x86
        (154.5, spec.hopper_outer_w, spec.hopper_outer_w, 9.0),
        (156.0, spec.hopper_outer_w - 2.0, spec.hopper_outer_w - 2.0, 8.5),  # crisp top bevel
    ]

    # Inner funnel opens from (56x58) at Z=126 up to (78x78) at Z=148..156
    inner_stations = [
        (125.0, spec.chute_w, spec.chute_d, 3.0),
        (132.0, spec.chute_w, spec.chute_d, 3.0),
        (145.0, spec.hopper_outer_w - 8.0, spec.hopper_outer_w - 8.0, 6.5),
        (157.0, spec.hopper_outer_w - 6.0, spec.hopper_outer_w - 6.0, 6.0),
    ]

    with BuildPart() as bp:
        for i in range(len(outer_stations) - 1):
            za, wa, da, ca = outer_stations[i]
            zb, wb, db, cb = outer_stations[i + 1]
            with BuildSketch(Plane.XY.offset(za)):
                Polygon(*_chamfered_rect_pts(wa, da, ca))
            with BuildSketch(Plane.XY.offset(zb)):
                Polygon(*_chamfered_rect_pts(wb, db, cb))
            loft()

        # Subtract inner funnel cavity
        for i in range(len(inner_stations) - 1):
            za, wa, da, ca = inner_stations[i]
            zb, wb, db, cb = inner_stations[i + 1]
            with BuildSketch(Plane.XY.offset(za)):
                Polygon(*_chamfered_rect_pts(wa, da, ca))
            with BuildSketch(Plane.XY.offset(zb)):
                Polygon(*_chamfered_rect_pts(wb, db, cb))
            loft(mode=Mode.SUBTRACT)

    return bp.part


def _build_internal_baffles_and_ramp(spec: GantrySpec) -> Part:
    """Build 2 alternating 45° support-free tumbling baffles (with subtle
    deflector ribs) plus the solid lower exit ramp inside the shaft.

    Shaft interior: X in [-28, +28] (56 mm), Y in [-29, +29] (58 mm).
    Minimum clear pass-through gap: 27 mm (> 16 mm d6 diagonal of 27.7 mm with tilt).
    """
    cw = spec.chute_w + 2.0  # embed 1 mm into left/right inner shaft walls for watertight union
    y_front = -spec.chute_d / 2.0 - 1.0  # -30.0 mm
    y_back = spec.chute_d / 2.0 + 1.0    # +30.0 mm
    thick_z = 5.6  # vertical slice thickness -> 4.0 mm perpendicular thickness at 45°

    with BuildPart() as bp:
        # Baffle 1: mounted on BACK wall (Y=+29), slopes DOWN toward FRONT to Y=-2.0
        # Top surface: (Y=+30, Z=122) -> (Y=-2, Z=90) [exact 45°]
        # Gap to front wall (Y=-29): 27.0 mm
        b1_pts = [
            (y_back, 122.0),
            (-2.0, 90.0),
            (-2.0, 90.0 - thick_z),
            (y_back, 122.0 - thick_z),
        ]
        with BuildSketch(Plane.YZ):
            Polygon(*b1_pts)
        extrude(amount=cw / 2.0, both=True)

        # Baffle 2: mounted on FRONT wall (Y=-29), slopes DOWN toward BACK to Y=+2.0
        # Top surface: (Y=-30, Z=86) -> (Y=+2, Z=54) [exact 45°]
        # Vertical clearance below Baffle 1 tip (Y=-2, Z=84.4): ramp at Y=-2 is Z=58 -> 26.4 mm!
        # Gap to back wall (Y=+29): 27.0 mm
        b2_pts = [
            (y_front, 86.0),
            (2.0, 54.0),
            (2.0, 54.0 - thick_z),
            (y_front, 86.0 - thick_z),
        ]
        with BuildSketch(Plane.YZ):
            Polygon(*b2_pts)
        extrude(amount=cw / 2.0, both=True)

        # Subtle longitudinal tumbler V-ribs on top of Baffle 1 & Baffle 2 to kick dice sideways
        for bx_off in (-11.0, 11.0):
            # Rib on Baffle 1
            r1 = [
                (26.0, 118.0),
                (1.0, 93.0),
                (1.0, 95.2),
                (26.0, 120.2),
            ]
            with BuildSketch(Plane.YZ.offset(bx_off)):
                Polygon(*r1)
            extrude(amount=1.4, both=True)

            # Rib on Baffle 2 (offset in X so ribs are staggered!)
            r2 = [
                (-26.0, 82.0),
                (-1.0, 57.0),
                (-1.0, 59.2),
                (-26.0, 84.2),
            ]
            with BuildSketch(Plane.YZ.offset(bx_off * 0.55)):
                Polygon(*r2)
            extrude(amount=1.4, both=True)

        # Solid lower Exit Ramp sitting flush on Z = 0 (zero overhangs!)
        # Slopes cleanly from Back wall (Y=+30, Z=42) -> Front shaft wall (Y=-30, Z=8.5)
        # -> Hood exit mouth (Y=-60, Z=5.6).
        # Clearance under Baffle 2 tip (Y=+2, Z=48.4): ramp at Y=+2 is Z=26.4 -> 22.0 mm!
        # Let's lower ramp start to Z=38 at Y=+30 -> ramp at Y=+2 is Z=23.5 -> 24.9 mm clearance!
        # Slope from (+30, 38) to (-30, 8.2) is atan(29.8/60) = 26.4° (super smooth roll!).
        y_hood_end = -spec.core_d / 2.0 - spec.hood_protrude  # -60.0 mm
        ramp_pts = [
            (y_back, 0.0),
            (y_hood_end, 0.0),
            (y_hood_end, spec.hood_ramp_exit_z),
            (-30.0, 8.2),
            (y_back, 38.0),
        ]
        with BuildSketch(Plane.YZ):
            Polygon(*ramp_pts)
        extrude(amount=cw / 2.0, both=True)

    return bp.part


def _build_exit_hood_outer(spec: GantrySpec) -> Part:
    """Build the protruding front MechBay blast-door exit hood (solid outer
    volume before cutting the vaulted 45° tunnel).

    Spans Y = -36 (embedded 2 mm into core front wall) to Y = -60 (hood mouth).
    Top glacis slopes upward at 45° from Z = 40 at Y = -60 to Z = 62 at Y = -38.
    """
    hw = spec.hood_outer_w / 2.0  # 29.0 mm
    y_back = -spec.core_d / 2.0 + 2.0  # -36.0 mm
    y_front = -spec.core_d / 2.0 - spec.hood_protrude  # -60.0 mm
    z_side = 20.0
    z_mouth_top = 40.0
    # 45° octagonal cross-section: (±29, 0) -> (±29, 20) -> (±9, 40) -> (-9, 40)
    # Extrude straight back to y_back, then add a 45° sloped upper glacis wedge
    # rising from (Y=-60, Z=40) to (Y=-36, Z=64) intersected with the octagonal width!
    z_top_max = z_mouth_top + (y_back - y_front)  # 64.0 mm

    with BuildPart() as outer_prism:
        # Full-height octagonal hood silhouette in X-Z extruded along Y
        pts_xz = [
            (-hw, 0.0),
            (hw, 0.0),
            (hw, z_side),
            (hw - 20.0, z_side + 20.0),  # (9, 40) - wait, let's raise peak so glacis clips cleanly!
            (hw - 20.0, z_top_max + 2.0),
            (-(hw - 20.0), z_top_max + 2.0),
            (-(hw - 20.0), z_side + 20.0),
            (-hw, z_side),
        ]
        # Better: keep the chamfered side facets running all the way up along the 45° glacis!
        # Extrude a simple block of width 58 mm in X clipped by the 45° sloped top roof
        # AND 45° side bevels!
        # Let's construct it via clean loft from front face (Y=-60) to back face (Y=-36):
        # Front face at Y=-60: (±29, 0) -> (±29, 20) -> (±10, 39) -> (-10, 39)
        # Back face at Y=-36:  (±29, 0) -> (±29, 44) -> (±10, 63) -> (-10, 63)
        # Notice both faces have the EXACT same 6-point octagonal topology, shifted +24 mm
        # in Z over +24 mm in Y -> EXACT 45° sloped glacis roof AND 45° chamfered shoulders!
        dz = y_back - y_front  # 24.0 mm
        ch = 18.0  # 45° upper corner bevel
        front_pts = [
            (-hw, 0.0),
            (hw, 0.0),
            (hw, 22.0),
            (hw - ch, 22.0 + ch),  # (11, 40)
            (-(hw - ch), 22.0 + ch),
            (-hw, 22.0),
        ]
        back_pts = [
            (-hw, 0.0),
            (hw, 0.0),
            (hw, 22.0 + dz),
            (hw - ch, 22.0 + ch + dz),  # (11, 64)
            (-(hw - ch), 22.0 + ch + dz),
            (-hw, 22.0 + dz),
        ]
        with BuildSketch(Plane.XZ.offset(-y_front)):
            # Note: Plane.XZ normal points in -Y! So offset(-y_front) = offset(+60) puts Y = -60!
            Polygon(*front_pts)
        with BuildSketch(Plane.XZ.offset(-y_back)):
            Polygon(*back_pts)
        loft()

    return outer_prism.part


def _build_exit_tunnel_cutout(spec: GantrySpec) -> Part:
    """Build the 100% support-free 45° vaulted exit tunnel cutting through
    the front wall and exit hood (Y = -62 to -26 mm).
    """
    # Inner width = 44 mm (X in [-22, +22]), wall thickness = 7 mm at sides of hood!
    # Vertical sides from Z = 4.5 (clipped cleanly above the ramp) to Z = 15.0 mm,
    # then 45° gabled ceiling rising from (±22, 15.0) to peak (0, 37.0) -> 0% overhangs!
    # Check wall thickness at Y=-60 mouth:
    #   Outer hood at X=0 is Z=40.0 -> 3.0 mm roof thickness at mouth (and thickens rapidly going back!).
    #   Let's set vertical side top to Z=13.5 -> peak at Z=35.5 -> 4.5 mm solid roof at mouth!
    #   Clearance above ramp (Z=5.6 at mouth): 35.5 - 5.6 = 29.9 mm peak, 22 mm at X=±8 -> huge for 16 mm d6!
    ihw = 22.0
    z_bot = 4.0  # stays safely below ramp surface (5.6 mm) -> we union ramp AFTER cutting tunnel, OR cut above ramp!
    # Wait: if we cut the tunnel BEFORE adding the lower exit ramp, the ramp sits cleanly on Z=0!
    z_side = 13.5
    z_peak = z_side + ihw  # 35.5 mm (exact 45° pitch!)

    y_front = -spec.core_d / 2.0 - spec.hood_protrude - 2.0  # -62.0 mm
    y_back = -spec.chute_d / 2.0 + 3.0                        # -26.0 mm (breaks cleanly into shaft!)

    tunnel_pts = [
        (-ihw, z_bot),
        (ihw, z_bot),
        (ihw, z_side),
        (0.0, z_peak),
        (-ihw, z_side),
    ]
    with BuildPart() as bp:
        with BuildSketch(Plane.XZ.offset(-y_front)):
            Polygon(*tunnel_pts)
        # Plane.XZ normal points -Y, so negative extrude goes in +Y toward the shaft!
        extrude(amount=-(y_back - y_front))
    return bp.part


def _build_side_armor_panel(
    panel_w: float,
    panel_h: float,
    panel_t: float = 3.2,
    *,
    include_louver_top: bool = True,
    include_bottom_vent_scoop: bool = True,
) -> Part:
    """Build a detailed BattleTech Gunmetal Gray armor plate in local XY (flat on Z=0..panel_t).

    Local coordinates:
        X : [-panel_w/2, +panel_w/2]
        Y : [0, panel_h] (maps to tower vertical Z!)
        Z : [0, panel_t] (0 sits inside recessed core pocket, +panel_t faces outward!)

    All grooves and louver slats use 45° slopes so when mounted vertically on the
    tower walls, there are ZERO steep overhangs!
    """
    hw = panel_w / 2.0
    c = 3.2  # outer corner chamfer
    b = 1.6  # outer perimeter 45° bevel depth (matches proud projection -> 0% bottom/top overhangs!)

    # Base armored plate with crisp 45° bevels on BOTH the front exposed edge
    # AND the rear embedded edge (so both Matte Black and Gunmetal bodies have
    # zero horizontal overhang shelves when inspected independently!).
    with BuildPart() as bp:
        def _oct(inset: float) -> list[tuple[float, float]]:
            x = hw - inset
            y0 = inset
            y1 = panel_h - inset
            ch = max(c - inset * 0.5, 1.0)
            return [
                (-x + ch, y0),
                (x - ch, y0),
                (x, y0 + ch),
                (x, y1 - ch),
                (x - ch, y1),
                (-x + ch, y1),
                (-x, y1 - ch),
                (-x, y0 + ch),
            ]

        # Rear 45° embedded bevel: Z = 0 -> (panel_t - b)
        with BuildSketch(Plane.XY):
            Polygon(*_oct(panel_t - b))
        with BuildSketch(Plane.XY.offset(panel_t - b)):
            Polygon(*_oct(0.0))
        loft()

        # Front 45° exposed bevel: Z = (panel_t - b) -> panel_t
        with BuildSketch(Plane.XY.offset(panel_t - b)):
            Polygon(*_oct(0.0))
        with BuildSketch(Plane.XY.offset(panel_t)):
            Polygon(*_oct(b))
        loft()

        # --- Industrial Armor Panel Seam Grooves (45° V-grooves -> 0% overhangs!) ---
        # Horizontal main belt seam dividing upper and lower armor modules
        mid_y = panel_h * 0.48
        groove_d = 1.0
        with BuildSketch(Plane.YZ):
            Polygon(
                (mid_y - groove_d, panel_t + 0.1),
                (mid_y + groove_d, panel_t + 0.1),
                (mid_y, panel_t - groove_d),
            )
        extrude(amount=hw - 2.0, both=True, mode=Mode.SUBTRACT)

        # Asymmetric vertical panel seam on lower half (classic BattleTech hull plating)
        # Plane.XZ normal = -Y, so offset(-4.0) is Y=+4.0, negative extrude goes +Y
        vx = -panel_w * 0.14
        with BuildSketch(Plane.XZ.offset(-4.0)):
            Polygon(
                (vx - groove_d, panel_t + 0.1),
                (vx + groove_d, panel_t + 0.1),
                (vx, panel_t - groove_d),
            )
        extrude(amount=-(mid_y - 4.0), mode=Mode.SUBTRACT)

        # Secondary upper stepped armor plate detail seam (right side)
        vx2 = panel_w * 0.18
        with BuildSketch(Plane.XZ.offset(-(mid_y + 2.0))):
            Polygon(
                (vx2 - groove_d, panel_t + 0.1),
                (vx2 + groove_d, panel_t + 0.1),
                (vx2, panel_t - groove_d),
            )
        extrude(amount=-(panel_h - mid_y - 6.0), mode=Mode.SUBTRACT)

        # --- Support-Free 45° Armored Louver Vent Grille ---
        if include_louver_top:
            vent_w = panel_w * 0.56
            vent_y0 = panel_h * 0.62
            slat_count = 5
            slat_pitch = 4.2
            slat_depth = 1.4
            for i in range(slat_count):
                yc = vent_y0 + i * slat_pitch
                with BuildSketch(Plane.YZ):
                    Polygon(
                        (yc - 1.4, panel_t + 0.1),
                        (yc + 1.4, panel_t + 0.1),
                        (yc, panel_t - slat_depth),
                    )
                extrude(amount=vent_w / 2.0, both=True, mode=Mode.SUBTRACT)

        # --- Industrial Corner Bolt / Rivet Dimples (45° conical countersinks) ---
        rivet_positions = [
            (-hw + 4.8, 5.0),
            (hw - 4.8, 5.0),
            (-hw + 4.8, mid_y - 4.5),
            (hw - 4.8, mid_y - 4.5),
            (-hw + 4.8, mid_y + 4.5),
            (hw - 4.8, mid_y + 4.5),
            (-hw + 4.8, panel_h - 5.0),
            (hw - 4.8, panel_h - 5.0),
        ]
        with Locations([(rx, ry, panel_t + 0.05) for rx, ry in rivet_positions]):
            Cone(
                bottom_radius=0.45,
                top_radius=1.35,
                height=0.90,
                align=(Align.CENTER, Align.CENTER, Align.MAX),
                mode=Mode.SUBTRACT,
            )

        # --- Lower Side Armored Vent Scoop Fairing (Concept A bottom side detail!) ---
        if include_bottom_vent_scoop:
            # Sits right at Y = 0..14 mm (flat on print bed Z = 0!), projects +2.6 mm outward
            # and slopes back at 45° on sides and top -> 0% overhangs!
            scoop_w = 18.0
            with BuildSketch(Plane.XY.offset(panel_t - 0.6)):
                with Locations((0.0, 7.0)):
                    Rectangle(scoop_w, 14.0)
            with BuildSketch(Plane.XY.offset(panel_t + 2.4)):
                with Locations((0.0, 5.5)):
                    Rectangle(scoop_w - 6.0, 11.0)
            loft()
            for sy in (2.8, 5.6, 8.4):
                with BuildSketch(Plane.YZ):
                    Polygon(
                        (sy - 0.85, panel_t + 2.5),
                        (sy + 0.85, panel_t + 2.5),
                        (sy, panel_t + 1.5),
                    )
                extrude(amount=(scoop_w - 8.5) / 2.0, both=True, mode=Mode.SUBTRACT)

    return bp.part


def _build_hood_gunmetal_trim(spec: GantrySpec) -> Part:
    """Build the Gunmetal Gray front octagonal bezel + inlaid V-chevron hazard
    stripes on the 45° sloped Exit Hood glacis roof.
    """
    hw = spec.hood_outer_w / 2.0  # 29.0 mm
    y_front = -spec.core_d / 2.0 - spec.hood_protrude  # -60.0 mm
    ch = 18.0
    bezel_t = 1.8
    bezel_w = 4.2

    with BuildPart() as bp:
        # 1. Octagonal front blast-door bezel inlaid 1.8 mm into mouth face
        #    Lofted inward with a 45° top taper so neither body has a horizontal ceiling!
        outer_pts = [
            (-hw, 0.0),
            (hw, 0.0),
            (hw, 22.0),
            (hw - ch, 22.0 + ch),
            (-(hw - ch), 22.0 + ch),
            (-hw, 22.0),
        ]
        inner_pts = [
            (-(hw - bezel_w), 0.0),
            (hw - bezel_w, 0.0),
            (hw - bezel_w, 22.0 - 1.5),
            (hw - ch - 1.8, 22.0 + ch - bezel_w),
            (-(hw - ch - 1.8), 22.0 + ch - bezel_w),
            (-(hw - bezel_w), 22.0 - 1.5),
        ]
        # Shift rear cross-section upward by bezel_t (45° slope matching the hood glacis!)
        outer_back = [(x, (z + bezel_t) if z > 0 else 0.0) for x, z in outer_pts]
        inner_back = [(x, (z + bezel_t) if z > 0 else 0.0) for x, z in inner_pts]
        with BuildSketch(Plane.XZ.offset(-y_front)):
            Polygon(*outer_pts)
        with BuildSketch(Plane.XZ.offset(-(y_front + bezel_t))):
            Polygon(*outer_back)
        loft()
        with BuildSketch(Plane.XZ.offset(-(y_front - 0.1))):
            Polygon(*inner_pts)
        with BuildSketch(Plane.XZ.offset(-(y_front + bezel_t + 0.1))):
            Polygon(*inner_back)
        loft(mode=Mode.SUBTRACT)

        # 2. Inlaid V-Chevron Hazard Stripes on the 45° sloped Exit Hood glacis!
        # The glacis surface lies on the plane: Z - Y = 100.0 (since at Y=-60, Z=40; at Y=-38, Z=62!)
        # Plane normal = (0, -1/sqrt(2), +1/sqrt(2)).
        # Build 3 bold V-chevrons on a local plane aligned to the 45° glacis and extrude
        # 2.0 mm inward into the hood (clipped cleanly to the hood solid in caller!).
        glacis_origin = (0.0, -49.0, 51.0)
        glacis_plane = Plane(
            origin=glacis_origin,
            x_dir=(1.0, 0.0, 0.0),
            z_dir=(0.0, -1.0 / math.sqrt(2.0), 1.0 / math.sqrt(2.0)),
        )
        # Local Y along glacis runs up-slope from -15.5 mm (mouth) to +15.5 mm (tower face)
        stripe_w = 4.6
        for y_off in (-11.0, 0.0, 11.0):
            # V-chevron pointing down-slope (-Y_local)
            v_pts = [
                (0.0, y_off - 4.0),
                (26.0, y_off + 9.0),
                (26.0, y_off + 9.0 + stripe_w),
                (0.0, y_off - 4.0 + stripe_w),
                (-26.0, y_off + 9.0 + stripe_w),
                (-26.0, y_off + 9.0),
            ]
            with BuildSketch(glacis_plane):
                Polygon(*v_pts)
            # Extrude slightly outward (+0.2) and inward (-2.2) so clipping by outer hood
            # produces dead-flush 2.0 mm deep inlaid Gunmetal stripes!
            extrude(amount=0.3)
            with BuildSketch(glacis_plane):
                Polygon(*v_pts)
            extrude(amount=-2.2)

    return bp.part


def build_parts(spec: GantrySpec = SPEC) -> tuple[Part, Part]:
    """Build and return (frame_matte_black, armor_gunmetal) as two non-overlapping
    watertight parts seated on Z = 0.
    """
    # ------------------------------------------------------------------
    # 1. Build Primary Matte Black Structural Exo-Frame + Core + Hood
    # ------------------------------------------------------------------
    with BuildPart() as core_bp:
        # Core structural tower body (Z = 0..132 mm), slightly inset from 76 mm
        # to 71.6 mm on the panel faces so the 3.2 mm Gunmetal armor panels seat
        # inside clean 2.2 mm deep recessed pockets with 1.0 mm crisp relief!
        Box(spec.core_w - 2.0, spec.core_d - 2.0, 132.0, align=(Align.CENTER, Align.CENTER, Align.MIN))

    frame = core_bp.part

    # Add 4 symmetric beveled corner exo-frame columns
    col_tr = _build_corner_column(spec)
    for rot_z in (0.0, 90.0, 180.0, 270.0):
        frame = frame + col_tr.rotate(Axis.Z, rot_z)

    # Add 45° flared octagonal top drop hopper (Z = 128..156 mm)
    frame = frame + _build_flared_hopper(spec)

    # Add protruding front MechBay exit hood outer solid
    hood_outer = _build_exit_hood_outer(spec)
    frame = frame + hood_outer

    # Subtract main internal dice shaft (56 x 58 mm, Z = 10..134 mm; lower ramp replaces bottom!)
    with BuildPart() as shaft_bp:
        with BuildSketch(Plane.XY.offset(8.0)):
            Polygon(*_chamfered_rect_pts(spec.chute_w, spec.chute_d, 3.0))
        extrude(amount=126.0)
    frame = frame - shaft_bp.part

    # Subtract 45° vaulted front exit tunnel through front wall & hood
    tunnel_cut = _build_exit_tunnel_cutout(spec)
    frame = frame - tunnel_cut

    # Union internal 45° tumbling baffles + solid lower exit ramp (sits on Z = 0!)
    frame = frame + _build_internal_baffles_and_ramp(spec)

    # Re-trim any slight ramp overshoot outside hood outer silhouette at bottom
    # (ramp width is 58 mm == hood outer width, clean!)
    # Subtract the two vertical female dovetail docking slots on the front column faces (Y = -42 mm)
    # Add a 45° roof taper above dock_h so the blind slot top has 0% horizontal overhang!
    y_dock = -spec.col_outer_d / 2.0  # -42.0 mm
    slot_cut = make_dock_rail_profile(
        spec, is_male=False, height=spec.dock_h + 0.5, root_embed=1.5
    )
    # 45° self-supporting triangular cap above the slot (from Y = -42 to -39, Z = 32.5 -> 35.5)
    with BuildPart() as cap_bp:
        cap_y = spec.dock_depth + 0.2
        with BuildSketch(Plane.YZ):
            Polygon(
                (-1.5, spec.dock_h + 0.4),
                (cap_y, spec.dock_h + 0.4),
                (-1.5, spec.dock_h + 0.4 + cap_y + 1.5),
            )
        extrude(amount=spec.dock_head_w / 2.0, both=True)
    slot_cut = slot_cut + cap_bp.part
    for sx in (-spec.dock_x_center, spec.dock_x_center):
        # Use `.moved()` so both left and right columns get symmetric vertical docking slots!
        frame = frame - slot_cut.moved(Location((sx, y_dock, -0.1)))

    # ------------------------------------------------------------------
    # 2. Build Secondary Gunmetal Gray Armor Panels + Hood Trim/Chevrons
    # ------------------------------------------------------------------
    # Side & Back tall panels: sit flush on Z = 0..124 mm between corner columns (56 mm wide)
    side_panel = _build_side_armor_panel(
        panel_w=56.0,
        panel_h=124.0,
        panel_t=3.2,
        include_louver_top=True,
        include_bottom_vent_scoop=True,
    )
    back_panel = _build_side_armor_panel(
        panel_w=56.0,
        panel_h=124.0,
        panel_t=3.2,
        include_louver_top=True,
        include_bottom_vent_scoop=False,  # Back face stays FLAT for clean Travel Mode nesting!
    )
    # Upper Front panel (above exit hood glacis, Z = 65..125 mm -> 60 mm tall!)
    front_upper_panel = _build_side_armor_panel(
        panel_w=56.0,
        panel_h=60.0,
        panel_t=3.2,
        include_louver_top=True,
        include_bottom_vent_scoop=False,
    )

    # Mount each panel at core wall depth (37.0 mm - 1.6 mm embed = 35.4 mm -> outer face at 38.6 mm,
    # projecting 1.6 mm proud of core with a matching 1.6 mm 45° perimeter bevel -> 0% overhangs!)
    embed_r = spec.core_w / 2.0 - 2.6  # 35.4 mm
    armor_pieces: list[Part] = []

    # Right (+X) panel: sits flat on Z = 0
    p_right = side_panel.rotate(Axis.X, 90.0).rotate(Axis.Z, 90.0).move(Location((embed_r, 0.0, 0.0)))
    armor_pieces.append(p_right)

    # Left (-X) panel: sits flat on Z = 0
    p_left = side_panel.rotate(Axis.X, 90.0).rotate(Axis.Z, -90.0).move(Location((-embed_r, 0.0, 0.0)))
    armor_pieces.append(p_left)

    # Back (+Y) panel: sits flat on Z = 0 (outer face at Y = +38.6 mm, inside +42 mm columns!)
    p_back = back_panel.rotate(Axis.X, 90.0).rotate(Axis.Z, 180.0).move(Location((0.0, embed_r, 0.0)))
    armor_pieces.append(p_back)

    # Upper Front (-Y) panel: starts at Z = 65 mm above exit hood glacis
    p_front = front_upper_panel.rotate(Axis.X, 90.0).move(Location((0.0, -embed_r, 65.0)))
    armor_pieces.append(p_front)

    # Hood octagonal bezel + flush V-chevron hazard stripes, clipped cleanly to outer hood minus tunnel!
    hood_trim_raw = _build_hood_gunmetal_trim(spec)
    hood_shell = hood_outer - tunnel_cut
    hood_trim = hood_trim_raw & hood_shell
    armor_pieces.append(hood_trim)

    # Combine all Gunmetal pieces into one clean compound/part
    armor = armor_pieces[0]
    for ap in armor_pieces[1:]:
        armor = armor + ap

    # ------------------------------------------------------------------
    # 3. Ensure ZERO Overlap Between Primary & Secondary Bodies
    # ------------------------------------------------------------------
    # Also ensure armor never clips into shaft or tunnel
    armor = armor - shaft_bp.part - tunnel_cut
    # Ensure bottom sits cleanly >= Z = 0
    with BuildPart() as sub_bed:
        Box(200.0, 200.0, 20.0, align=(Align.CENTER, Align.CENTER, Align.MAX))
    frame = frame - sub_bed.part
    armor = armor - sub_bed.part

    # Subtract exact armor volume from frame so the two nozzles meet dead-flush with zero overlap!
    frame = frame - armor

    # Seat both together on Z = 0
    min_z = min(frame.bounding_box().min.Z, armor.bounding_box().min.Z)
    if abs(min_z) > 1e-6:
        frame = frame.move(Location((0.0, 0.0, -min_z)))
        armor = armor.move(Location((0.0, 0.0, -min_z)))

    frame.label = "gantry_frame_matte_black"
    frame.color = COLOR_MATTE_BLACK
    armor.label = "gantry_armor_gunmetal"
    armor.color = COLOR_GUNMETAL

    return frame, armor


def build(spec: GantrySpec = SPEC) -> Compound:
    """Build the 2-color Concept A MechBay Gantry Dice Tower assembly."""
    frame, armor = build_parts(spec)
    return Compound(label="bt_gantry_tower", children=[frame, armor])


if __name__ == "__main__":
    model = build()
    bb = model.bounding_box()
    print(f"Tower bbox: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
