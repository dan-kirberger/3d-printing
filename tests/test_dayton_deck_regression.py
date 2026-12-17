"""End-to-end Dayton Deck (`dayton_beacon`) v1 vs. v2 assembly regression suite.

Validates every acceptance criterion from Epic #1 across all simulation subsystems:
- Swept insertion kinematics & FlexZone snap-detent detection (`tools.sim.kinematics`)
- 6-DOF post-assembly retention & slide-out detent probes (`tools.sim.kinematics`)
- Linear click-travel & 360° rotary actuation sweeps (`tools.sim.kinematics`)
- Verified vendor hardware port keep-outs & 3D collision-free cable slack (`tools.sim.cables`)
- Analytical PLA cantilever snap-fit strain & XY print-orientation checks (`models.lib.snap_fit`)
- Headless MP4 & GIF assembly video rendering (`tools.sim.video`)
"""

from __future__ import annotations

from pathlib import Path

import imageio.v3 as iio
import pytest

from tests.fixtures.dayton_deck import (
    BASE_DETENT_TRAVEL_MM,
    FEATHER_Z,
    build_dayton_deck_v1_spec,
    build_dayton_deck_v2_spec,
)
from tools.sim.report import CheckResult, CheckStatus, SimulationReport
from tools.simulate_assembly import simulate_assembly


def _check_by_name(report: SimulationReport, name: str) -> CheckResult:
    matches = [c for c in report.checks if c.name == name]
    assert len(matches) == 1, f"Expected exactly 1 check named {name!r}, found {len(matches)}"
    return matches[0]


