"""Unit tests for analytical cantilever snap-fit & FDM layer-orientation validator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from models.lib.snap_fit import (
    MATERIALS,
    MaterialPreset,
    analyze_cantilever_snap,
    evaluate_snap_fit_ref,
    format_snap_fit_report,
    taper_factor,
)


def test_material_presets_match_fdm_defaults() -> None:
    assert set(MATERIALS.keys()) == {"PLA", "PETG", "ABS", "ASA"}

    pla = MATERIALS["PLA"]
    assert pla.modulus_mpa == pytest.approx(3200.0)
    assert pla.allowable_strain_pct == pytest.approx(1.75)
    assert pla.warn_strain_pct == pytest.approx(1.5)
    assert pla.max_strain_pct == pytest.approx(2.0)
    assert pla.friction_mu == pytest.approx(0.25)

    petg = MATERIALS["PETG"]
    assert petg.modulus_mpa == pytest.approx(2100.0)
    assert petg.allowable_strain_pct == pytest.approx(3.5)
    assert petg.warn_strain_pct == pytest.approx(3.0)
    assert petg.max_strain_pct == pytest.approx(4.0)
    assert petg.friction_mu == pytest.approx(0.30)

    for key in ("ABS", "ASA"):
        mat = MATERIALS[key]
        assert mat.modulus_mpa == pytest.approx(2200.0)
        assert mat.allowable_strain_pct == pytest.approx(3.0)
        assert mat.warn_strain_pct == pytest.approx(2.5)
        assert mat.max_strain_pct == pytest.approx(3.5)
        assert mat.friction_mu == pytest.approx(0.28)


def test_rectangular_beam_exact_hand_calculated_formulas() -> None:
    """Verify exact strain, deflection force, mating forces, and safety factor."""
    length = 18.0
    thickness = 1.6
    width = 6.0
    deflection = 1.5
    ramp_deg = 30.0
    return_deg = 45.0

    res = analyze_cantilever_snap(
        beam_length_mm=length,
        root_thickness_mm=thickness,
        beam_width_mm=width,
        deflection_mm=deflection,
        ramp_angle_deg=ramp_deg,
        return_angle_deg=return_deg,
        taper_ratio=1.0,
        material="PLA",
        beam_axis=(0.0, 1.0, 0.0),
        deflection_axis=(1.0, 0.0, 0.0),
    )

    # Hand calculations:
    # eps_max = 1.5 * 1.6 * 1.5 / 18^2 = 3.6 / 324 = 1/90 = 0.0111111... (1.1111%)
    expected_eps = (1.5 * thickness * deflection) / (length**2)
    expected_eps_pct = expected_eps * 100.0
    # P = b * t^2 * E * eps_max / (6 * L) = 6 * 2.56 * 3200 * (1/90) / 108 = 5.05679012... N
    expected_p = (width * (thickness**2) * 3200.0 * expected_eps) / (6.0 * length)
    # W_in = P * (mu + tan(30)) / (1 - mu * tan(30))
    mu = 0.25
    tan30 = math.tan(math.radians(30.0))
    expected_w_in = expected_p * (mu + tan30) / (1.0 - mu * tan30)
    # W_ret = P * (mu + tan(45)) / (1 - mu * tan(45)) = P * (1.25 / 0.75)
    expected_w_ret = expected_p * (mu + 1.0) / (1.0 - mu * 1.0)

    assert res.material == "PLA"
    assert res.taper_factor_k == pytest.approx(1.0, rel=1e-12)
    assert res.max_strain_pct == pytest.approx(expected_eps_pct, rel=1e-9)
    assert res.allowable_strain_pct == pytest.approx(1.75)
    assert res.strain_safety_factor == pytest.approx(1.75 / expected_eps_pct, rel=1e-9)
    assert res.deflection_force_n == pytest.approx(expected_p, rel=1e-9)
    assert res.insertion_force_n == pytest.approx(expected_w_in, rel=1e-9)
    assert res.retention_force_n == pytest.approx(expected_w_ret, rel=1e-9)
    assert res.force_rating == "crisp_tactile"
    assert res.z_layer_alignment == pytest.approx(0.0, abs=1e-12)
    assert res.z_layer_delamination_risk is False
    assert res.status == "PASS"
    assert res.warnings == ()
    assert res.errors == ()


def test_tapered_cantilever_reduces_peak_strain_and_force() -> None:
    """2:1 tapered beam (taper_ratio=0.5) follows BASF K ≈ 1.64 and lowers peak strain."""
    k_rect = taper_factor(1.0)
    k_half = taper_factor(0.5)
    k_near_one = taper_factor(0.99999)
    k_quarter = taper_factor(0.25)

    assert k_rect == pytest.approx(1.0, rel=1e-12)
    assert k_half == pytest.approx(1.63553233, rel=1e-5)
    assert k_near_one == pytest.approx(1.0 + 0.75 * 1e-5, rel=1e-7)
    assert k_quarter > k_half > k_rect

    common = dict(
        beam_length_mm=14.0,
        root_thickness_mm=1.8,
        beam_width_mm=6.0,
        deflection_mm=1.6,
        ramp_angle_deg=30.0,
        material="PLA",
        beam_axis=(1.0, 0.0, 0.0),
    )
    rect = analyze_cantilever_snap(**common, taper_ratio=1.0)
    tapered = analyze_cantilever_snap(**common, taper_ratio=0.5)

    assert tapered.taper_factor_k == pytest.approx(k_half, rel=1e-9)
    assert tapered.max_strain_pct < rect.max_strain_pct
    assert tapered.max_strain_pct == pytest.approx(rect.max_strain_pct / k_half, rel=1e-9)
    assert tapered.deflection_force_n == pytest.approx(rect.deflection_force_n / k_half, rel=1e-9)
    # This clip fails in rectangular PLA (> 2.0%), but passes once tapered 2:1!
    assert rect.status == "FAIL"
    assert tapered.status == "PASS"


def test_stiff_short_clip_fails_in_pla_and_passes_in_petg() -> None:
    """Short PLA clip (> 2.0% strain) fails, while identical clip in PETG (< 3.0%) passes."""
    geom = dict(
        beam_length_mm=12.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.4,
        ramp_angle_deg=30.0,
        return_angle_deg=45.0,
        taper_ratio=1.0,
        beam_axis=(0.0, 1.0, 0.0),
    )
    pla_res = analyze_cantilever_snap(**geom, material="PLA")
    petg_res = analyze_cantilever_snap(**geom, material="PETG")

    # eps_max = 1.5 * 1.6 * 1.4 / 144 = 2.333%
    assert pla_res.max_strain_pct == pytest.approx(2.3333333, rel=1e-5)
    assert pla_res.status == "FAIL"
    assert any("strain" in err.lower() for err in pla_res.errors)

    assert petg_res.max_strain_pct == pytest.approx(pla_res.max_strain_pct, rel=1e-9)
    assert petg_res.force_rating == "crisp_tactile"
    assert petg_res.status == "PASS"
    assert petg_res.errors == ()
    assert petg_res.warnings == ()


def test_pla_warn_strain_band() -> None:
    """Strain between PLA warn (1.5%) and fail (2.0%) produces WARN without FAIL."""
    # eps_max = 1.5 * 1.6 * 1.2 / 13^2 = 1.704% (between 1.5% and 2.0%)
    res = analyze_cantilever_snap(
        beam_length_mm=13.0,
        root_thickness_mm=1.6,
        beam_width_mm=5.0,
        deflection_mm=1.2,
        ramp_angle_deg=30.0,
        material="pla",  # Also exercises case-insensitive lookup
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert 1.5 < res.max_strain_pct < 2.0
    assert res.status == "WARN"
    assert res.errors == ()
    assert any("strain" in w.lower() for w in res.warnings)


def test_fdm_z_layer_orientation_delamination_check() -> None:
    """Vertical Z-axis cantilever flags delamination risk; XY-printed cantilever passes."""
    base = dict(
        beam_length_mm=18.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
        ramp_angle_deg=30.0,
        material="PLA",
    )

    vertical = analyze_cantilever_snap(
        **base,
        beam_axis=(0.0, 0.0, 1.0),
        deflection_axis=(1.0, 0.0, 0.0),
        print_z_axis=(0.0, 0.0, 1.0),
    )
    assert vertical.z_layer_alignment == pytest.approx(1.0, rel=1e-9)
    assert vertical.z_layer_delamination_risk is True
    assert vertical.status == "WARN"
    assert any("delamination" in w.lower() for w in vertical.warnings)

    xy_flat = analyze_cantilever_snap(
        **base,
        beam_axis=(0.0, 1.0, 0.0),
        deflection_axis=(1.0, 0.0, 0.0),
        print_z_axis=(0.0, 0.0, 1.0),
    )
    assert xy_flat.z_layer_alignment == pytest.approx(0.0, abs=1e-12)
    assert xy_flat.z_layer_delamination_risk is False
    assert xy_flat.status == "PASS"
    assert xy_flat.warnings == ()

    # 45-degree inclined beam still aligns ~70.7% with Z (> 0.5 threshold)
    tilted_45 = analyze_cantilever_snap(**base, beam_axis=(0.0, 1.0, 1.0))
    assert tilted_45.z_layer_alignment == pytest.approx(math.sqrt(0.5), rel=1e-9)
    assert tilted_45.z_layer_delamination_risk is True

    # Non-default print_z_axis (e.g. rotated part) and non-unit beam_axis
    rotated = analyze_cantilever_snap(
        **base,
        beam_axis=(5.0, 0.0, 0.0),
        print_z_axis=(2.0, 0.0, 0.0),
    )
    assert rotated.z_layer_alignment == pytest.approx(1.0, rel=1e-9)
    assert rotated.z_layer_delamination_risk is True


def test_steep_ramp_angle_self_locking_fails() -> None:
    """Insertion ramp angle exceeding friction self-lock (1 - mu * tan(a) <= 0) fails."""
    # For PLA (mu=0.25), self-lock occurs at atan(1/0.25) = 75.9638 deg
    res = analyze_cantilever_snap(
        beam_length_mm=18.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.2,
        ramp_angle_deg=78.0,
        return_angle_deg=90.0,
        material="PLA",
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert math.isinf(res.insertion_force_n)
    assert math.isinf(res.retention_force_n)
    assert res.force_rating == "excessive"
    assert res.status == "FAIL"
    assert any("self-lock" in err.lower() for err in res.errors)


def test_permanent_return_angle_does_not_fail() -> None:
    """A 90-degree square return undercut is a valid permanent snap-fit (retention = inf)."""
    res = analyze_cantilever_snap(
        beam_length_mm=18.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
        ramp_angle_deg=30.0,
        return_angle_deg=90.0,
        material="PLA",
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert math.isfinite(res.insertion_force_n)
    assert math.isinf(res.retention_force_n)
    assert res.status == "PASS"


def test_force_rating_bands_flimsy_stiff_and_excessive() -> None:
    """Verify too_flimsy (<2 N), stiff (20-35 N), and excessive (>35 N) warnings."""
    flimsy = analyze_cantilever_snap(
        beam_length_mm=25.0,
        root_thickness_mm=1.0,
        beam_width_mm=3.0,
        deflection_mm=1.0,
        ramp_angle_deg=25.0,
        material="PETG",
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert flimsy.insertion_force_n < 2.0
    assert flimsy.force_rating == "too_flimsy"
    assert flimsy.status == "WARN"
    assert any("flimsy" in w.lower() for w in flimsy.warnings)

    stiff = analyze_cantilever_snap(
        beam_length_mm=18.0,
        root_thickness_mm=1.8,
        beam_width_mm=18.0,
        deflection_mm=1.5,
        ramp_angle_deg=35.0,
        material="PLA",
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert 20.0 < stiff.insertion_force_n <= 35.0
    assert stiff.force_rating == "stiff"
    assert stiff.status == "WARN"
    assert any("stiff" in w.lower() for w in stiff.warnings)

    excessive = analyze_cantilever_snap(
        beam_length_mm=18.0,
        root_thickness_mm=1.8,
        beam_width_mm=25.0,
        deflection_mm=1.5,
        ramp_angle_deg=45.0,
        material="PLA",
        beam_axis=(1.0, 0.0, 0.0),
    )
    assert math.isfinite(excessive.insertion_force_n)
    assert excessive.insertion_force_n > 35.0
    assert excessive.force_rating == "excessive"
    assert excessive.status == "WARN"
    assert any("excessive" in w.lower() for w in excessive.warnings)


def test_evaluate_snap_fit_ref_duck_typed_adapter() -> None:
    """Adapter evaluates SnapFitRef-like dataclasses, namespaces, and dicts seamlessly."""

    @dataclass(frozen=True)
    class MockSnapFitRef:
        id: str
        part_id: str
        beam_length_mm: float
        root_thickness_mm: float
        beam_width_mm: float
        deflection_mm: float
        ramp_angle_deg: float = 30.0
        return_angle_deg: float = 60.0
        taper_ratio: float = 0.75
        material: str = "PETG"
        beam_axis: tuple[float, float, float] = (0.0, 1.0, 0.0)
        deflection_axis: tuple[float, float, float] = (1.0, 0.0, 0.0)
        print_z_axis: tuple[float, float, float] = (0.0, 0.0, 1.0)

    ref = MockSnapFitRef(
        id="pcb_latch_left",
        part_id="enclosure_base",
        beam_length_mm=15.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
    )
    from_ref = evaluate_snap_fit_ref(ref)
    direct = analyze_cantilever_snap(
        beam_length_mm=15.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
        ramp_angle_deg=30.0,
        return_angle_deg=60.0,
        taper_ratio=0.75,
        material="PETG",
        beam_axis=(0.0, 1.0, 0.0),
        deflection_axis=(1.0, 0.0, 0.0),
        print_z_axis=(0.0, 0.0, 1.0),
    )
    assert from_ref == direct
    assert from_ref.status == "PASS"

    # Minimal stub with `bend_axis` fallback and mapping input
    stub = SimpleNamespace(
        beam_length_mm=18.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
        bend_axis=(0.0, 0.0, 1.0),
    )
    stub_res = evaluate_snap_fit_ref(stub)
    assert stub_res.z_layer_delamination_risk is True
    assert stub_res.status == "WARN"

    mapping_res = evaluate_snap_fit_ref(
        {
            "beam_length_mm": 18.0,
            "root_thickness_mm": 1.6,
            "beam_width_mm": 6.0,
            "deflection_mm": 1.5,
        }
    )
    assert mapping_res.status == "PASS"

    with pytest.raises(AttributeError, match="beam_length_mm"):
        evaluate_snap_fit_ref(SimpleNamespace(root_thickness_mm=1.6))


def test_zero_deflection_and_custom_material_and_report_formatting() -> None:
    zero_res = analyze_cantilever_snap(
        beam_length_mm=18.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=0.0,
        material="PLA",
    )
    assert zero_res.max_strain_pct == 0.0
    assert math.isinf(zero_res.strain_safety_factor)
    assert zero_res.deflection_force_n == 0.0
    assert zero_res.insertion_force_n == 0.0
    assert zero_res.force_rating == "too_flimsy"

    custom = MaterialPreset(
        name="Nylon-PA12",
        modulus_mpa=1700.0,
        allowable_strain_pct=5.0,
        warn_strain_pct=4.5,
        max_strain_pct=6.0,
        friction_mu=0.20,
    )
    custom_res = analyze_cantilever_snap(
        beam_length_mm=14.0,
        root_thickness_mm=1.6,
        beam_width_mm=6.0,
        deflection_mm=1.5,
        material=custom,
    )
    assert custom_res.material == "Nylon-PA12"
    assert custom_res.status == "PASS"

    report = format_snap_fit_report({"clip_a": custom_res, "clip_zero": zero_res})
    assert "clip_a" in report
    assert "Nylon-PA12" in report
    assert "WARN:" in report
    assert format_snap_fit_report({}) == "Snap-fit checks: none configured."


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(beam_length_mm=0.0, root_thickness_mm=1.6, beam_width_mm=6.0, deflection_mm=1.0),
        dict(beam_length_mm=-5.0, root_thickness_mm=1.6, beam_width_mm=6.0, deflection_mm=1.0),
        dict(beam_length_mm=15.0, root_thickness_mm=0.0, beam_width_mm=6.0, deflection_mm=1.0),
        dict(beam_length_mm=15.0, root_thickness_mm=1.6, beam_width_mm=-1.0, deflection_mm=1.0),
        dict(beam_length_mm=15.0, root_thickness_mm=1.6, beam_width_mm=6.0, deflection_mm=-0.1),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            ramp_angle_deg=0.0,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            ramp_angle_deg=90.0,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            return_angle_deg=0.0,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            return_angle_deg=95.0,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            taper_ratio=0.20,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            taper_ratio=1.1,
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            material="UNOBTAINIUM",
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            beam_axis=(0.0, 0.0, 0.0),
        ),
        dict(
            beam_length_mm=15.0,
            root_thickness_mm=1.6,
            beam_width_mm=6.0,
            deflection_mm=1.0,
            print_z_axis=(1.0, 0.0),
        ),
    ],
)
def test_invalid_inputs_raise_value_error(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        analyze_cantilever_snap(**kwargs)
