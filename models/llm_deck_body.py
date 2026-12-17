"""
LLM Deck (Concept B v3.2) — Open-Back Slide-Over Shell
====================================================================
Parametric build123d model for the Bambu Lab X2D (Matte White or Matte Black
PLA/PETG, 0% supports, prints UPSIDE-DOWN with the Top Deck flat on Z = 0).

v3 Architecture ("Open-Desk Electronics Sled + Slide-Over Shell"):
  - Completely OPEN rear (+Y = 72.0): wire ALL 3 boards (Feather + OLED + Encoder)
    on the open Base Sled wide-open on your desk with zero cable unplugging, then
    slide the entire pre-wired Sled straight forward (+Y -> -Y) into this Shell!
  - Solid 1.8 mm sloped 22 deg Front Bezel Lip stops the Faceplate dead-flush from
    behind (cannot fall forward!).
  - 47.0 mm shell height + sleek 2.6 mm overhead LED strip guide rails give >1.0 mm
    vertical clearance so the entire pre-wired Sled glides cleanly underneath the
    7-LED WS2812B strip from rear to front!
  - Bottom 45 deg sliding dovetail grooves + 2x rear snap-detent pockets
    click-lock the Base Sled flush and close the rear wall cleanly.

v3.2:
  - Dome apertures take a drop-in + twist lock (notches, ledge, nubs, end stops). All of it
    opens toward the interior, so it stays support-free printed upside-down.
  - LED strip rails gained 45 deg retaining lips: the strip sits LEDs-up, so its adhesive
    faces away from the deck and nothing held it before. Left/right end stops are open in
    the middle so the pre-wired leads can exit.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from build123d import (
    Axis,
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
    chamfer,
    extrude,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.llm_deck import CFG, LlmDeckConfig, ring_sector


def build_assembled(cfg: LlmDeckConfig = CFG):
    """Build the v3 Open-Back Slide-Over Shell in assembled desk orientation (Z = 0 on desk)."""
    W = cfg.outer_width
    D = cfg.outer_depth
    H = cfg.outer_height       # 47.0 mm
    wt = cfg.wall_t            # 3.0 mm
    td = cfg.top_deck_t        # 3.2 mm
    y_top = cfg.front_top_y    # 18.99 mm
    tilt_rad = cfg.tilt_rad

    with BuildPart() as part:
        # ------------------------------------------------------------------
        # 1. Outer Wedge Solid (X = -W/2 .. +W/2, Y = 0 .. D, Z = 0 .. H)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.YZ):
            Polygon(
                (0.0, 0.0),
                (D, 0.0),
                (D, H),
                (y_top, H),
                align=None,
            )
        extrude(amount=W / 2.0, both=True)

        # Crisp 45 deg industrial bevels along left/right side perimeters
        side_edges = [
            e
            for e in part.edges()
            if (abs(e.bounding_box().min.X + W / 2.0) < 1e-3 and abs(e.bounding_box().max.X + W / 2.0) < 1e-3)
            or (abs(e.bounding_box().min.X - W / 2.0) < 1e-3 and abs(e.bounding_box().max.X - W / 2.0) < 1e-3)
        ]
        chamfer(side_edges, length=cfg.edge_chamfer)

        # Crisp 0.8 mm bed chamfer on top deck front/rear edges (Z = H sits on bed!)
        top_edges = [
            e
            for e in part.edges()
            if abs(e.bounding_box().min.Z - H) < 1e-3 and abs(e.bounding_box().max.Z - H) < 1e-3
        ]
        chamfer(top_edges, length=0.8)

        # ------------------------------------------------------------------
        # 2. Open-Back Hollow Interior Cavity with 45 deg Self-Supporting Inner Rails!
        #    When printed upside-down, the transition from inner side wall (X = +/-65.0)
        #    to the top of the dovetail rail (X = +/-61.6 at Z = 3.8 mm) tapers at an
        #    exact 45 deg (Z = 3.8 .. 7.2 mm) -> ZERO horizontal shelf overhangs!
        # ------------------------------------------------------------------
        front_lip_y = cfg.fp_front_lip / math.cos(tilt_rad)  # 1.94 mm along Y
        z_floor = cfg.base_floor_t                           # 3.8 mm
        z_ramp_top = z_floor + 3.4                           # 7.2 mm (exact 45 deg from 61.6 -> 65.0!)
        inner_z_top = H - td                                 # 43.80 mm
        inner_y_front_bot = z_floor * math.tan(tilt_rad) + front_lip_y
        inner_y_front_top = inner_z_top * math.tan(tilt_rad) + front_lip_y

        # 2a. Main upper cavity (Z = 7.2 .. 43.8, full width X = -65.0 .. +65.0)
        with BuildSketch(Plane.YZ):
            Polygon(
                (z_ramp_top * math.tan(tilt_rad) + front_lip_y, z_ramp_top),
                (D + 2.0, z_ramp_top),
                (D + 2.0, inner_z_top),
                (inner_y_front_top, inner_z_top),
                align=None,
            )
        extrude(amount=W / 2.0 - wt, both=True, mode=Mode.SUBTRACT)

        # 2b. Exact 45 deg tapered transition (Z = 3.8 .. 7.2, X tapers +/-61.6 -> +/-65.0)
        #     Plane.XZ at Y = front_lip_y, extrude toward +Y (amount = -(D + 2))
        gx_in_rail = cfg.base_groove_outer_x - (z_floor - 1.0)  # 61.6 mm
        with BuildSketch(Plane.XZ.offset(-inner_y_front_bot)):
            Polygon(
                (-gx_in_rail, z_floor),
                (gx_in_rail, z_floor),
                (W / 2.0 - wt, z_ramp_top + 0.1),
                (-(W / 2.0 - wt), z_ramp_top + 0.1),
                align=None,
            )
        extrude(amount=-(D - inner_y_front_bot + 2.0), mode=Mode.SUBTRACT)

        # 2c. Open lower front center (X = -61.5 .. +61.5, Z = -1..3.8) so Faceplate & Sled clear freely!
        with BuildSketch(Plane.YZ):
            Polygon(
                (front_lip_y, -1.0),
                (D + 2.0, -1.0),
                (D + 2.0, z_floor + 0.1),
                (inner_y_front_bot, z_floor + 0.1),
                align=None,
            )
        extrude(amount=gx_in_rail - 0.1, both=True, mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 3. Front Bezel Viewing Window (cut through the 1.8 mm sloped front lip,
        #    open to bottom Z = 0 -> 0% overhangs when printed upside-down!)
        #    Left/Right/Top solid bezel lips capture the Faceplate cleanly from the front!
        # ------------------------------------------------------------------
        front_plane = Plane(
            origin=(0.0, 0.0, 0.0),
            x_dir=(1.0, 0.0, 0.0),
            z_dir=(0.0, -math.cos(tilt_rad), math.sin(tilt_rad)),
        )

        open_w = cfg.fp_width - 2.0 * cfg.fp_track_depth           # 117.2 mm
        open_v_top = cfg.front_slope_len - cfg.fp_top_margin - 1.6 # 41.69 mm
        with BuildSketch(front_plane.offset(0.5)):
            with Locations((0.0, open_v_top / 2.0 - 1.5)):
                Rectangle(open_w, open_v_top + 3.0)
        extrude(amount=-(cfg.fp_front_lip + 3.0), mode=Mode.SUBTRACT)

        # ------------------------------------------------------------------
        # 4. Top Deck Circular Dome Apertures (X = +/-41.7, Y = 45.0)
        # ------------------------------------------------------------------
        with BuildSketch(Plane.XY.offset(H + 1.0)):
            with Locations((-cfg.dome_x, cfg.dome_y), (cfg.dome_x, cfg.dome_y)):
                Circle(cfg.dome_hole_d / 2.0)
        extrude(amount=-(td + 3.0), mode=Mode.SUBTRACT)

        # 4b. Dome twist-lock: entry notches (full depth) + locking pockets below the ledge.
        #     Domes turn clockwise (seen from above) by dome_twist_deg into the end stop.
        half = cfg.dome_tab_half_deg
        r_in, r_out = cfg.dome_hole_d / 2.0 - 0.6, cfg.dome_pocket_r
        z_under = H - td - 0.5
        for dx in (-cfg.dome_x, cfg.dome_x):
            for a in cfg.dome_tab_angles:
                entry = a + cfg.dome_twist_deg
                for a0, a1, z_top in (
                    (entry - half - 2.0, entry + half + 2.0, H + 1.0),
                    (a - half - 1.0, entry + half, H - cfg.dome_ledge_t),
                ):
                    with BuildSketch(Plane.XY.offset(z_under)):
                        with Locations((dx, cfg.dome_y)):
                            Polygon(*ring_sector(r_in, r_out, a0, a1), align=None)
                    extrude(amount=z_top - z_under, mode=Mode.SUBTRACT)

                # Click nub just behind the locked tab's trailing edge
                nub_a = math.radians(a + half + 3.5)
                nub_c = cfg.dome_tab_r - cfg.dome_nub_bite + cfg.dome_nub_r
                with BuildSketch(Plane.XY.offset(H - td)):
                    with Locations(
                        (dx + nub_c * math.cos(nub_a), cfg.dome_y + nub_c * math.sin(nub_a))
                    ):
                        Circle(cfg.dome_nub_r)
                extrude(amount=td - cfg.dome_ledge_t + 0.2)

        # ------------------------------------------------------------------
        # 5. Internal WS2812B Strip Guide Rails (Z = 40.4 .. 43.8 mm)
        #    Leaves >1.0 mm vertical clearance above the sliding
        #    Base+Faceplate Sled (max Z = 39.25 mm)
        # ------------------------------------------------------------------
        rail_t = 1.8
        rail_h = cfg.strip_channel_h
        rail_y_off = cfg.strip_w / 2.0 + rail_t / 2.0

        with BuildSketch(Plane.XY.offset(inner_z_top)):
            with Locations(
                (0.0, cfg.dome_y - rail_y_off),
                (0.0, cfg.dome_y + rail_y_off),
            ):
                Rectangle(54.0, rail_t)
        extrude(amount=-rail_h)

        # Outer rails. The right end has a stop; the left end is open so the strip can bend down.
        for x0, x1 in ((-cfg.strip_bend_x, -55.2), (55.2, 61.2)):
            with BuildSketch(Plane.XY.offset(inner_z_top)):
                with Locations(
                    ((x0 + x1) / 2.0, cfg.dome_y - rail_y_off),
                    ((x0 + x1) / 2.0, cfg.dome_y + rail_y_off),
                ):
                    Rectangle(x1 - x0, rail_t)
            extrude(amount=-rail_h)
        with BuildSketch(Plane.XY.offset(inner_z_top)):
            with Locations((cfg.strip_len / 2.0 + 0.9, cfg.dome_y)):
                Rectangle(1.8, cfg.strip_w + 2.0 * rail_t)
        extrude(amount=-rail_h)

        # Left wall recess beside the hanging strip tail and its leads (45 deg lower edge)
        wall_x = W / 2.0 - wt
        with BuildSketch(Plane.XZ.offset(-25.0)):
            Polygon(
                (-wall_x + 0.2, inner_z_top),
                (-wall_x - cfg.strip_recess, inner_z_top),
                (-wall_x - cfg.strip_recess, 13.0),
                (-wall_x, 13.0 - cfg.strip_recess),
                (-wall_x + 0.2, 13.0 - cfg.strip_recess),
                align=None,
            )
        extrude(amount=-41.0, mode=Mode.SUBTRACT)

        # 5b. 45 deg retaining lips under the strip (support-free upside-down)
        lip_top = inner_z_top - cfg.strip_space_t
        lip_bot = inner_z_top - rail_h
        y_wall = cfg.strip_w / 2.0 + 0.2      # 0.2 mm embedded in the rail
        y_lip = cfg.strip_w / 2.0 - cfg.strip_lip
        for x0, lip_len in ((-cfg.strip_bend_x, cfg.strip_bend_x - 55.2), (-24.0, 8.0), (16.0, 8.0), (55.2, 4.8)):
            for side in (-1.0, 1.0):
                with BuildSketch(Plane.YZ.offset(x0)):
                    Polygon(
                        (cfg.dome_y + side * y_wall, lip_top + 0.2),
                        (cfg.dome_y + side * y_lip, lip_top - cfg.strip_lip),
                        (cfg.dome_y + side * y_lip, lip_bot),
                        (cfg.dome_y + side * y_wall, lip_bot),
                        align=None,
                    )
                extrude(amount=lip_len)

        # ------------------------------------------------------------------
        # 6. Bottom 45 deg Sliding Dovetail Grooves + Rear Snap-Detent Pockets
        #    Base Sled floor = 3.8 mm (1.0 mm vertical detent skirt + 2.8 mm 45 deg ramp)
        # ------------------------------------------------------------------
        z_floor = cfg.base_floor_t         # 3.8 mm
        z_skirt = 1.0                      # 1.0 mm vertical detent skirt
        z_ramp = z_floor - z_skirt         # 2.8 mm exact 45 deg dovetail ramp
        gx_out = cfg.base_groove_outer_x   # 64.4 mm
        gx_in = gx_out - z_ramp            # 61.6 mm (exact 45 deg!)

        y_start = 4.6
        with BuildSketch(Plane.XZ.offset(-y_start)):
            Polygon(
                (-gx_out, -0.5),
                (gx_out, -0.5),
                (gx_out, z_skirt),
                (gx_in, z_floor),
                (-gx_in, z_floor),
                (-gx_out, z_skirt),
                align=None,
            )
        extrude(amount=-(D - y_start + 2.0), mode=Mode.SUBTRACT)

        # 2x Tactile Snap-Detent Pockets (Z = 0 .. z_skirt, 0% overhang!)
        det_y = cfg.base_detent_y
        det_hl = cfg.base_detent_len / 2.0 # 2.5 mm
        det_r = cfg.base_detent_r          # 0.55 mm
        for sign in (-1.0, 1.0):
            with BuildSketch(Plane.XY.offset(-0.2)):
                Polygon(
                    (sign * (gx_out - 0.3), det_y - det_hl - 0.8),
                    (sign * (gx_out + det_r), det_y - det_hl + 0.4),
                    (sign * (gx_out + det_r), det_y + det_hl - 0.4),
                    (sign * (gx_out - 0.3), det_y + det_hl + 0.8),
                    align=None,
                )
            extrude(amount=z_skirt + 0.2, mode=Mode.SUBTRACT)

        # Ensure Top Deck is mathematically flush at Z = H
        with BuildSketch(Plane.XY.offset(H)):
            with Locations((0.0, D / 2.0)):
                Rectangle(W + 4.0, D + 4.0)
        extrude(amount=2.0, mode=Mode.SUBTRACT)

    result = part.part
    result.color = Color(0x262930)
    result.label = "llm_deck_body"
    return result


def build(cfg: LlmDeckConfig = CFG):
    """Return print-oriented Main Wedge Body (upside-down, Top Deck flat on Z = 0)."""
    p = build_assembled(cfg)
    p = p.rotate(Axis.X, 180.0)
    p = p.move(Location((0.0, cfg.outer_depth, cfg.outer_height)))
    p.color = Color(0x262930)
    p.label = "llm_deck_body"
    return p
