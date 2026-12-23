"""Zero-tape Drop-In Filament Drybox Hygrometer Sled v2 (4L Cereal Container).

v2 updates from v1 physical fit-test print:
- Removed raised side spool ramps and narrowed the flat middle ladder spine to 44 mm
  (from 66 mm) so it clears the container's inward finger-grip indents completely and
  sits cleanly between the Bambu spool flanges (zero spool lift).
- Narrowed both front and rear ends to a 54 mm upper width with 4.0 mm 45-deg bottom-side
  chamfers (46 mm flat bottom footprint) so the sled sits dead-flat in the bottom trough
  without riding up on curved container corners.
- Deeper front bezel coverage (39 mm LCD window, 4.0 mm bottom lip, 34 mm rear cutout)
  so the hygrometer feels solidly held while staying open-backed & easy to lift out.
- Narrower, flat-on-bed compliant rear leaf spring (46 mm span, 0.9 mm arms, no bottom
  chamfer) for crisp Layer 1 adhesion and smooth self-centering tension.
- Fits 4 sleds side-by-side on a single Bambu Lab X2D build plate; 0% supports.

Run inspection:
    uv run python tools/inspect_part.py models/drybox_hygrometer_sled.py
"""

from __future__ import annotations

import math

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Circle,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    Rectangle,
    Rotation,
    SlotOverall,
    add,
    extrude,
)

from models.lib.drybox_sled import CFG, DryboxSledConfig


def _cut_bottom_side_chamfers(part: Part, half_w: float, relief: float, y_len: float) -> Part:
    """Cut 45-deg bottom-left and bottom-right relief chamfers to clear container floor curves."""
    for side in (-1.0, 1.0):
        x_edge = side * half_w
        with BuildPart() as side_cham:
            with BuildSketch(Plane.XZ):
                if side > 0:
                    Polygon(
                        (x_edge - relief, -1.0),
                        (x_edge + 4.0, -1.0),
                        (x_edge + 4.0, relief),
                        (x_edge, relief),
                        (x_edge - relief, 0.0),
                    )
                else:
                    Polygon(
                        (x_edge - 4.0, -1.0),
                        (x_edge + relief, -1.0),
                        (x_edge + relief, 0.0),
                        (x_edge, relief),
                        (x_edge - 4.0, relief),
                    )
            extrude(amount=y_len, both=True)
        part = part - side_cham.part
    return part


def _build_front_pocket(c: DryboxSledConfig) -> Part:
    """Build the 3-deg forward-tilted top-loading hygrometer pocket."""
    tilt_loc = Location((0.0, c.y_front, 0.0)) * Rotation(c.wall_tilt_deg, 0.0, 0.0)

    outer_w = c.pocket_outer_w
    outer_d = c.pocket_outer_d
    z_pad_below = 2.0
    total_h = c.pocket_top_z + z_pad_below

    # 1. Outer solid shell in tilted frame
    pocket = Box(
        outer_w,
        outer_d,
        total_h,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, 0.0, -z_pad_below)))

    # 2. Internal hygrometer drop-in cavity (open at top)
    cav = Box(
        c.pocket_inner_w,
        c.pocket_inner_d,
        c.pocket_inner_h + 4.0,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, c.pocket_front_wall, c.pocket_floor_z)))
    pocket = pocket - cav

    # 3. Front U-shaped LCD display window (39 mm wide x 4 mm bottom lip -> solid bezel grip)
    win = Box(
        c.pocket_window_w,
        c.pocket_front_wall + 2.0,
        c.pocket_inner_h + 4.0,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, -1.0, c.pocket_floor_z + c.pocket_bottom_lip_h)))
    pocket = pocket - win

    # 4. Wide open rear back cutout (keeps sensor vents breathing + easy finger lift)
    rear_open = Box(
        c.pocket_rear_open_w,
        c.pocket_rear_wall + 2.0,
        c.pocket_inner_h + 4.0,
        align=(Align.CENTER, Align.MIN, Align.MIN),
    ).move(Location((0.0, c.pocket_front_wall + c.pocket_inner_d - 1.0, c.pocket_floor_z)))
    pocket = pocket - rear_open

    # 5. Pocket floor airflow vent slot (straight through to bottom)
    with BuildPart() as vent_cutter:
        with BuildSketch(Plane.XY.offset(-z_pad_below - 1.0)):
            with Locations((0.0, c.pocket_front_wall + c.pocket_inner_d / 2.0)):
                SlotOverall(28.0, 7.0)
        extrude(amount=c.pocket_floor_z + z_pad_below + 2.0)
    pocket = pocket - vent_cutter.part

    # Rotate into world frame and trim dead-flat at Z = 0
    world_pocket = pocket.move(tilt_loc)
    keep_above_bed = Box(
        outer_w + 20.0,
        outer_d + 20.0,
        c.pocket_top_z + 20.0,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    ).move(Location((0.0, c.y_front + outer_d / 2.0, 0.0)))
    world_pocket = world_pocket & keep_above_bed

    # 45-deg front-bottom relief chamfer clearing container bottom-front inner curve
    r_cham = c.bottom_fillet_relief
    with BuildPart() as front_cham:
        with BuildSketch(Plane.YZ):
            Polygon(
                (c.y_front - 5.0, -1.0),
                (c.y_front + r_cham, -1.0),
                (c.y_front + r_cham, 0.0),
                (c.y_front, r_cham),
                (c.y_front - 5.0, r_cham),
            )
        extrude(amount=outer_w + 10.0, both=True)
    world_pocket = world_pocket - front_cham.part

    # 45-deg bottom-left & bottom-right chamfers (54 mm -> 46 mm flat floor footprint)
    world_pocket = _cut_bottom_side_chamfers(
        world_pocket,
        half_w=outer_w / 2.0,
        relief=c.bottom_side_relief,
        y_len=c.sled_rigid_l + 20.0,
    )

    return world_pocket


