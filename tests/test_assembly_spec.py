"""Unit tests for the declarative `ASSEMBLY_SPEC` schema, `tools/sim/report.py`,
`tools/simulate_assembly.py` CLI/plugin dispatch, and `models/bt_gantry_assembly.py`.
"""

from __future__ import annotations

import json
import sys
import types
from dataclasses import FrozenInstanceError, dataclass
from pathlib import Path

import pytest

from models.bt_gantry_assembly import ASSEMBLY_SPEC as BT_GANTRY_SPEC
from models.bt_gantry_assembly import build_assembly_spec as build_bt_gantry_spec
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
    parse_port_ref,
)
from tools import simulate_assembly
from tools.sim.report import (
    CableRouteResult,
    CheckResult,
    CheckStatus,
    PartTrajectory,
    SimulationReport,
    TrajectorySample,
)


def _dummy_builder() -> str:
    return "dummy_shape"


def _make_valid_spec() -> AssemblySpec:
    return AssemblySpec(
        name="demo_enclosure",
        description="Synthetic enclosure assembly exercising all spec fields.",
        camera_views=("iso", "front"),
        parts=(
            PartSpec(
                id="base",
                builder=_dummy_builder,
                final_location=(0.0, 0.0, 0.0),
                color=(0.2, 0.2, 0.25),
                insertion_order=0,
                is_outer_shell=True,
                role="printed",
            ),
            PartSpec(
                id="lid",
                builder=_dummy_builder,
                final_location=(0.0, 0.0, 20.0),
                color=(0.3, 0.6, 0.8),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -30.0), steps=10, label="Drop lid"),
                ),
                flex_zones=(
                    FlexZone(
                        name="left_latch",
                        bounds_min=(-22.0, -5.0, 15.0),
                        bounds_max=(-18.0, 5.0, 21.0),
                        expected_min_mm3=0.1,
                        expected_max_mm3=5.0,
                    ),
                ),
                expect_detent=True,
                is_outer_shell=True,
            ),
        ),
        hardware=(
            HardwareRef(
                id="mcu_pcb",
                vendor_part_id="adafruit_qt_py_rp2040",
                location=(0.0, 0.0, 4.0),
                active_ports=("usbc", "stemma_qt"),
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 0.0, -15.0), steps=8),),
            ),
            HardwareRef(
                id="sensor_pcb",
                vendor_part_id="adafruit_stemma_bme280",
                location=(25.0, 0.0, 4.0),
                active_ports=("stemma_qt",),
                insertion_order=1,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="mcu_pcb",
                axes=((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
                probe_distances_mm=(1.0, 5.0, 15.0),
                mode="assert_blocked",
                after_parts=("base", "lid"),
                label="PCB trapped inside closed shell",
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="lid_release",
                part_id="lid",
                kind="linear",
                axis=(0.0, 0.0, 1.0),
                stroke_mm=5.0,
                steps=5,
                ignore_parts=("base",),
            ),
            ActuationCheck(
                id="usbc_plug_insert",
                part_id="usbc_boot",
                kind="plug_sweep",
                axis=(0.0, 1.0, 0.0),
                origin=(0.0, -25.0, 6.0),
                stroke_mm=12.0,
                tool_builder=_dummy_builder,
            ),
        ),
        cables=(
            CableSpec(
                id="i2c_harness",
                port_a="mcu_pcb.stemma_qt",
                port_b="sensor_pcb.stemma_qt",
                length_mm=50.0,
                min_slack_mm=5.0,
                min_bend_radius_mm=6.0,
                wire_diameter_mm=1.8,
                label="STEMMA QT jumper",
            ),
        ),
        snap_fits=(
            SnapFitRef(
                id="lid_clip_left",
                part_id="lid",
                beam_length_mm=10.0,
                root_thickness_mm=1.6,
                beam_width_mm=5.0,
                deflection_mm=1.2,
                ramp_angle_deg=30.0,
                return_angle_deg=45.0,
                material="PLA",
                beam_axis=(0.0, 0.0, -1.0),
                deflection_axis=(1.0, 0.0, 0.0),
                print_z_axis=(0.0, 0.0, 1.0),
            ),
        ),
    )


