"""
Dayton Desk Alarm Beacon (Concept B v3.1) — Flat-Printed Front Faceplate
========================================================================
Parametric build123d model for the Bambu Lab X2D (Matte Black or Matte White
PLA/PETG, 0% supports, prints FACE-DOWN flat on Z = 0).

v3.1 Upgrades (verified against official Adafruit STEP models & snap-fit simulator):
  - Keeps 100% real-world verified PID 938 OLED pins (30.48 x 27.94 mm) & viewing
    window (31.4 x 17.0 mm, +1.5 mm offset) updated for the real 2.00 mm display
    glass thickness verified from adafruit_938.step.
  - Removes brittle Z-printed vertical snap teeth (flagged by models/lib/snap_fit.py
    at >100 N / Z-layer delamination risk) in favor of clean snug 4-corner cradles:
      * OLED seats positively on its 4 verified corner alignment pins
      * Encoder seats snugly in its 4-corner anti-rotation cradle and is locked
        rock-solidly from behind by the Base Sled's 4-corner Encoder Buttress!
  - Docks cleanly onto the front of the Base Sled wide-open on your desk so both
    50 mm STEMMA QT cables stay plugged in the entire time!
"""

from __future__ import annotations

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
    Rectangle,
    RectangleRounded,
    chamfer,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.dayton_beacon import CFG, DaytonBeaconConfig


