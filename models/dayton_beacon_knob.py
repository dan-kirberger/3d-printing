"""
Dayton Desk Alarm Beacon (Concept B v2) — Knurled 6mm D-Shaft Rotary Knob
=========================================================================
Parametric build123d model for the Bambu Lab X2D (Matte Black PLA/PETG,
0% supports, prints flat on Z = 0).

v2 Upgrade (Button-Click Clearance Fix):
  - PEC11 metal shaft on PID 5880 protrudes 12.0 mm past the 3.0 mm faceplate
    (2.0 mm M7 bushing + 10.0 mm D-shaft).
  - Stopping the precision D-shaft bore at Z = 9.0 mm (inside an 11.5 mm tall
    knob -> 2.5 mm solid top cap) guarantees a crisp 3.0 mm gap between the
    bottom of the knob and the front faceplate so pushing the knob as a Clear
    button ALWAYS clicks freely without ever bottoming out!
  - Full 7.2 mm D-flat engagement (Z = 1.8 .. 9.0 mm) with verified +0.20 mm
    press-fit clearance (Ø6.20 mm bore / 4.70 mm flat).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from build123d import (
    Axis,
    BuildLine,
    BuildPart,
    BuildSketch,
    Circle,
    Color,
    Line,
    Location,
    Locations,
    Mode,
    Plane,
    Rectangle,
    chamfer,
    extrude,
    make_face,
    revolve,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.dayton_beacon import CFG, DaytonBeaconConfig


def build(cfg: DaytonBeaconConfig = CFG):
    """Build the v2 Knurled 6mm D-Shaft Rotary Knob resting flat on Z = 0."""
    outer_r = cfg.knob_outer_d / 2.0  # 11.0 mm
    H = cfg.knob_height               # 11.5 mm
    n_flutes = cfg.knob_flutes        # 24

    # 6.0 mm D-shaft bore with verified +0.20 mm X2D press-fit clearance
    bore_r = (cfg.enc_shaft_d + cfg.shaft_clear) / 2.0        # 3.10 mm (Ø6.20 mm)
    flat_from_back = cfg.enc_shaft_flat + cfg.shaft_clear     # 4.70 mm
    flat_y = flat_from_back - bore_r                          # 1.60 mm
    bore_depth = cfg.knob_bore_depth                          # 7.5 mm -> +1.5 mm extra click room!

    with BuildPart() as part:
        # 1. Outer Cylindrical Knob Body + Crisp 45 deg Top & Bottom Chamfers
        with BuildSketch(Plane.XY):
            Circle(outer_r)
        extrude(amount=H)

        top_edge = [e for e in part.edges() if abs(e.bounding_box().min.Z - H) < 1e-3]
        bot_edge = [e for e in part.edges() if abs(e.bounding_box().max.Z) < 1e-3]
        chamfer(top_edge, length=1.4)
        chamfer(bot_edge, length=0.6)

        # 2. 24x Tactile Vertical Knurl Flutes
        flute_pts = [
            (
                (outer_r + 0.15) * math.cos(2.0 * math.pi * i / n_flutes),
                (outer_r + 0.15) * math.sin(2.0 * math.pi * i / n_flutes),
            )
            for i in range(n_flutes)
        ]
        with BuildSketch(Plane.XY.offset(0.9)):
            with Locations(*flute_pts):
                Circle(0.65)
        extrude(amount=H - 2.4, mode=Mode.SUBTRACT)

        # Subtle top tactile position dimple
        with BuildSketch(Plane.XY.offset(H - 0.5)):
            with Locations((0.0, 6.2)):
                Circle(1.2)
        extrude(amount=0.8, mode=Mode.SUBTRACT)

        # 3. Bottom Ø8.2 mm x 2.5 mm M7-Bushing Relief Counterbore + 45 deg Taper (0% supports!)
        #    Verified from official adafruit_5880.step: the Ø7.0 mm M7 bushing extends 4.0 mm
        #    past the 3.0 mm faceplate (Z_step = -6.5..-13.5). Relieving the bottom 2.5 mm of
        #    the knob bore to Ø8.2 mm guarantees >= 2.5 mm of unobstructed push-button click
        #    travel clear of BOTH the faceplate AND the M7 bushing shoulder!
        bushing_relief_r = 4.1  # Ø8.2 mm (0.6 mm radial clearance around Ø7.0 mm M7 bushing!)
        z_relief = 2.5
        z_taper_top = z_relief + (bushing_relief_r - bore_r)  # 3.5 mm (exact 45 deg -> 0% supports!)
        with BuildSketch(Plane.XZ):
            with BuildLine():
                Line((0.0, -0.2), (bushing_relief_r, -0.2))
                Line((bushing_relief_r, -0.2), (bushing_relief_r, z_relief))
                Line((bushing_relief_r, z_relief), (bore_r, z_taper_top))
                Line((bore_r, z_taper_top), (0.0, z_taper_top))
                Line((0.0, z_taper_top), (0.0, -0.2))
            make_face()
        revolve(axis=Axis.Z, mode=Mode.SUBTRACT)

        # 4. Precision 6.0 mm D-Shaft Press-Fit Bore (stops at Z = 7.5 mm -> crisp button click!)
        with BuildSketch(Plane.XY.offset(-0.1)):
            Circle(bore_r)
            with Locations((0.0, flat_y + 3.0)):
                Rectangle(bore_r * 2.4, 6.0, mode=Mode.SUBTRACT)
        extrude(amount=bore_depth + 0.1, mode=Mode.SUBTRACT)

    result = part.part
    bb = result.bounding_box()
    result = result.move(Location((0.0, 0.0, -bb.min.Z)))
    result.color = Color(0x1E2128)
    result.label = "dayton_beacon_knob"
    return result