# ---------------------------------------------------------------------------
# 1. AssemblySpec schema & validation tests
# ---------------------------------------------------------------------------


def test_valid_assembly_spec_passes_validation_and_metadata_json() -> None:
    spec = _make_valid_spec()
    assert spec.validate() == []

    # InsertionStep motion convention: offset_at(t) = -t * delta
    step = spec.parts[1].insertion_path[0]
    assert step.travel_mm == pytest.approx(30.0)
    assert step.offset_at(1.0) == pytest.approx((0.0, 0.0, 30.0))
    assert step.offset_at(0.5) == pytest.approx((0.0, 0.0, 15.0))
    assert step.offset_at(0.0) == pytest.approx((0.0, 0.0, 0.0))

    # Ordering & lookup helpers
    assert [b.id for b in spec.ordered_bodies()] == ["base", "mcu_pcb", "sensor_pcb", "lid"]
    assert set(spec.part_map().keys()) == {"base", "lid"}
    assert set(spec.hardware_map().keys()) == {"mcu_pcb", "sensor_pcb"}

    # JSON-safe metadata excludes callables
    meta = spec.to_metadata_dict()
    encoded = json.dumps(meta)
    decoded = json.loads(encoded)
    assert decoded["name"] == "demo_enclosure"
    assert len(decoded["parts"]) == 2
    assert "builder" not in decoded["parts"][0]
    assert decoded["actuation_checks"][1]["has_tool_builder"] is True
    assert decoded["cables"][0]["port_a"] == "mcu_pcb.stemma_qt"


def test_assembly_spec_dataclasses_are_frozen() -> None:
    spec = _make_valid_spec()
    with pytest.raises(FrozenInstanceError):
        spec.name = "mutated"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        spec.parts[0].insertion_order = 99  # type: ignore[misc]


def test_parse_port_ref_validation() -> None:
    assert parse_port_ref("mcu_pcb.stemma_qt") == ("mcu_pcb", "stemma_qt")
    for bad in ("", "no_dot", "a.b.c", ".port", "hw.", " hw.port", "hw.port "):
        with pytest.raises(ValueError):
            parse_port_ref(bad)


def test_validate_catches_duplicate_ids_and_body_collisions() -> None:
    spec = AssemblySpec(
        name="dup_test",
        parts=(
            PartSpec(id="shell", builder=_dummy_builder),
            PartSpec(id="shell", builder=_dummy_builder),
        ),
        hardware=(
            HardwareRef(id="shell", vendor_part_id="v1"),
            HardwareRef(id="pcb", vendor_part_id="v2", active_ports=("p1", "p2")),
            HardwareRef(id="pcb", vendor_part_id="v3"),
        ),
        cables=(
            CableSpec(id="c1", port_a="pcb.p1", port_b="pcb.p2", length_mm=30.0),
            CableSpec(id="c1", port_a="pcb.p1", port_b="pcb.p2", length_mm=30.0),
        ),
        snap_fits=(
            SnapFitRef(
                id="sf1",
                part_id="shell",
                beam_length_mm=8.0,
                root_thickness_mm=1.5,
                beam_width_mm=4.0,
                deflection_mm=1.0,
            ),
            SnapFitRef(
                id="sf1",
                part_id="shell",
                beam_length_mm=8.0,
                root_thickness_mm=1.5,
                beam_width_mm=4.0,
                deflection_mm=1.0,
            ),
        ),
    )
    errors = spec.validate()
    joined = "\n".join(errors)
    assert "Duplicate part id 'shell'" in joined
    assert "Hardware id 'shell' collides" in joined
    assert "Duplicate hardware id 'pcb'" in joined
    assert "Duplicate cable id 'c1'" in joined
    assert "Duplicate snap_fit id 'sf1'" in joined


