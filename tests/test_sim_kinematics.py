"""Unit and integration tests for `tools/sim/kinematics.py`.

Covers:
1. Uncaptured front faceplate escaping forward (-Y) -> retention FAIL (0.000 mm^3).
2. Enclosed C-channel front faceplate captured on all 6 cardinal axes after base
   locks -> retention PASS & smooth upward (+Z) insertion PASS.
3. Slide-in base with NO detent bump (`expect_detent=True` + `assert_detent`) ->
   kinematics WARN & retention FAIL; WITH localized snap-detent bump in `FlexZone` ->
   PASS with logged `detent_click_travel_mm` and `0.000 mm^3` seated overlap.
4. Rotary knob with 0.0 mm gap (bottomed out on faceplate) -> linear click FAIL;
   knob with 3.0 mm gap -> linear 1.5 mm click PASS (>= 1.0 mm remaining gap) AND
   360-deg rotary spin PASS (plus negative test for blocked rotary lug & tight margin).
5. USB-C plug boot `plug_sweep`: blocked bezel wall -> FAIL; cleared cutout -> PASS.
6. Multi-step insertion paths, hard-clash detection, `FlexZone` max exceedance,
   `HardwareRef` vendor proxy fallback & intrinsic XYZ Euler placement.
7. End-to-end slow integration test on `models/bt_gantry_assembly.py`.
"""

from __future__ import annotations

from typing import Any

import pytest
from build123d import Align, Box, BuildPart, Cylinder, Locations, Mode

from models.bt_gantry_assembly import build_assembly_spec as build_bt_gantry_spec
from models.lib.assembly_spec import (
    DEFAULT_CARDINAL_AXES,
    ActuationCheck,
    AssemblySpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
    RetentionCheck,
)
from models.lib.vendor_parts import compute_port_world_pose, get_vendor_part
from tools.sim.kinematics import (
    build_world_shapes,
    intersection_volume,
    run_actuation,
    run_kinematics,
    run_retention,
)
from tools.sim.report import CheckStatus, SimulationReport
from tools.simulate_assembly import simulate_assembly

# ---------------------------------------------------------------------------
# Helper CAD builders for fast synthetic fixtures
# ---------------------------------------------------------------------------


def _box_from_bounds(
    bounds_min: tuple[float, float, float],
    bounds_max: tuple[float, float, float],
) -> Any:
    dx = bounds_max[0] - bounds_min[0]
    dy = bounds_max[1] - bounds_min[1]
    dz = bounds_max[2] - bounds_min[2]
    cx = 0.5 * (bounds_min[0] + bounds_max[0])
    cy = 0.5 * (bounds_min[1] + bounds_max[1])
    cz = 0.5 * (bounds_min[2] + bounds_max[2])
    with BuildPart() as bp:
        with Locations((cx, cy, cz)):
            Box(dx, dy, dz)
    return bp.part


# --- Case 1: Uncaptured front faceplate (open front shell, no retention lip) ---


def _build_open_front_shell() -> Any:
    with BuildPart() as bp:
        # Outer 50 x 30 x 30 mm box (X=-25..25, Y=-15..15, Z=0..30)
        with Locations((0.0, 0.0, 15.0)):
            Box(50.0, 30.0, 30.0)
        # Rear inner cavity behind faceplate shoulder (X=-19..19, Y=-11.8..12, Z=5..25)
        with Locations((0.0, 0.1, 15.0)):
            Box(38.0, 23.8, 20.0, mode=Mode.SUBTRACT)
        # Open front recess for faceplate (X=-22..22, Y=-15..-11.8, Z=3..27) — NO front lip!
        with Locations((0.0, -13.4, 15.0)):
            Box(44.0, 3.2, 24.0, mode=Mode.SUBTRACT)
    return bp.part


def _build_uncaptured_faceplate() -> Any:
    return _box_from_bounds((-21.8, -15.0, 3.2), (21.8, -12.0, 26.8))


# --- Case 2: Enclosed C-channel front faceplate + locking base ---


def _build_c_channel_shell() -> Any:
    """Top-closed, bottom-open C-channel housing capturing faceplate in +/-X, +/-Y, +Z."""
    with BuildPart() as bp:
        # Outer shell spanning Z = 3..30 (bottom open at Z = 0..3 for upward slide-in)
        with Locations((0.0, 0.0, 16.5)):
            Box(50.0, 30.0, 27.0)
        # Main rear interior cavity (X=-20..20, Y=-10..12, Z=3..27)
        with Locations((0.0, 1.0, 15.0)):
            Box(40.0, 22.0, 24.0, mode=Mode.SUBTRACT)
        # C-channel groove behind front retention lip (X=-21..21, Y=-13..-10, Z=3..27)
        with Locations((0.0, -11.5, 15.0)):
            Box(42.0, 3.0, 24.0, mode=Mode.SUBTRACT)
        # Front display window through front lip (X=-17..17, Y=-15..-13, Z=3..24)
        with Locations((0.0, -14.0, 13.5)):
            Box(34.0, 2.0, 21.0, mode=Mode.SUBTRACT)
    return bp.part


