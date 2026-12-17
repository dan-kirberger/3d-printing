"""Dayton Deck (`dayton_beacon`) v1 vs. v2 parametric CAD regression fixtures.

Faithfully models the mechanical enclosure geometry and verified Adafruit vendor
hardware (`adafruit_5768` Prop-Maker Feather, `adafruit_938` 1.3" STEMMA QT OLED,
`adafruit_5880` I2C QT Rotary Encoder) for the Dayton Deck desktop console:

- `build_dayton_deck_v1_spec()`: Reproduces all four real-world v1 physical bugs:
    1. Flat open front rebate (no retaining lip) allowing the faceplate to escape
       forward along `-Y` with `0.000 mm³` resistance.
    2. Slide-in rear base missing snap-detent bumps (`0.000 mm³` resistance along `+Y`).
    3. Rotary knob bottomed out flush against the faceplate (`0.0 mm` gap) so the
       `1.5 mm` push-button click travel clashes into the faceplate.
    4. Feather placed on the far-right half of the base with a cheek wall obstructing
       its `stemma` port keep-out AND stretching the `50 mm` STEMMA QT harness from
       `oled.stemma_left` -> `feather.stemma` well past its slack budget.

- `build_dayton_deck_v2_spec()`: Reproduces the corrected v2 mechanical architecture:
    1. Enclosed front C-channel bezel lip capturing the upward-sliding faceplate on
       all 6 axes (`±X, ±Y, ±Z`) once the slide-in rear base locks in underneath.
    2. Symmetric snap-detent bumps engaging cleanly inside declared `FlexZone`s at
       `60.0 mm` along the `70.0 mm` `-Y` slide-in stroke, seating at `0.000 mm³`,
       and passing `assert_detent` along `+Y` slide-out.
    3. Far-left Feather tray with a snap-over PCB retention clip engaging cleanly
       inside its `FlexZone` at `Z = 7.65 mm` and seating at `0.000 mm³`.
    4. Rotary knob seated `3.0 mm` clear of the faceplate, passing both `1.5 mm`
       linear click-travel (`>= 1.0 mm` remaining clearance) and `360°` rotary spin.
    5. Both `50 mm` STEMMA QT cables (`feather.stemma` <-> `oled.stemma_left`,
       `oled.stemma_right` <-> `encoder.stemma_left`) routing collision-free with
       generous slack and `0.000 mm³` port keep-out clash.
    6. XY-printed PLA cantilever snap-fit beam passing analytical strain, tactile
       insertion force, and Z-layer orientation checks.
"""

from __future__ import annotations

from build123d import Align, Box, BuildPart, Cylinder, Location, Locations, Mode, Part

from models.lib.assembly_spec import (
    DEFAULT_CARDINAL_AXES,
    ActuationCheck,
    AssemblySpec,
    CableSpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
    RetentionCheck,
    SnapFitRef,
)

# ---------------------------------------------------------------------------
# Shared Dayton Deck Enclosure Constants (mm)
# ---------------------------------------------------------------------------

OUTER_W = 136.0       # X in [-68.0, +68.0]
OUTER_D = 76.0        # Y in [0.0, 76.0] (front at Y=0, rear opening at Y=76)
OUTER_H = 54.0        # Z in [0.0, 54.0]
WALL = 3.0            # Inner cavity X in [-65.0, +65.0], Z_top = 51.0

# Front faceplate envelope
FP_W = 129.2          # X in [-64.6, +64.6] (0.4 mm/side clearance inside X=±65)
FP_Y_FRONT = 2.2      # Seated front face (0.2 mm clear of v2 front lip Y=2.0)
FP_THICK = 3.0        # Y in [2.2, 5.2]
FP_Z_BOT = 6.4        # 0.4 mm clear above base front locking nose (Z=6.0)
FP_Z_TOP = 50.6       # 0.4 mm clear below bezel top wall (Z=51.0)
FP_H = FP_Z_TOP - FP_Z_BOT  # 44.2 mm

# Front panel component centers (faceplate faces -Y; boards rotated +90 deg about X)
OLED_X = -16.0
OLED_Y = 12.2         # Display glass front at Y = 12.2 - 6.53 = 5.67 mm (0.47 mm clear of FP rear 5.2)
OLED_Z = 25.0

ENCODER_X = 36.0
ENCODER_Y = 17.5      # Bushing Y in [2.4, 9.4]; shaft Y in [-8.43, 2.4]
ENCODER_Z = 25.0