def test_validate_catches_bad_port_refs_retention_and_zero_axes() -> None:
    spec = AssemblySpec(
        name="bad_refs",
        parts=(
            PartSpec(
                id="body",
                builder=_dummy_builder,
                insertion_path=(InsertionStep(delta=(0.0, 0.0, 0.0), steps=0),),
                flex_zones=(
                    FlexZone(
                        name="bad_box",
                        bounds_min=(5.0, 0.0, 0.0),
                        bounds_max=(1.0, 2.0, 2.0),
                        expected_min_mm3=3.0,
                        expected_max_mm3=1.0,
                    ),
                ),
            ),
        ),
        hardware=(
            HardwareRef(id="hw1", vendor_part_id="v1", active_ports=("usb",)),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="missing_part",
                axes=((0.0, 0.0, 0.0),),
                probe_distances_mm=(-1.0,),
                after_parts=("ghost",),
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="a1",
                part_id="missing_act_part",
                kind="linear",
                axis=(0.0, 0.0, 0.0),
                stroke_mm=0.0,
                steps=0,
            ),
            ActuationCheck(
                id="a2",
                part_id="body",
                kind="rotary",
                axis=(0.0, 0.0, 1.0),
                angle_deg=0.0,
            ),
        ),
        cables=(
            CableSpec(id="bad_fmt", port_a="not_dotted", port_b="hw1.usb", length_mm=20.0),
            CableSpec(id="bad_port", port_a="hw1.missing", port_b="ghost.p1", length_mm=20.0),
            CableSpec(id="self_loop", port_a="hw1.usb", port_b="hw1.usb", length_mm=-5.0),
        ),
        snap_fits=(
            SnapFitRef(
                id="bad_snap",
                part_id="unknown_part",
                beam_length_mm=10.0,
                root_thickness_mm=1.6,
                beam_width_mm=5.0,
                deflection_mm=1.0,
                beam_axis=(0.0, 1.0, 0.0),
                deflection_axis=(0.0, -2.0, 0.0),  # collinear with beam_axis
                print_z_axis=(0.0, 0.0, 0.0),
            ),
        ),
    )
    errors = spec.validate()
    joined = "\n".join(errors)

    assert "non-zero motion vector" in joined
    assert "steps must be >= 1" in joined
    assert "bounds_min.X" in joined
    assert "expected_max_mm3" in joined
    assert "missing_part" in joined
    assert "non-zero finite 3-tuple" in joined
    assert "probe_distances_mm[0]" in joined
    assert "ghost" in joined
    assert "missing_act_part" in joined
    assert "stroke_mm must be non-zero" in joined
    assert "angle_deg must be non-zero" in joined
    assert "must use '<hardware_id>.<port_name>'" in joined
    assert "not listed in hardware 'hw1' active_ports" in joined
    assert "unknown hardware id 'ghost'" in joined
    assert "connects port 'hw1.usb' to itself" in joined
    assert "length_mm must be > 0.0" in joined
    assert "unknown_part" in joined
    assert "must not be collinear" in joined


# ---------------------------------------------------------------------------
# 2. SimulationReport JSON round-trip, exit codes, and formatters
# ---------------------------------------------------------------------------


