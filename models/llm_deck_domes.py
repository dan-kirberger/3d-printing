"""
LLM Deck (Concept B) — 2x Fluted Fresnel Alarm Domes
====================================================================
Parametric build123d model for the Bambu Lab X2D (Bambu PETG Translucent Clear
or White PLA, 0% supports, prints flat on Z = 0).

Key Features:
  - Prints a ready-to-use pair (Left = "Needs You", Right = "Done") on one plate
  - Drop in + twist ~35 deg clockwise to lock (v3.2): three bed-level tabs turn under a
    ledge in the top deck and click past small nubs; twist back to remove
  - Bottom Ø24.0 mm plug skirt (0.20 mm radial clearance inside the
    Body's Ø24.4 mm top-deck apertures) flaring at exact 45 deg (0% supports!)
    into a sleek Ø28.0 mm stepped industrial collar seated on the top deck
  - 16 crisp vertical Fresnel flutes around the Ø23.6 mm translucent barrel scatter
    light from the 2x WS2812B LEDs underneath for an authentic alarm-bulb glow
  - Thin 1.2 mm hollow dome shell with smooth hemispherical interior crown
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
    CenterArc,
    Circle,
    Color,
    Compound,
    Line,
    Location,
    Locations,
    Mode,
    Plane,
    Polygon,
    extrude,
    make_face,
    revolve,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.llm_deck import CFG, LlmDeckConfig, ring_sector


def build_single_dome(cfg: LlmDeckConfig = CFG):
    """
    Build one Fluted Fresnel Alarm Dome centered at (X=0, Y=0) with bottom of
    the plug skirt resting flat on Z = 0.

    Z profile:
      Z = 0.0 .. 1.2  : 3x twist-lock tabs (Ø26.4 mm)
      Z = 0.0 .. 2.8  : Ø24.0 mm plug skirt (inserts into top deck)
      Z = 2.8 .. 4.8  : 45 deg flared transition to Ø28.0 mm stepped flange (0% overhang!)
      Z = 4.8 .. 6.6  : Ø28.0 mm stepped outer collar (seats visibly above top deck)
      Z = 6.6 .. 16.4 : Ø23.6 mm cylindrical fluted barrel (16 vertical Fresnel ribs)
      Z = 16.4 .. 25.0: Smooth rounded hemispherical dome cap (total visible height ~22.2 mm)
    """
    plug_r = (cfg.dome_hole_d - 2.0 * cfg.dome_plug_clear) / 2.0  # 12.0 mm (Ø24.0)
    flange_r = cfg.dome_flange_d / 2.0                            # 14.0 mm (Ø28.0)
    barrel_r = cfg.dome_outer_d / 2.0                             # 11.8 mm (Ø23.6)
    wall = cfg.dome_wall_t                                        # 1.2 mm

    z_plug_top = 2.8
    z_flare_top = z_plug_top + (flange_r - plug_r)                # 4.8 mm (exact 45 deg!)
    z_collar_top = z_flare_top + 1.8                              # 6.6 mm
    z_cyl_top = 15.2                                              # Smooth cylinder height
    # True tangent hemispherical dome cap (radius = barrel_r = 11.8 mm -> z_top = 27.0 mm, ~24.2 mm visible)
    # Wait: slightly lower z_cyl_top = 13.6 so total height = 25.4 mm (~22.6 mm visible above top deck!)
    z_cyl_top = 13.6
    z_top = z_cyl_top + barrel_r                                  # 25.4 mm total (~22.6 mm visible)

    inner_r = barrel_r - wall                                     # 10.6 mm
    inner_crown_r = 2.2                                           # Tiny Ø4.4 mm self-bridging crown
    inner_top = z_top - wall - 0.6                                # 23.6 mm
    # 45 deg self-supporting inner conical taper starts at:
    z_inner_taper_start = inner_top - (inner_r - inner_crown_r)   # 15.2 mm (exact 45 deg!)

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Outer Revolved Convex Industrial Beacon Shell (Plane.XZ -> revolve Z)
        #    CenterArc from 0 deg to 90 deg is mathematically tangent to barrel
        #    and meets Z-axis cleanly at 90 deg (100% watertight!).
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XZ):
            with BuildLine():
                Line((0.0, 0.0), (plug_r, 0.0))
                Line((plug_r, 0.0), (plug_r, z_plug_top))
                Line((plug_r, z_plug_top), (flange_r, z_flare_top))
                Line((flange_r, z_flare_top), (flange_r, z_collar_top))
                Line((flange_r, z_collar_top), (barrel_r, z_collar_top))
                Line((barrel_r, z_collar_top), (barrel_r, z_cyl_top))
                # Stop arc at 86 deg (~0.8 mm apex flat) so revolve has zero pole singularity!
                arc = CenterArc((0.0, z_cyl_top), barrel_r, 0.0, 86.0)
                apex_pt = arc @ 1.0
                Line(apex_pt, (0.0, apex_pt.Y))
                Line((0.0, apex_pt.Y), (0.0, 0.0))
            make_face()
        revolve(axis=Axis.Z)

        # ------------------------------------------------------------------
        # 2. 16x Crisp Vertical Fresnel Flutes Around Barrel
        #    Centers embedded inside barrel_r - 0.35 mm for clean OCCT boolean union
        # ------------------------------------------------------------------
        flute_ring_r = barrel_r - 0.35
        flute_pts = [
            (
                flute_ring_r * math.cos(2.0 * math.pi * i / cfg.dome_flutes),
                flute_ring_r * math.sin(2.0 * math.pi * i / cfg.dome_flutes),
            )
            for i in range(cfg.dome_flutes)
        ]
        with BuildSketch(Plane.XY.offset(z_collar_top - 0.2)):
            with Locations(*flute_pts):
                Circle(cfg.dome_flute_r + 0.15)
        extrude(amount=(z_cyl_top - z_collar_top) + 0.2)

        # ------------------------------------------------------------------
        # 3. Hollow Translucent Interior (45 deg self-supporting inner crown!)
        #    Zero interior supports, zero drooping bridges, clean glowing wall.
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XZ):
            with BuildLine():
                Line((0.0, -0.5), (inner_r, -0.5))
                Line((inner_r, -0.5), (inner_r, z_inner_taper_start))
                Line((inner_r, z_inner_taper_start), (inner_crown_r, inner_top))
                Line((inner_crown_r, inner_top), (0.0, inner_top))
                Line((0.0, inner_top), (0.0, -0.5))
            make_face()
        revolve(axis=Axis.Z, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 4. Twist-Lock Tabs (flat on the bed, shown in the LOCKED orientation)
        # ------------------------------------------------------------------
        half = cfg.dome_tab_half_deg
        with BuildSketch(Plane.XY):
            for a in cfg.dome_tab_angles:
                Polygon(*ring_sector(plug_r - 0.6, cfg.dome_tab_r, a - half, a + half), align=None)
        extrude(amount=cfg.dome_tab_h)

    dome = part.part
    bb = dome.bounding_box()
    dome = dome.move(Location((0.0, 0.0, -bb.min.Z)))
    dome.color = Color(0xE8EEF2)
    return dome


def build(cfg: LlmDeckConfig = CFG):
    """Build a print-ready pair (2x) of Translucent Fluted Alarm Domes on Z = 0."""
    left_dome = build_single_dome(cfg).move(Location((-18.0, 0.0, 0.0)))
    left_dome.color = Color(0xF5B971)  # Warm amber tint preview
    left_dome.label = "dome_needs_you"

    right_dome = build_single_dome(cfg).move(Location((18.0, 0.0, 0.0)))
    right_dome.color = Color(0x7FE3A8)  # Emerald green tint preview
    right_dome.label = "dome_done"

    return Compound(label="llm_deck_domes", children=[left_dome, right_dome])