def _build_middle_ladder(c: DryboxSledConfig) -> Part:
    """Build the narrow flat 44 mm open ladder linking front pocket and rear bay.

    Clears the container's inward finger-grip indents and sits cleanly between the
    Bambu spool flanges with zero raised ramps and zero spool lift.
    """
    y_start = c.y_front + c.pocket_outer_d - 2.0
    y_end = c.bay_floor_y_front + 2.0
    span_len = y_end - y_start
    span_cy = (y_start + y_end) / 2.0
    inner_cut_w = c.ladder_w - 2.0 * c.rail_w

    with BuildPart() as ladder:
        # Twin flat spine rails (X = +/-15..+/-22 mm)
        with BuildSketch(Plane.XY):
            with Locations((0.0, span_cy)):
                Rectangle(c.ladder_w, span_len)
            with Locations((0.0, span_cy)):
                Rectangle(inner_cut_w, span_len + 4.0, mode=Mode.SUBTRACT)
        extrude(amount=c.rail_h)

        # Two slim cross-braces keeping twin rails rigid and parallel
        for cy in (-30.0, 14.0):
            with BuildSketch(Plane.XY):
                with Locations((0.0, cy)):
                    Rectangle(c.ladder_w - c.rail_w, c.cross_brace_w)
            extrude(amount=c.rail_h)

    return ladder.part


def _build_rear_desiccant_bay(c: DryboxSledConfig) -> Part:
    """Build the open-top vented desiccant packet bay with 46 mm floor footprint."""
    tan_t = math.tan(c.wall_tilt_rad)
    y_r0 = c.y_rear
    y_r_top = y_r0 + c.bay_rear_top_z * tan_t

    outer_pts = [
        (c.bay_floor_y_front, 0.0),
        (y_r0, 0.0),
        (y_r_top, c.bay_rear_top_z),
        (c.bay_front_top_y, c.bay_front_top_z),
        (c.bay_floor_y_front, c.rail_h),
    ]

    wt = c.bay_wall_t
    front_y_off = wt * 1.25
    inner_pts = [
        (c.bay_floor_y_front + front_y_off, c.rail_h),
        (y_r0 - wt + c.rail_h * tan_t, c.rail_h),
        (y_r_top - wt + 6.0 * tan_t, c.bay_rear_top_z + 6.0),
        (c.bay_front_top_y + front_y_off + 2.0, c.bay_rear_top_z + 6.0),
        (c.bay_front_top_y + front_y_off, c.bay_front_top_z),
    ]

    with BuildPart() as bay:
        # Outer solid shell
        with BuildSketch(Plane.YZ):
            Polygon(*outer_pts)
        extrude(amount=c.bay_outer_w / 2.0, both=True)

        # Hollow interior pocket (open top)
        inner_w = c.bay_outer_w - 2.0 * wt
        with BuildSketch(Plane.YZ):
            Polygon(*inner_pts)
        extrude(amount=inner_w / 2.0, both=True, mode=Mode.SUBTRACT)

        # Side-wall 45-deg pointed-arch ventilation slots (solid continuous top rim, 0% overhangs)
        side_slots = [
            (74.0, 10.0, 26.0),
            (81.0, 10.0, 28.0),
            (88.0, 10.0, 30.0),
        ]
        slot_w = 4.0
        for sy, z0, z1 in side_slots:
            hw = slot_w / 2.0
            with BuildSketch(Plane.YZ):
                Polygon(
                    (sy - hw, z0),
                    (sy + hw, z0),
                    (sy + hw, z1 - hw),
                    (sy, z1),
                    (sy - hw, z1 - hw),
                )
            extrude(amount=c.bay_outer_w / 2.0 + 3.0, both=True, mode=Mode.SUBTRACT)

        # Rear-wall pointed-arch ventilation slots (clear of center spring post)
        rear_slot_w = 4.0
        for rx in (-16.0, -9.0, 9.0, 16.0):
            hw = rear_slot_w / 2.0
            peak_h = hw * 1.4
            z0, z1 = 17.5, 33.5
            with BuildSketch(Plane.XZ.offset(-(y_r0 - 6.0))):
                Polygon(
                    (rx - hw, z0),
                    (rx + hw, z0),
                    (rx + hw, z1 - peak_h),
                    (rx, z1),
                    (rx - hw, z1 - peak_h),
                )
            extrude(amount=-16.0, mode=Mode.SUBTRACT)

        # Floor ventilation slots (straight vertical cuts through Z = 0..rail_h)
        for sx in (-13.0, 0.0, 13.0):
            with BuildSketch(Plane.XY.offset(-1.0)):
                with Locations((sx, 76.0)):
                    SlotOverall(22.0, 5.0, rotation=90.0)
            extrude(amount=c.rail_h + 2.0, mode=Mode.SUBTRACT)

    part = bay.part

    # 45-deg rear-bottom relief chamfer (outside spring center post width so spring stays flat)
    r_cham = 2.5
    with BuildPart() as rear_cham:
        with BuildSketch(Plane.YZ):
            Polygon(
                (y_r0 - r_cham, -1.0),
                (y_r0 + 5.0, -1.0),
                (y_r0 + 5.0, r_cham),
                (y_r0, r_cham),
                (y_r0 - r_cham, 0.0),
            )
        extrude(amount=c.bay_outer_w + 10.0, both=True)
    part = part - rear_cham.part

    # 45-deg bottom-left & bottom-right chamfers (54 mm -> 46 mm flat floor footprint)
    part = _cut_bottom_side_chamfers(
        part,
        half_w=c.bay_outer_w / 2.0,
        relief=c.bottom_side_relief,
        y_len=c.sled_rigid_l + 20.0,
    )

    return part