# Slide-in base geometry
BASE_W = 128.0        # X in [-64.0, +64.0] (1.0 mm clear of bezel side walls |X|=65)
BASE_Z_BOT = 2.7      # 0.2 mm clear above bezel bottom guide ledges (Z=2.5)
BASE_FLOOR_T = 3.0    # Base floor Z in [2.7, 5.7]
BASE_Y_START = 7.6    # Clears bezel rear retaining flange (Y in [5.4, 7.4])
BASE_Y_END = 75.8
BASE_SLIDE_TRAVEL_MM = 70.0
BASE_DETENT_TRAVEL_MM = 60.0  # Offset Y = +10.0 mm during insertion -> snap peak

# Feather placement
FEATHER_Z = 6.0               # Seated PCB Z in [6.0, 7.6], component top Z = 18.0
FEATHER_V2_LOC = (-36.0, 24.5, FEATHER_Z)  # Far-left tray near OLED stemma_left & left USB-C
FEATHER_V1_LOC = (34.0, 48.0, FEATHER_Z)   # Far-right half (stretches 50 mm cable > 80 mm)
FEATHER_DROP_STEP_MM = 1.65   # At k = steps - 1, Feather bottom sits at exact Z = 6.0 + 1.65 = 7.65 mm
FEATHER_DROP_STEPS = 15       # Total drop travel = 24.75 mm (t=1 top Z = 42.75 < 51.0 bezel top)

# Rotary knob geometry
KNOB_OD = 22.0
KNOB_LEN = 15.0
KNOB_BORE_D = 6.4     # 0.2 mm radial clearance over 6.0 mm PEC11 shaft
KNOB_V2_GAP_MM = 3.0  # 3.0 mm air gap in front of faceplate -> 1.5 mm remaining after 1.5 mm click


def _box_from_bounds(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    *,
    mode: Mode = Mode.ADD,
) -> None:
    """Add or subtract an axis-aligned box spanning exact `[x0, x1] x [y0, y1] x [z0, z1]`."""
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    cz = 0.5 * (z0 + z1)
    with Locations((cx, cy, cz)):
        Box(x1 - x0, y1 - y0, z1 - z0, mode=mode)


# ---------------------------------------------------------------------------
# Parametric Builders — Shared & Versioned Parts
# ---------------------------------------------------------------------------


def build_bezel(*, front_retaining_lip: bool, with_detent_ridges: bool, with_usbc_cutout: bool) -> Part:
    """Build the Dayton Deck outer bezel housing (`X=-68..68, Y=0..76, Z=0..54`)."""
    with BuildPart() as bp:
        # Left wall, right wall, and top shell
        _box_from_bounds(-68.0, -65.0, 0.0, OUTER_D, 0.0, OUTER_H)
        _box_from_bounds(65.0, 68.0, 0.0, OUTER_D, 0.0, OUTER_H)
        _box_from_bounds(-68.0, 68.0, 0.0, OUTER_D, 51.0, OUTER_H)

        # Inner bottom & upper slide guide ledges for the slide-in rear base
        # Upper ledges terminate at Y=72.5 so the base rear end-wall (Y=73.0..75.8) clears cleanly
        _box_from_bounds(-65.0, -62.0, 7.6, OUTER_D, 0.0, 2.5)
        _box_from_bounds(62.0, 65.0, 7.6, OUTER_D, 0.0, 2.5)
        _box_from_bounds(-65.0, -62.0, 7.6, 72.5, 15.5, 18.0)
        _box_from_bounds(62.0, 65.0, 7.6, 72.5, 15.5, 18.0)

        # Rear faceplate backing flange (forms the back half of the front faceplate slot)
        # Clear of faceplate (Y=2.2..5.2) by 0.2 mm and clear of base nose (|X|<=58) by 1.0 mm
        _box_from_bounds(-65.0, -59.0, 5.4, 7.4, 0.0, 51.0)
        _box_from_bounds(59.0, 65.0, 5.4, 7.4, 0.0, 51.0)
        _box_from_bounds(-65.0, 65.0, 5.4, 7.4, 46.0, 51.0)

        if front_retaining_lip:
            # v2 enclosed front C-channel lip (Y in [0.0, 2.0]) capturing faceplate in -Y
            _box_from_bounds(-68.0, -59.0, 0.0, 2.0, 0.0, 51.0)
            _box_from_bounds(59.0, 68.0, 0.0, 2.0, 0.0, 51.0)
            _box_from_bounds(-68.0, 68.0, 0.0, 2.0, 46.0, 51.0)

        if with_detent_ridges:
            # Symmetric inward snap-detent ridges at Y in [64.0, 66.0], Z in [10.0, 14.0]
            # Base side walls sit at |X|=64.0 (0.2 mm clear); base detent nubs extend to |X|=64.8
            _box_from_bounds(-65.0, -64.2, 64.0, 66.0, 10.0, 14.0)
            _box_from_bounds(64.2, 65.0, 64.0, 66.0, 10.0, 14.0)

        if with_usbc_cutout:
            # Left-wall USB-C plug access cutout aligned with v2 Feather usb_c port
            # Feather usb_c: origin=(-62.58, 24.5, 8.67), keepout Y=24.5±6.0, Z=8.67±3.5
            _box_from_bounds(-69.0, -61.5, 17.5, 31.5, 4.5, 13.5, mode=Mode.SUBTRACT)

    return bp.part


