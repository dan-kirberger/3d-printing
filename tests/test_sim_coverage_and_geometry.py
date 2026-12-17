"""Tests for CAD-linked snap checks, twist insertion, riders, service loops, and spec coverage."""

from __future__ import annotations

from pathlib import Path

import pytest
from build123d import Box, Location

from models.lib.assembly_spec import (
    AssemblySpec,
    CableSpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
    RetentionCheck,
    SnapFitRef,
)
from tools.sim.cables import run_cables
from tools.sim.coverage import run_coverage, unprobed_directions
from tools.sim.kinematics import run_kinematics
from tools.sim.report import CheckStatus, SimulationReport
from tools.sim.snap_geometry import run_snap_geometry


def _box(size, center):
    return Box(*size).moved(Location(center))


def _by_name(report: SimulationReport) -> dict:
    return {c.name: c for c in report.checks}


# --- Snap beams vs. real CAD -------------------------------------------------


def _latch(*, fused_ledge: bool = False, tip_attached: bool = False):
    """Beam 2 x 16 x 6 mm rooted in a block at Y < 0."""
    part = _box((10, 10, 6), (0, -5, 3)) + _box((2, 16, 6), (0, 8, 3))
    if fused_ledge:
        part += _box((3, 16, 1.5), (2.5, 8, 0.75))
    if tip_attached:
        part += _box((10, 4, 6), (0, 18, 3))
    return part


def _snap_report(part, **overrides) -> dict:
    ref = SnapFitRef(
        id="latch",
        part_id="base",
        beam_length_mm=16.0,
        root_thickness_mm=overrides.pop("thickness", 2.0),
        beam_width_mm=6.0,
        deflection_mm=0.6,
        root_center=overrides.pop("root_center", (0.0, 0.0, 3.0)),
    )
    spec = AssemblySpec(
        name="t", parts=(PartSpec(id="base", builder=lambda: part),), snap_fits=(ref,)
    )
    assert spec.validate() == []
    report = SimulationReport(assembly_name="t")
    run_snap_geometry(spec, report)
    return _by_name(report)


def test_free_cantilever_passes() -> None:
    assert _snap_report(_latch())["latch:geometry"].status == CheckStatus.PASS


@pytest.mark.parametrize(
    ("part_kwargs", "ref_kwargs", "expected"),
    [
        ({"fused_ledge": True}, {}, "blocked"),
        ({"tip_attached": True}, {}, "not a cantilever"),
        ({}, {"thickness": 4.0}, "solid in CAD"),
    ],
)
def test_beam_that_cannot_flex_as_declared_fails(part_kwargs, ref_kwargs, expected) -> None:
    check = _snap_report(_latch(**part_kwargs), **ref_kwargs)["latch:geometry"]
    assert check.status == CheckStatus.FAIL
    assert expected in check.message


def test_unlinked_snap_fit_is_not_probed_but_is_a_coverage_gap() -> None:
    assert _snap_report(_latch(), root_center=None) == {}


# --- Twist insertion ---------------------------------------------------------


def _twist_spec(stop_x: float, zones: tuple[FlexZone, ...] = ()) -> AssemblySpec:
    """A bar along X that drops along Y and twists 90 deg clockwise into place."""
    return AssemblySpec(
        name="twist",
        parts=(
            PartSpec(id="post", builder=lambda: _box((2, 2, 2), (stop_x, stop_x, 0))),
            PartSpec(
                id="bar",
                builder=lambda: _box((20, 2, 2), (0, 0, 0)),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -30.0), steps=6),
                    InsertionStep(delta=(0.0, 0.0, 0.0), steps=18, rotation_deg=-90.0),
                ),
                flex_zones=zones,
            ),
        ),
    )


def test_twist_sweep_hits_obstacle_only_inside_its_arc() -> None:
    # Post at 45 deg: radius 5.7 is inside the bar's 10 mm reach, radius 17 is not. The bar is
    # clear of both in its seated and its entry pose, so only the rotary sweep can see it.
    for stop_x, expected in ((4.0, CheckStatus.FAIL), (12.0, CheckStatus.PASS)):
        spec = _twist_spec(stop_x)
        assert spec.validate() == []
        report = SimulationReport(assembly_name="twist")
        run_kinematics(spec, report)
        assert _by_name(report)["insert_bar"].status == expected


def test_only_one_rotary_step_is_allowed() -> None:
    step = InsertionStep(delta=(0.0, 0.0, 0.0), rotation_deg=10.0)
    spec = AssemblySpec(
        name="t", parts=(PartSpec(id="p", builder=lambda: None, insertion_path=(step, step)),)
    )
    assert any("at most one rotary step" in e for e in spec.validate())


# --- Riders ------------------------------------------------------------------