def build(cfg: DaytonBeaconConfig = CFG):
    """
    Build the v3.1 Front Faceplate in print orientation (front visible face
    at Z = 0, rear PCB cradles extending upward in +Z, 0% supports).
    """
    fp_w = cfg.fp_width - 2.0 * cfg.slide_clear  # 121.6 mm
    fp_h = cfg.fp_height - 0.3                   # 38.57 mm
    ft = cfg.fp_thick                            # 3.0 mm

    oled_x = cfg.oled_u                          # -14.0 mm
    oled_pcb_y = 0.0
    oled_win_y = -cfg.oled_win_v_offset          # -1.5 mm (+1.5 mm UP assembled)

    enc_x = cfg.enc_u                            # +37.5 mm
    enc_y = oled_win_y                           # Dead-level with OLED screen!

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Base Faceplate Slab (Z = 0 .. ft, front visible face at Z = 0)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY):
            Rectangle(fp_w, fp_h)
        extrude(amount=ft)

        # ------------------------------------------------------------------
        # 2. Verified OLED Viewing Window (31.4 x 17.0 mm) + 45 deg Front Chamfer
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY.offset(-0.5)):
            with Locations((oled_x, oled_win_y)):
                RectangleRounded(cfg.oled_win_w, cfg.oled_win_h, 1.2)
        extrude(amount=ft + 1.0, mode=Mode.SUBTRACT)

        win_front_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z) < 1e-3
            and abs(e.bounding_box().max.Z) < 1e-3
            and e.bounding_box().min.X > oled_x - cfg.oled_win_w / 2.0 - 1.0
            and e.bounding_box().max.X < oled_x + cfg.oled_win_w / 2.0 + 1.0
            and e.bounding_box().min.Y > oled_win_y - cfg.oled_win_h / 2.0 - 1.0
            and e.bounding_box().max.Y < oled_win_y + cfg.oled_win_h / 2.0 + 1.0
        ]
        chamfer(win_front_edges, length=1.1)

        # Optional 0.8 mm rear amber-film pocket behind OLED window
        with BuildSketch(Plane.XY.offset(ft - cfg.oled_film_pocket_t)):
            with Locations((oled_x, oled_win_y)):
                Rectangle(cfg.oled_win_w + 3.0, cfg.oled_win_h + 3.0)
        extrude(amount=cfg.oled_film_pocket_t + 0.5, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 3. Rotary Encoder M7 Bushing Bore (Ø7.5 mm) + Clean 45 deg Bevel
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY.offset(-0.5)):
            with Locations((enc_x, enc_y)):
                Circle(cfg.enc_bushing_d / 2.0)
        extrude(amount=ft + 1.0, mode=Mode.SUBTRACT)

        enc_front_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z) < 1e-3
            and abs(e.bounding_box().max.Z) < 1e-3
            and e.bounding_box().min.X > enc_x - cfg.enc_bushing_d
            and e.bounding_box().max.X < enc_x + cfg.enc_bushing_d
        ]
        chamfer(enc_front_edges, length=0.6)

        # ------------------------------------------------------------------
        # 4. Rear OLED (PID 938) Snug 4-Pin Cradle
        #    Verified 35.6 x 33.0 mm PCB + 30.48 x 27.94 mm corner pins +
        #    verified 2.00 mm glass thickness (PCB sits Z = ft + 2.0 .. ft + 3.57).
        #    Open left/right for STEMMA QT cables!
        # ------------------------------------------------------------------
        pcb_w = cfg.oled_pcb_w + 2.0 * cfg.pcb_clear  # 36.2 mm
        pcb_h = cfg.oled_pcb_h + 2.0 * cfg.pcb_clear  # 33.6 mm
        wall = 1.5
        cradle_h = cfg.oled_glass_t + cfg.oled_pcb_t + 1.2  # 4.8 mm

        # Continuous top & bottom perimeter walls
        for sy in (-1.0, 1.0):
            rail_y = oled_pcb_y + sy * (pcb_h / 2.0 + wall / 2.0)
            with BuildSketch(Plane.XY.offset(ft)):
                with Locations((oled_x, rail_y)):
                    Rectangle(pcb_w + 2.0 * wall, wall)
            extrude(amount=cradle_h)

        # Corner side cheek tabs (leave middle 20 mm wide open for STEMMA QT!)
        tab_h = 6.0
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        oled_x + sx * (pcb_w / 2.0 + wall / 2.0),
                        oled_pcb_y + sy * (pcb_h / 2.0 - tab_h / 2.0),
                    )):
                        Rectangle(wall, tab_h)
                extrude(amount=cradle_h)

        # 4x Verified Ø2.1 mm corner alignment pins (30.48 x 27.94 mm, taller for 2.0 mm glass!)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        oled_x + sx * (cfg.oled_hole_dx / 2.0),
                        oled_pcb_y + sy * (cfg.oled_hole_dy / 2.0),
                    )):
                        Circle(1.05)
                extrude(amount=4.6)

        # ------------------------------------------------------------------
        # 5. Rear Rotary Encoder (PID 5880) Snug Anti-Rotation Cradle
        #    PEC11 body = 6.5 mm -> PCB sits Z = ft + 6.5 .. ft + 8.07 mm!
        #    Backed solidly on all 4 bare PCB corners by the Base Sled's Buttress!
        # ------------------------------------------------------------------
        ew = cfg.enc_pcb_w + 2.0 * 0.25               # 26.1 mm snug slip fit
        eh = cfg.enc_pcb_h + 2.0 * 0.25               # 25.8 mm snug slip fit
        enc_wall_h = cfg.enc_body_h + cfg.enc_pcb_t + 0.8  # 8.9 mm

        # Continuous top & bottom perimeter walls
        for sy in (-1.0, 1.0):
            ey = enc_y + sy * (eh / 2.0 + wall / 2.0)
            with BuildSketch(Plane.XY.offset(ft)):
                with Locations((enc_x, ey)):
                    Rectangle(ew + 2.0 * wall, wall)
            extrude(amount=enc_wall_h)

        # 4x corner anti-rotation cheek brackets (leave middle 14 mm open for STEMMA QT)
        etab_h = 5.5
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        enc_x + sx * (ew / 2.0 + wall / 2.0),
                        enc_y + sy * (eh / 2.0 - etab_h / 2.0),
                    )):
                        Rectangle(wall, etab_h)
                extrude(amount=enc_wall_h)

        # 4x internal seating ledges (Z = ft .. ft + 6.5) supporting PCB corners cleanly
        boss_s = 3.2
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        enc_x + sx * (ew / 2.0 - boss_s / 2.0),
                        enc_y + sy * (eh / 2.0 - boss_s / 2.0),
                    )):
                        Rectangle(boss_s, boss_s)
                extrude(amount=cfg.enc_body_h)

    result = part.part
    bb = result.bounding_box()
    result = result.move(Location((0.0, 0.0, -bb.min.Z)))
    result.color = Color(0x454A54)
    result.label = "dayton_beacon_faceplate"
    return result
