"""Digital assembly & clearance verification for the Drybox Hygrometer Sled (v2).

Models realistic phantom envelopes for:
- Measured rectangular mini hygrometer (47 x 27 mm bezel, 44 x 25 x 13.7 mm body + clips)
- Bambu Lab 1 kg reusable spool (200 mm OD x 66.8 mm wide with realistic twin 2.9 mm flanges
  resting directly on the container floor straddling the 44 mm narrow middle ladder, plus
  192 mm OD wound filament drum between flanges)
- Standard silica desiccant packet (48 x 10 x 34 mm) seated inside the rear vented bay

Run verification + color-coded preview:
    uv run python -m models.drybox_hygrometer_sled_assembly
    uv run python tools/inspect_part.py models/drybox_hygrometer_sled_assembly.py --exports-dir <scratch>
"""

from __future__ import annotations

import math

from build123d import (
    Align,
    Axis,
    Box,
    Color,
    Compound,
    Cylinder,
    Location,
    Part,
    Rotation,
)

from models.drybox_hygrometer_sled import build as build_sled
from models.lib.drybox_sled import CFG, DryboxSledConfig


def build_phantom_hygrometer(c: DryboxSledConfig = CFG) -> Part:
    """Build phantom hygrometer seated inside the 3-deg tilted front pocket."""
    tilt_loc = Location((0.0, c.y_front, 0.0)) * Rotation(c.wall_tilt_deg, 0.0, 0.0)
    y0 = c.pocket_front_wall + 0.1
    z0 = c.pocket_floor_z + 0.1
    bezel_t = 2.0

    bezel = Box(
        c.hygro_bezel_w,
        bezel_t,
        c.hygro_bezel_h,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, y0, z0)))

    body = Box(
        47.6,
        c.hygro_depth - bezel_t,
        25.0,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, y0 + bezel_t, z0 + (c.hygro_bezel_h - 25.0) / 2.0)))

    return (bezel + body).move(tilt_loc)


def build_phantom_spool(c: DryboxSledConfig = CFG, y_offset: float = 0.0) -> Part:
    """Build realistic Bambu Lab 1 kg spool (twin 200 mm flanges + 192 mm filament core)."""
    flange_t = (c.spool_w - c.spool_flange_inner_w) / 2.0  # ~2.9 mm per flange
    flange_x = (c.spool_flange_inner_w + flange_t) / 2.0

    def _disc(radius: float, width: float, x_pos: float = 0.0) -> Part:
        return (
            Cylinder(
                radius=radius,
                height=width,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
            )
            .rotate(Axis.Y, 90.0)
            .move(Location((x_pos, 0.0, 0.0)))
        )

    left_flange = _disc(c.spool_od / 2.0, flange_t, -flange_x)
    right_flange = _disc(c.spool_od / 2.0, flange_t, flange_x)
    filament_core = _disc(96.0, c.spool_flange_inner_w + 0.2, 0.0)  # 192 mm OD full roll
    hub_cut = _disc(27.5, c.spool_w + 4.0, 0.0)

    spool = ((left_flange + right_flange + filament_core) - hub_cut).move(
        Location((0.0, y_offset, c.spool_center_z + 0.05))
    )
    return spool


def build_phantom_desiccant_packet(c: DryboxSledConfig = CFG) -> Part:
    """Build phantom silica gel packet (48 x 10 x 34 mm) seated inside the rear vented bay."""
    pkt = Box(
        48.0,
        10.0,
        34.0,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    pkt = pkt.move(Location((0.0, 85.5, c.rail_h + 0.3)) * Rotation(-c.wall_tilt_deg, 0.0, 0.0))
    return pkt


def build(c: DryboxSledConfig = CFG) -> Compound:
    """Return color-coded full assembly preview (sled + hygrometer + Bambu spool + packet)."""
    sled = build_sled(c)
    sled.color = Color(0.16, 0.62, 0.56)         # Teal printed sled

    hygro = build_phantom_hygrometer(c)
    hygro.color = Color(0.15, 0.17, 0.20)        # Matte black hygrometer

    spool = build_phantom_spool(c)
    spool.color = Color(0.90, 0.65, 0.22)        # Gold/orange Bambu filament spool

    packet = build_phantom_desiccant_packet(c)
    packet.color = Color(0.92, 0.93, 0.95)       # White silica desiccant packet

    return Compound(children=[sled, hygro, spool, packet])


def verify(c: DryboxSledConfig = CFG) -> bool:
    """Run quantitative 0.000 mm^3 boolean interference & clearance checks."""
    sled = build_sled(c)
    hygro = build_phantom_hygrometer(c)
    spool = build_phantom_spool(c)
    packet = build_phantom_desiccant_packet(c)

    checks = [
        ("sled vs hygrometer (seated)", sled, hygro),
        ("sled vs Bambu spool (centered, Z=0)", sled, spool),
        ("sled vs Bambu spool (rolled -6 mm fwd)", sled, build_phantom_spool(c, y_offset=-6.0)),
        ("sled vs desiccant packet", sled, packet),
        ("spool vs hygrometer", spool, hygro),
        ("spool vs desiccant packet", spool, packet),
    ]

    tilt_rad = c.wall_tilt_rad
    for step_mm in (10.0, 20.0, 30.0):
        dy = -step_mm * math.sin(tilt_rad)
        dz = step_mm * math.cos(tilt_rad)
        hygro_lifted = hygro.moved(Location((0.0, dy, dz)))
        checks.append((f"sled vs hygrometer drop-in (+{step_mm:.0f} mm)", sled, hygro_lifted))

    ok = True
    print("=== Drybox Hygrometer Sled v2 Digital Assembly Verification ===")
    for label, a, b in checks:
        inter = a & b
        vol = inter.volume if inter is not None else 0.0
        dist = a.distance_to(b)
        status = "PASS" if vol < 1e-3 else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"  [{status}] {label:42s} | overlap={vol:.4f} mm^3 | min_gap={dist:.2f} mm")

    # Analytical rear leaf spring bending strain check
    tip_r = 1.4
    arm_len = math.hypot(
        c.spring_arm_span_x - tip_r - (c.spring_post_w / 2.0 - 0.6),
        c.spring_uncompressed_reach - tip_r - (c.spring_post_d - 0.5),
    )
    for travel_mm in (2.0, 4.0, 5.5):
        strain_pct = (1.5 * c.spring_t * travel_mm / (arm_len * arm_len)) * 100.0
        print(f"  [INFO] Rear leaf spring (L={arm_len:.1f} mm, t={c.spring_t} mm) @ {travel_mm:.1f} mm travel -> {strain_pct:.2f}% peak strain")

    bb = sled.bounding_box()
    est_real_g = sled.volume / 1000.0 * 1.24 * 0.88
    print(f"  [INFO] Sled v2 dims: {bb.size.X:.1f} W x {bb.size.Y:.1f} L (rigid {c.sled_rigid_l:.1f} + spring) x {bb.size.Z:.1f} H mm")
    print(f"  [INFO] Floor contact widths: 46.0 mm ends / 44.0 mm middle ladder | Est. real sliced PLA: ~{est_real_g:.0f} g")

    return ok


if __name__ == "__main__":
    passed = verify()
    raise SystemExit(0 if passed else 1)