def test_dayton_deck_v1_flags_all_four_real_world_failures() -> None:
    """Dayton Deck v1 must reproduce and flag all four real-world v1 mechanical & wiring failures."""
    spec = build_dayton_deck_v1_spec()
    assert spec.validate() == []

    report = simulate_assembly(spec)

    # Overall simulation must FAIL with exit code 1
    assert report.overall_status == CheckStatus.FAIL
    assert report.exit_code == 1

    # 1. Faceplate forward escape (-Y) in flat open front rebate -> retention FAIL
    fp_ret = _check_by_name(report, "retention_faceplate_assert_blocked")
    assert fp_ret.category == "retention"
    assert fp_ret.status == CheckStatus.FAIL
    assert "-Y" in fp_ret.metrics["failed_axes"]
    assert fp_ret.metrics["axes"]["-Y"]["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    # 2. Slide-in rear base missing snap-detent -> kinematics WARN + retention assert_detent FAIL
    base_ins = _check_by_name(report, "insert_base")
    assert base_ins.category == "kinematics"
    assert base_ins.status == CheckStatus.WARN
    assert base_ins.metrics["detent_click_travel_mm"] is None
    assert base_ins.metrics["peak_flex_overlap_mm3"] == pytest.approx(0.0, abs=1e-4)

    base_ret = _check_by_name(report, "retention_base_assert_detent")
    assert base_ret.category == "retention"
    assert base_ret.status == CheckStatus.FAIL
    assert "+Y" in base_ret.metrics["failed_axes"]
    assert base_ret.metrics["axes"]["+Y"]["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    # 3. Rotary knob bottomed out (0 mm gap) against faceplate -> 1.5 mm button-press actuation FAIL
    knob_click = _check_by_name(report, "knob_click")
    assert knob_click.category == "actuation"
    assert knob_click.status == CheckStatus.FAIL
    assert knob_click.metrics["initial_clearance_mm"] == pytest.approx(0.0, abs=0.05)
    assert knob_click.metrics["min_clearance_mm"] < 1.0
    assert knob_click.metrics["max_clash_mm3"] > 10.0
    assert "faceplate" in knob_click.metrics["clashing_obstacles"]

    # 4a. Far-right Feather cheek wall blocking STEMMA QT port keep-out -> cables FAIL
    feather_port = _check_by_name(report, "port_keepout:feather.stemma")
    assert feather_port.category == "cables"
    assert feather_port.status == CheckStatus.FAIL
    assert feather_port.metrics["clash_mm3"] > 10.0
    assert "base" in feather_port.metrics["offending_obstacles"]

    # 4b. 50 mm STEMMA QT cable (oled.stemma_left -> feather.stemma) exceeds slack budget -> cables FAIL
    feather_cable = _check_by_name(report, "cable:stemma_oled_to_feather")
    assert feather_cable.category == "cables"
    assert feather_cable.status == CheckStatus.FAIL
    assert feather_cable.metrics["path_found"] is True
    assert feather_cable.metrics["routed_length_mm"] > 50.0
    assert feather_cable.metrics["slack_mm"] < 0.0

    route_map = {r.cable_id: r for r in report.cable_routes}
    assert route_map["stemma_oled_to_feather"].status == CheckStatus.FAIL
    assert route_map["stemma_oled_to_feather"].slack_mm < 0.0


def test_dayton_deck_v2_passes_all_checks_and_renders_video(tmp_path: Path) -> None:
    """Dayton Deck v2 must pass every kinematic, retention, actuation, cable, snap-fit & video check."""
    spec = build_dayton_deck_v2_spec()
    assert spec.validate() == []

    report = simulate_assembly(
        spec,
        video_formats=["gif", "mp4"],
        out_dir=tmp_path,
    )

    # Overall PASS: exit code 0, zero FAIL checks, zero WARN checks (every check PASS)
    assert report.exit_code == 0
    assert report.overall_status == CheckStatus.PASS
    assert [c for c in report.checks if c.status == CheckStatus.FAIL] == []
    assert [c for c in report.checks if c.status == CheckStatus.WARN] == []
    assert all(c.status == CheckStatus.PASS for c in report.checks)

    traj_map = {t.part_id: t for t in report.trajectories}

    # 1. Faceplate upward +Z insertion PASS & full 6-DOF retention PASS
    fp_ins = _check_by_name(report, "insert_faceplate")
    assert fp_ins.status == CheckStatus.PASS
    assert fp_ins.metrics["peak_rigid_clash_mm3"] == pytest.approx(0.0, abs=1e-4)
    assert fp_ins.metrics["seated_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    fp_ret = _check_by_name(report, "retention_faceplate_assert_blocked")
    assert fp_ret.status == CheckStatus.PASS
    assert fp_ret.metrics["failed_axes"] == []
    assert set(fp_ret.metrics["axes"].keys()) == {"+X", "-X", "+Y", "-Y", "+Z", "-Z"}

    # 2. Slide-in base symmetric snap-detent click @ 60 mm, 0.000 mm^3 seated, assert_detent PASS
    base_ins = _check_by_name(report, "insert_base")
    assert base_ins.status == CheckStatus.PASS
    assert base_ins.metrics["detent_click_travel_mm"] == pytest.approx(
        BASE_DETENT_TRAVEL_MM, abs=0.5
    )
    assert base_ins.metrics["peak_flex_overlap_mm3"] > 1.0
    assert base_ins.metrics["seated_clash_mm3"] == pytest.approx(0.0, abs=1e-4)
    assert traj_map["base"].detent_click_travel_mm == pytest.approx(BASE_DETENT_TRAVEL_MM, abs=0.5)

    base_ret = _check_by_name(report, "retention_base_assert_detent")
    assert base_ret.status == CheckStatus.PASS
    assert base_ret.metrics["axes"]["+Y"]["peak_clash_mm3"] > 1.0

    # 3. Feather drop-in -Z with snap-over PCB clip spike at world Z = 7.65 mm & 0.000 mm^3 seated
    feather_ins = _check_by_name(report, "insert_feather")
    assert feather_ins.status == CheckStatus.PASS
    assert feather_ins.metrics["seated_clash_mm3"] == pytest.approx(0.0, abs=1e-4)
    assert feather_ins.metrics["peak_flex_overlap_mm3"] > 0.5
    feather_traj = traj_map["feather"]
    assert feather_traj.detent_click_travel_mm is not None
    click_samples = [s for s in feather_traj.samples if s.event == "detent_click"]
    assert len(click_samples) == 1
    assert FEATHER_Z + click_samples[0].offset_mm[2] == pytest.approx(7.65, abs=0.05)

    # 4. Rotary knob 1.5 mm click-travel (>= 1.0 mm remaining clearance) & 360 deg spin PASS
    knob_click = _check_by_name(report, "knob_click")
    assert knob_click.status == CheckStatus.PASS
    assert knob_click.metrics["initial_clearance_mm"] == pytest.approx(3.0, abs=0.05)
    assert knob_click.metrics["min_clearance_mm"] >= 1.0
    assert knob_click.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    knob_spin = _check_by_name(report, "knob_spin")
    assert knob_spin.status == CheckStatus.PASS
    assert knob_spin.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    # 5. All active port keep-outs clear (0.000 mm^3) & both 50 mm STEMMA QT cables PASS with slack
    for port_fqn in (
        "oled.stemma_left",
        "oled.stemma_right",
        "encoder.stemma_left",
        "feather.stemma",
        "feather.usb_c",
    ):
        pk = _check_by_name(report, f"port_keepout:{port_fqn}")
        assert pk.status == CheckStatus.PASS
        assert pk.metrics["clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    route_map = {r.cable_id: r for r in report.cable_routes}
    for cable_id in ("stemma_oled_to_feather", "stemma_oled_to_encoder"):
        chk = _check_by_name(report, f"cable:{cable_id}")
        assert chk.status == CheckStatus.PASS
        assert chk.metrics["slack_mm"] >= 5.0
        route = route_map[cable_id]
        assert route.status == CheckStatus.PASS
        assert route.slack_mm >= 5.0
        assert len(route.waypoints_3d) >= 2

    # 6. Cantilever snap-fit beam PASS (PLA strain safe & XY continuous perimeter orientation)
    sf_chk = _check_by_name(report, "base_detent_clip")
    assert sf_chk.category == "snap_fits"
    assert sf_chk.status == CheckStatus.PASS
    assert sf_chk.metrics["material"] == "PLA"
    assert sf_chk.metrics["max_strain_pct"] < 1.5
    assert sf_chk.metrics["z_layer_delamination_risk"] is False
    assert sf_chk.metrics["z_layer_alignment"] == pytest.approx(0.0, abs=1e-6)

    # 7. Both MP4 and GIF animation files exist and are valid non-empty media payloads
    mp4_path = tmp_path / "dayton_beacon_v2_assembly_sim.mp4"
    gif_path = tmp_path / "dayton_beacon_v2_assembly_sim.gif"
    assert mp4_path.is_file() and mp4_path.stat().st_size > 4096
    assert gif_path.is_file() and gif_path.stat().st_size > 4096

    # Validate GIF header and frame decode
    assert gif_path.read_bytes()[:6] in (b"GIF87a", b"GIF89a")
    gif_frame = iio.imread(gif_path, index=0)
    assert gif_frame.ndim == 3 and gif_frame.shape[0] > 0 and gif_frame.shape[1] > 0

    # Validate MP4 ISO BMFF ftyp container header and frame decode
    mp4_head = mp4_path.read_bytes()[:32]
    assert b"ftyp" in mp4_head
    mp4_frame = next(iter(iio.imiter(mp4_path)))
    assert mp4_frame.ndim == 3 and mp4_frame.shape == (600, 800, 3)
