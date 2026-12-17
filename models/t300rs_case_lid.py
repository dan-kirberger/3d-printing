"""
T300RS Pedals USB-C HID Inline Enclosure v2 — Two-Color Motorsport Sliding Lid
==============================================================================
Parametric build123d 2-body Compound for the Bambu Lab X2D Dual-Nozzle printer
(0% supports, prints upside-down flat on Z = 0 so the flush two-color racing
stripes & LED halo ring sit face-down on the PEI bed for a seamless finish with
only 3 tool-change layers!).

Bodies (assign filaments in Bambu Studio):
  1. Lid_MatteBlack : Main 45 deg sliding dovetail lid + integral USB-C front
                      skirt/clamp + indestructible gusseted rear RP2040 ski-ramp
                      block + MEIRIYFA hold-down + flush +X RJ12 drop-down cap
  2. Lid_AccentRed  : Flush 0.60 mm (3-layer) motorsport graphics:
                      - Center telemetry racing stripe + twin outer speed pinstripes
                      - Circular accent halo ring framing the chamfered RGB LED peephole
                      - Color-coded BOOT pinhole indicator dot
"""

from __future__ import annotations

import sys
from pathlib import Path

from build123d import (
    Axis,
    BuildPart,
    BuildSketch,
    Circle,
    Color,
    Compound,
    Cone,
    Location,
    Locations,
    Mode,
    Plane,
    Polygon,
    Rectangle,
    SlotOverall,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.t300rs_case import CFG, T300RSCaseConfig


def _build_inlay_assembled(cfg: T300RSCaseConfig = CFG):
    """Build the flush 0.60 mm (3-layer) Motorsport Racing Accent Inlay in assembled coords."""
    z_top = cfg.lid_top_z                  # 37.40 mm
    z_in0 = z_top - cfg.inlay_depth        # 36.80 mm
    t = cfg.inlay_depth                    # 0.60 mm

    r_led_top = cfg.led_hole_top_d / 2.0   # 2.30 mm
    r_halo_out = 3.15                      # 0.85 mm crisp halo ring (0.33 mm clear of BOOT/RESET holes!)

    with BuildPart() as inlay:
        # 1. Center racing stripe (X = 1.6 .. 86.0, 2.0 mm wide) running straight through LED halo
        with BuildSketch(Plane.XY.offset(z_in0)):
            with Locations(((1.6 + 86.0) / 2.0, 0.0)):
                Rectangle(86.0 - 1.6, 2.0)
        extrude(amount=t)

        # 2. Circular accent halo ring surrounding the chamfered RGB LED peephole
        with BuildSketch(Plane.XY.offset(z_in0)):
            with Locations((cfg.led_x, cfg.led_y)):
                Circle(r_halo_out)
        extrude(amount=t)

        # 3. Twin outer motorsport pinstripes (Y = +/-7.4 mm, 1.3 mm wide, X = 4.5 .. 86.0)
        #    Cleanly outside BOOT/RESET pinholes (+/-4.5) and inside snap-detent flex slots (+/-11.2)
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(z_in0)):
                with Locations(((4.5 + 86.0) / 2.0, sign * 7.4)):
                    Rectangle(86.0 - 4.5, 1.3)
            extrude(amount=t)

        # 4. Color-coded BOOT pinhole indicator dot (forward of BOOT @ X = 15.62, Y = -4.50)
        with BuildSketch(Plane.XY.offset(z_in0)):
            with Locations((cfg.boot_x - 3.0, cfg.boot_y)):
                Circle(0.85)
        extrude(amount=t)

        # Subtract the RGB LED peephole cone cleanly from the inlay so zero overlap with aperture!
        with BuildSketch(Plane.XY.offset(z_in0 - 0.5)):
            with Locations((cfg.led_x, cfg.led_y)):
                Circle(r_led_top)
        extrude(amount=t + 1.0, mode=Mode.SUBTRACT)

    p = inlay.part
    p.color = Color(0.82, 0.14, 0.14)  # Racing Red (or any accent filament in Bambu Studio!)
    p.label = "Lid_AccentRed"
    return p


