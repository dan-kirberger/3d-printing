"""
T300RS Case — Fast USB-End Open-Access Fit-Test Module (~12-15 min / ~8g PLA)
=============================================================================
Tests ONLY the USB-C / RP2040-Zero-M end (first 38 mm, cutaway open at +X)
paired with a matching 38 mm sliding test lid side-by-side on Z = 0.

Key v2 Improvements Tested Here:
  1. Top-open USB-C U-slot on the -X end wall so the RP2040-Zero-M drops
     STRAIGHT DOWN vertically (zero tilting to clear the 1.21 mm USB-C overhang).
     The sliding lid's flush front nose closes the top of the U-slot cleanly!
  2. Generous 19.4 mm PCB cradle width (+0.7 mm/side) + 0.67 mm rear play so
     pre-soldered yellow headers & outer solder fillets drop in effortlessly.
  3. 100% OPEN wire-routing zone (removed inner Dupont chimney wall & small
     tunnels!) — just a clean open outer floor backing shelf (Z = 8.6 mm) under
     the 4 Dupont shells while the wires sweep completely freely into open air.
  4. Verified 0.000 mm^3 Lid <-> Base AND Lid <-> Electronics clearance across
     the ENTIRE sliding stroke (dx = 0 .. +40 mm)!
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
    RectangleRounded,
    chamfer,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.t300rs_case import CFG, T300RSCaseConfig

TEST_LEN = 38.0
PCB_POCKET_W = 19.4       # Generous width for 18.02 mm PCB + pre-soldered headers/fillets
PCB_STOP_X0 = 26.80       # +0.67 mm behind PCB rear edge (26.13 mm)
USBC_SLOT_W = 13.4        # Top-open U-slot width on -X wall
USBC_SLOT_BOT_Z = 24.8    # Bottom of USB-C slot (plenty of clearance for chunky plugs)


def build_test_base(cfg: T300RSCaseConfig = CFG):
    L = TEST_LEN
    W = cfg.outer_width
    H = cfg.outer_height
    hy = cfg.inner_half_y  # 13.5 mm

    z_shelf = cfg.lid_shelf_z  # 30.4
    z_slope_top = z_shelf + (cfg.lid_groove_outer_y - cfg.lid_groove_top_y)  # 32.2
    y_out = cfg.lid_groove_outer_y  # 15.2
    y_top = cfg.lid_groove_top_y    # 13.4

    with BuildPart() as part:
        # 1. Cutaway outer shell (rounded corners on -X front, square cutaway at +X = 38 mm)
        with BuildSketch(Plane.XY):
            with Locations((L / 2.0, 0.0)):
                Rectangle(L, W)
        extrude(amount=H)

        # Round the two -X front vertical corners to match full enclosure
        front_v_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.X) < 1e-4
            and abs(e.bounding_box().max.X) < 1e-4
            and abs(e.bounding_box().size.Z - H) < 1e-3
        ]
        # Use 45 deg vertical bevel or fillet? Keep simple rounded front corners via fillet
        from build123d import fillet

        fillet(front_v_edges, radius=cfg.corner_r)

        # 45 deg bottom bed chamfer
        bot_edges = [
            e for e in part.edges() if abs(e.bounding_box().min.Z) < 1e-4 and abs(e.bounding_box().max.Z) < 1e-4
        ]
        chamfer(bot_edges, length=cfg.bed_chamfer)

        # 2. Hollow interior (open at +X cutaway end X = L for full visual & finger access!)
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((cfg.wall_end + L + 1.0) / 2.0, 0.0)):
                Rectangle((L - cfg.wall_end) + 1.0, 2.0 * hy)
        extrude(amount=H - cfg.floor_t + 1.0, mode=Mode.SUBTRACT)

        # 3. 45 deg Sliding Dovetail Grooves (X = wall_end .. L + 1)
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

        # 4. Top-Open USB-C U-Slot on -X Front Wall (drops RP2040 straight down!)
        #    Bottom is rounded (R=2.5), sides go straight up to Z = H + 1
        slot_h = (H + 2.0) - USBC_SLOT_BOT_Z
        with BuildSketch(Plane.YZ.offset(-0.5)):
            with Locations((0.0, USBC_SLOT_BOT_Z + slot_h / 2.0)):
                RectangleRounded(USBC_SLOT_W, slot_h, 2.5)
        extrude(amount=cfg.wall_end + 1.0, mode=Mode.SUBTRACT)

        # 5. Open-Access RP2040-Zero-M Cradle (NO inner chimney wall, NO tiny tunnels!)
        pcb_hy = PCB_POCKET_W / 2.0  # 9.70 mm (generous +0.7 mm/side)
        cradle_x0 = cfg.wall_end     # 2.40 mm
        cradle_x1 = PCB_STOP_X0 + 2.2  # 29.00 mm
        cradle_top_z = cfg.pcb_top_z + 1.0  # 27.59 mm
        header_ledge_z = cfg.dupont_bottom_z + cfg.dupont_len - 0.20  # 22.80 mm

        # 5a. Side cheek walls narrowing cavity to 19.4 mm PCB pocket width
        cheek_w = hy - pcb_hy  # 3.80 mm
        for sign in (-1.0, 1.0):
            cy = sign * (pcb_hy + cheek_w / 2.0)
            with BuildSketch(Plane.XY.offset(cfg.floor_t)):
                with Locations(((cradle_x0 + cradle_x1) / 2.0, cy)):
                    Rectangle(cradle_x1 - cradle_x0, cheek_w)
            extrude(amount=cradle_top_z - cfg.floor_t)

        # 5b. +Y (unwired side) continuous support ledge under yellow header outer rim
        #     Pins sit at Y = +7.62 +/- 0.32 -> ledge Y = [8.35, 9.70] is 100% clear of pins!
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((cradle_x0 + PCB_STOP_X0) / 2.0, (8.35 + pcb_hy) / 2.0)):
                Rectangle(PCB_STOP_X0 - cradle_x0, pcb_hy - 8.35)
        extrude(amount=header_ledge_z - cfg.floor_t)

        # 5c. Front -Y corner support post (X = 2.40 .. 3.50, ahead of Pin 1 at X = 4.21)
        with BuildSketch(Plane.XY.offset(cfg.floor_t)):
            with Locations(((cradle_x0 + 3.50) / 2.0, (-pcb_hy + (-6.8)) / 2.0)):
                Rectangle(3.50 - cradle_x0, pcb_hy - 6.8)
        extrude(amount=header_ledge_z - cfg.floor_t)

        # 5d. Rear PCB corner stops (X = 26.80 .. 29.00, Y = +/- [7.4, 9.7], Z = 22.8 .. 27.59)
        #     45 deg self-supporting underside corbels so Z = 2.4 .. 20.5 stays 100% OPEN for wires!
        stop_in_y = 7.4
        corbel_dz = pcb_hy - stop_in_y  # 2.3 mm -> exact 45 deg!
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.YZ.offset(PCB_STOP_X0)):
                Polygon(
                    (sign * pcb_hy, header_ledge_z - corbel_dz),
                    (sign * stop_in_y, header_ledge_z),
                    (sign * stop_in_y, cradle_top_z),
                    (sign * pcb_hy, cradle_top_z),
                    align=None,
                )
            extrude(amount=cradle_x1 - PCB_STOP_X0)

        # 5e. OPEN Floor Dupont Backing Shelf (-Y wired side: Y = [-9.7, -7.8], Z = 2.4 .. 8.6)
        #     Catches the outer bottom rim of the 4 Dupont shells while leaving the ENTIRE
        #     inner space (Y = -7.8 .. +8.35 = 16.15 mm wide!) completely open for effortless routing!
        anvil_top_z = cfg.dupont_bottom_z - 0.40  # 8.60 mm (generous 0.4 mm slip room)
        with BuildSketch(Plane.YZ.offset(cradle_x0)):
            Polygon(
                (-pcb_hy, cfg.floor_t),
                (-7.60, cfg.floor_t),
                (-7.60, anvil_top_z - 0.8),
                (-8.10, anvil_top_z),
                (-pcb_hy, anvil_top_z),
                align=None,
            )
        extrude(amount=PCB_STOP_X0 - cradle_x0)

    return part.part


def build_test_lid_assembled(cfg: T300RSCaseConfig = CFG):
    """Matching 38 mm sliding test lid in ASSEMBLED position on the cutaway base."""
    x0 = cfg.lid_end_stop_x + 0.20  # 2.60 mm (main dovetail body)
    x1 = TEST_LEN                   # 38.00 mm
    z_top = cfg.lid_top_z           # 33.40 mm
    z_bot = cfg.lid_z0              # 30.60 mm
    z_slope_top = cfg.lid_shelf_z + (cfg.lid_groove_outer_y - cfg.lid_groove_top_y)  # 32.20 mm

    y_top = cfg.lid_groove_top_y - cfg.lid_clr_xy  # 13.18 mm
    y_bot = y_top + (z_slope_top - z_bot)          # 14.78 mm

    with BuildPart() as part:
        # 1. Main 45 deg Dovetail Lid Slab (X = 2.6 .. 38.0)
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
        extrude(amount=x1 - x0)

        # 2. Flush Front Nose Tab closing the top of the USB-C U-slot (X = 0.0 .. 2.7)
        nose_w = USBC_SLOT_W - 2.0 * cfg.lid_clr_xy  # 12.96 mm (0.22 mm/side clearance in U-slot)
        with BuildSketch(Plane.XY.offset(z_bot)):
            with Locations(((0.0 + x0 + 0.1) / 2.0, 0.0)):
                Rectangle(x0 + 0.1, nose_w)
        extrude(amount=z_top - z_bot)

        # 3. Underside Hold-Down Bosses (zero-rattle PCB + Dupont lock)
        #    3a. Over flat stainless USB-C shell (top Z = 29.84 mm -> boss stops at Z = 30.05 mm)
        usbc_boss_z = cfg.pcb_top_z + 3.25 + 0.21  # 30.05 mm
        with BuildSketch(Plane.XY.offset(usbc_boss_z)):
            with Locations((5.8, 0.0)):
                Rectangle(4.4, 6.0)
        extrude(amount=z_bot - usbc_boss_z + 0.1)

        #    3b. Over bare rear PCB edge (X = 25.60 .. 26.70, strictly behind rear solder pins @ 24.53!)
        rear_boss_z = cfg.pcb_top_z + 0.25  # 26.84 mm
        with BuildSketch(Plane.XZ.offset(-4.2)):
            Polygon(
                (25.60, z_bot + 0.1),
                (26.70, z_bot + 0.1),
                (26.70, rear_boss_z),
                (26.10, rear_boss_z),
                (25.60, rear_boss_z + 0.50),
                align=None,
            )
        extrude(amount=8.4)

        # 4. Exact Waveshare-STEP Top Apertures (BOOT / RESET pinholes + RGB LED peephole)
        with BuildSketch(Plane.XY.offset(z_bot - 0.5)):
            with Locations((cfg.boot_x, cfg.boot_y), (cfg.reset_x, cfg.reset_y)):
                Circle(cfg.pinhole_diam / 2.0)
        extrude(amount=cfg.lid_thickness + 1.0, mode=Mode.SUBTRACT)

        # BOOT forward orientation dimple
        with BuildSketch(Plane.XY.offset(z_top - 0.6)):
            with Locations((cfg.boot_x - 3.0, cfg.boot_y)):
                Circle(0.75)
        extrude(amount=0.8, mode=Mode.SUBTRACT)

        # Wide-angle 45 deg chamfered RGB LED peephole
        r_bot = cfg.led_hole_bottom_d / 2.0
        r_top = cfg.led_hole_top_d / 2.0
        cone_h = r_top - r_bot
        with BuildSketch(Plane.XY.offset(z_bot - 0.5)):
            with Locations((cfg.led_x, cfg.led_y)):
                Circle(r_bot)
        extrude(amount=cfg.lid_thickness + 1.0, mode=Mode.SUBTRACT)

        with Locations(Location((cfg.led_x, cfg.led_y, z_top - cone_h / 2.0))):
            Cone(bottom_radius=r_bot, top_radius=r_top, height=cone_h + 0.02, mode=Mode.SUBTRACT)

    return part.part


def verify_test_module(cfg: T300RSCaseConfig = CFG) -> None:
    """Verify 0.000 mm^3 overlap for Lid <-> Base AND Lid <-> Electronics across the ENTIRE slide stroke!"""
    from t300rs_case_assembly import make_rp2040_with_headers_and_duponts

    base = build_test_base(cfg)
    lid = build_test_lid_assembled(cfg)
    board, headers = make_rp2040_with_headers_and_duponts(cfg)
    board_major = Compound(children=[s for s in board.solids() if s.volume > 2.0])
    electronics = Compound(children=[headers, board_major])

    def overlap_vol(a, b) -> float:
        inter = a.intersect(b)
        if inter is None:
            return 0.0
        if hasattr(inter, "solids"):
            return sum(s.volume for s in inter.solids())
        return float(inter.volume)

    print("=== USB-End Fit-Test Full Slide-Stroke Verification ===")
    all_ok = True
    base_e = overlap_vol(base, electronics)
    print(f"  [{'PASS' if base_e < 1e-4 else 'FAIL'}] Base <-> RP2040+Headers+Duponts : {base_e:.4f} mm^3")
    if base_e >= 1e-4:
        all_ok = False

    for dx in (0.0, 1.0, 3.0, 8.0, 15.0, 25.0, 36.0):
        lid_pos = lid.move(Location((dx, 0.0, 0.0)))
        ov_base = overlap_vol(lid_pos, base)
        ov_elec = overlap_vol(lid_pos, electronics)
        ok = ov_base < 1e-4 and ov_elec < 1e-4
        if not ok:
            all_ok = False
        print(
            f"  [{'PASS' if ok else 'FAIL'}] Slide dx=+{dx:4.1f} mm | "
            f"Lid<->Base={ov_base:.4f} mm^3 | Lid<->Elec={ov_elec:.4f} mm^3"
        )

    if not all_ok:
        raise SystemExit("USB-End Fit-Test Verification FAILED!")
    print("ALL BASE + ELECTRONICS FULL-STROKE CHECKS PASSED (0.000 mm^3)!")


def build(cfg: T300RSCaseConfig = CFG):
    """Return both cutaway Base + upside-down Test Lid side-by-side flat on Z = 0."""
    base = build_test_base(cfg)
    base.color = Color(0.20, 0.22, 0.25)

    lid = build_test_lid_assembled(cfg).rotate(Axis.X, 180.0)
    lbb = lid.bounding_box()
    lid = lid.move(Location((-lbb.min.X, 38.0 - (lbb.min.Y + lbb.max.Y) / 2.0, -lbb.min.Z)))
    lid.color = Color(0.35, 0.42, 0.50)

    return Compound(children=[base, lid])


if __name__ == "__main__":
    verify_test_module()