def _build_rear_leaf_spring(c: DryboxSledConfig) -> Part:
    """Build a narrow (46 mm), flat-on-bed XY-printed compliant twin-wing leaf spring.

    Rests completely flat on Z = 0 with no bottom chamfer so Layer 1 adheres cleanly
    with zero stringing/wisps. Contacts only the flat center of the container rear wall.
    """
    y0 = c.y_rear - 2.6  # Overlap past rear-bottom chamfer into solid rear wall
    y_post_tip = c.y_rear + c.spring_post_d
    y_tip = c.y_rear + c.spring_uncompressed_reach
    x_tip = c.spring_arm_span_x
    t = c.spring_t
    tip_r = 1.4

    with BuildPart() as spring:
        # Center mounting post fusing solidly into rear bay wall from Z = 0
        with BuildSketch(Plane.XY):
            with Locations((0.0, (y0 + y_post_tip) / 2.0)):
                Rectangle(c.spring_post_w, y_post_tip - y0 + 0.2)
        extrude(amount=c.spring_h)

        # Two symmetric cantilevered leaf arms sweeping outward to rounded contact pads
        for side in (-1.0, 1.0):
            p0 = (side * (c.spring_post_w / 2.0 - 0.6), y_post_tip - 0.5)
            p1 = (side * (x_tip - tip_r), y_tip - tip_r)

            dx = p1[0] - p0[0]
            dy = p1[1] - p0[1]
            length = math.hypot(dx, dy)
            nx = -dy / length * side
            ny = dx / length * side
            if ny < 0:
                nx, ny = -nx, -ny

            half_t = t / 2.0
            arm_poly = [
                (p0[0] - nx * half_t, p0[1] - ny * half_t),
                (p1[0] - nx * half_t, p1[1] - ny * half_t),
                (p1[0] + nx * half_t, p1[1] + ny * half_t),
                (p0[0] + nx * half_t, p0[1] + ny * half_t),
            ]
            with BuildSketch(Plane.XY):
                Polygon(*arm_poly)
                with Locations((p1[0], p1[1])):
                    Circle(tip_r)
            extrude(amount=c.spring_h)

    return spring.part


def build(cfg: DryboxSledConfig = CFG) -> Part:
    """Build the complete v2 zero-tape drop-in drybox hygrometer sled seated on Z = 0."""
    front = _build_front_pocket(cfg)
    ladder = _build_middle_ladder(cfg)
    rear = _build_rear_desiccant_bay(cfg)
    spring = _build_rear_leaf_spring(cfg)

    with BuildPart() as merged:
        add(front)
        add(ladder)
        add(rear)
        add(spring)

    sled = merged.part
    sled = sled.move(Location((0.0, 0.0, -sled.bounding_box().min.Z)))
    return sled


if __name__ == "__main__":
    part = build()
    bb = part.bounding_box()
    print(f"Drybox Hygrometer Sled v2: {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm")
    print(f"Volume: {part.volume:.1f} mm^3 (~{part.volume * 0.00124 * 0.88:.1f} g real PLA est.)")