def _build_c_channel_faceplate() -> Any:
    return _box_from_bounds((-20.8, -12.8, 3.2), (20.8, -10.2, 26.8))


def _build_locking_base() -> Any:
    return _box_from_bounds((-25.0, -15.0, 0.0), (25.0, 15.0, 3.0))


# --- Case 3: Slide-in base with optional snap-detent bump in FlexZone ---


def _build_slide_housing(with_detent: bool) -> Any:
    """U-channel housing with side rail grooves open at -Y and optional inward detent ridges."""
    with BuildPart() as bp:
        # Outer body X=-21..21, Y=-20..20, Z=0..12
        with Locations((0.0, 0.0, 6.0)):
            Box(42.0, 40.0, 12.0)
        # Central interior opening (X=-17..17, Y=-20..17, Z=0..12)
        with Locations((0.0, -1.5, 6.0)):
            Box(34.0, 37.0, 12.0, mode=Mode.SUBTRACT)
        # Side rail grooves (X=-18.6..18.6, Y=-20..17, Z=2.0..5.2)
        with Locations((0.0, -1.5, 3.6)):
            Box(37.2, 37.0, 3.2, mode=Mode.SUBTRACT)

        if with_detent:
            # Twin localized inward detent bumps at Y=-15..-13, Z=2.5..4.7, protruding 0.6 mm
            for sx in (-1.0, 1.0):
                with Locations((sx * 18.3, -14.0, 3.6)):
                    Box(0.6, 2.0, 2.2)
    return bp.part


def _build_slide_base(with_detent_ears: bool) -> Any:
    """Slide-in base plate riding in side grooves; detent ears clear bump once seated."""
    with BuildPart() as bp:
        # Main base plate X=-17.7..17.7 (clears 18.0 bump walls), Y=-19.8..16.8, Z=2.2..5.0
        with Locations((0.0, -1.5, 3.6)):
            Box(35.4, 36.6, 2.8)
        if with_detent_ears:
            # Compliant snap-detent ears at Y=-11.5..-8.5 protruding to X=+/-18.35
            # When seated (offset=0), ears are past the Y=-15..-13 bump -> 0.000 mm^3 clash.
            # At offset_y=-4 mm (travel=36 mm), ears cross Y=-15..-13 -> localized flex spike!
            for sx in (-1.0, 1.0):
                with Locations((sx * 18.025, -10.0, 3.6)):
                    Box(0.65, 3.0, 2.2)
    return bp.part


# --- Case 4: Rotary knob (0.0 mm gap vs 3.0 mm gap + 360-deg spin) ---


def _build_knob_faceplate(with_side_boss: bool = False) -> Any:
    with BuildPart() as bp:
        # Faceplate X=-20..20, Y=-20..20, Z=0..2.0 with central 8 mm shaft clearance hole
        with Locations((0.0, 0.0, 1.0)):
            Box(40.0, 40.0, 2.0)
        with Locations((0.0, 0.0, 1.0)):
            Cylinder(radius=4.0, height=2.0, mode=Mode.SUBTRACT)
        if with_side_boss:
            # Protruding bezel post at X=+11..15, Y=-2..2, Z=2..14 that blocks an asymmetric knob lug
            with Locations((13.0, 0.0, 8.0)):
                Box(4.0, 4.0, 12.0)
    return bp.part


def _build_encoder_shaft() -> Any:
    with BuildPart() as bp:
        with Locations((0.0, 0.0, 6.0)):
            Cylinder(radius=3.0, height=12.0)
    return bp.part


def _build_rotary_knob(gap_above_faceplate_mm: float, pointer_lug_len_mm: float = 0.0) -> Any:
    z_bottom = 2.0 + gap_above_faceplate_mm
    knob_h = 10.0
    with BuildPart() as bp:
        with Locations((0.0, 0.0, z_bottom + knob_h / 2.0)):
            Cylinder(radius=8.0, height=knob_h)
        if pointer_lug_len_mm > 0.0:
            # Asymmetric pointer wing sticking out along -X initially (rotates around Z into +X)
            with Locations((-(8.0 + pointer_lug_len_mm / 2.0 - 1.0), 0.0, z_bottom + knob_h / 2.0)):
                Box(pointer_lug_len_mm + 2.0, 3.0, 4.0)
    return bp.part