def test_simulation_report_json_roundtrip_and_formatters() -> None:
    report = SimulationReport(
        assembly_name="demo_enclosure",
        checks=[
            CheckResult("schema", "assembly_spec", CheckStatus.PASS, "Valid spec", {"parts": 2}),
            CheckResult("snap_fits", "lid_clip_left", CheckStatus.WARN, "High strain (82% allowable)"),
            CheckResult("cables", "cable_routing", CheckStatus.SKIP, "Runner not installed"),
        ],
        trajectories=[
            PartTrajectory(
                part_id="lid",
                samples=[
                    TrajectorySample(1.0, 0.0, (0.0, 0.0, 30.0), 0.0, False, "start"),
                    TrajectorySample(0.2, 24.0, (0.0, 0.0, 6.0), 1.45, True, "detent_peak"),
                    TrajectorySample(0.0, 30.0, (0.0, 0.0, 0.0), 0.0, False, "seated"),
                ],
                peak_clash_mm3=1.45,
                detent_click_travel_mm=24.0,
                status=CheckStatus.PASS,
            )
        ],
        cable_routes=[
            CableRouteResult(
                cable_id="i2c_harness",
                port_a="mcu_pcb.stemma_qt",
                port_b="sensor_pcb.stemma_qt",
                waypoints_3d=[(0.0, 0.0, 4.0), (12.5, 4.0, 4.0), (25.0, 0.0, 4.0)],
                routed_length_mm=31.2,
                bend_allowance_mm=6.0,
                cable_length_mm=50.0,
                slack_mm=12.8,
                status=CheckStatus.PASS,
                message="Clean channel clearance",
            )
        ],
        video_path="renders/demo_enclosure_assembly.mp4",
        elapsed_s=1.25,
    )

    assert report.overall_status == CheckStatus.WARN
    assert report.exit_code == 0

    # Round-trip via JSON string and dict
    raw_json = report.to_json()
    restored = SimulationReport.from_dict(json.loads(raw_json))
    assert restored == report
    assert SimulationReport.from_json(raw_json) == report

    # Terminal formatter
    term = report.format_terminal()
    assert "demo_enclosure" in term
    assert "Overall: WARN" in term
    assert "[PASS]" in term and "[WARN]" in term and "[SKIP]" in term
    assert "detent @ 24.00 mm" in term
    assert "i2c_harness" in term
    assert "renders/demo_enclosure_assembly.mp4" in term

    # Markdown formatter
    md = report.format_markdown()
    assert "## Assembly Simulation Report — `demo_enclosure`" in md
    assert "⚠️ WARN" in md
    assert "### Trajectories" in md
    assert "### Cable Routes" in md
    assert "`renders/demo_enclosure_assembly.mp4`" in md


def test_simulation_report_exit_code_semantics() -> None:
    empty = SimulationReport("empty")
    assert empty.overall_status == CheckStatus.SKIP
    assert empty.exit_code == 0

    only_skip = SimulationReport(
        "skipped",
        checks=[CheckResult("kinematics", "insertion", CheckStatus.SKIP, "not yet")],
    )
    assert only_skip.overall_status == CheckStatus.SKIP
    assert only_skip.exit_code == 0

    passed = SimulationReport(
        "ok",
        checks=[
            CheckResult("schema", "spec", CheckStatus.PASS, "ok"),
            CheckResult("cables", "cables", CheckStatus.SKIP, "not yet"),
        ],
    )
    assert passed.overall_status == CheckStatus.PASS
    assert passed.exit_code == 0

    failed_check = SimulationReport(
        "bad",
        checks=[
            CheckResult("schema", "spec", CheckStatus.PASS, "ok"),
            CheckResult("kinematics", "insertion", CheckStatus.FAIL, "clash"),
        ],
    )
    assert failed_check.overall_status == CheckStatus.FAIL
    assert failed_check.exit_code == 1

    failed_cable = SimulationReport(
        "bad_cable",
        checks=[CheckResult("schema", "spec", CheckStatus.PASS, "ok")],
        cable_routes=[
            CableRouteResult(
                cable_id="c1",
                port_a="a.1",
                port_b="b.1",
                waypoints_3d=[],
                routed_length_mm=80.0,
                bend_allowance_mm=10.0,
                cable_length_mm=50.0,
                slack_mm=-40.0,
                status=CheckStatus.FAIL,
                message="Too short",
            )
        ],
    )
    assert failed_cable.overall_status == CheckStatus.FAIL
    assert failed_cable.exit_code == 1


# ---------------------------------------------------------------------------
# 3. tools/simulate_assembly.py CLI loading & dynamic plugin dispatch
# ---------------------------------------------------------------------------