def build_faceplate() -> Part:
    """Build the front faceplate with OLED viewport window and rotary encoder bushing bore."""
    with BuildPart() as bp:
        _box_from_bounds(
            -FP_W / 2.0,
            FP_W / 2.0,
            FP_Y_FRONT,
            FP_Y_FRONT + FP_THICK,
            FP_Z_BOT,
            FP_Z_TOP,
        )
        # OLED active display viewport window (29.42 x 14.7 mm viewport + generous bezel margin)
        _box_from_bounds(
            OLED_X - 15.5,
            OLED_X + 15.5,
            FP_Y_FRONT - 1.0,
            FP_Y_FRONT + FP_THICK + 1.0,
            OLED_Z - 8.5,
            OLED_Z + 8.5,
            mode=Mode.SUBTRACT,
        )
        # Rotary encoder 7.0 mm bushing clearance hole (7.6 mm dia) along Y axis
        with Locations(Location((ENCODER_X, FP_Y_FRONT + FP_THICK / 2.0, ENCODER_Z), (90.0, 0.0, 0.0))):
            Cylinder(radius=3.8, height=FP_THICK + 2.0, mode=Mode.SUBTRACT)

    return bp.part


def build_base(
    *,
    with_detent_nubs: bool,
    with_feather_tray_clip: bool,
    with_v1_blocking_cheek: bool,
) -> Part:
    """Build the slide-in rear base with faceplate-locking nose, guide rails, and optional detents."""
    with BuildPart() as bp:
        # Main base floor plate (Z in [2.7, 5.7])
        _box_from_bounds(-BASE_W / 2.0, BASE_W / 2.0, BASE_Y_START, BASE_Y_END, BASE_Z_BOT, BASE_Z_BOT + BASE_FLOOR_T)

        # USB-C plug boot floor relief along left edge (Feather usb_c keepout drops to Z=5.17)
        if with_feather_tray_clip:
            _box_from_bounds(-64.5, -61.5, 17.5, 31.5, BASE_Z_BOT - 0.5, BASE_Z_BOT + BASE_FLOOR_T + 0.5, mode=Mode.SUBTRACT)

        # Front faceplate-locking nose under faceplate (Y in [2.2, 7.6], Z in [2.7, 6.0], |X| <= 58)
        # Blocks faceplate from dropping down (-Z) once base is seated (0.4 mm clear of FP Z=6.4)
        _box_from_bounds(-58.0, 58.0, FP_Y_FRONT, BASE_Y_START, BASE_Z_BOT, 6.0)

        # Side guide rails riding between bezel bottom (Z=2.5) and upper (Z=15.5) guide ledges
        # Left rail stops behind USB-C cutout zone (Y >= 34.0) so USB-C plug clears cleanly
        _box_from_bounds(-64.0, -61.8, 34.0, BASE_Y_END, 5.7, 15.0)
        _box_from_bounds(61.8, 64.0, BASE_Y_START, BASE_Y_END, 5.7, 15.0)

        # Rear closure end-wall
        _box_from_bounds(-BASE_W / 2.0, BASE_W / 2.0, 73.0, BASE_Y_END, BASE_Z_BOT, 50.6)

        if with_detent_nubs:
            # Symmetric outward snap-detent nubs at seated Y in [54.0, 56.0], Z in [10.5, 13.5]
            # At slide-in travel = 60.0 mm (offset_y = +10.0 mm), nubs pass through bezel ridges
            # at Y in [64.0, 66.0] with 0.6 x 2.0 x 3.0 = 3.6 mm^3 elastic engagement per side.
            _box_from_bounds(-64.8, -64.0, 54.0, 56.0, 10.5, 13.5)
            _box_from_bounds(64.0, 64.8, 54.0, 56.0, 10.5, 13.5)

        if with_feather_tray_clip:
            # Far-left Feather drop-in tray guide rails & rear snap-over PCB retention clip
            fx, fy, _ = FEATHER_V2_LOC
            # Rear tray post behind Feather PCB (Y_max = fy + 11.43 = 35.93)
            _box_from_bounds(fx - 3.0, fx + 3.0, fy + 11.7, fy + 13.7, 5.7, 9.2)
            # Snap-over PCB clip barb overhanging rear PCB edge by 0.7 mm at Z in [7.8, 9.1]
            # Seated Feather PCB (Z=6.0..7.6) clears barb by 0.2 mm; component envelope is inset
            # 1.5 mm from PCB edge (Y <= fy + 9.93) so it clears barb (Y >= fy + 10.73) by 0.8 mm!
            # During -Z drop, at offset_z = +1.65 mm (Feather bottom Z = 7.65 mm), PCB engages barb.
            _box_from_bounds(fx - 2.0, fx + 2.0, fy + 10.73, fy + 11.7, 7.8, 9.1)
            # Front PCB locator stop (Y_min = fy - 11.43 = 13.07)
            _box_from_bounds(fx - 3.0, fx + 3.0, fy - 13.2, fy - 11.7, 5.7, 7.6)

        if with_v1_blocking_cheek:
            # v1 interior cheek wall encroaching into the far-right Feather's STEMMA QT
            # keep-out box (X in [37.42, 44.42], Y in [50.33, 55.33], Z in [12.37, 24.37]).
            # Vertical post sits clear behind the Feather PCB (Y_max = 59.43); upper flange
            # clips the +X flank of the keep-out (X >= 42.2) while leaving the port centerline
            # (X = 40.92) open so the 3D router still computes the full over-stretched cable path.
            _box_from_bounds(42.2, 47.0, 60.0, 63.0, 5.7, 24.0)
            _box_from_bounds(42.2, 47.0, 51.0, 60.0, 18.5, 24.0)

    return bp.part


