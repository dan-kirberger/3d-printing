"""Unit tests for port plug keep-out & interior 3D cable slack validation (`tools/sim/cables.py`)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Align, Box, BuildPart, Locations, Mode

from models.lib.assembly_spec import AssemblySpec, CableSpec, HardwareRef, PartSpec
from models.lib.vendor_parts import compute_port_world_pose, get_vendor_part
from tools.sim.cables import (
    _compile_obstacle_data,
    _segment_hits_triangles,
    _shape_to_trimeshes,
    build_port_keepout_solid,
    check_port_keepouts,
    compute_cable_length_and_bend_allowance,
    route_cable_3d,
    run_cables,
)
from tools.sim.report import CheckStatus, SimulationReport
from tools.simulate_assembly import simulate_assembly


# ---------------------------------------------------------------------------
# Helpers: lightweight synthetic build123d enclosures
# ---------------------------------------------------------------------------


def _make_base_plate(width_x: float = 160.0, depth_y: float = 80.0, thickness_z: float = 2.0):
    """Flat baseplate spanning Z = 0..thickness_z, centered in XY."""
    with BuildPart() as bp:
        Box(width_x, depth_y, thickness_z, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return bp.part


def _make_cheek_wall(x_center: float, y_center: float = 0.0, z_base: float = 2.0):
    """Vertical enclosure cheek wall (`3 mm` thick along X, `40 mm` wide in Y, `20 mm` tall)."""
    with BuildPart() as bp:
        with Locations((x_center, y_center, z_base)):
            Box(3.0, 40.0, 20.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return bp.part


def _make_hollow_enclosure(width_x: float = 120.0, depth_y: float = 100.0, height_z: float = 34.0, wall: float = 3.0):
    """Closed hollow enclosure with open interior cavity (`Z = wall .. height_z - wall`)."""
    with BuildPart() as bp:
        Box(width_x, depth_y, height_z, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, wall)):
            Box(
                width_x - 2.0 * wall,
                depth_y - 2.0 * wall,
                height_z - 2.0 * wall,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )
    return bp.part


def _make_closed_box_with_bulkhead(*, with_window: bool) -> object:
    """Closed hollow box (120 x 70 x 36 mm) split at X=0 by a solid internal bulkhead.

    When `with_window=True`, carves a 16 x 16 mm routing window on the +Y side (`Y = +20 mm`)
    so an interior cable must detour around the bulkhead wall rather than crossing straight
    along `Y = 0`.
    """
    with BuildPart() as bp:
        # Outer shell: X in [-60, 60], Y in [-35, 35], Z in [0, 36]
        Box(120.0, 70.0, 36.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Hollow interior: X in [-57, 57], Y in [-32, 32], Z in [3, 33]
        with Locations((0.0, 0.0, 3.0)):
            Box(114.0, 64.0, 30.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
        # Solid internal bulkhead at X in [-2, 2] spanning full interior Y and Z
        with Locations((0.0, 0.0, 3.0)):
            Box(4.0, 64.0, 30.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        if with_window:
            # Cutout window at Y in [12, 28], Z in [10, 26]
            with Locations((0.0, 20.0, 10.0)):
                Box(10.0, 16.0, 16.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    return bp.part


def _polyline_length(pts: list[tuple[float, float, float]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        a = np.array(pts[i], dtype=np.float64)
        b = np.array(pts[i + 1], dtype=np.float64)
        total += float(np.linalg.norm(b - a))
    return total


# ---------------------------------------------------------------------------
# 1. Keep-out solid geometry & bend allowance unit tests
# ---------------------------------------------------------------------------


def test_build_port_keepout_solid_orientation_and_volume() -> None:
    # Horizontal port (-X exit, e.g. USB-C: 12 mm wide in Y, 7 mm tall in Z, 24 mm deep along -X)
    solid_x = build_port_keepout_solid(
        world_origin=(-20.0, 0.0, 5.0),
        world_exit_dir=(-1.0, 0.0, 0.0),
        keepout_box=(12.0, 7.0, 24.0),
        standoff_mm=0.5,
    )
    bb_x = solid_x.bounding_box()
    assert solid_x.volume == pytest.approx(12.0 * 7.0 * 24.0, rel=1e-4)
    assert bb_x.max.X == pytest.approx(-20.5, abs=1e-4)
    assert bb_x.min.X == pytest.approx(-44.5, abs=1e-4)
    assert bb_x.max.Y - bb_x.min.Y == pytest.approx(12.0, abs=1e-4)
    assert bb_x.max.Z - bb_x.min.Z == pytest.approx(7.0, abs=1e-4)

    # Vertical port (+Z exit, e.g. Feather STEMMA QT: 7 x 5 x 12 mm along +Z)
    solid_z = build_port_keepout_solid(
        world_origin=(6.92, 4.83, 5.87),
        world_exit_dir=(0.0, 0.0, 1.0),
        keepout_box=(7.0, 5.0, 12.0),
        standoff_mm=0.5,
    )
    bb_z = solid_z.bounding_box()
    assert solid_z.volume == pytest.approx(7.0 * 5.0 * 12.0, rel=1e-4)
    assert bb_z.min.Z == pytest.approx(6.37, abs=1e-4)
    assert bb_z.max.Z == pytest.approx(18.37, abs=1e-4)
    assert bb_z.max.X - bb_z.min.X == pytest.approx(7.0, abs=1e-4)
    assert bb_z.max.Y - bb_z.min.Y == pytest.approx(5.0, abs=1e-4)


def test_compute_cable_length_and_bend_allowance_properties() -> None:
    # Straight run: zero bend allowance
    length_s, bend_s = compute_cable_length_and_bend_allowance(
        [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (25.0, 0.0, 0.0)],
        min_bend_radius_mm=6.0,
    )
    assert length_s == pytest.approx(25.0, abs=1e-6)
    assert bend_s == pytest.approx(0.0, abs=1e-6)

    # Sharp 90-degree corner vs discretized 90-degree arc have identical cumulative bend allowance
    sharp_pts = [(0.0, 0.0, 0.0), (20.0, 0.0, 0.0), (20.0, 20.0, 0.0)]
    len_sharp, bend_sharp = compute_cable_length_and_bend_allowance(sharp_pts, min_bend_radius_mm=6.0)
    assert len_sharp == pytest.approx(40.0, abs=1e-6)
    assert bend_sharp > 0.0

    # Replace corner with 5-point circular arc of radius 6 mm turning 90 deg
    arc_pts = [(0.0, 0.0, 0.0)]
    for a in np.linspace(0.0, math.pi / 2.0, 5):
        arc_pts.append((14.0 + 6.0 * math.sin(float(a)), 6.0 - 6.0 * math.cos(float(a)), 0.0))
    arc_pts.append((20.0, 20.0, 0.0))
    _, bend_arc = compute_cable_length_and_bend_allowance(arc_pts, min_bend_radius_mm=6.0)
    assert bend_arc == pytest.approx(bend_sharp, rel=1e-3)

    # Larger min_bend_radius_mm increases bend allowance proportionally
    _, bend_large = compute_cable_length_and_bend_allowance(sharp_pts, min_bend_radius_mm=12.0)
    assert bend_large == pytest.approx(2.0 * bend_sharp, rel=1e-6)


# ---------------------------------------------------------------------------
# 2. Port Keep-Out Checks (FAIL on cheek wall clash, PASS on open wall)
# ---------------------------------------------------------------------------


def test_port_keepout_fails_when_cheek_wall_blocks_stemma_port() -> None:
    # OLED (`adafruit_938`) seated at (0, 0, 2). Its `stemma_left` exits -X from X=-17.34
    # with keepout extending X in [-17.84, -29.84]. Place cheek wall right across X=-22!
    spec = AssemblySpec(
        name="blocked_stemma_keepout",
        parts=(
            PartSpec(id="base_plate", builder=_make_base_plate),
            PartSpec(id="left_cheek_wall", builder=lambda: _make_cheek_wall(x_center=-22.0)),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(0.0, 0.0, 2.0),
                active_ports=("stemma_left",),
            ),
        ),
    )

    results = check_port_keepouts(spec)
    assert len(results) == 1
    chk = results[0]
    assert chk.category == "cables"
    assert chk.status == CheckStatus.FAIL
    assert "oled.stemma_left" in chk.name
    assert "oled.stemma_left" in chk.message
    assert "left_cheek_wall" in chk.message
    assert chk.metrics["clash_mm3"] > 0.1
    assert "left_cheek_wall" in chk.metrics["offending_obstacles"]
    # Exact analytical overlap: 3 mm wall * 7 mm width * 4.5 mm height = 94.5 mm^3
    assert chk.metrics["offending_obstacles"]["left_cheek_wall"] == pytest.approx(94.5, rel=0.05)


def test_port_keepout_passes_with_open_wall_clearance() -> None:
    # Move cheek wall out to X = -36 mm (clear of keep-out ending at X = -29.84 mm)
    spec = AssemblySpec(
        name="clear_stemma_keepout",
        parts=(
            PartSpec(id="base_plate", builder=_make_base_plate),
            PartSpec(id="left_cheek_wall", builder=lambda: _make_cheek_wall(x_center=-36.0)),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(0.0, 0.0, 2.0),
                active_ports=("stemma_left",),
            ),
        ),
    )

    results = check_port_keepouts(spec)
    assert len(results) == 1
    chk = results[0]
    assert chk.status == CheckStatus.PASS
    assert chk.metrics["port"] == "oled.stemma_left"
    assert chk.metrics["clash_mm3"] == 0.0
    assert chk.metrics["offending_obstacles"] == {}


def test_port_keepout_detects_clash_with_other_hardware_but_ignores_self() -> None:
    # Place rotary encoder (`adafruit_5880`) directly in front of OLED's `stemma_right` keepout
    # OLED stemma_right exits +X from X=+17.34 to +29.84. Encoder PCB is 25.4 mm wide, so
    # centering encoder at X=+34 puts its left edge at X=+21.3 (deep inside OLED's keepout!).
    spec = AssemblySpec(
        name="hardware_to_hardware_keepout_clash",
        parts=(PartSpec(id="base_plate", builder=_make_base_plate),),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(0.0, 0.0, 2.0),
                active_ports=("stemma_right",),
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(34.0, 0.0, 2.0),
                active_ports=("stemma_right",),
            ),
        ),
    )

    results = {r.metrics["port"]: r for r in check_port_keepouts(spec)}
    assert results["oled.stemma_right"].status == CheckStatus.FAIL
    assert "encoder" in results["oled.stemma_right"].metrics["offending_obstacles"]
    assert "oled" not in results["oled.stemma_right"].metrics["offending_obstacles"]
    # Encoder's own right-side port exits into open air and must PASS
    assert results["encoder.stemma_right"].status == CheckStatus.PASS
    assert results["encoder.stemma_right"].metrics["clash_mm3"] == 0.0


# ---------------------------------------------------------------------------
# 3. Cable Routing & Slack Classification (FAIL short, PASS close, WARN tight)
# ---------------------------------------------------------------------------


def test_short_50mm_stemma_cable_across_70mm_span_fails_negative_slack() -> None:
    # OLED on left (-45, 0, 2) -> stemma_left exits -X at X=-62.34
    # Feather on right (+35, 0, 2) -> stemma exits +Z at X=+41.92 (> 100 mm apart!)
    spec = AssemblySpec(
        name="too_short_stemma_cable",
        parts=(PartSpec(id="base_plate", builder=lambda: _make_base_plate(180.0, 80.0, 2.0)),),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(-45.0, 0.0, 2.0),
                active_ports=("stemma_left",),
            ),
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=(35.0, 0.0, 2.0),
                active_ports=("stemma",),
            ),
        ),
        cables=(
            CableSpec(
                id="oled_to_feather",
                port_a="oled.stemma_left",
                port_b="feather.stemma",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
            ),
        ),
    )

    report = SimulationReport(assembly_name=spec.name)
    run_cables(spec, report)

    assert len(report.cable_routes) == 1
    route = report.cable_routes[0]
    assert route.cable_id == "oled_to_feather"
    assert route.status == CheckStatus.FAIL
    assert route.routed_length_mm > 70.0
    assert route.slack_mm < 0.0
    assert len(route.waypoints_3d) >= 2

    cable_checks = [c for c in report.checks if c.name == "cable:oled_to_feather"]
    assert len(cable_checks) == 1
    assert cable_checks[0].status == CheckStatus.FAIL
    assert report.overall_status == CheckStatus.FAIL
    assert report.exit_code == 1


def test_repositioned_boards_close_together_pass_with_collision_free_waypoints() -> None:
    # Reposition OLED directly above Feather inside an open hollow enclosure cavity:
    # Enclosure interior: X in [-57, +57], Y in [-47, +47], Z in [3, 31]
    # OLED at (0, +24, 3) -> stemma_right at (+17.34, +24.0, 6.05) exiting +X (clear of +57 wall)
    # Feather at (0, -8, 3) -> stemma at (+6.92, -3.17, 8.87) exiting +Z (clear of Z=31 lid)
    # Both port keep-outs are completely clear and a 60 mm STEMMA QT cable routes with >= 5 mm slack
    enclosure_builder = lambda: _make_hollow_enclosure(120.0, 100.0, 34.0, wall=3.0)  # noqa: E731
    spec = AssemblySpec(
        name="close_boards_pass",
        parts=(PartSpec(id="enclosure_shell", builder=enclosure_builder),),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(0.0, 24.0, 3.0),
                active_ports=("stemma_right",),
            ),
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=(0.0, -8.0, 3.0),
                active_ports=("stemma",),
            ),
        ),
        cables=(
            CableSpec(
                id="oled_to_feather",
                port_a="oled.stemma_right",
                port_b="feather.stemma",
                length_mm=60.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
            ),
        ),
    )

    report = SimulationReport(assembly_name=spec.name)
    run_cables(spec, report)

    assert len(report.cable_routes) == 1
    route = report.cable_routes[0]
    assert route.status == CheckStatus.PASS
    assert route.slack_mm >= 5.0
    assert len(route.waypoints_3d) >= 3

    # Verify exact start & end anchors match compute_port_world_pose
    oled_pt, _ = compute_port_world_pose(
        get_vendor_part("adafruit_938").ports["stemma_right"], (0.0, 24.0, 3.0)
    )
    feather_pt, _ = compute_port_world_pose(
        get_vendor_part("adafruit_5768").ports["stemma"], (0.0, -8.0, 3.0)
    )
    assert route.waypoints_3d[0] == pytest.approx(oled_pt, abs=1e-4)
    assert route.waypoints_3d[-1] == pytest.approx(feather_pt, abs=1e-4)

    # Verify routed interior segments do not intersect the enclosure shell
    shell_obs = _compile_obstacle_data(_shape_to_trimeshes(enclosure_builder()))
    for i in range(len(route.waypoints_3d) - 1):
        p0 = np.array(route.waypoints_3d[i], dtype=np.float64)
        p1 = np.array(route.waypoints_3d[i + 1], dtype=np.float64)
        assert not _segment_hits_triangles(p0, p1, shell_obs)

    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0


def test_tight_slack_classifies_as_warn() -> None:
    # Two boards side-by-side: OLED stemma_right facing Encoder stemma_left across open gap.
    # OLED at (-28, 0, 2) -> stemma_right at (-10.66, 0, 5.05) exiting +X
    # Encoder at (+24, 0, 2) -> stemma_left at (+11.36, 0, 5.05) exiting -X
    # Straight span = 22.02 mm, zero bend allowance -> choose length_mm = 25.0, min_slack_mm = 6.0
    # Expected slack ~ 2.98 mm (0 <= slack < min_slack_mm) => WARN!
    spec = AssemblySpec(
        name="tight_slack_warn",
        parts=(PartSpec(id="base_plate", builder=lambda: _make_base_plate(120.0, 60.0, 2.0)),),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(-28.0, 0.0, 2.0),
                active_ports=("stemma_right",),
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(24.0, 0.0, 2.0),
                active_ports=("stemma_left",),
            ),
        ),
        cables=(
            CableSpec(
                id="tight_jumper",
                port_a="oled.stemma_right",
                port_b="encoder.stemma_left",
                length_mm=25.0,
                min_slack_mm=6.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
            ),
        ),
    )

    report = SimulationReport(assembly_name=spec.name)
    run_cables(spec, report)

    assert len(report.cable_routes) == 1
    route = report.cable_routes[0]
    assert route.status == CheckStatus.WARN
    assert 0.0 <= route.slack_mm < 6.0

    cable_checks = [c for c in report.checks if c.name == "cable:tight_jumper"]
    assert len(cable_checks) == 1
    assert cable_checks[0].status == CheckStatus.WARN
    assert report.overall_status == CheckStatus.WARN
    assert report.exit_code == 0


# ---------------------------------------------------------------------------
# 4. Bulkhead A* Detour Around Solid Wall & Sealed Cavity Failure
# ---------------------------------------------------------------------------


def test_astar_routes_around_solid_bulkhead_through_side_window() -> None:
    box_with_window = _make_closed_box_with_bulkhead(with_window=True)
    obs_meshes = _shape_to_trimeshes(box_with_window)
    obs_data = _compile_obstacle_data(obs_meshes)

    # Port A on left side of bulkhead, Port B on right side, directly facing across X=0 wall at Y=-10
    start_pt = (-30.0, -10.0, 18.0)
    start_dir = (1.0, 0.0, 0.0)
    end_pt = (30.0, -10.0, 18.0)
    end_dir = (-1.0, 0.0, 0.0)

    # Confirm the straight line really is blocked by the bulkhead!
    assert _segment_hits_triangles(
        np.array(start_pt, dtype=np.float64),
        np.array(end_pt, dtype=np.float64),
        obs_data,
    )

    waypoints = route_cable_3d(
        start_pt,
        start_dir,
        end_pt,
        end_dir,
        obs_meshes,
        wire_diameter_mm=2.0,
        min_bend_radius_mm=6.0,
        voxel_pitch_mm=3.0,
    )
    assert waypoints is not None
    assert waypoints[0] == pytest.approx(start_pt, abs=1e-4)
    assert waypoints[-1] == pytest.approx(end_pt, abs=1e-4)

    # Path must detour through the +Y window (Y in [12, 28]) so max Y > 10 and length > straight line (60 mm)
    max_y = max(wp[1] for wp in waypoints)
    assert max_y > 10.0
    routed_len = _polyline_length(waypoints)
    straight_len = 60.0
    assert routed_len > straight_len + 15.0

    # Every single segment of the routed polyline must be completely collision-free!
    for i in range(len(waypoints) - 1):
        p0 = np.array(waypoints[i], dtype=np.float64)
        p1 = np.array(waypoints[i + 1], dtype=np.float64)
        assert not _segment_hits_triangles(p0, p1, obs_data), (
            f"Routed segment {i} ({waypoints[i]} -> {waypoints[i + 1]}) intersected bulkhead!"
        )


def test_completely_sealed_bulkhead_returns_none() -> None:
    sealed_box = _make_closed_box_with_bulkhead(with_window=False)
    obs_meshes = _shape_to_trimeshes(sealed_box)

    waypoints = route_cable_3d(
        start_pt=(-30.0, 0.0, 18.0),
        start_dir=(1.0, 0.0, 0.0),
        end_pt=(30.0, 0.0, 18.0),
        end_dir=(-1.0, 0.0, 0.0),
        obstacle_meshes=obs_meshes,
        wire_diameter_mm=2.0,
        min_bend_radius_mm=6.0,
        voxel_pitch_mm=3.0,
    )
    assert waypoints is None


def test_cable_referenced_ports_are_auto_checked_and_sealed_enclosure_fails_in_run_cables() -> None:
    # Boards seated on opposite sides of a sealed bulkhead (`active_ports=()` on both,
    # relying on spec.cables to activate `oled.stemma_right` and `encoder.stemma_left`).
    spec = AssemblySpec(
        name="sealed_bulkhead_run_cables",
        parts=(
            PartSpec(
                id="sealed_shell",
                builder=lambda: _make_closed_box_with_bulkhead(with_window=False),
            ),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(-35.0, 0.0, 3.0),
                active_ports=(),
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(35.0, 0.0, 3.0),
                active_ports=(),
            ),
        ),
        cables=(
            CableSpec(
                id="blocked_jumper",
                port_a="oled.stemma_right",
                port_b="encoder.stemma_left",
                length_mm=100.0,
            ),
        ),
    )

    report = SimulationReport(assembly_name=spec.name)
    run_cables(spec, report)

    # Both cable-referenced ports must have been checked for plug keep-out clearance
    keepout_ports = {
        c.metrics["port"] for c in report.checks if c.name.startswith("port_keepout:")
    }
    assert keepout_ports == {"oled.stemma_right", "encoder.stemma_left"}

    # Cable route must FAIL cleanly with empty waypoints & negative slack
    assert len(report.cable_routes) == 1
    route = report.cable_routes[0]
    assert route.status == CheckStatus.FAIL
    assert route.waypoints_3d == []
    assert route.slack_mm < 0.0
    assert report.overall_status == CheckStatus.FAIL
    assert report.exit_code == 1


# ---------------------------------------------------------------------------
# 5. End-to-End `simulate_assembly(spec, checks=["cables"])` & SKIP Behavior
# ---------------------------------------------------------------------------


def test_run_cables_skips_cleanly_when_no_ports_or_cables() -> None:
    spec = AssemblySpec(
        name="mechanical_only",
        parts=(PartSpec(id="base_plate", builder=_make_base_plate),),
    )
    report = simulate_assembly(spec, checks=["cables"])
    cable_checks = [c for c in report.checks if c.category == "cables"]
    assert len(cable_checks) == 1
    assert cable_checks[0].status == CheckStatus.SKIP
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0


def test_simulate_assembly_end_to_end_cables_phase() -> None:
    # Full end-to-end enclosure with OLED + Feather + rotated Rotary Encoder + two STEMMA QT cables
    spec = AssemblySpec(
        name="e2e_stemma_enclosure",
        parts=(
            PartSpec(id="base_plate", builder=lambda: _make_base_plate(180.0, 110.0, 2.0)),
            PartSpec(id="far_left_wall", builder=lambda: _make_cheek_wall(x_center=-82.0)),
        ),
        hardware=(
            HardwareRef(
                id="oled",
                vendor_part_id="adafruit_938",
                location=(-45.0, 0.0, 2.0),
                active_ports=("stemma_left", "stemma_right"),
            ),
            HardwareRef(
                id="feather",
                vendor_part_id="adafruit_5768",
                location=(15.0, 0.0, 2.0),
                active_ports=("stemma",),
            ),
            HardwareRef(
                id="encoder",
                vendor_part_id="adafruit_5880",
                location=(15.0, 32.0, 2.0),
                rotation_deg=(0.0, 0.0, 90.0),
                active_ports=("stemma_right",),
            ),
        ),
        cables=(
            CableSpec(
                id="i2c_oled",
                port_a="oled.stemma_right",
                port_b="feather.stemma",
                length_mm=85.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
            ),
            CableSpec(
                id="i2c_encoder",
                port_a="feather.stemma",
                port_b="encoder.stemma_right",
                length_mm=80.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=2.0,
            ),
        ),
    )

    report = simulate_assembly(spec, checks=["cables"])

    # Schema + 4 port keep-out checks + 2 cable slack checks
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0
    assert len(report.cable_routes) == 2

    keepout_checks = [c for c in report.checks if c.name.startswith("port_keepout:")]
    assert len(keepout_checks) == 4
    assert all(c.status == CheckStatus.PASS for c in keepout_checks)

    route_checks = [c for c in report.checks if c.name.startswith("cable:")]
    assert len(route_checks) == 2
    assert all(c.status == CheckStatus.PASS for c in route_checks)

    # Ensure full report serializes cleanly to JSON & renders terminal/markdown summaries
    raw_json = report.to_json()
    restored = SimulationReport.from_json(raw_json)
    assert restored == report
    assert "i2c_oled" in report.format_terminal()
    assert "i2c_encoder" in report.format_markdown()