def test_load_assembly_spec_supports_attribute_and_factory(tmp_path: Path) -> None:
    attr_script = tmp_path / "attr_asm.py"
    attr_script.write_text(
        "from models.lib.assembly_spec import AssemblySpec, PartSpec\n"
        "ASSEMBLY_SPEC = AssemblySpec(name='from_attr', parts=(PartSpec(id='p1', builder=lambda: None),))\n",
        encoding="utf-8",
    )
    assert simulate_assembly.load_assembly_spec(attr_script).name == "from_attr"

    fn_script = tmp_path / "fn_asm.py"
    fn_script.write_text(
        "from models.lib.assembly_spec import AssemblySpec, PartSpec\n"
        "def build_assembly_spec():\n"
        "    return AssemblySpec(name='from_fn', parts=(PartSpec(id='p1', builder=lambda: None),))\n",
        encoding="utf-8",
    )
    assert simulate_assembly.load_assembly_spec(fn_script).name == "from_fn"

    empty_script = tmp_path / "empty_asm.py"
    empty_script.write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="ASSEMBLY_SPEC"):
        simulate_assembly.load_assembly_spec(empty_script)


def test_parse_checks_arg() -> None:
    assert simulate_assembly.parse_checks_arg(None) == list(simulate_assembly.ALL_CHECKS)
    assert simulate_assembly.parse_checks_arg("kinematics, retention, kinematics") == [
        "kinematics",
        "retention",
    ]
    with pytest.raises(ValueError, match="Unknown check"):
        simulate_assembly.parse_checks_arg("kinematics,bogus")


def test_simulate_assembly_skips_missing_runners_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    # Ensure optional runner modules appear absent regardless of future wave merges
    monkeypatch.setattr(simulate_assembly, "_load_optional_callable", lambda mod, fn: None)
    spec = _make_valid_spec()
    report = simulate_assembly.simulate_assembly(spec, video_formats=("mp4",))

    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0
    by_cat = {c.category: c.status for c in report.checks}
    assert by_cat["schema"] == CheckStatus.PASS
    assert by_cat["kinematics"] == CheckStatus.SKIP
    assert by_cat["retention"] == CheckStatus.SKIP
    assert by_cat["actuation"] == CheckStatus.SKIP
    assert by_cat["cables"] == CheckStatus.SKIP
    assert by_cat["snap_fits"] == CheckStatus.SKIP
    assert by_cat["video"] == CheckStatus.SKIP


def test_simulate_assembly_dispatches_to_mocked_plugin_runners(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[str] = []

    fake_kin = types.ModuleType("tools.sim.kinematics")

    def _run_kin(spec: AssemblySpec, report: SimulationReport) -> None:
        calls.append("kinematics")
        report.checks.append(CheckResult("kinematics", "sweep", CheckStatus.PASS, "0 clash"))

    def _run_ret(spec: AssemblySpec, report: SimulationReport) -> None:
        calls.append("retention")
        report.checks.append(CheckResult("retention", "ret", CheckStatus.PASS, "blocked"))

    def _run_act(spec: AssemblySpec, report: SimulationReport) -> None:
        calls.append("actuation")
        report.checks.append(CheckResult("actuation", "act", CheckStatus.PASS, "clear"))

    fake_kin.run_kinematics = _run_kin  # type: ignore[attr-defined]
    fake_kin.run_retention = _run_ret  # type: ignore[attr-defined]
    fake_kin.run_actuation = _run_act  # type: ignore[attr-defined]

    fake_cables = types.ModuleType("tools.sim.cables")

    def _run_cables(spec: AssemblySpec, report: SimulationReport) -> None:
        calls.append("cables")
        report.checks.append(CheckResult("cables", "i2c_harness", CheckStatus.PASS, "12mm slack"))

    fake_cables.run_cables = _run_cables  # type: ignore[attr-defined]

    @dataclass
    class _FakeSnapEval:
        passed: bool
        safety_factor: float
        max_strain: float
        mating_force_n: float

    fake_snap = types.ModuleType("models.lib.snap_fit")

    def _eval_snap(ref: SnapFitRef) -> _FakeSnapEval:
        calls.append(f"snap:{ref.id}")
        return _FakeSnapEval(passed=True, safety_factor=1.85, max_strain=0.011, mating_force_n=6.2)

    fake_snap.evaluate_snap_fit_ref = _eval_snap  # type: ignore[attr-defined]

    fake_video = types.ModuleType("tools.sim.video")

    def _render_video(
        spec: AssemblySpec, report: SimulationReport, out_dir: Path, fmt: str = "mp4"
    ) -> Path:
        calls.append(f"video:{fmt}")
        out_path = out_dir / f"{spec.name}.{fmt}"
        out_path.write_bytes(b"fake")
        return out_path

    fake_video.render_assembly_video = _render_video  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "tools.sim.kinematics", fake_kin)
    monkeypatch.setitem(sys.modules, "tools.sim.cables", fake_cables)
    monkeypatch.setitem(sys.modules, "models.lib.snap_fit", fake_snap)
    monkeypatch.setitem(sys.modules, "tools.sim.video", fake_video)

    fake_coverage = types.ModuleType("tools.sim.coverage")

    def _run_coverage(spec: AssemblySpec, report: SimulationReport) -> None:
        calls.append("coverage")

    fake_coverage.run_coverage = _run_coverage  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tools.sim.coverage", fake_coverage)

    spec = _make_valid_spec()
    report = simulate_assembly.simulate_assembly(
        spec,
        video_formats=("mp4", "gif"),
        out_dir=tmp_path,
    )

    assert calls == [
        "kinematics",
        "retention",
        "actuation",
        "cables",
        "snap:lid_clip_left",
        "coverage",
        "video:mp4",
        "video:gif",
    ]
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0
    assert report.video_path == str(tmp_path / "demo_enclosure.gif")
    snap_checks = [c for c in report.checks if c.category == "snap_fits"]
    assert len(snap_checks) == 1
    assert snap_checks[0].status == CheckStatus.PASS
    assert snap_checks[0].metrics["safety_factor"] == pytest.approx(1.85)


