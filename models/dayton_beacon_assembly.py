"""
Dayton Desk Alarm Beacon (Concept B v3) — Digital Assembly & Programmatic Simulation
====================================================================================
Declares `ASSEMBLY_SPEC` / `build_assembly_spec()` for `tools/simulate_assembly.py`,
using our real parametric v3 printed parts AND the official SHA-256-verified Adafruit
STEP models (`adafruit_5768`, `adafruit_938`, `adafruit_5880` — with automatic fallback
to `build_proxy_solid()` if offline).

Run full simulation + cutaway MP4/GIF animation:
    uv run python tools/simulate_assembly.py models/dayton_beacon_assembly.py --video

Legacy standalone quick check / 6-view preview:
    uv run python models/dayton_beacon_assembly.py
    uv run python tools/inspect_part.py models/dayton_beacon_assembly.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from build123d import (
    Axis,
    Box,
    Color,
    Compound,
    Location,
    import_step,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dayton_beacon_base import build as build_base
from dayton_beacon_body import build_assembled as build_body_assembled
from dayton_beacon_domes import build_single_dome
from dayton_beacon_faceplate import build as build_faceplate_print
from dayton_beacon_knob import build as build_knob_print
from models.lib.assembly_spec import (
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
from models.lib.dayton_beacon import CFG, DaytonBeaconConfig
from models.lib.vendor_parts import build_proxy_solid, get_vendor_part

VENDOR_CAD_DIR = REPO_ROOT / "import" / "vendor_cad"
_STEP_CACHE: dict[str, Compound] = {}


def load_vendor_hardware_solid(vendor_part_id: str, min_solid_vol_mm3: float = 0.5):
    """Load cached official vendor STEP centered at `pcb_center_bottom_z0`.

    Filters out microscopic `< min_solid_vol_mm3` SMD passives (0402 resistors/pads)
    so OCCT booleans and headless video tessellation stay fast while preserving 100%
    of mechanical envelopes (PCB, USB-C, JST, STEMMA QT sockets, screw terminal,
    OLED glass/ribbon, and PEC11 body/bushing/shaft/pins). Falls back cleanly to
    `build_proxy_solid()` if the cached `.step` has not been fetched yet.
    """
    cache_key = f"{vendor_part_id}:{min_solid_vol_mm3}"
    if cache_key in _STEP_CACHE:
        return _STEP_CACHE[cache_key]

    step_path = VENDOR_CAD_DIR / f"{vendor_part_id}.step"
    if not step_path.exists():
        return build_proxy_solid(vendor_part_id)

    meta = get_vendor_part(vendor_part_id)
    px, py, _ = meta.pcb_size_mm
    raw = import_step(str(step_path))
    kept = [s for s in raw.solids() if s.volume >= min_solid_vol_mm3]
    comp = Compound(children=kept).moved(Location((-px / 2.0, -py / 2.0, 0.0)))
    if vendor_part_id == "adafruit_5880":
        # Adafruit's generic PEC11 STEP uses a round 6.0 mm shaft; trim the exact 4.5 mm
        # flat D-shaft profile (Z = -14.0 .. -22.0, Y < -1.50) matching the physical unit
        # and knob D-bore orientation while keeping the exact Ø7.0 x 7.0 mm M7 bushing!
        d_trim = Box(10.0, 6.0, 9.0).moved(Location((0.0, -1.50 - 3.0, -18.0)))
        trimmed = [s - d_trim if s.bounding_box().min.Z < -14.0 else s for s in comp.solids()]
        comp = Compound(children=trimmed)
    _STEP_CACHE[cache_key] = comp
    return comp


def fp_local_to_world(u: float, v_local: float, w_local: float, cfg: DaytonBeaconConfig = CFG) -> tuple[float, float, float]:
    """Map print-frame Front Faceplate `(u, v_local, w_local)` to assembled world `(X, Y, Z)`."""
    tilt_rad = cfg.tilt_rad
    v_c = cfg.fp_v_center
    inset = cfg.fp_front_lip + 0.2  # 2.0 mm behind outer sloped face
    cy = v_c * math.sin(tilt_rad) + inset * math.cos(tilt_rad)
    cz = v_c * math.cos(tilt_rad) - inset * math.sin(tilt_rad)
    y_w = cy - v_local * math.sin(tilt_rad) + w_local * math.cos(tilt_rad)
    z_w = cz - v_local * math.cos(tilt_rad) - w_local * math.sin(tilt_rad)
    return (u, y_w, z_w)


def place_faceplate(fp, cfg: DaytonBeaconConfig = CFG):
    """Transform print-oriented Front Faceplate into exact assembled pose behind Shell lip."""
    tilt = cfg.front_tilt_deg
    tilt_rad = cfg.tilt_rad
    p = fp.rotate(Axis.X, -(90.0 + tilt))

    v_c = cfg.fp_v_center
    inset = cfg.fp_front_lip + 0.2  # 2.0 mm behind outer sloped face
    cy = v_c * math.sin(tilt_rad) + inset * math.cos(tilt_rad)
    cz = v_c * math.cos(tilt_rad) - inset * math.sin(tilt_rad)
    return p.move(Location((0.0, cy, cz)))


def place_knob(knob, cfg: DaytonBeaconConfig = CFG, press_mm: float = 0.0):
    """Place Knurled Knob onto PID 5880 encoder shaft in assembled world coordinates."""
    tilt = cfg.front_tilt_deg
    tilt_rad = cfg.tilt_rad
    p = knob.rotate(Axis.X, 90.0 - tilt)

    v_enc = cfg.fp_v_center + cfg.oled_win_v_offset
    # Real PEC11 shaft tip on adafruit_5880.step sits at 11.9 mm past 3.0 mm faceplate
    # (total 21.4 mm from PCB front - 6.5 mm body - 3.0 mm faceplate = 11.9 mm).
    nominal_gap_from_fp = (11.9 - cfg.knob_bore_depth) - press_mm
    protrude = nominal_gap_from_fp - (cfg.fp_front_lip + 0.2)
    ky = v_enc * math.sin(tilt_rad) - protrude * math.cos(tilt_rad)
    kz = v_enc * math.cos(tilt_rad) + protrude * math.sin(tilt_rad)
    return p.move(Location((cfg.enc_u, ky, kz)))


def build_parts_dict(cfg: DaytonBeaconConfig = CFG) -> dict:
    body = build_body_assembled(cfg)
    base = build_base(cfg)
    faceplate = place_faceplate(build_faceplate_print(cfg), cfg)
    knob = place_knob(build_knob_print(cfg), cfg)

    dome_z = cfg.outer_height - 2.8
    dome_l = build_single_dome(cfg).move(Location((-cfg.dome_x, cfg.dome_y, dome_z)))
    dome_l.color = Color(0xF5A642)
    dome_l.label = "dome_needs_you"

    dome_r = build_single_dome(cfg).move(Location((cfg.dome_x, cfg.dome_y, dome_z)))
    dome_r.color = Color(0x3EDB82)
    dome_r.label = "dome_done"

    return {
        "body": body,
        "base": base,
        "faceplate": faceplate,
        "knob": knob,
        "dome_left": dome_l,
        "dome_right": dome_r,
    }


def _build_usbc_plug_tool(cfg: DaytonBeaconConfig = CFG):
    """External USB-C plug boot geometry (12 x 7 x 24 mm) aligned to Feather rear USB-C port."""
    fz_bot = cfg.base_floor_t + cfg.feather_standoff_h
    usbc_z = fz_bot + 2.67  # Verified from adafruit_5768.step (Z=0.57..4.77 -> center 2.67)
    # Plug starts seated just inside rear recess (Y = outer_depth - 1.5 .. outer_depth + 22.5)
    return Box(12.0, 24.0, 7.0).moved(
        Location((cfg.feather_x, cfg.outer_depth + 10.5, usbc_z))
    )


def build_assembly_spec(cfg: DaytonBeaconConfig = CFG) -> AssemblySpec:
    """Declarative `AssemblySpec` for `tools/simulate_assembly.py`."""
    tilt = cfg.front_tilt_deg
    tilt_rad = cfg.tilt_rad
    inward_normal = (0.0, math.cos(tilt_rad), -math.sin(tilt_rad))
    outward_normal = (0.0, -math.cos(tilt_rad), math.sin(tilt_rad))

    # Feather (PID 5768): USB-C faces +Y (rear wall), screw terminal faces -Y (front),
    # STEMMA QT faces +Z (straight up) on the +X side closest to the OLED.
    fy_rear = cfg.outer_depth - cfg.wall_t - 0.3
    feather_loc = (
        cfg.feather_x,
        fy_rear - 1.18 - 25.4,  # PCB 50.8 mm + 1.18 mm USB-C overhang fits flush inside rear wall
        cfg.base_floor_t + cfg.feather_standoff_h,
    )
    feather_rot = (0.0, 0.0, -90.0)

    # OLED (PID 938): glass is 2.00 mm on -Z of STEP -> PCB front sits at w_local = fp_thick + 2.0
    # Rz=180 places the flex ribbon at the bottom (+Y_fp) and active viewport +1.5 mm up!
    oled_loc = fp_local_to_world(cfg.oled_u, 0.0, cfg.fp_thick + 2.0, cfg)
    oled_rot = (-(90.0 + tilt), 0.0, 180.0)

    # Encoder (PID 5880): PEC11 body is 6.5 mm on -Z of STEP -> PCB front at w_local = fp_thick + 6.5
    enc_loc = fp_local_to_world(cfg.enc_u, -cfg.oled_win_v_offset, cfg.fp_thick + cfg.enc_body_h, cfg)
    enc_rot = (-(90.0 + tilt), 0.0, 0.0)

    # Knob center in world coordinates for 360 deg spin sweep
    knob_axis_origin = fp_local_to_world(cfg.enc_u, -cfg.oled_win_v_offset, -4.0, cfg)

    dome_z = cfg.outer_height - 2.8

    return AssemblySpec(
        name="dayton_beacon_v3",
        description=(
            "Dayton Deck v3 Open-Desk Electronics Sled + Slide-Over Shell verified against "
            "official Adafruit STEP models (PID 5768 Prop-Maker Feather, PID 938 1.3\" OLED, "
            "PID 5880 I2C QT Rotary Encoder), 50 mm STEMMA QT cables, knob click travel, "
            "and analytical FDM cantilever snap-fit checks."
        ),
        parts=(
            PartSpec(
                id="body",
                builder=lambda: build_body_assembled(cfg),
                color=(0.18, 0.20, 0.25),
                insertion_order=0,
                is_outer_shell=True,
                role="printed",
            ),
            PartSpec(
                id="faceplate",
                builder=lambda: place_faceplate(build_faceplate_print(cfg), cfg),
                color=(0.30, 0.48, 0.70),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, -70.0, 0.0),
                        steps=14,
                        label="Slide pre-wired Faceplate forward (-Y) underneath overhead LED rails",
                    ),
                ),
                role="printed",
            ),
            PartSpec(
                id="base",
                builder=lambda: build_base(cfg),
                color=(0.24, 0.58, 0.48),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, -70.0, 0.0),
                        steps=14,
                        label="Slide Open-Desk Electronics Sled forward (-Y) into Shell until detents click",
                    ),
                ),
                flex_zones=(
                    FlexZone(
                        name="base_detent_left",
                        bounds_min=(-65.4, 62.0, -0.2),
                        bounds_max=(-63.8, 72.5, 1.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=10.0,
                    ),
                    FlexZone(
                        name="base_detent_right",
                        bounds_min=(63.8, 62.0, -0.2),
                        bounds_max=(65.4, 72.5, 1.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=10.0,
                    ),
                ),
                expect_detent=True,
                role="printed",
            ),
            PartSpec(
                id="dome_left",
                builder=lambda: build_single_dome(cfg).moved(Location((-cfg.dome_x, cfg.dome_y, dome_z))),
                color=(0.96, 0.65, 0.26),
                insertion_order=4,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, -20.0),
                        steps=5,
                        label="Press left translucent alarm dome (-Z) into top deck",
                    ),
                ),
                role="printed",
            ),
            PartSpec(
                id="dome_right",
                builder=lambda: build_single_dome(cfg).moved(Location((cfg.dome_x, cfg.dome_y, dome_z))),
                color=(0.24, 0.86, 0.51),
                insertion_order=4,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, -20.0),
                        steps=5,
                        label="Press right translucent alarm dome (-Z) into top deck",
                    ),
                ),
                role="printed",
            ),
            PartSpec(
                id="knob",
                builder=lambda: place_knob(build_knob_print(cfg), cfg),
                color=(0.82, 0.45, 0.22),
                insertion_order=5,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 14.0 * math.cos(tilt_rad), -14.0 * math.sin(tilt_rad)),
                        steps=7,
                        label="Press knurled knob onto PID 5880 D-shaft along 22 deg axis",
                    ),
                ),
                role="printed",
            ),
        ),
        hardware=(
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=feather_loc,
                rotation_deg=feather_rot,
                active_ports=("stemma", "usb_c"),
                insertion_order=3,
                builder=lambda: load_vendor_hardware_solid("adafruit_5768"),
            ),
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=oled_loc,
                rotation_deg=oled_rot,
                active_ports=("stemma_left", "stemma_right"),
                insertion_order=3,
                builder=lambda: load_vendor_hardware_solid("adafruit_938"),
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=enc_loc,
                rotation_deg=enc_rot,
                active_ports=("stemma_left",),
                insertion_order=3,
                builder=lambda: load_vendor_hardware_solid("adafruit_5880"),
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=(
                    outward_normal,
                    inward_normal,
                    (1.0, 0.0, 0.0),
                    (-1.0, 0.0, 0.0),
                    (0.0, 0.0, 1.0),
                ),
                probe_distances_mm=(2.5, 5.0, 15.0),
                mode="assert_blocked",
                after_parts=("body", "base"),
                label="Faceplate captured forward by Shell lip, backward by Sled stops, and laterally",
            ),
            RetentionCheck(
                part_id="base",
                axes=((0.0, 1.0, 0.0),),
                probe_distances_mm=(5.0, 10.0, 20.0),
                mode="assert_detent",
                after_parts=("body",),
                label="Base Sled rear snap-detent tactile retention along +Y slide-out",
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click",
                part_id="knob",
                kind="linear",
                axis=inward_normal,
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.5,
                ignore_parts=("encoder",),
                label="Rotary knob 1.5 mm push-button click travel clear of faceplate & shell",
            ),
            ActuationCheck(
                id="knob_spin",
                part_id="knob",
                kind="rotary",
                axis=outward_normal,
                origin=knob_axis_origin,
                angle_deg=360.0,
                steps=12,
                ignore_parts=("encoder",),
                label="Rotary knob 360 deg free rotation sweep",
            ),
            ActuationCheck(
                id="usbc_plug_insert",
                part_id="usbc_plug",
                kind="plug_sweep",
                axis=(0.0, -1.0, 0.0),
                stroke_mm=14.0,
                steps=7,
                tool_builder=lambda: _build_usbc_plug_tool(cfg),
                ignore_parts=("feather",),
                label="External USB-C cable boot straight insertion into rear port",
            ),
        ),
        cables=(
            CableSpec(
                id="stemma_feather_to_oled",
                port_a="feather.stemma",
                port_b="oled.stemma_right",  # Rz=180 puts OLED stemma_right on -X facing Feather
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT Feather (upward) -> OLED left (-X)",
            ),
            CableSpec(
                id="stemma_oled_to_encoder",
                port_a="oled.stemma_left",  # Rz=180 puts OLED stemma_left on +X facing Encoder
                port_b="encoder.stemma_left",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
                label="50 mm STEMMA QT OLED right (+X) -> Encoder left (-X)",
            ),
        ),
        snap_fits=(
            SnapFitRef(
                id="base_detent_flex_beam",
                part_id="base",
                beam_length_mm=13.0,
                root_thickness_mm=1.8,
                beam_width_mm=3.8,
                deflection_mm=0.35,
                ramp_angle_deg=35.0,
                return_angle_deg=35.0,
                taper_ratio=1.0,
                material="PLA",
                beam_axis=(0.0, 1.0, 0.0),
                deflection_axis=(1.0, 0.0, 0.0),
                print_z_axis=(0.0, 0.0, 1.0),
                label="Base Sled XY-printed flex-slot snap-detent rail",
            ),
            SnapFitRef(
                id="feather_xy_latch",
                part_id="base",
                beam_length_mm=14.0,
                root_thickness_mm=1.8,
                beam_width_mm=6.0,
                deflection_mm=0.65,
                ramp_angle_deg=30.0,
                return_angle_deg=45.0,
                taper_ratio=1.0,
                material="PLA",
                beam_axis=(0.0, 1.0, 0.0),
                deflection_axis=(1.0, 0.0, 0.0),
                print_z_axis=(0.0, 0.0, 1.0),
                label="Feather tray XY-printed horizontal cantilever PCB latch (0% Z-layer tension)",
            ),
        ),
    )


ASSEMBLY_SPEC = build_assembly_spec(CFG)


def build(cfg: DaytonBeaconConfig = CFG):
    """Return full assembled multi-color Compound for 6-view visual inspection."""
    parts = build_parts_dict(cfg)
    return Compound(label="dayton_beacon_assembly", children=list(parts.values()))


if __name__ == "__main__":
    from tools.simulate_assembly import simulate_assembly

    report = simulate_assembly(ASSEMBLY_SPEC)
    print(report.format_terminal())
    raise SystemExit(report.exit_code)
