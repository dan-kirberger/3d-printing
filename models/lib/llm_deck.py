"""
Shared Parametric Configuration & Helpers — LLM Deck (Concept B)
================================================================================
Single source of truth for all 5 printable parts and the digital assembly check:
  - models/llm_deck_body.py       (Main Matte Black wedge shell, prints top-down)
  - models/llm_deck_faceplate.py  (Flat-printed front bezel for OLED + Encoder)
  - models/llm_deck_base.py       (Slide-in bottom plate + Feather cradle + feet)
  - models/llm_deck_domes.py      (2x Fluted translucent PETG Fresnel domes)
  - models/llm_deck_knob.py       (Knurled 6mm D-shaft rotary knob)
  - models/llm_deck_assembly.py   (Full digital assembly + 0.000 mm^3 clash check)

Assembled Coordinate Frame (resting flat on desk at Z = 0):
  - X : Left (-X) to Right (+X), symmetric around X = 0
  - Y : Front toe (Y = 0) to Rear wall (Y = outer_depth = 72.0)
  - Z : Desk surface (Z = 0) to Top deck (Z = outer_height = 47.0)
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LlmDeckConfig:
    # ------------------------------------------------------------------
    # Overall Concept B Wedge Envelope (mm)
    # ------------------------------------------------------------------
    outer_width: float = 136.0       # X: -68.0 .. +68.0
    outer_depth: float = 72.0        # Y: 0.0 .. 72.0
    outer_height: float = 47.0       # Z: 0.0 .. 47.0 (+3 mm headroom so sled slides cleanly under LED strip!)
    front_tilt_deg: float = 22.0     # Sloped front face angle from vertical
    wall_t: float = 3.0              # Perimeter structural walls
    top_deck_t: float = 3.2          # Top deck thickness
    base_floor_t: float = 3.8        # Beefier slide-in sled floor for crisp dovetail + snap detents
    corner_r: float = 5.0            # Outer vertical corner fillet
    edge_chamfer: float = 1.2        # Clean 45 deg industrial chamfer

    # ------------------------------------------------------------------
    # Fit Clearances (Verified Bambu Lab X2D 0.4 mm nozzle)
    # ------------------------------------------------------------------
    slide_clear: float = 0.20        # Dovetail / track per-side clearance
    pcb_clear: float = 0.30          # Snug drop-in PCB cradle clearance per side
    dome_plug_clear: float = 0.20    # Friction-fit dome plug radial clearance
    shaft_clear: float = 0.20        # 6.0 mm D-shaft press-fit clearance

    # ------------------------------------------------------------------
    # 2x Fluted Alarm Domes & Uncut 8-LED WS2812B Strip (60 LED/m)
    #   60 LED/m pitch = 16.67 mm -> LEDs 0,1 centered at -41.7 mm;
    #   LEDs 5,6 centered at +41.7 mm; LEDs 2,3,4 stay dark under top deck!
    # ------------------------------------------------------------------
    dome_x: float = 41.7             # Symmetric +/- X dome centers
    dome_y: float = 45.0             # Centered on flat top deck (Y = 17.8 .. 72.0)
    dome_hole_d: float = 24.4        # Top deck circular aperture diameter
    dome_flange_d: float = 28.0      # Stepped outer collar diameter seated on top deck
    dome_flange_h: float = 2.4       # Stepped collar height
    dome_outer_d: float = 23.6       # Outer diameter across fluted barrel
    dome_height: float = 22.0        # Total visible height above top deck
    dome_wall_t: float = 1.2         # Translucent PETG light-diffusing wall
    dome_flutes: int = 16            # Vertical Fresnel light-scattering ribs
    dome_flute_r: float = 0.9        # Flute rib protrusion radius

    # Drop-in + twist dome lock (v3.2): 3 tabs on the plug drop through notches in the deck and
    # turn clockwise under a ledge, past a small nub, until they hit a stop.
    dome_seat_drop: float = 2.95     # Plug depth below deck surface with the flare seated
    dome_tab_angles: tuple[float, ...] = (90.0, 210.0, 330.0)  # Locked tab centers
    dome_tab_half_deg: float = 12.0
    dome_tab_r: float = 13.2         # Tab reach; hidden under the 14 mm collar
    dome_tab_h: float = 1.2
    dome_pocket_r: float = 13.5      # 0.3 mm radial clearance around the tabs
    dome_ledge_t: float = 1.6        # Deck left above the locked tabs
    dome_twist_deg: float = 35.0
    dome_nub_r: float = 0.8
    dome_nub_bite: float = 0.15      # Radial interference as the tab passes the nub

    strip_len: float = 120.0         # Flat part: 7 LEDs (~117 mm) + small margin
    strip_pcb_w: float = 9.25        # Measured on the real strip
    strip_w: float = 9.85            # Channel between rails: strip + 0.6 mm clearance
    strip_channel_h: float = 3.4     # Depth of internal LED strip guide rails, incl. retaining lips
    strip_stack_t: float = 1.27      # Measured overall thickness at an LED
    strip_space_t: float = 2.2       # Deck underside -> lips; spare height is for the wire joints
    strip_lip: float = 0.9           # Inward lip per side; strip bows to snap past the 8.05 mm gap
    # One spare, unlit LED at the lead end bends down the left wall, so the soldered joint and its
    # 4 mm thick sleeve hang in open space instead of turning a corner in 6.7 mm.
    strip_bend_x: float = 58.6       # Left rails end here and the strip starts to bend
    strip_tail_x: float = 63.9       # Inner face of the hanging tail (5.3 mm bend radius)
    strip_recess: float = 1.4        # Left inner wall thinned from 3.0 to 1.6 mm beside the tail

    # ------------------------------------------------------------------
    # Flat-Printed Front Faceplate (docks onto Base Sled wide-open on desk,
    # then entire pre-wired Sled slides forward into Top Shell as ONE unit!)
    # ------------------------------------------------------------------
    fp_thick: float = 3.0            # Front panel plate thickness
    fp_width: float = 122.0          # Panel width along X (-61 .. +61)
    fp_front_lip: float = 1.8        # Solid front bezel lip on Shell (stops faceplate cleanly!)
    fp_track_depth: float = 2.4      # Front bezel overlap width per side
    fp_top_margin: float = 7.4       # Leaves >= 7.4 mm top bezel so sled clears overhead LED rails!
    fp_bottom_gap: float = 0.3       # Small clearance above slide-in sled floor

    # ------------------------------------------------------------------
    # 1.3" 128x64 STEMMA QT OLED (Adafruit PID 938, STEMMA QT Revision)
    #   Verified on X2D print: 35.6 x 33.0 mm (1.4" x 1.3") PCB,
    #   mounting holes at exact 30.48 x 27.94 mm (1.20" x 1.10").
    #   Shifted to X = -14.0 mm so the far-left Feather tray (X = -47.5 mm) has
    #   generous room and a direct ~15 mm STEMMA QT cable path!
    # ------------------------------------------------------------------
    oled_u: float = -14.0            # Left-of-center, clear of far-left Feather tray
    oled_pcb_w: float = 35.6
    oled_pcb_h: float = 33.0
    oled_pcb_t: float = 1.6
    oled_glass_t: float = 2.0        # Verified exact 2.00 mm from official adafruit_938.step!
    oled_win_w: float = 31.4         # Generous (+1.0 mm/side) around 29.42 mm active area
    oled_win_h: float = 17.0         # Generous (+1.15 mm/side) around 14.70 mm active area
    oled_win_v_offset: float = 1.5   # Active area center offset above 33.0 mm PCB midline
    oled_hole_dx: float = 30.48      # 1.20" mounting hole X pitch (verified perfect fit!)
    oled_hole_dy: float = 27.94      # 1.10" mounting hole Y pitch (verified perfect fit!)
    oled_film_pocket_t: float = 0.8  # Optional amber Kapton/gel film pocket depth

    # ------------------------------------------------------------------
    # I2C QT Rotary Encoder (Adafruit PID 5880, Pre-Soldered D-Shaft)
    #   PEC11 shaft extends 12.0 mm past 3.0 mm faceplate (2.0 mm M7 bushing +
    #   10.0 mm D-shaft). Stopping knob D-bore at 9.0 mm guarantees ~3.0 mm
    #   push-button click clearance between knob bottom and faceplate!
    # ------------------------------------------------------------------
    enc_u: float = 37.5              # Right side on faceplate (21.1 mm gap from OLED)
    enc_pcb_w: float = 25.6
    enc_pcb_h: float = 25.3
    enc_pcb_t: float = 1.6
    enc_body_h: float = 6.5          # Height from PCB front face to M7 bushing shoulder
    enc_bushing_d: float = 7.5       # Clearance hole for M7x0.75 threaded bushing
    enc_shaft_d: float = 6.0         # Nominal 6.0 mm metal D-shaft diameter
    enc_shaft_flat: float = 4.5      # Nominal distance from round back to D-flat
    enc_ring_d: float = 24.4         # Subtle front recessed circular knob bezel

    # Custom 3D-printed knurled knob (v3: shorter 7.5 mm bore -> extra +1.5 mm click travel!)
    knob_outer_d: float = 22.0
    knob_height: float = 11.0        # 7.5 mm bore + 3.5 mm solid cap -> guaranteed crisp click!
    knob_flutes: int = 24
    knob_bore_depth: float = 7.5     # Stops earlier on D-shaft so button NEVER bottoms out!

    # ------------------------------------------------------------------
    # Slide-In Bottom Base Plate + Far-Left Prop-Maker Feather Tray (PID 5768)
    #   Feather at X = -47.5 mm (far left when looking head-on): its +X STEMMA QT
    #   port faces directly at the OLED's left STEMMA QT port with plenty of slack!
    # ------------------------------------------------------------------
    base_rail_h: float = 3.2         # Beefy 3.2 mm 45 deg dovetail bevel height (3.8 mm floor)
    base_detent_y: float = 63.0      # Rear snap-detent position along Y
    base_flex_root_y: float = 52.0   # Detent spring is rooted here and free at base_flex_tip_y
    base_flex_tip_y: float = 66.5
    base_flex_t: float = 2.4         # Detent spring thickness at the bed
    latch_root_y: float = 32.0       # Feather latch: rooted at the front tray post
    latch_len: float = 16.0
    latch_t: float = 1.8
    latch_h: float = 10.0            # Full height, bed to top
    latch_tooth: float = 0.85        # 0.58 mm over a centered PCB, 0.31 mm worst case
    latch_tooth_len: float = 3.5
    base_detent_r: float = 0.55      # Tactile snap-detent protrusion depth
    base_detent_len: float = 5.0     # Snap-detent bump length along Y
    base_top_inset: float = 4.0      # Narrower top width inset from outer wall
    feather_pcb_l: float = 52.1      # Tray wall length; the front stop sets the PCB position
    feather_board_l: float = 50.8    # Bare PCB length (adafruit_5768.step)
    feather_end_clear: float = 0.2   # Gap at each end between PCB and front stop / rear wall
    feather_pcb_w: float = 22.8      # X width
    feather_standoff_h: float = 2.0  # Under-board clearance for SMD components
    feather_x: float = -46.2         # Far left (looking head-on), cleanly inside left flex slot!
    # USB-C port dimensions (two-step factory bezel, verified on t300rs_case)
    usbc_shell_w: float = 10.4
    usbc_shell_h: float = 5.0
    usbc_boot_w: float = 13.8
    usbc_boot_h: float = 8.4

    # 4x Verified 10.5 mm x 1.2 mm rubber foot recesses (3/8" pads)
    foot_d: float = 10.5
    foot_depth: float = 1.2
    foot_inset_x: float = 14.0
    foot_inset_y: float = 11.0

    # ------------------------------------------------------------------
    # Derived Geometry Properties
    # ------------------------------------------------------------------
    @property
    def tilt_rad(self) -> float:
        return math.radians(self.front_tilt_deg)

    @property
    def front_top_y(self) -> float:
        """Y coordinate where the 22 deg sloped front face meets Z = outer_height."""
        return self.outer_height * math.tan(self.tilt_rad)

    @property
    def front_slope_len(self) -> float:
        """Full sloped length of the front face from Z = 0 to Z = outer_height."""
        return self.outer_height / math.cos(self.tilt_rad)

    @property
    def fp_height(self) -> float:
        """Sloped height of the removable Front Faceplate (fits from base top up to top margin)."""
        v_bottom = (self.base_floor_t + self.fp_bottom_gap) / math.cos(self.tilt_rad)
        return self.front_slope_len - self.fp_top_margin - v_bottom

    @property
    def fp_v_start(self) -> float:
        """Distance along sloped front face from (Y=0, Z=0) to bottom edge of faceplate."""
        return (self.base_floor_t + self.fp_bottom_gap) / math.cos(self.tilt_rad)

    @property
    def fp_v_center(self) -> float:
        """Midpoint of the Front Faceplate along the sloped front face."""
        return self.fp_v_start + self.fp_height / 2.0

    @property
    def base_groove_outer_x(self) -> float:
        """Half-width at bottom of 45 deg base dovetail groove."""
        return self.outer_width / 2.0 - self.wall_t - 0.6

    @property
    def base_groove_inner_x(self) -> float:
        """Half-width at top of 45 deg base dovetail groove (exact 45 deg)."""
        return self.base_groove_outer_x - self.base_rail_h


def ring_sector(r_in: float, r_out: float, start_deg: float, end_deg: float, n: int = 16):
    """Return closed polygon points for a ring sector centered on the origin."""
    angles = [math.radians(start_deg + (end_deg - start_deg) * i / n) for i in range(n + 1)]
    outer = [(r_out * math.cos(a), r_out * math.sin(a)) for a in angles]
    inner = [(r_in * math.cos(a), r_in * math.sin(a)) for a in reversed(angles)]
    return outer + inner


CFG = LlmDeckConfig()