def _rider_spec(lintel_z: float) -> AssemblySpec:
    """A sled slides in along -Y carrying a tall board; a lintel crosses the opening."""
    return AssemblySpec(
        name="ride",
        parts=(
            PartSpec(id="lintel", builder=lambda: _box((40, 2, 2), (0, 30, lintel_z))),
            PartSpec(
                id="sled",
                builder=lambda: _box((20, 20, 2), (0, 0, 1)),
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, -60.0, 0.0), steps=30),),
            ),
            PartSpec(
                id="board",
                builder=lambda: _box((10, 10, 10), (0, 0, 7)),
                insertion_order=2,
                rides_with="sled",
            ),
        ),
    )


def test_rider_is_swept_with_its_carrier() -> None:
    for lintel_z, expected in ((10.0, CheckStatus.FAIL), (20.0, CheckStatus.PASS)):
        spec = _rider_spec(lintel_z)
        assert spec.validate() == []
        report = SimulationReport(assembly_name="ride")
        run_kinematics(spec, report)
        checks = _by_name(report)
        assert checks["insert_sled"].status == CheckStatus.PASS
        assert checks["insert_board"].status == expected


def test_rides_with_must_reference_an_earlier_body() -> None:
    def spec(**kwargs) -> AssemblySpec:
        return AssemblySpec(
            name="t",
            parts=(
                PartSpec(id="a", builder=lambda: None, insertion_order=1),
                PartSpec(id="b", builder=lambda: None, **kwargs),
            ),
        )

    assert spec(rides_with="a", insertion_order=1).validate() == []
    assert any("must name another body" in e for e in spec(rides_with="nope").validate())
    assert any("must not precede" in e for e in spec(rides_with="a").validate())


# --- Service loop ------------------------------------------------------------


def test_service_loop_requires_cable_to_reach_open_pose() -> None:
    for length, expected in ((60.0, CheckStatus.FAIL), (200.0, CheckStatus.PASS)):
        spec = AssemblySpec(
            name="t",
            parts=(PartSpec(id="p", builder=lambda: _box((1, 1, 1), (0, 0, -50))),),
            hardware=(
                HardwareRef(id="a", vendor_part_id="adafruit_938", location=(-60.0, 0.0, 0.0)),
                HardwareRef(id="b", vendor_part_id="adafruit_938"),
            ),
            cables=(
                CableSpec(
                    id="c",
                    port_a="a.stemma_right",
                    port_b="b.stemma_left",
                    length_mm=length,
                    service_offset=(0.0, 80.0, 0.0),
                ),
            ),
        )
        assert spec.validate() == []
        report = SimulationReport(assembly_name="t")
        run_cables(spec, report)
        assert _by_name(report)["service_loop:c"].status == expected


# --- Coverage ----------------------------------------------------------------


def test_coverage_warns_about_each_gap_and_clears_when_filled(tmp_path: Path) -> None:
    def spec(*, complete: bool) -> AssemblySpec:
        checks = (
            tuple(RetentionCheck(part_id=i) for i in ("lid", "board")) if complete else ()
        )
        return AssemblySpec(
            name="t",
            parts=(
                PartSpec(id="shell", builder=lambda: None, is_outer_shell=True),
                PartSpec(
                    id="lid",
                    builder=lambda: None,
                    insertion_order=1,
                    insertion_path=(InsertionStep(delta=(0.0, 0.0, -5.0)),) if complete else (),
                ),
            ),
            hardware=(
                HardwareRef(
                    id="board",
                    vendor_part_id="adafruit_938",
                    insertion_order=1,
                    rides_with="lid",
                ),
            ),
            retention_checks=checks,
            snap_fits=(
                SnapFitRef(
                    id="clip",
                    part_id="lid",
                    beam_length_mm=10.0,
                    root_thickness_mm=1.6,
                    beam_width_mm=5.0,
                    deflection_mm=0.5,
                    root_center=(0.0, 0.0, 0.0) if complete else None,
                ),
            ),
        )

    report = SimulationReport(assembly_name="t")
    run_coverage(spec(complete=False), report, vendor_cad_dir=tmp_path)
    assert {c.name: c.status for c in report.checks} == dict.fromkeys(
        ("retention", "insertion", "snap_geometry", "vendor_cad"), CheckStatus.WARN
    )
    assert report.exit_code == 0  # Gaps warn; they never fail a build

    (tmp_path / "adafruit_938.step").write_text("cached", encoding="utf-8")
    report = SimulationReport(assembly_name="t")
    run_coverage(spec(complete=True), report, vendor_cad_dir=tmp_path)
    assert {c.status for c in report.checks} == {CheckStatus.PASS}


def test_unprobed_directions_lists_the_missing_ones() -> None:
    spec = AssemblySpec(
        name="t",
        parts=(PartSpec(id="sled", builder=lambda: None),),
        retention_checks=(RetentionCheck(part_id="sled", axes=((0.0, 1.0, 0.0),)),),
    )
    assert unprobed_directions(spec) == {"sled": ["+X", "-X", "-Y", "+Z", "-Z"]}