def test_cli_json_output_and_invalid_spec_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    valid_script = tmp_path / "valid_asm.py"
    valid_script.write_text(
        "from models.lib.assembly_spec import AssemblySpec, PartSpec\n"
        "ASSEMBLY_SPEC = AssemblySpec(name='cli_ok', parts=(PartSpec(id='p1', builder=lambda: None),))\n",
        encoding="utf-8",
    )
    rc = simulate_assembly.main([str(valid_script), "--json", "--checks", "snap_fits", "--no-video"])
    captured = capsys.readouterr()
    assert rc == 0
    parsed = json.loads(captured.out)
    assert parsed["assembly_name"] == "cli_ok"
    assert parsed["overall_status"] == "PASS"
    assert parsed["exit_code"] == 0

    invalid_script = tmp_path / "invalid_asm.py"
    invalid_script.write_text(
        "from models.lib.assembly_spec import AssemblySpec\n"
        "ASSEMBLY_SPEC = AssemblySpec(name='', parts=())\n",
        encoding="utf-8",
    )
    rc_bad = simulate_assembly.main([str(invalid_script), "--json"])
    captured_bad = capsys.readouterr()
    assert rc_bad == 1
    parsed_bad = json.loads(captured_bad.out)
    assert parsed_bad["overall_status"] == "FAIL"
    assert parsed_bad["exit_code"] == 1
    assert parsed_bad["checks"][0]["category"] == "schema"


# ---------------------------------------------------------------------------
# 4. Reference real-workspace model: models/bt_gantry_assembly.py
# ---------------------------------------------------------------------------


