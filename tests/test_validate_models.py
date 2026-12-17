"""Unit tests for `tools/validate_models.py` classification, diff selection, and reporting."""

from __future__ import annotations

from pathlib import Path

from tools.validate_models import (
    ModelValidationResult,
    evaluate_metrics,
    format_markdown_summary,
    is_assembly_model,
    select_models_from_changed_files,
)


def _sample_metrics(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "extents_mm": {"x": 50.0, "y": 40.0, "z": 20.0},
        "bounds_mm": {"min": [0.0, 0.0, 0.0], "max": [50.0, 40.0, 20.0]},
        "fits_x2d_single_nozzle": True,
        "fits_x2d_dual_nozzle": True,
        "is_watertight": True,
        "is_winding_consistent": True,
        "body_count": 1,
        "triangle_count": 120,
        "volume_cm3": 40.0,
        "est_pla_grams_typical": 17.4,
        "est_pla_grams_solid": 49.6,
        "bed_contact_mm2": 2000.0,
        "overhang_45deg_mm2": 0.0,
        "overhang_60deg_mm2": 0.0,
        "overhang_45deg_pct": 0.0,
        "warnings": [],
    }
    base.update(overrides)
    return base


def test_is_assembly_model_by_filename() -> None:
    assert is_assembly_model(Path("models/bt_gantry_assembly.py")) is True
    assert is_assembly_model(Path("models/desk_cable_clip.py")) is False


def test_evaluate_metrics_passes_valid_printable_part() -> None:
    errors, warnings = evaluate_metrics(_sample_metrics(), is_assembly=False)
    assert errors == []
    assert warnings == []


def test_evaluate_metrics_rejects_oversized_printable_part_but_allows_assembly() -> None:
    oversized = _sample_metrics(
        extents_mm={"x": 353.0, "y": 530.0, "z": 62.0},
        fits_x2d_single_nozzle=False,
        fits_x2d_dual_nozzle=False,
        warnings=["Exceeds X2D single-nozzle build volume (256.0x256.0x260.0 mm)."],
    )

    part_errors, _ = evaluate_metrics(oversized, is_assembly=False)
    assert any("Exceeds X2D single-nozzle" in e for e in part_errors)

    asm_errors, asm_warnings = evaluate_metrics(oversized, is_assembly=True)
    assert asm_errors == []
    assert asm_warnings == []


def test_evaluate_metrics_rejects_floating_or_non_watertight_part() -> None:
    floating = _sample_metrics(
        bounds_mm={"min": [0.0, 0.0, 5.0], "max": [50.0, 40.0, 25.0]},
        is_watertight=False,
        bed_contact_mm2=0.0,
    )
    errors, _ = evaluate_metrics(floating, is_assembly=False)
    assert any("watertight" in e for e in errors)
    assert any("Z=0" in e for e in errors)
    assert any("bed contact" in e for e in errors)


def test_select_models_from_changed_files_handles_triggers_and_assemblies() -> None:
    all_models = [
        Path("models/bt_gantry_assembly.py"),
        Path("models/bt_gantry_tower.py"),
        Path("models/bt_gantry_tray.py"),
        Path("models/desk_cable_clip.py"),
    ]

    # Docs-only change skips CAD builds
    selected, _ = select_models_from_changed_files(["README.md", "docs/garage_ideas.md"], all_models)
    assert selected == []

    # Changing a standalone part validates only that part
    selected, _ = select_models_from_changed_files(["models/desk_cable_clip.py"], all_models)
    assert [p.name for p in selected] == ["desk_cable_clip.py"]

    # Changing a sub-part automatically pulls in its matching `*_assembly.py`
    selected, _ = select_models_from_changed_files(["models/bt_gantry_tower.py"], all_models)
    assert [p.name for p in selected] == ["bt_gantry_assembly.py", "bt_gantry_tower.py"]

    # Changing models/lib/ or tools/inspect_part.py validates all models
    selected, _ = select_models_from_changed_files(["models/lib/dovetail.py"], all_models)
    assert len(selected) == len(all_models)

    # Changing tools/sim/ or tools/simulate_assembly.py also triggers full validation
    selected_sim, _ = select_models_from_changed_files(["tools/sim/kinematics.py"], all_models)
    assert len(selected_sim) == len(all_models)
    selected_cli, _ = select_models_from_changed_files(["tools/simulate_assembly.py"], all_models)
    assert len(selected_cli) == len(all_models)


def test_format_markdown_summary_renders_table_and_diagnostics() -> None:
    results = [
        ModelValidationResult(
            path="models/desk_cable_clip.py",
            name="desk_cable_clip",
            is_assembly=False,
            status="PASS",
            elapsed_s=0.12,
            metrics=_sample_metrics(),
        ),
        ModelValidationResult(
            path="models/bad_part.py",
            name="bad_part",
            is_assembly=False,
            status="FAIL",
            elapsed_s=0.05,
            errors=["Mesh is NOT watertight/manifold."],
        ),
    ]
    md = format_markdown_summary(results, reason="Unit test run")
    assert "## Bambu Lab X2D — CAD Model Validation Report" in md
    assert "`desk_cable_clip`" in md
    assert "✅ PASS" in md
    assert "❌ FAIL" in md
    assert "Mesh is NOT watertight/manifold." in md