def build_knob(*, v2_clearance: bool) -> Part:
    """Build the rotary encoder knob oriented along the encoder shaft (`-Y`).

    - v1 (`v2_clearance=False`): `12.2 mm` bore bottomed out flush against the faceplate
      (`Y_back = 2.20 mm`, `0.0 mm` gap) so pushing the encoder button clashes immediately.
    - v2 (`v2_clearance=True`): `10.5 mm` blind bore seating on the shaft tip with a
      `3.000 mm` faceplate gap (`Y_back = -0.80 mm`), leaving `1.500 mm` after a `1.5 mm` click.
    """
    y_back = (FP_Y_FRONT - KNOB_V2_GAP_MM) if v2_clearance else FP_Y_FRONT
    bore_depth = 10.5 if v2_clearance else 12.2

    with BuildPart() as bp:
        # Outer cylindrical knob extending forward (-Y) from y_back
        with Locations(Location((ENCODER_X, y_back, ENCODER_Z), (90.0, 0.0, 0.0))):
            Cylinder(
                radius=KNOB_OD / 2.0,
                height=KNOB_LEN,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
            # Blind shaft bore from rear face forward along -Y
            Cylinder(
                radius=KNOB_BORE_D / 2.0,
                height=bore_depth,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )

    return bp.part


# ---------------------------------------------------------------------------
# Declarative AssemblySpec Factories: v1 (Failing Baseline) vs. v2 (Fixed)
# ---------------------------------------------------------------------------


def build_dayton_deck_v1_spec() -> AssemblySpec:
    """Build the Dayton Deck v1 `AssemblySpec` exhibiting all four real-world failures."""
    return AssemblySpec(
        name="dayton_beacon_v1",
        description=(
            "Dayton Deck v1 baseline enclosure reproducing all four real-world mechanical "
            "and wiring bugs (faceplate forward escape, missing base detent, bottomed-out "
            "knob click clash, and far-right Feather port clash + over-stretched 50 mm cable)."
        ),
        parts=(
            PartSpec(
                id="bezel",
                builder=lambda: build_bezel(
                    front_retaining_lip=False,
                    with_detent_ridges=False,
                    with_usbc_cutout=False,
                ),
                color=(0.20, 0.23, 0.28),
                insertion_order=0,
                is_outer_shell=True,
                role="printed",
            ),
            PartSpec(
                id="faceplate",
                builder=build_faceplate,
                color=(0.30, 0.52, 0.72),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 20.0, 0.0),
                        steps=8,
                        label="Seat faceplate into flat open front rebate",
                    ),
                ),
                role="printed",
            ),
            PartSpec(
                id="base",
                builder=lambda: build_base(
                    with_detent_nubs=False,
                    with_feather_tray_clip=False,
                    with_v1_blocking_cheek=True,
                ),
                color=(0.24, 0.64, 0.48),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, -BASE_SLIDE_TRAVEL_MM, 0.0),
                        steps=14,
                        label="Slide rear base into bezel (missing detent bump)",
                    ),
                ),
                expect_detent=True,
                role="printed",
            ),
            PartSpec(
                id="knob",
                builder=lambda: build_knob(v2_clearance=False),
                color=(0.82, 0.45, 0.22),
                insertion_order=5,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 14.0, 0.0),
                        steps=6,
                        label="Press knob onto encoder shaft (bottomed out at 0 mm gap)",
                    ),
                ),
                role="printed",
            ),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(OLED_X, OLED_Y, OLED_Z),
                rotation_deg=(90.0, 0.0, 0.0),
                active_ports=("stemma_left", "stemma_right"),
                insertion_order=3,
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(ENCODER_X, ENCODER_Y, ENCODER_Z),
                rotation_deg=(90.0, 0.0, 0.0),
                active_ports=("stemma_left",),
                insertion_order=3,
            ),
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=FEATHER_V1_LOC,
                rotation_deg=(0.0, 0.0, 0.0),
                active_ports=("stemma",),
                insertion_order=4,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=DEFAULT_CARDINAL_AXES,
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="assert_blocked",
                after_parts=("base",),
                label="Faceplate 6-DOF capture (v1 flat rebate escapes -Y)",
            ),
            RetentionCheck(
                part_id="base",
                axes=((0.0, 1.0, 0.0),),
                probe_distances_mm=(5.0, 10.0, 20.0),
                mode="assert_detent",
                after_parts=("bezel",),
                label="Rear base snap-detent retention along +Y slide-out",
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click",
                part_id="knob",
                kind="linear",
                axis=(0.0, 1.0, 0.0),
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.0,
                ignore_parts=("encoder",),
                label="Rotary encoder 1.5 mm button-press click travel",
            ),
        ),
        cables=(
            CableSpec(
                id="stemma_oled_to_feather",
                port_a="oled.stemma_left",
                port_b="feather.stemma",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT OLED left -> far-right Feather",
            ),
            CableSpec(
                id="stemma_oled_to_encoder",
                port_a="oled.stemma_right",
                port_b="encoder.stemma_left",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT OLED right -> Encoder left",
            ),
        ),
    )


