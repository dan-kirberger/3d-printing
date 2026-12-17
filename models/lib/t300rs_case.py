"""
Shared parametric configuration for the T300RS Pedals USB-C HID Inline Enclosure v2
("Motorsport Telemetry Box" — X2D Dual-Nozzle Two-Color Edition).

Coordinate Convention (Assembled Case):
  - X: Inline length from USB-C end (X = 0) to RJ12 end (X = outer_len = 110.0)
  - Y: Centered at Y = 0 (left/wired Dupont row at -Y, right row at +Y)
  - Z: Base bottom resting on print bed at Z = 0, top of lid at Z = outer_height (37.4)

Verified on X2D test prints (v1 + USB-End cutaway):
  - MEIRIYFA RJ12 stepped cradle: exact 10/10 fit (dimensions preserved unchanged!)
  - Sliding dovetail lid clearance: 0.22 mm/side felt great in PLA (preserved!)
  - Official Waveshare RP2040_Zero.stp top aperture coords: LED & pinholes aligned spot-on!
  - v2 Upgrades:
      * +12 mm longer (110 mm, 44 mm central wire-slack bay) & +4 mm taller (37.4 mm,
        10.6 mm wire-bend clearance beneath Dupont shells)
      * Sweet-spot 18.8 mm RP2040 cradle width (drops straight in cleanly, minimal wiggle)
      * Two-step USB-C front bezel (tight 10.6 mm inner frame + 13.4 mm outer boot recess)
      * Indestructible gusseted rear PCB hold-down block with lead-in ski ramp
      * Top-open +X RJ12 U-slot closed flush by lid's integral drop-down end cap
      * Motorsport styling: 45 deg top/bottom bevels, 5x angled side grip louvers,
        chevron slide-open thumb grips, and flush 0.60 mm X2D two-color racing stripes!
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class T300RSCaseConfig:
    # ------------------------------------------------------------------
    # Outer Enclosure Envelope (Motorsport Telemetry Silhouette)
    # ------------------------------------------------------------------
    outer_len: float = 110.0         # X: +12 mm longer for roomy 44 mm central wire bay
    outer_width: float = 34.8        # Y: [-17.4, +17.4]
    outer_height: float = 37.4       # Z: +4 mm taller for relaxed 10.6 mm wire bend under Duponts
    corner_r: float = 3.5            # Outer vertical corner fillet radius
    bed_chamfer: float = 1.6         # Crisp 45 deg motorsport bottom bevel
    top_edge_chamfer: float = 1.2    # Matching 45 deg upper rail outer bevel

    wall_side: float = 3.9           # Side wall thickness (houses dovetail rails + 0.9 mm side louvers)
    wall_end: float = 2.4            # USB-C (-X) & RJ12 (+X) end wall thickness
    floor_t: float = 2.4             # Solid floor thickness

    # Corner rubber-foot recesses (verified on Bambu X2D: 10.5 mm x 1.2 mm)
    foot_diam: float = 10.5
    foot_depth: float = 1.2
    foot_inset_x: float = 11.5
    foot_inset_y: float = 9.0

    # ------------------------------------------------------------------
    # Sliding Dovetail Lid Geometry (0.22 mm verified great on X2D PLA!)
    # ------------------------------------------------------------------
    lid_shelf_z: float = 34.4        # Floor of dovetail groove on base
    lid_top_z: float = 37.4          # Top outer surface of assembled case
    lid_groove_outer_y: float = 15.2 # Outer half-width of base groove at lid_shelf_z
    lid_groove_top_y: float = 13.4   # Inner half-width of base lip at top (1.8 mm @ exact 45 deg)
    lid_clr_xy: float = 0.22         # Verified X2D PLA sliding dovetail side clearance
    lid_clr_z: float = 0.20          # Vertical sliding clearance above shelf
    lid_end_stop_x: float = 2.4      # Main dovetail stops behind -X front wall

    # Snap-detent bump near +X end for crisp toolless click
    detent_x: float = 96.0
    detent_r: float = 0.65           # Protrusion / pocket depth
    detent_len: float = 4.5

    # Flush X2D dual-nozzle inlay thickness (3 layers @ 0.20 mm = zero purge waste!)
    inlay_depth: float = 0.60

    # ------------------------------------------------------------------
    # Waveshare RP2040-Zero-M Placement & Verified Official STEP Offsets
    # ------------------------------------------------------------------
    usbc_face_x: float = 1.40
    usbc_overhang: float = 1.21      # Official STEP: 24.82 - 23.61
    pcb_len: float = 23.52           # Official STEP: 23.61 - 0.09
    pcb_width: float = 18.02         # Official STEP: 17.96 - (-0.06)
    pcb_t: float = 1.09              # Official STEP PCB thickness
    pcb_pocket_w: float = 18.80      # Sweet-spot width (+0.39 mm/side: easy drop-in, low wiggle)
    pcb_stop_x0: float = 26.55       # +0.42 mm behind PCB rear edge (26.13 mm)

    # Vertical stack (+4 mm taller than v1):
    #   floor=2.4 -> wire bend 10.6 -> Dupont 14.0 -> yellow header 2.5 -> PCB 1.09
    dupont_bottom_z: float = 13.0    # Bottom of 14.0 mm female Dupont black shells
    dupont_len: float = 14.0
    header_base_h: float = 2.5       # Yellow pre-soldered header plastic height
    # -> pcb_bottom_z = 29.50 mm
    # -> pcb_top_z    = 30.59 mm
    # -> usbc_top_z   = 33.84 mm (0.56 mm clear under lid_shelf_z = 34.40)

    header_row_y: float = 7.62       # Official STEP: +/-7.62 mm (0.600" spacing)
    header_strip_w: float = 2.54     # Standard 2.54 mm yellow header & Dupont shell width

    # Two-Step Factory-Clean USB-C Front Bezel (-X end wall)
    usbc_inner_w: float = 10.6       # Tight inner frame hugging 9.58 mm metal USB-C shell
    usbc_inner_bot_z: float = 30.2   # Hugs underside of USB-C (0.4 mm below PCB top)
    usbc_outer_w: float = 13.4       # Wide outer cable-boot recess for chunky/braided plugs
    usbc_outer_bot_z: float = 28.6   # Generous bottom clearance for thick USB-C overmolds
    usbc_outer_depth: float = 1.3    # Depth of outer cable-boot counterbore from X = 0

    # Top-surface features from official Waveshare STEP (verified aligned on test print!)
    boot_from_pcb_front: float = 16.01   # 23.61 - 7.60
    boot_y: float = -4.50
    reset_from_pcb_front: float = 16.01  # 23.61 - 7.60
    reset_y: float = +4.50
    led_from_pcb_front: float = 15.48    # 23.61 - 8.13 (L1_ASM WS2812B-1515)
    led_y: float = 0.00

    pinhole_diam: float = 2.1            # Clean paperclip / toothpick pinhole
    led_hole_bottom_d: float = 3.0       # Inner aperture right over WS2812
    led_hole_top_d: float = 4.6          # Wide-angle chamfered peephole inside flush accent halo

    # ------------------------------------------------------------------
    # MEIRIYFA RJ12 6P6C Screw Terminal Block (+X end)
    # ------------------------------------------------------------------
    meiriyfa_total_len: float = 34.9     # Tightened to 34.6 mm actual + 0.3 mm (zero inward slop!)
    meiriyfa_green_len: float = 10.8
    meiriyfa_black_len: float = 24.6     # 24.1 mm actual + 0.5 mm play before shoulder backstop
    meiriyfa_nose_len: float = 10.5
    meiriyfa_shoulder_w: float = 25.8    # Exact v1 fit
    meiriyfa_green_w: float = 23.2       # Snug pocket for 22.5 mm green block (+0.35 mm/side)
    meiriyfa_nose_w: float = 18.4        # Exact v1 fit
    meiriyfa_height: float = 18.4        # Exact v1 fit
    meiriyfa_plinth_z: float = 9.4       # Centered vertically inside 37.4 mm tall v2 box

    # RJ12 port U-slot on +X end wall (top-open so all lid hold-down blocks slide through!)
    rj12_cutout_w: float = 15.6
    rj12_cutout_h: float = 14.4

    # ------------------------------------------------------------------
    # Derived Coordinates
    # ------------------------------------------------------------------
    @property
    def inner_half_y(self) -> float:
        return self.outer_width / 2.0 - self.wall_side  # 13.5 mm (exact same 27.0 mm cavity!)

    @property
    def pcb_x0(self) -> float:
        return self.usbc_face_x + self.usbc_overhang  # 2.61 mm

    @property
    def pcb_x1(self) -> float:
        return self.pcb_x0 + self.pcb_len  # 26.13 mm

    @property
    def pcb_bottom_z(self) -> float:
        return self.dupont_bottom_z + self.dupont_len + self.header_base_h  # 29.50 mm

    @property
    def pcb_top_z(self) -> float:
        return self.pcb_bottom_z + self.pcb_t  # 30.59 mm

    @property
    def usbc_top_z(self) -> float:
        return self.pcb_top_z + 3.25  # 33.84 mm

    @property
    def usbc_center_z(self) -> float:
        return self.pcb_top_z + 1.62  # 32.21 mm

    @property
    def boot_x(self) -> float:
        return self.pcb_x0 + self.boot_from_pcb_front  # 18.62 mm

    @property
    def reset_x(self) -> float:
        return self.pcb_x0 + self.reset_from_pcb_front  # 18.62 mm

    @property
    def led_x(self) -> float:
        return self.pcb_x0 + self.led_from_pcb_front  # 18.09 mm

    @property
    def meiriyfa_x1(self) -> float:
        return self.outer_len - self.wall_end  # 107.6 mm

    @property
    def meiriyfa_x0(self) -> float:
        return self.meiriyfa_x1 - self.meiriyfa_total_len  # 72.2 mm

    @property
    def meiriyfa_black_x0(self) -> float:
        return self.meiriyfa_x1 - self.meiriyfa_black_len  # 83.4 mm

    @property
    def meiriyfa_nose_x0(self) -> float:
        return self.meiriyfa_x1 - self.meiriyfa_nose_len  # 97.1 mm

    @property
    def rj12_center_z(self) -> float:
        return self.meiriyfa_plinth_z + self.meiriyfa_height / 2.0  # 18.6 mm

    @property
    def rj12_bot_z(self) -> float:
        return self.rj12_center_z - self.rj12_cutout_h / 2.0  # 11.4 mm

    @property
    def rj12_top_z(self) -> float:
        return self.rj12_center_z + self.rj12_cutout_h / 2.0  # 25.8 mm

    @property
    def lid_z0(self) -> float:
        return self.lid_shelf_z + self.lid_clr_z  # 34.6 mm

    @property
    def lid_thickness(self) -> float:
        return self.lid_top_z - self.lid_z0  # 2.8 mm


CFG = T300RSCaseConfig()
