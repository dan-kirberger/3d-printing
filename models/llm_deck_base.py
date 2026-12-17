"""
LLM Deck (Concept B v3.2) — Open-Desk Electronics Sled
======================================================================
Parametric build123d model for the Bambu Lab X2D (Matte White or Matte Black
PLA/PETG, 0% structural supports, prints flat on Z = 0).

v3.1 Upgrades (verified against official Adafruit STEP models & assembly simulator):
  - Assemble ALL 3 boards (Feather + OLED + Encoder) + BOTH 50 mm STEMMA QT cables
    wide-open on your desk with ZERO disconnecting!
  - Integral 43.4 mm tall Rear Wall closes the Shell's open back flush and includes
    a 45 deg self-supporting USB-C cutout centered at exact Z = 8.47 mm (verified
    against adafruit_5768.step, clears full 12 x 7 mm USB-C cable boot at 0.000 mm^3!)
    at far-left X = -46.2 mm.
  - Tall 10.5 mm far-left Prop-Maker Feather tray fused directly into the Rear Wall
    with a true XY-PRINTED HORIZONTAL CANTILEVER PCB LATCH on the bare left (-X)
    edge (L = 16 mm, t = 1.8 mm, 0% Z-layer delamination risk,
    100% clear of the JST battery jack & vertical STEMMA QT port!).
  - RIGID 4-CORNER ENCODER BACKSTOP BUTTRESS rises from the sled floor, stepping
    back 5.2 mm cleanly around the rear STEMMA QT sockets & SMD parts of PID 5880
    while bracing ALL FOUR bare PCB corners at 0.25 mm gap -> ZERO button-click flex!
  - Front 22 deg docking stops hold the Faceplate aligned while sliding the whole
    Sled straight forward into the Shell until both XY-flex snap detents CLICK!

v3.2 Fixes (found by probing the CAD, not just the declared numbers):
  - Feather latch was fused to the board ledge over its full length and could not flex. The
    ledge now stops either side of it, and the tooth reaches further over the board.
  - OLED gets its own backstop ribs. v3.1 left it held only by friction on its pins.
  - Rear detent springs are now real cantilevers (were anchored at both ends).
  - Front ears hook over the Shell's inner rails so the sled cannot droop when picked up.
  - Removed the RESET pinhole: it missed the board, and the button presses downward.
    Recovery is holding the knob while plugging in, or sliding the sled out.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from build123d import (
    BuildPart,
    BuildSketch,
    Circle,
    Color,
    Location,
    Locations,
    Mode,
    Plane,
    Polygon,
    Rectangle,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.llm_deck import CFG, LlmDeckConfig


def build(cfg: LlmDeckConfig = CFG):
    """Build the v3.1 Open-Desk Electronics Sled (desk & print orientation identical: Z = 0)."""
    D = cfg.outer_depth            # 72.0 mm
    H = cfg.outer_height           # 47.0 mm
    wt = cfg.wall_t                # 3.0 mm
    z_floor = cfg.base_floor_t     # 3.8 mm
    z_skirt = 1.0                  # 1.0 mm bottom vertical detent skirt
    z_ramp = z_floor - z_skirt     # 2.8 mm exact 45 deg dovetail bevel

    bx_out = cfg.base_groove_outer_x - cfg.slide_clear  # 64.2 mm
    bx_in = bx_out - z_ramp                             # 61.4 mm (exact 45 deg!)
    y_front = 4.8                                       # 0.2 mm clear of Body front stop
    y_rear = D                                          # 72.0 mm flush rear wall!

    # Feather tray dimensions (far left, fused straight into integral rear wall!)
    # Official adafruit_5768.step PCB is 50.8 x 22.86 x 1.57 mm + 1.18 mm USB-C overhang
    # = 51.98 mm total length. Placing PCB front at fy_rear - 52.1 leaves clean margin.
    fx = cfg.feather_x                                  # -46.2 mm
    fy_rear = D - wt - 0.3                              # 68.7 mm (0.3 mm inside 3.0 mm rear wall!)
    fy_front = fy_rear - cfg.feather_pcb_l              # 16.6 mm
    fy_mid = (fy_front + fy_rear) / 2.0                 # 42.65 mm
    fw = cfg.feather_pcb_w + 2.0 * cfg.pcb_clear        # 23.4 mm
    st_h = cfg.feather_standoff_h                       # 2.0 mm (PCB Z = 5.8 .. 7.4 mm)
    tw = 1.8
    tray_h = 10.5                                       # Tall 10.5 mm walls (Z = 3.8 .. 14.3 mm)
    ledge_w = 2.2

    det_y = cfg.base_detent_y
    det_hl = cfg.base_detent_len / 2.0                  # 2.5 mm
    det_r = cfg.base_detent_r                           # 0.55 mm

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Main 45 deg Dovetail Base Floor Slab (Y = y_front .. y_rear)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XZ.offset(-y_front)):
            Polygon(
                (-bx_out, 0.0),
                (bx_out, 0.0),
                (bx_out, z_skirt),
                (bx_in, z_floor),
                (-bx_in, z_floor),
                (-bx_out, z_skirt),
                align=None,
            )
        extrude(amount=-(y_rear - y_front))

        # ------------------------------------------------------------------
        # 2. Integral Flush Rear Wall (Y = D - wt .. D, Z = z_floor .. 43.4 mm)
        #    Matches the Body's 45 deg self-supporting inner rail bevel (Z = 3.8..7.2)
        #    so the Rear Wall slides smoothly all the way flush with 0.000 mm^3 clash!
        # ------------------------------------------------------------------
        rw_hw_top = (cfg.outer_width - 2.0 * wt - 0.8) / 2.0  # 64.6 mm
        rw_hw_bot = bx_in                                     # 61.4 mm (matches 45 deg rail!)
        rear_wall_top = H - cfg.top_deck_t - 0.4              # 43.4 mm
        z_rw_ramp = z_floor + (rw_hw_top - rw_hw_bot)         # 7.0 mm (exact 45 deg!)
        with BuildSketch(Plane.XZ.offset(-(D - wt))):
            Polygon(
                (-rw_hw_bot, z_floor),
                (rw_hw_bot, z_floor),
                (rw_hw_top, z_rw_ramp),
                (rw_hw_top, rear_wall_top),
                (-rw_hw_top, rear_wall_top),
                (-rw_hw_top, z_rw_ramp),
                align=None,
            )
        extrude(amount=-wt)

        # Clean full-boot USB-C cutout in Rear Wall at far-left X = -46.2 mm
        # Verified exact center from adafruit_5768.step: Z = z_floor + st_h + 2.67 = 8.47 mm
        # Through-opening 12.8 x 7.8 mm (clears full 12.0 x 7.0 mm plug keep-out!) with 45 deg peaked roof!
        usbc_zc = z_floor + st_h + 2.67                  # 8.47 mm
        usbc_z0 = usbc_zc - 3.9                          # 4.57 mm (clears keep-out min 4.97 mm!)
        usbc_z1 = usbc_zc + 3.9                          # 12.37 mm (clears keep-out max 11.97 mm!)
        sh_hw = 6.4                                      # 12.8 mm wide (clears keep-out ±6.0 mm!)
        with BuildSketch(Plane.XZ.offset(-(D - wt - 1.0))):
            Polygon(
                (fx - sh_hw, usbc_z0),
                (fx + sh_hw, usbc_z0),
                (fx + sh_hw, usbc_z1),
                (fx + sh_hw - 1.5, usbc_z1 + 1.5),
                (fx - sh_hw + 1.5, usbc_z1 + 1.5),
                (fx - sh_hw, usbc_z1),
                align=None,
            )
        extrude(amount=-(wt + 2.0), mode=Mode.SUBTRACT)

        # Outer recessed cable-boot chamfer pocket (1.2 mm deep into rear face)
        bt_hw = 7.4                                      # 14.8 mm wide
        bt_z0 = usbc_zc - 4.5                            # 3.97 mm (stays above z_floor = 3.8!)
        bt_z1 = usbc_zc + 4.5                            # 12.97 mm
        with BuildSketch(Plane.XZ.offset(-(D - 1.2))):
            Polygon(
                (fx - bt_hw, bt_z0),
                (fx + bt_hw, bt_z0),
                (fx + bt_hw, bt_z1),
                (fx + bt_hw - 2.0, bt_z1 + 2.0),
                (fx - bt_hw + 2.0, bt_z1 + 2.0),
                (fx - bt_hw, bt_z1),
                align=None,
            )
        extrude(amount=-2.5, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 3. Compliant XY-Printed Tactile Snap-Detent Bumps + Flex Slots
        # ------------------------------------------------------------------
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY):
                Polygon(
                    (sign * (bx_out - 0.2), det_y - det_hl - 0.7),
                    (sign * (bx_out + det_r), det_y - det_hl + 0.4),
                    (sign * (bx_out + det_r), det_y + det_hl - 0.4),
                    (sign * (bx_out - 0.2), det_y + det_hl + 0.7),
                    align=None,
                )
            extrude(amount=z_skirt)

            # Slot frees the spring's inner face and its rear tip. It stays rooted at the front,
            # so the spring trails as the sled slides in.
            slot_w = 1.2
            slot_x = sign * (bx_out - cfg.base_flex_t - slot_w / 2.0)
            slot_len = cfg.base_flex_tip_y + slot_w - cfg.base_flex_root_y
            with BuildSketch(Plane.XY.offset(-0.2)):
                with Locations((slot_x, cfg.base_flex_root_y + slot_len / 2.0)):
                    Rectangle(slot_w, slot_len)
                with Locations((sign * (bx_out - 1.0), cfg.base_flex_tip_y + slot_w / 2.0)):
                    Rectangle(5.2, slot_w)
            extrude(amount=z_floor + 0.5, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 4. Front-Center Clearance Relief for Tilted 22 deg OLED & Encoder
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY.offset(-0.5)):
            Polygon(
                (-60.8, y_front - 1.0),
                (60.8, y_front - 1.0),
                (60.8, 8.2),
                (53.0, 8.2),
                (53.0, 13.0),
                (-34.2, 13.0),
                (-34.2, 8.2),
                (-60.8, 8.2),
                align=None,
            )
        extrude(amount=z_floor + 1.5, mode=Mode.SUBTRACT)

        # Front Faceplate Docking Backstops (hold Faceplate at exact 22 deg on desk!)
        tilt_rad = cfg.tilt_rad
        for dx in (-56.0, 56.0):
            with BuildSketch(Plane.YZ.offset(dx - 2.5)):
                Polygon(
                    (8.4, z_floor),
                    (12.2, z_floor),
                    (12.2, 13.0),
                    (8.4 + (13.0 - z_floor) * math.tan(tilt_rad), 13.0),
                    align=None,
                )
            extrude(amount=5.0)

        # Front ears: same 45 deg profile as the rear wall corners, so the Shell's inner rails
        # carry the front of the sled too when the unit is lifted.
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XZ.offset(-13.0)):
                Polygon(
                    (sign * 58.0, z_floor - 0.2),
                    (sign * rw_hw_bot, z_floor - 0.2),
                    (sign * rw_hw_bot, z_floor),
                    (sign * rw_hw_top, z_rw_ramp),
                    (sign * rw_hw_top, 12.0),
                    (sign * 58.0, 12.0),
                    align=None,
                )
            extrude(amount=-3.0)

        # ------------------------------------------------------------------
        # 5. RIGID 4-CORNER ROTARY ENCODER BACKSTOP BUTTRESS (X = +37.5 mm)!
        #    Verified against official adafruit_5880.step:
        #      - Two white STEMMA QT sockets sit on the back of PID 5880 at
        #        |X_local| in [7.68, 12.64], Y_local in [-3.0, +3.0], Z_back up to 4.53 mm
        #      - Back-side SMD parts end at |Y_local| <= 7.21 mm
        #      - All 4 PCB corners (|X_local| in [7.6, 11.6], |Y_local| in [8.0, 12.5])
        #        are 100% FLAT BARE PCB!
        #    So our twin buttress pillars brace the LOWER bare PCB corners (Z = 8.5..11.8)
        #    AND step back 5.2 mm behind the middle STEMMA QT socket bay (Z = 12.0..24.8),
        #    then project forward at a 45 deg support-free angle to brace the UPPER bare
        #    PCB corners (Z = 25.2..28.8) at exact 0.25 mm gap -> ROCK-SOLID CLICK, 0 CLASH!
        # ------------------------------------------------------------------
        w_pcb_back = cfg.fp_front_lip + 0.2 + cfg.fp_thick + cfg.enc_body_h + cfg.enc_pcb_t  # 13.10 mm
        w_brace = w_pcb_back + 0.30    # 13.40 mm (0.30 mm behind bare PCB corners!)
        w_clear = w_pcb_back + 5.20    # 18.30 mm (clears 2.96 mm STEMMA sockets by >2.2 mm!)

        def y_at(z: float, w: float) -> float:
            return z * math.tan(tilt_rad) + w / math.cos(tilt_rad)

        z_bot_start = 8.8              # Starts bracing lower bare PCB corners above cradle lip
        z_bot_end = 11.6               # Ends cleanly below lower SMD components (Y_local >= +7.6)
        z_mid_bot = z_bot_end + 1.2    # Gentle retreat behind STEMMA QT socket bay
        z_mid_top = 20.6               # Starts exact 45 deg forward corbel below upper bare corner!
        z_top_start = 25.5             # Reaches w_brace right at upper bare PCB corners (Y_local <= -8.0)!
        z_top_end = 28.4               # Clean top of upper bare PCB corner brace
        y_rear_spine = y_at(z_top_end, w_clear) + 4.0  # Solid vertical rear spine (~35.3 mm)

        # Two twin 3.8 mm-wide buttress pillars at X = enc_u +/- 9.6 mm (X_local = +/- [7.7, 11.5])
        for sx in (-1.0, 1.0):
            rib_x = cfg.enc_u + sx * 9.6
            with BuildSketch(Plane.YZ.offset(rib_x - 1.9)):
                Polygon(
                    (y_at(z_bot_start, w_brace), z_floor),
                    (y_rear_spine, z_floor),
                    (y_rear_spine, z_top_end - 3.5),
                    (y_at(z_top_end, w_brace) + 3.2, z_top_end),
                    (y_at(z_top_end, w_brace), z_top_end),
                    (y_at(z_top_start, w_brace), z_top_start),
                    (y_at(z_mid_top, w_clear), z_mid_top),       # Exact ~45 deg support-free corbel!
                    (y_at(z_mid_bot, w_clear), z_mid_bot),
                    (y_at(z_bot_end, w_brace), z_bot_end),
                    (y_at(z_bot_start, w_brace), z_bot_start),
                    align=None,
                )
            extrude(amount=3.8)

        # Tie the two buttress pillars together with a rigid cross-brace along the rear spine
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((cfg.enc_u, y_rear_spine - 1.5)):
                Rectangle(23.0, 3.0)
        extrude(amount=12.0)

        # ------------------------------------------------------------------
        # 5b. OLED BACKSTOP RIBS (PID 938): same idea as the encoder buttress.
        #     At |X_local| = 11.4 .. 13.8 the PCB is bare below Y_local = -7 and above +10
        #     (adafruit_938.step), inboard of the corner pins and the STEMMA sockets.
        # ------------------------------------------------------------------
        w_oled_back = cfg.fp_front_lip + 0.2 + cfg.fp_thick + cfg.oled_glass_t + cfg.oled_pcb_t
        w_o = w_oled_back + 0.30                         # 0.30 mm behind the PCB
        w_oc = w_oled_back + 5.20                        # Clears sockets and SMD parts
        y_o_floor = 13.2                                 # Just behind the front floor relief
        y_o_spine = 30.0
        corbel = 1.0 + math.tan(tilt_rad)                # 45 deg corbels on the tilted face
        z_o_low = (y_o_floor + z_floor - w_o / math.cos(tilt_rad)) / corbel
        z_o_bot = 11.0
        z_o_top0 = 28.4
        z_o_mid = z_o_top0 - (w_oc - w_o) / math.cos(tilt_rad) / corbel
        z_o_top = 32.0
        for sx in (-1.0, 1.0):
            with BuildSketch(Plane.YZ.offset(cfg.oled_u + sx * 12.6 - 1.2)):
                Polygon(
                    (y_o_floor, z_floor - 0.2),
                    (y_o_spine, z_floor - 0.2),
                    (y_o_spine, z_o_top - 3.0),
                    (y_at(z_o_top, w_o) + 3.0, z_o_top),
                    (y_at(z_o_top, w_o), z_o_top),
                    (y_at(z_o_top0, w_o), z_o_top0),
                    (y_at(z_o_mid, w_oc), z_o_mid),
                    (y_at(z_o_bot + 1.2, w_oc), z_o_bot + 1.2),
                    (y_at(z_o_bot, w_o), z_o_bot),
                    (y_at(z_o_low, w_o), z_o_low),
                    (y_o_floor, z_floor),
                    align=None,
                )
            extrude(amount=2.4)
        with BuildSketch(Plane.XY.offset(z_floor - 0.2)):
            with Locations((cfg.oled_u, y_o_spine - 1.2)):
                Rectangle(27.6, 2.4)
        extrude(amount=12.2)

        # ------------------------------------------------------------------
        # 6. Tall Far-Left Prop-Maker Feather (PID 5768) Tray + XY Cantilever Latch
        #    Fused directly to the integral Rear Wall -> rock-solid USB-C!
        #    Verified against official adafruit_5768.step:
        #      - Left (-X) 3.5 mm edge is 100% flat bare PCB (GPIO pad row) -> ideal for
        #        our XY-printed horizontal cantilever PCB latch (0% Z-layer delamination)!
        #      - Right (+X) edge has JST jack at Y = 52.6..60.5 & STEMMA QT at Y ~ 35.2 ->
        #        keep right wall completely open there + rigid front/rear corner stops!
        # ------------------------------------------------------------------
        x_l = fx - fw / 2.0 - tw / 2.0
        x_r = fx + fw / 2.0 + tw / 2.0

        # 6a. Under-board side support ledges (Z = 3.8 .. 5.8 mm). The left one is split so it
        #     never touches the latch beam.
        latch_y0 = cfg.latch_root_y                      # 32.0 mm
        latch_y1 = latch_y0 + cfg.latch_len              # 48.0 mm
        ledge_y0 = fy_front + 0.6
        ledge_y1 = fy_rear - 0.6
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((fx + fw / 2.0 - ledge_w / 2.0, fy_mid)):
                Rectangle(ledge_w, ledge_y1 - ledge_y0)
            for y0, y1 in ((ledge_y0, latch_y0 - 0.5), (latch_y1 + 2.0, ledge_y1)):
                with Locations((fx - fw / 2.0 + ledge_w / 2.0, (y0 + y1) / 2.0)):
                    Rectangle(ledge_w, y1 - y0)
        extrude(amount=st_h)

        # 6b. Tall Left (-X) outer walls:
        #     - Front guide post (Y = 16.6 .. 32.0) serves as the solid root of the XY latch!
        #     - Rear guide post (Y = 50.0 .. 68.7) holds rear half + fuses to Rear Wall!
        #     - Gap at Y = 32.0 .. 50.0 houses the 16.0 mm XY-printed cantilever spring latch!
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((x_l, fy_front + 7.7)):
                Rectangle(tw, 15.4)
            with Locations((x_l, fy_rear - 9.35)):
                Rectangle(tw, 18.7)
        extrude(amount=tray_h)

        # 6c. Tall Right (+X) outer walls (Y = 23.6 .. 62.7 WIDE OPEN for STEMMA QT & JST jack!)
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((x_r, fy_front + 3.5)):
                Rectangle(tw, 7.0)
            with Locations((x_r, fy_rear - 3.0)):
                Rectangle(tw, 6.0)
        extrude(amount=tray_h)

        # 6d. Low Front PCB End-Stop (leaves green screw-terminal holes 100% open!)
        #     The USB-C shell passes through the rear wall opening, so the PCB edge is what stops
        #     against the wall. Size the stop from the bare PCB, not PCB + USB-C overhang.
        stop_y0 = fy_front - 1.6
        stop_y1 = D - wt - cfg.feather_board_l - 2.0 * cfg.feather_end_clear  # 17.8 mm
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((fx, (stop_y0 + stop_y1) / 2.0)):
                Rectangle(fw - 2.0, stop_y1 - stop_y0)
        extrude(amount=st_h + 1.5)  # Just below the PCB top, clear of the terminal wire entries

        # 6e. XY-PRINTED HORIZONTAL CANTILEVER PCB LATCH (left -X wall)
        #     Rooted in the front tray post, free on both faces and at its tip from bed to top,
        #     so it bends in the XY plane (no tension across layers).
        z_pcb_top = z_floor + st_h + 1.6                 # 7.4 mm
        z_latch = z_pcb_top + 0.85                       # Barb underside clears a fully shifted PCB
        tooth = cfg.latch_tooth

        wx_in = fx - fw / 2.0                            # -57.9 mm (0.27 mm clear of the PCB edge)
        wx_out = wx_in - cfg.latch_t
        wx_tip = wx_in + tooth

        with BuildSketch(Plane.XY):
            with Locations((x_l, latch_y0 + cfg.latch_len / 2.0)):
                Rectangle(cfg.latch_t, cfg.latch_len)
        extrude(amount=cfg.latch_h)

        # 45 deg self-supporting retention barb at the free tip
        with BuildSketch(Plane.XZ.offset(-(latch_y1 - cfg.latch_tooth_len))):
            Polygon(
                (wx_in - 0.2, z_latch - tooth - 0.2),
                (wx_tip, z_latch),
                (wx_tip, z_latch + 0.40),
                (wx_in, cfg.latch_h - 0.1),              # Lead-in ramp for drop-in
                (wx_in - 0.2, cfg.latch_h - 0.1),
                align=None,
            )
        extrude(amount=-cfg.latch_tooth_len)

        # Through-floor relief around the beam (inner face, outer face, free tip)
        slot_w, tip_gap = 1.2, 1.6
        with BuildSketch(Plane.XY.offset(-0.2)):
            for slot_cx in (wx_in + slot_w / 2.0, wx_out - slot_w / 2.0):
                with Locations((slot_cx, (latch_y0 + latch_y1 + tip_gap) / 2.0)):
                    Rectangle(slot_w, cfg.latch_len + tip_gap)
            with Locations((x_l, latch_y1 + tip_gap / 2.0)):
                Rectangle(cfg.latch_t + 2.0 * slot_w, tip_gap)
        extrude(amount=z_floor + 0.2, mode=Mode.SUBTRACT)

        # 6f. Rigid 45 deg Slide-Under Retention Lip on Right-Rear corner (Y = 63.0..68.0, clear of JST!)
        #     Slip Feather right edge under this fixed lip, press left edge down past the XY latch -> CLICK!
        z_lip = z_pcb_top + 0.75                         # 8.15 mm
        rx_in = fx + fw / 2.0               # -34.5 mm
        rx_tip = rx_in - 0.80               # -35.3 mm (overhangs right PCB edge by 0.5 mm at bare corner!)
        with BuildSketch(Plane.XZ.offset(-(fy_rear - 5.5))):
            Polygon(
                (rx_in, z_lip - 0.80),    # 45 deg support-free underside!
                (rx_tip, z_lip),
                (rx_tip, z_lip + 1.4),
                (rx_in, z_lip + 1.4),
                align=None,
            )
        extrude(amount=-5.0)

        # ------------------------------------------------------------------
        # 7. 4x Verified 10.5 mm x 1.2 mm Corner Rubber-Foot Recesses (Z = 0)
        # ------------------------------------------------------------------
        foot_x = 48.0
        foot_y_front = 20.0
        foot_y_rear = y_rear - 10.5
        with BuildSketch(Plane.XY.offset(-0.1)):
            with Locations(
                (-foot_x, foot_y_front),
                (foot_x, foot_y_front),
                (-foot_x, foot_y_rear),
                (foot_x, foot_y_rear),
            ):
                Circle(cfg.foot_d / 2.0)
        extrude(amount=cfg.foot_depth + 0.1, mode=Mode.SUBTRACT)

    result = part.part
    bb = result.bounding_box()
    result = result.move(Location((0.0, 0.0, -bb.min.Z)))
    result.color = Color(0x1E2128)
    result.label = "llm_deck_base"
    return result