def build_assembled_bodies(cfg: T300RSCaseConfig = CFG):
    """Build (main_lid_body, accent_inlay_body) in ASSEMBLED position on top of the base."""
    x0 = cfg.lid_end_stop_x + 0.20      # 2.60 mm (main dovetail front)
    x1 = cfg.outer_len                  # 110.00 mm (flush with +X end of base)
    lid_len = x1 - x0                   # 107.40 mm

    z_top = cfg.lid_top_z               # 37.40 mm
    z_bot = cfg.lid_z0                  # 34.60 mm
    z_slope_top = cfg.lid_shelf_z + (cfg.lid_groove_outer_y - cfg.lid_groove_top_y)  # 36.20 mm

    y_top = cfg.lid_groove_top_y - cfg.lid_clr_xy      # 13.18 mm (verified 0.22 mm PLA slide!)
    y_bot = y_top + (z_slope_top - z_bot)              # 14.78 mm

    inlay = _build_inlay_assembled(cfg)

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Main 45 deg Dovetail Lid Slab (X = 2.6 .. 110.0)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.YZ.offset(x0)):
            Polygon(
                (-y_bot, z_bot),
                (y_bot, z_bot),
                (y_top, z_slope_top),
                (y_top, z_top),
                (-y_top, z_top),
                (-y_top, z_slope_top),
                align=None,
            )
        extrude(amount=lid_len)

        # ------------------------------------------------------------------
        # 2. Flush Front USB-C Nose Cap + Tight Inner Skirt & USB-C Hold-Down
        #    10.16 mm wide (slides cleanly through the 10.6 mm U-slot all the way
        #    to X = 0.0!) and drops down at X = 1.35..8.2 to Z = 34.10 mm
        #    (0.26 mm above 33.84 mm USB-C shell -> closes dark gap & locks board!)
        # ------------------------------------------------------------------
        inner_skirt_w = cfg.usbc_inner_w - 2.0 * cfg.lid_clr_xy  # 10.16 mm
        with BuildSketch(Plane.XY.offset(z_bot)):
            with Locations(((0.0 + x0 + 0.1) / 2.0, 0.0)):
                Rectangle(x0 + 0.1, inner_skirt_w)
        extrude(amount=z_top - z_bot)

        usbc_clamp_z = cfg.usbc_top_z + 0.26  # 34.10 mm
        with BuildSketch(Plane.XY.offset(usbc_clamp_z)):
            with Locations(((cfg.usbc_outer_depth + 0.1 + x0 + 0.1) / 2.0, 0.0)):
                Rectangle((x0 + 0.1) - (cfg.usbc_outer_depth + 0.1), inner_skirt_w)
        extrude(amount=z_bot - usbc_clamp_z + 0.1)

        # Continuous solid hold-down pad directly over the stainless USB-C shell (X = 2.6 .. 8.2)
        with BuildSketch(Plane.XY.offset(usbc_clamp_z)):
            with Locations(((x0 + 8.2) / 2.0, 0.0)):
                Rectangle(8.2 - x0, 7.6)
        extrude(amount=z_bot - usbc_clamp_z + 0.1)

        # ------------------------------------------------------------------
        # 3. Indestructible Gusseted Rear RP2040 Hold-Down Block + Ski Ramp
        #    Extends 5.2 mm backward into the open wire bay (X = 25.6 .. 30.8)
        #    with a 45 deg rear structural gusset and gentle front lead-in ramp!
        #    Strictly behind all 5 rear solder pins (X <= 25.38 mm) on entire slide!
        # ------------------------------------------------------------------
        rear_clamp_z = cfg.pcb_top_z + 0.26  # 30.85 mm (0.26 mm clear of PCB top 30.59 mm)
        with BuildSketch(Plane.XZ.offset(-4.2)):
            Polygon(
                (25.60, z_bot + 0.1),
                (31.80, z_bot + 0.1),
                (29.80, rear_clamp_z),          # Beefy 45 deg rear structural gusset!
                (26.60, rear_clamp_z),          # 3.2 mm flat clamping zone over rear PCB edge
                (25.60, rear_clamp_z + 0.80),   # Gentle front ski ramp guides board down smoothly
                align=None,
            )
        extrude(amount=8.4)

        # ------------------------------------------------------------------
        # 4. Integral MEIRIYFA Hold-Down Block + Flush +X RJ12 Drop-Down Cap
        #    Monolithic rear block that holds the MEIRIYFA housing rattle-free
        #    AND seals the top of the +X RJ12 U-slot flush down to Z = 25.9 mm!
        # ------------------------------------------------------------------
        meiriyfa_clamp_z = cfg.meiriyfa_plinth_z + cfg.meiriyfa_height + 0.20  # 28.00 mm
        with BuildSketch(Plane.XZ.offset(-5.0)):
            Polygon(
                (85.0, z_bot + 0.1),
                (cfg.meiriyfa_x1 + 0.1, z_bot + 0.1),
                (cfg.meiriyfa_x1 + 0.1, meiriyfa_clamp_z),
                (86.5, meiriyfa_clamp_z),
                (85.0, meiriyfa_clamp_z + 1.5),  # Smooth 45 deg front lead-in ramp
                align=None,
            )
        extrude(amount=10.0)

        # Flush +X RJ12 drop-down bezel cap (X = 107.6 .. 110.0, closes Z = 25.9 .. 34.6!)
        rj12_cap_w = cfg.rj12_cutout_w - 2.0 * cfg.lid_clr_xy  # 15.16 mm
        rj12_cap_bot_z = cfg.rj12_top_z + 0.15                 # 25.95 mm
        with BuildSketch(Plane.XY.offset(rj12_cap_bot_z)):
            with Locations(((cfg.meiriyfa_x1 + x1) / 2.0, 0.0)):
                Rectangle(x1 - cfg.meiriyfa_x1, rj12_cap_w)
        extrude(amount=z_bot - rj12_cap_bot_z + 0.1)

        # ------------------------------------------------------------------
        # 5. Compliant Snap-Detent Bumps + Flex-Relief Slots (X = 96.0)
        # ------------------------------------------------------------------
        det_half_l = (cfg.detent_len - 0.6) / 2.0
        bump_out = cfg.detent_r - 0.10
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(z_slope_top)):
                Polygon(
                    (cfg.detent_x - det_half_l, sign * (y_top - 0.3)),
                    (cfg.detent_x - det_half_l + bump_out, sign * (y_top + bump_out)),
                    (cfg.detent_x + det_half_l - bump_out, sign * (y_top + bump_out)),
                    (cfg.detent_x + det_half_l, sign * (y_top - 0.3)),
                    align=None,
                )
            extrude(amount=z_top - z_slope_top)

            with BuildSketch(Plane.XY.offset(z_bot - 0.5)):
                with Locations((cfg.detent_x, sign * (y_top - 2.0))):
                    SlotOverall(12.0, 1.1)
            extrude(amount=cfg.lid_thickness + 1.0, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 6. Top-Surface Apertures (Exact Waveshare RP2040-Zero STEP Alignment)
        # ------------------------------------------------------------------
        # 6a. BOOT & RESET Pinholes (2.1 mm dia)
        with BuildSketch(Plane.XY.offset(z_bot - 0.5)):
            with Locations((cfg.boot_x, cfg.boot_y), (cfg.reset_x, cfg.reset_y)):
                Circle(cfg.pinhole_diam / 2.0)
        extrude(amount=cfg.lid_thickness + 1.0, mode=Mode.SUBTRACT)

        # 6b. Wide-Angle 45 deg Chamfered RGB LED Peephole (inside flush red halo ring!)
        r_bot = cfg.led_hole_bottom_d / 2.0  # 1.50 mm
        r_top = cfg.led_hole_top_d / 2.0     # 2.30 mm
        cone_h = r_top - r_bot               # 0.80 mm (exact 45 deg!)
        with BuildSketch(Plane.XY.offset(z_bot - 0.5)):
            with Locations((cfg.led_x, cfg.led_y)):
                Circle(r_bot)
        extrude(amount=cfg.lid_thickness + 1.0, mode=Mode.SUBTRACT)

        with Locations(Location((cfg.led_x, cfg.led_y, z_top - cone_h / 2.0))):
            Cone(bottom_radius=r_bot, top_radius=r_top, height=cone_h + 0.02, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 7. Motorsport Chevron Thumb-Grip Grooves (>>> pointing in slide-open +X!)
        # ------------------------------------------------------------------
        for cx in (92.0, 96.0, 100.0):
            # Each chevron: recessed 0.55 mm deep, 1.2 mm stroke width, spans Y = [-6.5, +6.5]
            with BuildSketch(Plane.XY.offset(z_top - 0.55)):
                Polygon(
                    (cx - 2.6, -6.5),
                    (cx - 1.2, -6.5),
                    (cx + 2.4, 0.0),
                    (cx - 1.2, +6.5),
                    (cx - 2.6, +6.5),
                    (cx + 1.0, 0.0),
                    align=None,
                )
            extrude(amount=0.70, mode=Mode.SUBTRACT)

    # Subtract the flush 0.60 mm accent inlay volume from the Matte Black lid body
    # so the two X2D bodies touch with 0.0000 mm^3 overlap!
    main_body = part.part - inlay
    main_body.color = Color(0.18, 0.20, 0.23)  # Matte Black / Dark Slate
    main_body.label = "Lid_MatteBlack"
    return main_body, inlay


def build_assembled(cfg: T300RSCaseConfig = CFG):
    """Return 2-body Compound in ASSEMBLED position on top of the base."""
    main_body, inlay = build_assembled_bodies(cfg)
    return Compound(children=[main_body, inlay])


def build(cfg: T300RSCaseConfig = CFG):
    """Return 2-body Compound flipped UPSIDE-DOWN onto Z = 0 for support-free X2D printing."""
    main_body, inlay = build_assembled_bodies(cfg)
    main_rot = main_body.rotate(Axis.X, 180.0)
    inlay_rot = inlay.rotate(Axis.X, 180.0)
    bb = main_rot.bounding_box()
    shift = Location((-bb.min.X, -(bb.min.Y + bb.max.Y) / 2.0, -bb.min.Z))
    main_rot = main_rot.move(shift)
    inlay_rot = inlay_rot.move(shift)
    main_rot.color = main_body.color
    main_rot.label = main_body.label
    inlay_rot.color = inlay.color
    inlay_rot.label = inlay.label
    return Compound(children=[main_rot, inlay_rot])


if __name__ == "__main__":
    c = build()
    bb = c.bounding_box()
    print(f"T300RS Case Lid v2 (2-color print): {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm, bodies={len(c.children)}")
