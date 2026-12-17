"""
Dayton Desk Alarm Beacon — Fast OLED Fit-Test Coupon (~2.5 g, ~8 min)
=====================================================================
Minimal cutaway of ONLY the 1.3" STEMMA QT OLED (Adafruit PID 938) window and
rear mounting cradle, importing all dimensions directly from models/lib/dayton_beacon.py.

Purpose:
  1. Verify all 4x Ø2.1 mm alignment pins drop cleanly into PID 938's STEMMA QT
     mounting holes (30.48 x 27.94 mm / 1.20" x 1.10").
  2. Verify the 35.6 x 33.0 mm PCB seats flush inside the cradle walls with
     STEMMA QT cables plugged into both sides.
  3. Power on the OLED while seated in this coupon to confirm all 128x64 pixels
     sit dead-center inside the chamfered viewing window before re-printing the
     full faceplate!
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
    ft = cfg.fp_thick                              # 3.0 mm
    pcb_w = cfg.oled_pcb_w + 2.0 * cfg.pcb_clear   # 36.2 mm
    pcb_h = cfg.oled_pcb_h + 2.0 * cfg.pcb_clear   # 33.6 mm
    wall = 1.5
    cradle_h = 4.6

    # Coupon slab matches the exact faceplate height (40.4 mm) and compact 43 mm width
    coupon_w = pcb_w + 2.0 * wall + 3.8            # 43.0 mm
    coupon_h = cfg.fp_height - 0.3                 # 40.39 mm
    win_y = -cfg.oled_win_v_offset                 # -1.5 mm in print frame (+1.5 mm UP when assembled)

    with BuildPart() as part:
        # 1. Base coupon slab (front visible face on Z = 0)
        with BuildSketch(Plane.XY):
            Rectangle(coupon_w, coupon_h)
        extrude(amount=ft)

        # 2. Exact OLED viewing window + 45 deg front bezel chamfer
        with BuildSketch(Plane.XY.offset(-0.5)):
            with Locations((0.0, win_y)):
                RectangleRounded(cfg.oled_win_w, cfg.oled_win_h, 1.2)
        extrude(amount=ft + 1.0, mode=Mode.SUBTRACT)

        win_front_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z) < 1e-3
            and abs(e.bounding_box().max.Z) < 1e-3
            and e.bounding_box().min.X > -cfg.oled_win_w / 2.0 - 1.0
            and e.bounding_box().max.X < cfg.oled_win_w / 2.0 + 1.0
            and e.bounding_box().min.Y > win_y - cfg.oled_win_h / 2.0 - 1.0
            and e.bounding_box().max.Y < win_y + cfg.oled_win_h / 2.0 + 1.0
        ]
        chamfer(win_front_edges, length=1.1)

        # 3. Optional 0.8 mm rear amber-film recess
        with BuildSketch(Plane.XY.offset(ft - cfg.oled_film_pocket_t)):
            with Locations((0.0, win_y)):
                Rectangle(cfg.oled_win_w + 3.0, cfg.oled_win_h + 3.0)
        extrude(amount=cfg.oled_film_pocket_t + 0.5, mode=Mode.SUBTRACT)

        # 4. Exact rear PCB cradle rails (open left/right for STEMMA QT cables!)
        with BuildSketch(Plane.XY.offset(ft)):
            with Locations(
                (0.0, -pcb_h / 2.0 - wall / 2.0),
                (0.0, pcb_h / 2.0 + wall / 2.0),
            ):
                Rectangle(pcb_w + 2.0 * wall, wall)
        extrude(amount=cradle_h)

        tab_h = 6.0
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        sx * (pcb_w / 2.0 + wall / 2.0),
                        sy * (pcb_h / 2.0 - tab_h / 2.0),
                    )):
                        Rectangle(wall, tab_h)
                extrude(amount=cradle_h)

        # 5. Exact 4x Ø2.1 mm alignment pins at 30.48 x 27.94 mm (1.20" x 1.10")
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                with BuildSketch(Plane.XY.offset(ft)):
                    with Locations((
                        sx * (cfg.oled_hole_dx / 2.0),
                        sy * (cfg.oled_hole_dy / 2.0),
                    )):
                        Circle(1.05)
                extrude(amount=4.2)

        # Single small through-hole pip at TOP edge (Y = -coupon_h/2 + 2.0) to mark UP!
        with BuildSketch(Plane.XY.offset(-0.5)):
            with Locations((coupon_w / 2.0 - 2.5, -coupon_h / 2.0 + 2.0)):
                Circle(0.9)
        extrude(amount=ft + 1.0, mode=Mode.SUBTRACT)

    result = part.part
    bb = result.bounding_box()
    result = result.move(Location((0.0, 0.0, -bb.min.Z)))
    result.color = Color(0x454A54)
    result.label = "dayton_beacon_oled_test"
    return result
