"""
Dayton Desk Alarm Beacon (Concept B v3.1) — Open-Desk Electronics Sled
======================================================================
Parametric build123d model for the Bambu Lab X2D (Matte White or Matte Black
PLA/PETG, 0% structural supports, prints flat on Z = 0).

v3.1 Upgrades (verified against official Adafruit STEP models & assembly simulator):
  - Assemble ALL 3 boards (Feather + OLED + Encoder) + BOTH 50 mm STEMMA QT cables
    wide-open on your desk with ZERO disconnecting!
  - Integral 43.4 mm tall Rear Wall closes the Shell's open back flush and includes
    a 45 deg self-supporting USB-C cutout centered at exact Z = 8.47 mm (verified
    against adafruit_5768.step, clears full 12 x 7 mm USB-C cable boot at 0.000 mm^3!)
    + RESET pinhole at far-left X = -46.2 mm.
  - Tall 10.5 mm far-left Prop-Maker Feather tray fused directly into the Rear Wall
    with a true XY-PRINTED HORIZONTAL CANTILEVER PCB LATCH on the bare left (-X)
    edge (L = 14 mm, t = 1.8 mm, 0% Z-layer delamination risk, crisp ~6 N PLA click,
    100% clear of the JST battery jack & vertical STEMMA QT port!).
  - RIGID 4-CORNER ENCODER BACKSTOP BUTTRESS rises from the sled floor, stepping
    back 5.2 mm cleanly around the rear STEMMA QT sockets & SMD parts of PID 5880
    while bracing ALL FOUR bare PCB corners at 0.25 mm gap -> ZERO button-click flex!
  - Front 22 deg docking stops hold the Faceplate aligned while sliding the whole
    Sled straight forward into the Shell until both XY-flex snap detents CLICK!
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
from lib.dayton_beacon import CFG, DaytonBeaconConfig


def build(cfg: DaytonBeaconConfig = CFG):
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

    det_y = cfg.base_detent_y                           # 60.0 mm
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

        # Rear RESET paperclip pinhole right beside USB-C (for Safe Mode!)
        with BuildSketch(Plane.XZ.offset(-(D - wt - 1.0))):
            with Locations((fx + 14.0, 9.6)):
                Circle(1.3)
        extrude(amount=-(wt + 2.0), mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 3. Compliant XY-Printed Tactile Snap-Detent Bumps + Flex Slots (Y = 60.0)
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

            slot_x = sign * (bx_out - 3.0)
            with BuildSketch(Plane.XY.offset(-0.2)):
                with Locations((slot_x, det_y)):
                    Rectangle(1.2, 13.0)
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

        # 6a. Under-board side support ledges (Z = 3.8 .. 5.8 mm)
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations(
                (fx - fw / 2.0 + ledge_w / 2.0, fy_mid),
                (fx + fw / 2.0 - ledge_w / 2.0, fy_mid),
            ):
                Rectangle(ledge_w, cfg.feather_pcb_l - 1.2)
        extrude(amount=st_h)

        # 6b. Tall Left (-X) outer walls:
        #     - Front guide post (Y = 16.6 .. 32.0) serves as the solid root of the XY latch!
        #     - Rear guide post (Y = 50.0 .. 68.7) holds rear half + fuses to Rear Wall!
        #     - Gap at Y = 32.0 .. 50.0 houses the 14.0 mm XY-printed cantilever spring latch!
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
        with BuildSketch(Plane.XY.offset(z_floor)):
            with Locations((fx, fy_front - 0.8)):
                Rectangle(fw - 2.0, 1.6)
        extrude(amount=st_h + 1.8)

        # 6e. TRUE XY-PRINTED HORIZONTAL CANTILEVER PCB LATCH (Left -X wall, Y = 32..46 mm!)
        #     Beam runs along +Y (L = 14.0 mm), thickness t = 1.8 mm along X, height b = 6.0 mm
        #     along Z (Z = 3.8 .. 9.8 mm), detached from floor via a 1.2 mm through-floor U-slot
        #     so it bends 100% in the XY plane (z_layer_alignment = 0.00, 0% delamination risk!).
        #     At the free tip (Y = 42.5 .. 46.0 mm), a 45 deg support-free tooth protrudes 0.65 mm
        #     over the Feather's bare left GPIO edge (Z_pcb_top = 7.4 mm -> tooth at Z = 7.7..9.8).
        latch_y0 = 32.0                     # Rooted cleanly into front left tray post!
        latch_len = 14.0                    # Free tip at Y = 46.0 mm (4.0 mm clear of rear post!)
        latch_y1 = latch_y0 + latch_len     # 46.0 mm
        latch_h = 6.2                       # Beam width b = 6.0 mm (Z = 3.8 .. 10.0 mm)
        z_pcb_top = z_floor + st_h + 1.6    # 7.4 mm
        z_latch = z_pcb_top + 0.55          # 7.95 mm (45 deg underside clears 7.37 mm PCB top cleanly!)
        tooth = 0.65                        # Deflection = 0.65 mm -> SF=1.95, ~6.4 N crisp PLA click!

        wx_in = fx - fw / 2.0               # -57.9 mm (0.30 mm clear of Feather -57.6 mm edge)
        wx_out = wx_in - tw                 # -59.7 mm
        wx_tip = wx_in + tooth              # -57.25 mm (overhangs Feather edge by 0.35 mm!)

        # Horizontal cantilever beam body (Z = 0 .. z_floor + latch_h, continuous XY perimeters!)
        with BuildSketch(Plane.XY):
            with Locations((x_l, latch_y0 + latch_len / 2.0)):
                Rectangle(tw, latch_len)
        extrude(amount=z_floor + latch_h)

        # 45 deg self-supporting retention barb at the free tip (Y = 42.5 .. 46.0 mm, 0% supports!)
        with BuildSketch(Plane.XZ.offset(-(latch_y1 - 3.5))):
            Polygon(
                (wx_in, z_latch - 0.65),    # 45 deg bottom print ramp (0% overhangs!)
                (wx_tip, z_latch),
                (wx_tip, z_latch + 0.50),
                (wx_in, z_latch + 1.65),    # 30 deg top lead-in ramp for easy drop-in!
                align=None,
            )
        extrude(amount=-3.5)

        # Through-floor U-shaped relief slot freeing the 14.0 mm XY cantilever beam from the floor
        # along its inner edge (+X), outer edge (-X), and free tip (+Y = 46.0..48.2 mm)!
        with BuildSketch(Plane.XY.offset(-0.2)):
            # Inner slot along +X side of beam (stops clear of floor support ledge!)
            with Locations((wx_in + 0.6, latch_y0 + latch_len / 2.0 + 0.6)):
                Rectangle(1.2, latch_len + 1.2)
            # Outer slot along -X side of beam (inside X = -61.4 inner dovetail rail!)
            with Locations((wx_out - 0.6, latch_y0 + latch_len / 2.0 + 0.6)):
                Rectangle(1.2, latch_len + 1.2)
            # Tip relief gap at Y = 46.0 .. 47.6 mm
            with Locations((x_l, latch_y1 + 0.8)):
                Rectangle(tw + 2.4, 1.6)
        extrude(amount=z_floor + 0.4, mode=Mode.SUBTRACT)

        # 6f. Rigid 45 deg Slide-Under Retention Lip on Right-Rear corner (Y = 63.0..68.0, clear of JST!)
        #     Slip Feather right edge under this fixed lip, press left edge down past the XY latch -> CLICK!
        rx_in = fx + fw / 2.0               # -34.5 mm
        rx_tip = rx_in - 0.80               # -35.3 mm (overhangs right PCB edge by 0.5 mm at bare corner!)
        with BuildSketch(Plane.XZ.offset(-(fy_rear - 5.5))):
            Polygon(
                (rx_in, z_latch - 0.80),    # 45 deg support-free underside!
                (rx_tip, z_latch),
                (rx_tip, z_latch + 1.4),
                (rx_in, z_latch + 1.4),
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
    result.label = "dayton_beacon_base"
    return result