# --- Case 5: USB-C plug boot sweep against blocked vs cleared bezel wall ---


def _build_usb_bezel_wall(has_cutout: bool) -> Any:
    with BuildPart() as bp:
        # Wall at Y=0..3, X=-20..20, Z=0..16
        with Locations((0.0, 1.5, 8.0)):
            Box(40.0, 3.0, 16.0)
        if has_cutout:
            # Generous USB-C overmold boot cutout: 14 mm wide x 9 mm tall centered at (0, 1.5, 7.0)
            with Locations((0.0, 1.5, 7.0)):
                Box(14.0, 3.2, 9.0, mode=Mode.SUBTRACT)
    return bp.part


def _build_usbc_plug_boot() -> Any:
    # Overmold plug boot: 12 mm wide (X) x 14 mm long (Y) x 7 mm tall (Z), centered at origin
    with BuildPart() as bp:
        Box(12.0, 14.0, 7.0, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    return bp.part


# ---------------------------------------------------------------------------
# Core Test 1: Uncaptured front faceplate escapes forward (-Y)
# ---------------------------------------------------------------------------


def test_uncaptured_faceplate_escapes_forward_retention_fail() -> None:
    spec = AssemblySpec(
        name="uncaptured_faceplate",
        parts=(
            PartSpec(id="shell", builder=_build_open_front_shell, insertion_order=0),
            PartSpec(
                id="faceplate",
                builder=_build_uncaptured_faceplate,
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 20.0, 0.0), steps=8),),
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=DEFAULT_CARDINAL_AXES,
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="assert_blocked",
                label="Faceplate 6-DOF capture",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("kinematics", "retention"))
    assert report.overall_status == CheckStatus.FAIL
    assert report.exit_code == 1

    kin_checks = [c for c in report.checks if c.category == "kinematics"]
    assert all(c.status == CheckStatus.PASS for c in kin_checks)

    ret_checks = [c for c in report.checks if c.category == "retention"]
    assert len(ret_checks) == 1
    assert ret_checks[0].status == CheckStatus.FAIL
    assert ret_checks[0].metrics["failed_axes"] == ["-Y"]
    assert ret_checks[0].metrics["axes"]["-Y"]["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    # The other 5 axes must still be blocked by the surrounding shell walls
    for blocked_ax in ("+X", "-X", "+Y", "+Z", "-Z"):
        assert ret_checks[0].metrics["axes"][blocked_ax]["passed"] is True
        assert ret_checks[0].metrics["axes"][blocked_ax]["peak_clash_mm3"] > 10.0


# ---------------------------------------------------------------------------
# Core Test 2: Enclosed C-channel faceplate captured on all 6 axes after base locks
# ---------------------------------------------------------------------------


def test_c_channel_faceplate_captured_all_6_axes_and_inserts_cleanly() -> None:
    spec = AssemblySpec(
        name="enclosed_c_channel",
        parts=(
            PartSpec(id="shell", builder=_build_c_channel_shell, insertion_order=0),
            PartSpec(
                id="faceplate",
                builder=_build_c_channel_faceplate,
                insertion_order=1,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, 30.0),
                        steps=10,
                        label="Slide faceplate upward (+Z) into C-channel",
                    ),
                ),
            ),
            PartSpec(
                id="base",
                builder=_build_locking_base,
                insertion_order=2,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, 15.0), steps=6, label="Seat locking base"),
                ),
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=((0.0, 0.0, -1.0),),
                probe_distances_mm=(1.0, 5.0, 15.0),
                mode="allow_free",
                after_parts=("shell",),
                label="Open bottom before base locks",
            ),
            RetentionCheck(
                part_id="faceplate",
                axes=DEFAULT_CARDINAL_AXES,
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="assert_blocked",
                after_parts=("base",),
                label="Captured on all 6 axes after base locks",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("kinematics", "retention"))
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0

    by_name = {c.name: c for c in report.checks}
    assert by_name["insert_faceplate"].status == CheckStatus.PASS
    assert by_name["insert_faceplate"].metrics["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert by_name["insert_base"].status == CheckStatus.PASS

    # Verify trajectory endpoints
    fp_traj = next(t for t in report.trajectories if t.part_id == "faceplate")
    assert len(fp_traj.samples) == 11
    assert fp_traj.samples[0].t == pytest.approx(1.0)
    assert fp_traj.samples[0].offset_mm == pytest.approx((0.0, 0.0, -30.0))
    assert fp_traj.samples[-1].t == pytest.approx(0.0)
    assert fp_traj.samples[-1].event == "seated"

    # Verify all 6 axes blocked after base locks
    ret_blocked = by_name["retention_faceplate_assert_blocked"]
    assert ret_blocked.status == CheckStatus.PASS
    assert ret_blocked.metrics["failed_axes"] == []
    assert set(ret_blocked.metrics["obstacles"]) == {"shell", "base"}
    for ax in ("+X", "-X", "+Y", "-Y", "+Z", "-Z"):
        assert ret_blocked.metrics["axes"][ax]["peak_clash_mm3"] > 1.0

    # Verify before base locks, only shell was in obstacle set
    ret_before = by_name["retention_faceplate_allow_free"]
    assert ret_before.status == CheckStatus.PASS
    assert ret_before.metrics["obstacles"] == ["shell"]


# ---------------------------------------------------------------------------
# Core Test 3: Slide-in base without detent (WARN/FAIL) vs with detent bump (PASS)
# ---------------------------------------------------------------------------


def test_slide_base_without_detent_warns_kinematics_and_fails_retention() -> None:
    spec = AssemblySpec(
        name="slide_base_no_detent",
        parts=(
            PartSpec(
                id="housing",
                builder=lambda: _build_slide_housing(with_detent=False),
                insertion_order=0,
            ),
            PartSpec(
                id="slide_base",
                builder=lambda: _build_slide_base(with_detent_ears=False),
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 40.0, 0.0), steps=20),),
                flex_zones=(
                    FlexZone(
                        name="left_detent",
                        bounds_min=(-19.0, -16.0, 2.0),
                        bounds_max=(-17.5, -12.0, 5.5),
                        expected_min_mm3=0.1,
                        expected_max_mm3=8.0,
                    ),
                    FlexZone(
                        name="right_detent",
                        bounds_min=(17.5, -16.0, 2.0),
                        bounds_max=(19.0, -12.0, 5.5),
                        expected_min_mm3=0.1,
                        expected_max_mm3=8.0,
                    ),
                ),
                expect_detent=True,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="slide_base",
                axes=((0.0, -1.0, 0.0),),
                probe_distances_mm=(1.0, 4.0, 10.0),
                mode="assert_detent",
                label="Slide-in base pull-out detent",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("kinematics", "retention"))
    by_name = {c.name: c for c in report.checks}

    assert by_name["insert_slide_base"].status == CheckStatus.WARN
    assert by_name["insert_slide_base"].metrics["peak_flex_overlap_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert by_name["insert_slide_base"].metrics["detent_click_travel_mm"] is None

    assert by_name["retention_slide_base_assert_detent"].status == CheckStatus.FAIL
    assert by_name["retention_slide_base_assert_detent"].metrics["failed_axes"] == ["-Y"]
    assert report.overall_status == CheckStatus.FAIL


def test_slide_base_with_snap_detent_in_flex_zone_passes_with_click_travel() -> None:
    spec = AssemblySpec(
        name="slide_base_with_detent",
        parts=(
            PartSpec(
                id="housing",
                builder=lambda: _build_slide_housing(with_detent=True),
                insertion_order=0,
            ),
            PartSpec(
                id="slide_base",
                builder=lambda: _build_slide_base(with_detent_ears=True),
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 40.0, 0.0), steps=20),),
                flex_zones=(
                    FlexZone(
                        name="left_detent",
                        bounds_min=(-19.0, -16.0, 2.0),
                        bounds_max=(-17.5, -12.0, 5.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=5.0,
                    ),
                    FlexZone(
                        name="right_detent",
                        bounds_min=(17.5, -16.0, 2.0),
                        bounds_max=(19.0, -12.0, 5.5),
                        expected_min_mm3=0.5,
                        expected_max_mm3=5.0,
                    ),
                ),
                expect_detent=True,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="slide_base",
                axes=((0.0, -1.0, 0.0),),
                # Even coarse probe distances (1, 10 mm) should detect the bump via fine fallback!
                probe_distances_mm=(1.0, 10.0),
                mode="assert_detent",
                label="Slide-in base pull-out detent",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("kinematics", "retention"))
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0

    by_name = {c.name: c for c in report.checks}
    kin = by_name["insert_slide_base"]
    assert kin.status == CheckStatus.PASS
    assert kin.metrics["seated_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert kin.metrics["peak_rigid_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert kin.metrics["peak_flex_overlap_mm3"] > 1.0
    assert kin.metrics["detent_click_travel_mm"] == pytest.approx(36.0, abs=2.1)

    traj = next(t for t in report.trajectories if t.part_id == "slide_base")
    assert traj.status == CheckStatus.PASS
    assert traj.detent_click_travel_mm == pytest.approx(36.0, abs=2.1)
    assert any(s.event == "detent_click" and s.in_flex_zone for s in traj.samples)
    assert traj.samples[-1].event == "seated"
    assert traj.samples[-1].clash_mm3 == pytest.approx(0.0, abs=1e-6)

    ret = by_name["retention_slide_base_assert_detent"]
    assert ret.status == CheckStatus.PASS
    assert ret.metrics["axes"]["-Y"]["peak_clash_mm3"] > 1.0


# ---------------------------------------------------------------------------
# Core Test 4: Rotary knob linear click (0.0 mm vs 3.0 mm gap) & 360-deg spin
# ---------------------------------------------------------------------------


def test_rotary_knob_bottomed_out_fails_linear_click() -> None:
    spec = AssemblySpec(
        name="knob_bottomed_out",
        parts=(
            PartSpec(id="faceplate", builder=_build_knob_faceplate, insertion_order=0),
            PartSpec(id="encoder_shaft", builder=_build_encoder_shaft, insertion_order=1),
            PartSpec(
                id="knob",
                builder=lambda: _build_rotary_knob(gap_above_faceplate_mm=0.0),
                insertion_order=2,
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click",
                part_id="knob",
                kind="linear",
                axis=(0.0, 0.0, -1.0),
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.0,
                ignore_parts=("encoder_shaft",),
                label="Encoder push-button travel",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("actuation",))
    assert report.overall_status == CheckStatus.FAIL

    act = next(c for c in report.checks if c.name == "knob_click")
    assert act.status == CheckStatus.FAIL
    assert act.metrics["max_clash_mm3"] > 50.0
    assert act.metrics["initial_clearance_mm"] == pytest.approx(0.0, abs=1e-4)
    assert act.metrics["min_clearance_mm"] == pytest.approx(0.0, abs=1e-4)
    assert act.metrics["clashing_obstacles"] == ["faceplate"]


def test_rotary_knob_with_3mm_gap_passes_linear_click_and_360_spin() -> None:
    spec = AssemblySpec(
        name="knob_clear_actuation",
        parts=(
            PartSpec(id="faceplate", builder=_build_knob_faceplate, insertion_order=0),
            PartSpec(id="encoder_shaft", builder=_build_encoder_shaft, insertion_order=1),
            PartSpec(
                id="knob",
                builder=lambda: _build_rotary_knob(
                    gap_above_faceplate_mm=3.0, pointer_lug_len_mm=4.0
                ),
                insertion_order=2,
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click",
                part_id="knob",
                kind="linear",
                axis=(0.0, 0.0, -1.0),
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.0,
                ignore_parts=("encoder_shaft",),
                label="Encoder push-button travel",
            ),
            ActuationCheck(
                id="knob_spin_360",
                part_id="knob",
                kind="rotary",
                axis=(0.0, 0.0, 1.0),
                origin=(0.0, 0.0, 0.0),
                angle_deg=360.0,
                steps=12,
                ignore_parts=("encoder_shaft",),
                label="Full 360-deg knob rotation",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("actuation",))
    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0

    by_name = {c.name: c for c in report.checks}
    click = by_name["knob_click"]
    assert click.status == CheckStatus.PASS
    assert click.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert click.metrics["initial_clearance_mm"] == pytest.approx(3.0, abs=1e-3)
    assert click.metrics["min_clearance_mm"] == pytest.approx(1.5, abs=1e-3)

    spin = by_name["knob_spin_360"]
    assert spin.status == CheckStatus.PASS
    assert spin.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert spin.metrics["min_clearance_mm"] == pytest.approx(3.0, abs=1e-3)


def test_rotary_knob_fails_on_insufficient_bottom_margin_and_blocked_spin() -> None:
    # 2.0 mm gap with 1.5 mm stroke -> 0.0 clash, but 0.5 mm remaining < 1.0 mm required!
    # Plus side boss at X=+11..15 blocks the 5 mm pointer lug during 360-deg rotation!
    spec = AssemblySpec(
        name="knob_tight_margin_and_boss_clash",
        parts=(
            PartSpec(
                id="faceplate",
                builder=lambda: _build_knob_faceplate(with_side_boss=True),
                insertion_order=0,
            ),
            PartSpec(id="encoder_shaft", builder=_build_encoder_shaft, insertion_order=1),
            PartSpec(
                id="knob",
                builder=lambda: _build_rotary_knob(
                    gap_above_faceplate_mm=2.0, pointer_lug_len_mm=5.0
                ),
                insertion_order=2,
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="knob_click_tight",
                part_id="knob",
                kind="linear",
                axis=(0.0, 0.0, -1.0),
                stroke_mm=1.5,
                steps=6,
                min_clearance_mm=1.0,
                ignore_parts=("encoder_shaft",),
            ),
            ActuationCheck(
                id="knob_spin_blocked",
                part_id="knob",
                kind="rotary",
                axis=(0.0, 0.0, 1.0),
                origin=(0.0, 0.0, 0.0),
                angle_deg=360.0,
                steps=12,
                ignore_parts=("encoder_shaft",),
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("actuation",))
    by_name = {c.name: c for c in report.checks}

    click = by_name["knob_click_tight"]
    assert click.status == CheckStatus.FAIL
    assert click.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
    assert click.metrics["min_clearance_mm"] == pytest.approx(0.5, abs=1e-3)

    spin = by_name["knob_spin_blocked"]
    assert spin.status == CheckStatus.FAIL
    assert spin.metrics["max_clash_mm3"] > 1.0
    assert spin.metrics["clashing_obstacles"] == ["faceplate"]


# ---------------------------------------------------------------------------
# Core Test 5: USB-C plug boot plug_sweep (blocked bezel vs cleared cutout)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("has_cutout", "expected_status"),
    [
        (False, CheckStatus.FAIL),
        (True, CheckStatus.PASS),
    ],
)
def test_usbc_plug_sweep_blocked_vs_cleared_cutout(
    has_cutout: bool, expected_status: CheckStatus
) -> None:
    spec = AssemblySpec(
        name=f"usbc_plug_{'clear' if has_cutout else 'blocked'}",
        parts=(
            PartSpec(
                id="bezel_wall",
                builder=lambda: _build_usb_bezel_wall(has_cutout=has_cutout),
                insertion_order=0,
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="usbc_boot_insert",
                part_id="usbc_boot",
                kind="plug_sweep",
                axis=(0.0, 1.0, 0.0),
                origin=(0.0, -16.0, 7.0),
                stroke_mm=18.0,
                steps=9,
                tool_builder=_build_usbc_plug_boot,
                label="USB-C overmold boot insertion",
            ),
        ),
    )

    report = simulate_assembly(spec, checks=("actuation",))
    act = next(c for c in report.checks if c.name == "usbc_boot_insert")
    assert act.status == expected_status
    if has_cutout:
        assert act.metrics["max_clash_mm3"] == pytest.approx(0.0, abs=1e-6)
        assert act.metrics["min_clearance_mm"] >= 0.99
    else:
        assert act.metrics["max_clash_mm3"] > 100.0
        assert act.metrics["clashing_obstacles"] == ["bezel_wall"]


# ---------------------------------------------------------------------------
# Additional Edge Cases: Multi-step paths, hard clash, flex limit, HardwareRef
# ---------------------------------------------------------------------------


def test_multistep_insertion_path_and_hard_clash_detection() -> None:
    """Two-segment insertion (drop -Z then slide +Y under an overhang) succeeds,
    while a straight -Z drop through the overhang fails with `hard_clash`."""

    def _build_overhang_bracket() -> Any:
        with BuildPart() as bp:
            # Base floor Z=0..2, rear wall Y=12..15, top overhang Y=2..15, Z=12..15
            with Locations((0.0, 0.0, 1.0)):
                Box(30.0, 30.0, 2.0)
            with Locations((0.0, 13.5, 8.5)):
                Box(30.0, 3.0, 13.0)
            with Locations((0.0, 8.5, 13.5)):
                Box(30.0, 13.0, 3.0)
        return bp.part

    def _build_slider_block() -> Any:
        # Seated neatly under the overhang: X=-6..6, Y=3..11, Z=2.2..11.8
        return _box_from_bounds((-6.0, 3.0, 2.2), (6.0, 11.0, 11.8))

    # 2-step path: drop 15 mm down (-Z) in front of overhang, then slide +15 mm (+Y) under it
    ok_spec = AssemblySpec(
        name="multistep_clear",
        parts=(
            PartSpec(id="bracket", builder=_build_overhang_bracket, insertion_order=0),
            PartSpec(
                id="slider",
                builder=_build_slider_block,
                insertion_order=1,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -15.0), steps=5, label="Drop in front"),
                    InsertionStep(delta=(0.0, 15.0, 0.0), steps=5, label="Slide under lip"),
                ),
            ),
        ),
    )
    ok_report = simulate_assembly(ok_spec, checks=("kinematics",))
    assert ok_report.overall_status == CheckStatus.PASS
    slider_traj = next(t for t in ok_report.trajectories if t.part_id == "slider")
    assert len(slider_traj.samples) == 11  # 5 + 5 intervals, shared seam deduplicated
    assert slider_traj.samples[0].offset_mm == pytest.approx((0.0, -15.0, 15.0))
    assert slider_traj.samples[5].offset_mm == pytest.approx((0.0, -15.0, 0.0))
    assert slider_traj.samples[-1].offset_mm == pytest.approx((0.0, 0.0, 0.0))
    assert slider_traj.samples[-1].travel_mm == pytest.approx(30.0)
    assert slider_traj.samples[-1].event == "seated"

    # Naive 1-step vertical drop hits the top overhang -> hard_clash FAIL
    clash_spec = AssemblySpec(
        name="naive_drop_clash",
        parts=(
            PartSpec(id="bracket", builder=_build_overhang_bracket, insertion_order=0),
            PartSpec(
                id="slider",
                builder=_build_slider_block,
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 0.0, -20.0), steps=10),),
            ),
        ),
    )
    clash_report = simulate_assembly(clash_spec, checks=("kinematics",))
    assert clash_report.overall_status == CheckStatus.FAIL
    clash_traj = next(t for t in clash_report.trajectories if t.part_id == "slider")
    assert clash_traj.status == CheckStatus.FAIL
    assert any(s.event == "hard_clash" for s in clash_traj.samples)


def test_flex_zone_expected_max_exceeded_fails() -> None:
    spec = AssemblySpec(
        name="flex_over_limit",
        parts=(
            PartSpec(
                id="housing",
                builder=lambda: _build_slide_housing(with_detent=True),
                insertion_order=0,
            ),
            PartSpec(
                id="slide_base",
                builder=lambda: _build_slide_base(with_detent_ears=True),
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 40.0, 0.0), steps=20),),
                flex_zones=(
                    FlexZone(
                        name="left_detent",
                        bounds_min=(-19.0, -16.0, 2.0),
                        bounds_max=(-17.5, -12.0, 5.5),
                        expected_min_mm3=0.1,
                        expected_max_mm3=0.5,  # too tight for ~1.5 mm^3 per-side engagement
                    ),
                    FlexZone(
                        name="right_detent",
                        bounds_min=(17.5, -16.0, 2.0),
                        bounds_max=(19.0, -12.0, 5.5),
                        expected_min_mm3=0.1,
                        expected_max_mm3=0.5,
                    ),
                ),
                expect_detent=True,
            ),
        ),
    )
    report = simulate_assembly(spec, checks=("kinematics",))
    assert report.overall_status == CheckStatus.FAIL
    kin = next(c for c in report.checks if c.name == "insert_slide_base")
    assert kin.status == CheckStatus.FAIL
    assert "exceeded limit" in kin.message