def test_bt_gantry_assembly_spec_is_valid_and_matches_play_mode_docking() -> None:
    spec = build_bt_gantry_spec()
    assert spec.to_metadata_dict() == BT_GANTRY_SPEC.to_metadata_dict()
    assert BT_GANTRY_SPEC.validate() == []
    assert spec.validate() == []
    assert spec.name == "bt_gantry_play_assembly"

    parts = spec.part_map()
    assert set(parts.keys()) == {"gantry_tray", "gantry_tower"}

    tray = parts["gantry_tray"]
    tower = parts["gantry_tower"]
    assert tray.insertion_order == 0
    assert tray.final_location == pytest.approx((0.0, -42.0, 0.0))

    assert tower.insertion_order == 1
    assert tower.final_location == pytest.approx((0.0, 0.0, 0.0))
    assert len(tower.insertion_path) == 1
    assert tower.insertion_path[0].delta[0] == 0.0
    assert tower.insertion_path[0].delta[1] == 0.0
    assert tower.insertion_path[0].delta[2] < 0.0  # slides downward along -Z

    # Retention checks cover lateral X/Y blocking + upward +Z undocking
    blocked = [r for r in spec.retention_checks if r.mode == "assert_blocked"]
    free = [r for r in spec.retention_checks if r.mode == "allow_free"]
    assert len(blocked) == 1
    assert len(blocked[0].axes) == 4
    assert len(free) == 1
    assert free[0].axes == ((0.0, 0.0, 1.0),)

    # Metadata must serialize cleanly to JSON
    meta_json = json.dumps(spec.to_metadata_dict())
    assert "bt_gantry_play_assembly" in meta_json


def test_discover_assembly_specs_and_cli_all_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Real workspace discovery should find bt_gantry_assembly.py and skip non-spec assemblies
    real_specs = simulate_assembly.discover_assembly_specs()
    real_names = [p.name for p in real_specs]
    assert "bt_gantry_assembly.py" in real_names
    assert "kitchen_drawer_assembly.py" not in real_names

    # Synthetic directory discovery + --all + --markdown-summary
    (tmp_path / "good_assembly.py").write_text(
        "from models.lib.assembly_spec import AssemblySpec, PartSpec\n"
        "ASSEMBLY_SPEC = AssemblySpec(name='batch_good', parts=(PartSpec(id='p1', builder=lambda: None),))\n",
        encoding="utf-8",
    )
    (tmp_path / "factory_assembly.py").write_text(
        "from models.lib.assembly_spec import AssemblySpec, PartSpec\n"
        "def build_assembly_spec():\n"
        "    return AssemblySpec(name='batch_factory', parts=(PartSpec(id='p1', builder=lambda: None),))\n",
        encoding="utf-8",
    )
    (tmp_path / "plain_assembly.py").write_text("def build(): return None\n", encoding="utf-8")
    (tmp_path / "standalone_part.py").write_text("ASSEMBLY_SPEC = None\n", encoding="utf-8")

    discovered = simulate_assembly.discover_assembly_specs(tmp_path)
    assert [p.name for p in discovered] == ["factory_assembly.py", "good_assembly.py"]

    monkeypatch.setattr(simulate_assembly, "discover_assembly_specs", lambda: discovered)
    md_out = tmp_path / "summary.md"
    rc = simulate_assembly.main(
        ["--all", "--no-video", "--checks", "snap_fits", "--json", "--markdown-summary", str(md_out)]
    )
    captured = capsys.readouterr()
    assert rc == 0
    payload = json.loads(captured.out)
    assert payload["total"] == 2
    assert payload["failed"] == 0
    assert [a["assembly_name"] for a in payload["assemblies"]] == ["batch_factory", "batch_good"]

    md_text = md_out.read_text(encoding="utf-8")
    assert "batch_factory" in md_text
    assert "batch_good" in md_text

    # Add a failing assembly and verify --all exits 1
    (tmp_path / "bad_assembly.py").write_text(
        "from models.lib.assembly_spec import AssemblySpec\n"
        "ASSEMBLY_SPEC = AssemblySpec(name='', parts=())\n",
        encoding="utf-8",
    )
    all_with_bad = [tmp_path / "bad_assembly.py", *discovered]
    monkeypatch.setattr(simulate_assembly, "discover_assembly_specs", lambda: all_with_bad)
    rc_fail = simulate_assembly.main(["--all", "--no-video", "--checks", "snap_fits"])
    captured_fail = capsys.readouterr()
    assert rc_fail == 1
    assert "Batch Summary: 3 assembly(ies) simulated | 2 OK | 1 FAIL" in captured_fail.out
