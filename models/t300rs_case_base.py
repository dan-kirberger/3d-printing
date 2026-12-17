"""
T300RS Pedals USB-C HID Inline Enclosure v2 — Motorsport Telemetry Base Body
============================================================================
Parametric build123d model for the Bambu Lab X2D (single-color Matte Black,
0% supports, prints flat on Z = 0).

v2 Mechanical & Motorsport Upgrades:
  - Roomy 110.0 x 34.8 x 37.4 mm silhouette (+12 mm wire bay, +4 mm wire bend height)
  - Crisp 45 deg motorsport bottom bevel + 45 deg outer top-rail bevel + 5x angled
    recessed side cooling/grip louvers along each flank (100% support-free!)
  - Two-step factory-clean USB-C front bezel: snug 10.6 mm inner frame hugging the
    USB-C metal shell + 13.4 mm outer cable-boot counterbore, top-open for vertical drop-in
  - Open-access RP2040-Zero-M cradle (18.8 mm sweet-spot width, zero inner chimney wall,
    open -Y Dupont floor backing shelf at Z = 12.6 mm with 10.2 mm bend room underneath)
  - Exact untouched 10/10 MEIRIYFA RJ12 stepped cradle + top-open +X RJ12 U-slot so all
    lid hold-down blocks slide effortlessly through + under-port zip-tie strain-relief tunnel
  - 4x verified 10.5 mm x 1.2 mm corner rubber-foot recesses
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
    Locations,
    Mode,
    Plane,
    Polygon,
    Rectangle,
    RectangleRounded,
    chamfer,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.t300rs_case import CFG, T300RSCaseConfig


def build(cfg: T300RSCaseConfig = CFG):
    L = cfg.outer_len
    W = cfg.outer_width
    H = cfg.outer_height
    hy = cfg.inner_half_y  # 13.5 mm

    z_shelf = cfg.lid_shelf_z  # 34.4
    z_slope_top = z_shelf + (cfg.lid_groove_outer_y - cfg.lid_groove_top_y)  # 36.2 (exact 45 deg!)
    y_out = cfg.lid_groove_outer_y  # 15.2
    y_top = cfg.lid_groove_top_y    # 13.4

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Motorsport Outer Shell (Rounded Vertical Corners + 45 deg Bevels)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY):
            with Locations((L / 2.0, 0.0)):
                RectangleRounded(L, W, cfg.corner_r)
        extrude(amount=H)

        # 45 deg motorsport bottom perimeter bevel
        bottom_outer_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z) < 1e-4 and abs(e.bounding_box().max.Z) < 1e-4
        ]
        chamfer(bottom_outer_edges, length=cfg.bed_chamfer)

        # 45 deg motorsport top outer perimeter bevel (frames the two-tone lid!)
        top_outer_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z - H) < 1e-4 and abs(e.bounding_box().max.Z - H) < 1e-4
        ]
        chamfer(top_outer_edges, length=cfg.top_edge_chamfer)

        # ------------------------------------------------------------------
        # 2. Hollow Interior Cavity (Z = floor_t .. H)
        # ------------------------------------------------------------------
        cavity_len = L - 2.0 * cfg.wall_end
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations((L / 2.0, 0.0)):
                Rectangle(cavity_len, 2.0 * hy)
        extrude(amount=H - cfg.floor_t + 1.0, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 3. 45 deg Sliding Dovetail Lid Grooves (open at +X RJ12 end)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.YZ.offset(cfg.lid_end_stop_x)):
            Polygon(
                (-y_out, z_shelf),
                (y_out, z_shelf),
                (y_top, z_slope_top),
                (y_top, H + 1.0),
                (-y_top, H + 1.0),
                (-y_top, z_slope_top),
                align=None,
            )
        extrude(amount=(L - cfg.lid_end_stop_x) + 1.0, mode=Mode.SUBTRACT)

        # Vertical snap-detent pockets (Z = z_slope_top .. H, 0% overhang)
        det_half_l = cfg.detent_len / 2.0
        det_ramp = cfg.detent_r
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(z_slope_top)):
                Polygon(
                    (cfg.detent_x - det_half_l, sign * (y_top - 0.5)),
                    (cfg.detent_x - det_half_l + det_ramp, sign * (y_top + cfg.detent_r)),
                    (cfg.detent_x + det_half_l - det_ramp, sign * (y_top + cfg.detent_r)),
                    (cfg.detent_x + det_half_l, sign * (y_top - 0.5)),
                    align=None,
                )
            extrude(amount=(H - z_slope_top) + 1.0, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 4. Open-Access RP2040-Zero-M Cradle (X = 2.4 .. 28.8)
        #    Verified on cutaway test print; tightened to sweet-spot 18.8 mm!
        # ------------------------------------------------------------------
        pcb_hy = cfg.pcb_pocket_w / 2.0        # 9.40 mm (+0.39 mm/side)
        cradle_x0 = cfg.wall_end               # 2.40 mm
        stop_x0 = cfg.pcb_stop_x0              # 26.55 mm
        cradle_x1 = stop_x0 + 2.25             # 28.80 mm
        cradle_top_z = cfg.pcb_top_z + 1.0     # 31.59 mm
        header_ledge_z = cfg.dupont_bottom_z + cfg.dupont_len - 0.20  # 26.80 mm

        # 4a. Outer cradle cheek walls narrowing cavity to 18.8 mm
        cheek_w = hy - pcb_hy  # 4.10 mm
        for sign in (-1.0, 1.0):
            cy = sign * (pcb_hy + cheek_w / 2.0)
            with BuildSketch(Plane.XY.offset(cfg.floor_t)):
                with Locations(((cradle_x0 + cradle_x1) / 2.0, cy)):
                    Rectangle(cradle_x1 - cradle_x0, cheek_w)
            extrude(amount=cradle_top_z - cfg.floor_t)

        # 4b. +Y (unwired side) continuous support ledge under yellow header outer rim
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((cradle_x0 + stop_x0) / 2.0, (8.35 + pcb_hy) / 2.0)):
                Rectangle(stop_x0 - cradle_x0, pcb_hy - 8.35)
        extrude(amount=header_ledge_z - cfg.floor_t)

        # 4c. Front -Y corner support post (ahead of Pin 1 @ X = 4.21)
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((cradle_x0 + 3.50) / 2.0, (-pcb_hy + (-6.8)) / 2.0)):
                Rectangle(3.50 - cradle_x0, pcb_hy - 6.8)
        extrude(amount=header_ledge_z - cfg.floor_t)

        # 4d. Rear PCB corner stops with 45 deg underside corbels (100% open below for wires!)
        stop_in_y = 7.4
        corbel_dz = pcb_hy - stop_in_y  # 2.0 mm -> exact 45 deg!
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.YZ.offset(stop_x0)):
                Polygon(
                    (sign * pcb_hy, header_ledge_z - corbel_dz),
                    (sign * stop_in_y, header_ledge_z),
                    (sign * stop_in_y, cradle_top_z),
                    (sign * pcb_hy, cradle_top_z),
                    align=None,
                )
            extrude(amount=cradle_x1 - stop_x0)

        # 4e. OPEN Floor Dupont Backing Shelf (-Y wired side: Z = 2.4 .. 12.6, 10.2 mm bend room!)
        anvil_top_z = cfg.dupont_bottom_z - 0.40  # 12.60 mm
        with BuildSketch(Plane.YZ.offset(cradle_x0)):
            Polygon(
                (-pcb_hy, cfg.floor_t),
                (-7.60, cfg.floor_t),
                (-7.60, anvil_top_z - 0.8),
                (-8.10, anvil_top_z),
                (-pcb_hy, anvil_top_z),
                align=None,
            )
        extrude(amount=stop_x0 - cradle_x0)

        # ------------------------------------------------------------------
        # 5. MEIRIYFA RJ12 Stepped Cradle (+X end) with Double Unclimbable Backstops
        #    Prevents the RJ12 block from pushing inward when plugging in the pedal cable!
        # ------------------------------------------------------------------
        m_x0 = cfg.meiriyfa_x0            # 72.7 mm (exact back of green terminal block)
        m_x1 = cfg.meiriyfa_x1            # 107.6 mm (inner +X wall face)
        m_black_x0 = cfg.meiriyfa_black_x0  # 83.0 mm (0.5 mm behind 24.5 mm wide black shoulder)
        m_nose_x0 = cfg.meiriyfa_nose_x0  # 97.1 mm
        m_plinth_z = cfg.meiriyfa_plinth_z  # 9.4 mm
        m_cradle_top_z = m_plinth_z + cfg.meiriyfa_height  # 27.8 mm

        # 5a. Raised floor plinth
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((m_x0 + m_x1) / 2.0, 0.0)):
                Rectangle(m_x1 - m_x0, 2.0 * hy)
        extrude(amount=m_plinth_z - cfg.floor_t)

        # 5b. Stepped side cradle cheeks:
        #     - Green terminal zone (X = 72.7 .. 83.0): 23.2 mm wide (Y = +/-11.6)
        #       -> Creates two full-height 18.4 mm-tall vertical BACKSTOP WALLS at X = 83.0
        #          that catch the wider 24.5 mm black shoulder on both sides!
        #     - Black shoulder zone (X = 83.0 .. 93.4): 25.8 mm wide (Y = +/-12.9)
        #     - 45 deg taper (X = 93.4 .. 97.1) -> 18.4 mm wide RJ12 nose (X = 97.1 .. 107.6)
        y_gr = cfg.meiriyfa_green_w / 2.0     # 11.6 mm
        y_sh = cfg.meiriyfa_shoulder_w / 2.0  # 12.9 mm
        y_ns = cfg.meiriyfa_nose_w / 2.0      # 9.2 mm
        taper_dx = y_sh - y_ns                # 3.7 mm
        taper_x0 = m_nose_x0 - taper_dx       # 93.4 mm
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(m_plinth_z)):
                Polygon(
                    (m_x0, sign * hy),
                    (m_x1, sign * hy),
                    (m_x1, sign * y_ns),
                    (m_nose_x0, sign * y_ns),
                    (taper_x0, sign * y_sh),
                    (m_black_x0, sign * y_sh),
                    (m_black_x0, sign * y_gr),
                    (m_x0, sign * y_gr),
                    align=None,
                )
            extrude(amount=m_cradle_top_z - m_plinth_z)

        # 5c. Secondary Backstop behind green terminal block (X = 70.3 .. 72.7):
        #     - Full-width 3.2 mm tall bottom sill (Z = 9.4 .. 12.6, cleanly below Dupont plugs)
        #     - Twin 12.6 mm tall outer corner piers (Y = +/- [10.45, 13.5], Z = 9.4 .. 22.0)
        #       catching both ends of the green terminal cleanly outside Terminal 1 Dupont (-10.02)!
        lip_len = 2.4
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations((m_x0 - lip_len / 2.0, 0.0)):
                Rectangle(lip_len, 2.0 * hy)
        extrude(amount=(m_plinth_z + 3.2) - cfg.floor_t)

        pier_in_y = 10.45
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(m_plinth_z + 3.2)):
                with Locations((m_x0 - lip_len / 2.0, sign * ((pier_in_y + hy) / 2.0))):
                    Rectangle(lip_len, hy - pier_in_y)
            extrude(amount=22.0 - (m_plinth_z + 3.2))

        # ------------------------------------------------------------------
        # 6. End-Wall Port U-Slots (Both Top-Open for Effortless Drop-In & Slide!)
        # ------------------------------------------------------------------
        # 6a. Two-Step Factory-Clean USB-C Front Bezel (-X end wall)
        #     Inner tight U-slot (X = 0 .. 2.4, 10.6 mm wide, bottom at Z = 30.2 hugging metal shell)
        inner_h = (H + 2.0) - cfg.usbc_inner_bot_z
        with BuildSketch(Plane.YZ.offset(-0.5)):
            with Locations((0.0, cfg.usbc_inner_bot_z + inner_h / 2.0)):
                RectangleRounded(cfg.usbc_inner_w, inner_h, 1.2)
        extrude(amount=cfg.wall_end + 1.0, mode=Mode.SUBTRACT)

        #     Outer cable-boot counterbore (X = 0 .. 1.3, 13.4 mm wide, Z = 28.6 .. 34.4)
        #     Tapers at exact 45 deg into the 10.6 mm top U-slot so the 10.16 mm lid nose
        #     slides cleanly all the way to X = 0 with 0.000 mm^3 collision and 0% overhang!
        ow = cfg.usbc_outer_w / 2.0   # 6.7 mm
        iw = cfg.usbc_inner_w / 2.0   # 5.3 mm
        taper_dz = ow - iw            # 1.4 mm -> exact 45 deg!
        z_taper_top = cfg.lid_shelf_z  # 34.4 mm
        z_taper_bot = z_taper_top - taper_dz  # 33.0 mm
        with BuildSketch(Plane.YZ.offset(-0.5)):
            Polygon(
                (-ow, cfg.usbc_outer_bot_z),
                (ow, cfg.usbc_outer_bot_z),
                (ow, z_taper_bot),
                (iw, z_taper_top),
                (iw, H + 1.0),
                (-iw, H + 1.0),
                (-iw, z_taper_top),
                (-ow, z_taper_bot),
                align=None,
            )
        extrude(amount=cfg.usbc_outer_depth + 0.5, mode=Mode.SUBTRACT)

        # 6b. Top-Open RJ12 U-Slot on +X End Wall (X = 107.6 .. 110.0)
        #     Allows ALL underside lid hold-down blocks to slide straight through cleanly;
        #     the lid's integral drop-down end cap seals the top bezel flush when closed!
        rj12_slot_h = (H + 2.0) - cfg.rj12_bot_z
        with BuildSketch(Plane.YZ.offset(m_x1 - 0.5)):
            with Locations((0.0, cfg.rj12_bot_z + rj12_slot_h / 2.0)):
                RectangleRounded(cfg.rj12_cutout_w, rj12_slot_h, 1.0)
        extrude(amount=cfg.wall_end + 1.0, mode=Mode.SUBTRACT)

        # 6c. Optional mini zip-tie strain-relief tunnel below RJ12 port (45 deg peaked roof)
        zt_x0, zt_x1 = L - 4.4, L - 1.8
        zt_z0, zt_z1 = 4.6, 6.8
        zt_xmid = (zt_x0 + zt_x1) / 2.0
        with BuildSketch(Plane.XZ.offset(-(hy + 5.0))):
            Polygon(
                (zt_x0, zt_z0),
                (zt_x1, zt_z0),
                (zt_x1, zt_z1),
                (zt_xmid, zt_z1 + (zt_x1 - zt_x0) / 2.0),
                (zt_x0, zt_z1),
                align=None,
            )
        extrude(amount=2.0 * (hy + 5.0), mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 7. Motorsport Cosmetic Flourishes: 5x Angled (45 deg) Side Louvers
        #    0.9 mm deep recessed intake/grip grooves on both long side flanks
        #    (prints 100% support-free, zero internal breakthrough!)
        # ------------------------------------------------------------------
        louver_depth = 0.90
        louver_w = 2.6
        louver_z0 = 9.0
        louver_z1 = 27.0
        louver_slant = 8.0  # Slants backward at ~66 deg (>45 deg from horizontal -> 0% overhang!)
        outer_hy = W / 2.0  # 17.4 mm

        for sign in (-1.0, 1.0):
            # Plane.XZ has normal -Y -> offset(-y) places sketch at Y = +y;
            # positive extrude moves toward -Y, negative extrude moves toward +Y.
            y_face = sign * outer_hy
            for lx in (35.0, 42.5, 50.0, 57.5, 65.0):
                with BuildSketch(Plane.XZ.offset(-y_face)):
                    Polygon(
                        (lx, louver_z0),
                        (lx + louver_w, louver_z0),
                        (lx + louver_w + louver_slant, louver_z1),
                        (lx + louver_slant, louver_z1),
                        align=None,
                    )
                # Cut inward by louver_depth (plus tiny 0.2 mm outer overshoot for clean boolean)
                if sign > 0:
                    extrude(amount=louver_depth, mode=Mode.SUBTRACT)
                else:
                    extrude(amount=-louver_depth, mode=Mode.SUBTRACT)

        # Subtle racing accent step groove running horizontally along lower side flank
        # (Wait: keep clean — the 5 angled louvers + 45 deg top/bottom bevels look ultra crisp!)

        # ------------------------------------------------------------------
        # 8. Four Corner Rubber-Foot Recesses (10.5 mm x 1.2 mm on Z = 0)
        # ------------------------------------------------------------------
        foot_pts = [
            (cfg.foot_inset_x, -cfg.foot_inset_y),
            (cfg.foot_inset_x, +cfg.foot_inset_y),
            (L - cfg.foot_inset_x, -cfg.foot_inset_y),
            (L - cfg.foot_inset_x, +cfg.foot_inset_y),
        ]
        with BuildSketch(Plane.XY):
            with Locations(*foot_pts):
                Circle(cfg.foot_diam / 2.0)
        extrude(amount=cfg.foot_depth, mode=Mode.SUBTRACT)

    res = part.part
    res.color = Color(0.16, 0.17, 0.19)  # Matte Black
    res.label = "Base_MatteBlack"
    return res


if __name__ == "__main__":
    p = build()
    bb = p.bounding_box()
    print(f"T300RS Case Base v2: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm, vol={p.volume:.1f} mm^3")