def test_hardware_ref_proxy_fallback_and_euler_placement() -> None:
    """Verify `build_world_shapes` falls back to `build_proxy_solid` and aligns with
    `vendor_parts.compute_port_world_pose` under non-trivial XYZ rotations."""
    hw_loc = (10.0, -5.0, 4.0)
    hw_rot = (0.0, 0.0, 90.0)
    spec = AssemblySpec(
        name="hardware_proxy_test",
        parts=(
            PartSpec(
                id="tray",
                builder=lambda: _box_from_bounds((-30.0, -30.0, 0.0), (30.0, 30.0, 3.5)),
                insertion_order=0,
            ),
        ),
        hardware=(
            HardwareRef(
                id="feather_mcu",
                vendor_part_id="adafruit_5768",
                location=hw_loc,
                rotation_deg=hw_rot,
                insertion_order=1,
                insertion_path=(InsertionStep(delta=(0.0, 0.0, -15.0), steps=6),),
            ),
        ),
    )

    shapes = build_world_shapes(spec)
    assert set(shapes.keys()) == {"tray", "feather_mcu"}
    assert intersection_volume(shapes["tray"], shapes["feather_mcu"]) == pytest.approx(0.0, abs=1e-6)

    # Check rotated PCB bbox matches swapped X/Y dimensions from vendor_parts.json
    meta = get_vendor_part("adafruit_5768")
    bb = shapes["feather_mcu"].bounding_box()
    assert (bb.max.X - bb.min.X) == pytest.approx(meta.pcb_size_mm[1], abs=0.05)
    assert (bb.max.Y - bb.min.Y) == pytest.approx(meta.pcb_size_mm[0], abs=0.05)
    assert bb.min.Z == pytest.approx(hw_loc[2], abs=0.05)

    # Verify USB-C port world pose lies on the rotated PCB boundary
    usbc_origin, _ = compute_port_world_pose(meta.ports["usb_c"], hw_loc, hw_rot)
    assert bb.min.X - 2.0 <= usbc_origin[0] <= bb.max.X + 2.0
    assert bb.min.Y - 2.0 <= usbc_origin[1] <= bb.max.Y + 2.0

    report = SimulationReport(assembly_name=spec.name)
    run_kinematics(spec, report)
    run_retention(spec, report)
    run_actuation(spec, report)
    assert report.overall_status == CheckStatus.PASS
    by_cat = {c.category: c.status for c in report.checks}
    assert by_cat["kinematics"] == CheckStatus.PASS
    assert by_cat["retention"] == CheckStatus.SKIP
    assert by_cat["actuation"] == CheckStatus.SKIP