def build_dayton_deck_v2_spec() -> AssemblySpec:
    """Build the Dayton Deck v2 `AssemblySpec` passing every kinematic, wiring, and snap-fit check."""
    fx, fy, _ = FEATHER_V2_LOC
    return AssemblySpec(
        name="dayton_beacon_v2",
        description=(
            "Dayton Deck v2 redesigned enclosure with enclosed C-channel front lip, "
            "symmetric rear base snap-detents, far-left Feather snap-over PCB tray, "
            "3.0 mm knob click clearance, clean 50 mm STEMMA QT routing, and XY-printed PLA clip."
        ),
        parts=(
            PartSpec(
                id="bezel",
                builder=lambda: build_bezel(
                    front_retaining_lip=True,
                    with_detent_ridges=True,
                    with_usbc_cutout=True,
                ),
                color=(0.20, 0.23, 0.28),
                insertion_order=0,
                is_outer_shell=True,
                role="printed",
            ),
            PartSpec(
                id="faceplate",
                builder=build_faceplate,
                color=(0.30, 0.52, 0.72),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, 52.0),
                        steps=13,
                        label="Slide faceplate upward (+Z) into enclosed C-channel front lip",
                    ),
                ),
                role="printed",
            ),
            PartSpec(
                id="base",
                builder=lambda: build_base(
                    with_detent_nubs=True,
                    with_feather_tray_clip=True,
                    with_v1_blocking_cheek=False,
                ),
                color=(0.24, 0.64, 0.48),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, -BASE_SLIDE_TRAVEL_MM, 0.0),
                        steps=14,
                        label="Slide rear base forward (-Y) over symmetric snap-detents",
                    ),
                ),
                flex_zones=(
                    FlexZone(
                        name="base_detent_left",
                        bounds_min=(-65.2, 63.0, 9.5),
                        bounds_max=(-63.8, 67.0, 14.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=8.0,
                    ),
                    FlexZone(
                        name="base_detent_right",
                        bounds_min=(63.8, 63.0, 9.5),
                        bounds_max=(65.2, 67.0, 14.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=8.0,
                    ),
                ),
                expect_detent=True,
                role="printed",
            ),
            PartSpec(
                id="knob",
                builder=lambda: build_knob(v2_clearance=True),
                color=(0.82, 0.45, 0.22),
                insertion_order=5,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 14.0, 0.0),
                        steps=7,
                        label="Seat rotary knob onto encoder shaft tip with 3.0 mm faceplate gap",
                    ),
                ),
                role="printed",
            ),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(OLED_X, OLED_Y, OLED_Z),
                rotation_deg=(90.0, 0.0, 0.0),
                active_ports=("stemma_left", "stemma_right"),
                insertion_order=3,
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(ENCODER_X, ENCODER_Y, ENCODER_Z),
                rotation_deg=(90.0, 0.0, 0.0),
                active_ports=("stemma_left",),
                insertion_order=3,
            ),
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=FEATHER_V2_LOC,
                rotation_deg=(0.0, 0.0, 0.0),
                active_ports=("stemma", "usb_c"),
                insertion_order=4,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, -(FEATHER_DROP_STEP_MM * FEATHER_DROP_STEPS)),
                        steps=FEATHER_DROP_STEPS,
                        label="Drop Feather (-Z) into far-left tray past snap-over PCB clip",
                    ),
                ),
                flex_zones=(
                    FlexZone(
                        name="feather_pcb_clip",
                        bounds_min=(fx - 3.0, fy + 10.2, 7.5),
                        bounds_max=(fx + 3.0, fy + 12.2, 9.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=8.0,
                    ),
                ),
                expect_detent=True,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=DEFAULT_CARDINAL_AXES,
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="assert_blocked",
                after_parts=("base",),
                label="Faceplate 6-DOF capture in enclosed C-channel + base lock",
            ),
            RetentionCheck(
                part_id="base",
                axes=((0.0, 1.0, 0.0),),
                probe_distances_mm=(5.0, 10.0, 20.0),
                mode="assert_detent",
                after_parts=("bezel",),
                label="Rear base symmetric snap-detent retention along +Y slide-out",
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click",
                part_id="knob",
                kind="linear",
                axis=(0.0, 1.0, 0.0),
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.0,
                ignore_parts=("encoder",),
                label="Rotary encoder 1.5 mm button-press click travel",
            ),
            ActuationCheck(
                id="knob_spin",
                part_id="knob",
                kind="rotary",
                axis=(0.0, -1.0, 0.0),
                origin=(ENCODER_X, FP_Y_FRONT - KNOB_V2_GAP_MM - KNOB_LEN / 2.0, ENCODER_Z),
                angle_deg=360.0,
                steps=12,
                ignore_parts=("encoder",),
                label="Rotary knob 360 deg free spin sweep",
            ),
        ),
        cables=(
            CableSpec(
                id="stemma_oled_to_feather",
                port_a="oled.stemma_left",
                port_b="feather.stemma",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT OLED left -> far-left Feather",
            ),
            CableSpec(
                id="stemma_oled_to_encoder",
                port_a="oled.stemma_right",
                port_b="encoder.stemma_left",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT OLED right -> Encoder left",
            ),
        ),
        snap_fits=(
            SnapFitRef(
                id="base_detent_clip",
                part_id="base",
                beam_length_mm=15.0,
                root_thickness_mm=2.0,
                beam_width_mm=6.0,
                deflection_mm=0.8,
                ramp_angle_deg=30.0,
                return_angle_deg=45.0,
                taper_ratio=0.6,
                material="PLA",
                beam_axis=(0.0, 1.0, 0.0),
                deflection_axis=(1.0, 0.0, 0.0),
                print_z_axis=(0.0, 0.0, 1.0),
                label="Slide-in base XY-printed PLA cantilever snap-detent clip",
            ),
        ),
    )