def test_allow_free_fails_when_unexpectedly_blocked() -> None:
    spec = AssemblySpec(
        name="unexpectedly_blocked",
        parts=(
            PartSpec(id="shell", builder=_build_c_channel_shell, insertion_order=0),
            PartSpec(id="faceplate", builder=_build_c_channel_faceplate, insertion_order=1),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="faceplate",
                axes=((0.0, 0.0, 1.0),),  # blocked by shell roof!
                probe_distances_mm=(1.0, 5.0),
                mode="allow_free",
            ),
        ),
    )
    report = simulate_assembly(spec, checks=("retention",))
    ret = next(c for c in report.checks if c.category == "retention")
    assert ret.status == CheckStatus.FAIL
    assert ret.metrics["failed_axes"] == ["+Z"]


# ---------------------------------------------------------------------------
# End-to-End Integration Test (Slow): Real BattleTech MechBay Gantry
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_bt_gantry_assembly_kinematics_and_retention_pass() -> None:
    spec = build_bt_gantry_spec()
    report = simulate_assembly(spec, checks=("kinematics", "retention"))

    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0

    by_name = {c.name: c for c in report.checks}
    assert by_name["insert_gantry_tray"].status == CheckStatus.PASS
    assert by_name["insert_gantry_tower"].status == CheckStatus.PASS
    assert by_name["insert_gantry_tower"].metrics["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    ret_blocked = by_name["retention_gantry_tower_assert_blocked"]
    assert ret_blocked.status == CheckStatus.PASS
    assert ret_blocked.metrics["failed_axes"] == []
    for ax in ("+X", "-X", "+Y", "-Y"):
        assert ret_blocked.metrics["axes"][ax]["peak_clash_mm3"] > 1.0

    ret_free = by_name["retention_gantry_tower_allow_free"]
    assert ret_free.status == CheckStatus.PASS
    assert ret_free.metrics["axes"]["+Z"]["peak_clash_mm3"] == pytest.approx(0.0, abs=1e-4)

    tower_traj = next(t for t in report.trajectories if t.part_id == "gantry_tower")
    assert len(tower_traj.samples) == 13
    assert tower_traj.status == CheckStatus.PASS
    assert tower_traj.samples[-1].event == "seated"


@pytest.mark.parametrize(("limit", "expected"), [(2.0, CheckStatus.PASS), (0.8, CheckStatus.FAIL)])
def test_max_play_sums_opposite_directions(limit: float, expected: CheckStatus) -> None:
    """A board blocked both ways can still slide; 0.5 + 1.0 mm of gap is 1.5 mm of play."""

    def _tray() -> Any:
        stops = (_box_from_bounds((0, -2, 0), (10, -0.5, 5)), _box_from_bounds((0, 21, 0), (10, 23, 5)))
        return stops[0] + stops[1]

    spec = AssemblySpec(
        name="loose_board",
        parts=(
            PartSpec(id="tray", builder=_tray, insertion_order=0),
            PartSpec(
                id="board",
                builder=lambda: _box_from_bounds((0, 0, 1), (10, 20, 3)),
                insertion_order=1,
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="board",
                axes=((0.0, 1.0, 0.0), (0.0, -1.0, 0.0)),
                probe_distances_mm=(1.5,),
                max_play_mm=limit,
            ),
        ),
    )
    report = SimulationReport(assembly_name="loose_board")
    run_retention(spec, report)
    check = next(c for c in report.checks if c.category == "retention")
    assert check.status == expected
    assert check.metrics["play_mm"] == {"+Y/-Y": pytest.approx(1.5, abs=0.11)}
