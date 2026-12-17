"""Unit tests for `tools/inspect_part.py` mesh printability analysis."""

from __future__ import annotations

import numpy as np
import pytest
import trimesh

from tools.inspect_part import X2D_DUAL_NOZZLE_MM, X2D_SINGLE_NOZZLE_MM, analyze_mesh


def _box_on_bed(x: float, y: float, z: float, z_offset: float = 0.0) -> trimesh.Trimesh:
    mesh = trimesh.creation.box(extents=(x, y, z))
    mesh.apply_translation((0.0, 0.0, z / 2.0 + z_offset))
    return mesh


def test_standard_box_on_bed_passes_cleanly() -> None:
    mesh = _box_on_bed(40.0, 30.0, 20.0)
    metrics = analyze_mesh(mesh)

    assert metrics["is_watertight"] is True
    assert metrics["is_winding_consistent"] is True
    assert metrics["fits_x2d_single_nozzle"] is True
    assert metrics["fits_x2d_dual_nozzle"] is True
    assert metrics["extents_mm"] == {"x": 40.0, "y": 30.0, "z": 20.0}
    assert metrics["bounds_mm"]["min"][2] == pytest.approx(0.0, abs=1e-4)
    assert metrics["bed_contact_mm2"] == pytest.approx(1200.0, rel=1e-3)
    assert metrics["overhang_45deg_mm2"] == 0.0
    assert metrics["overhang_60deg_mm2"] == 0.0
    assert metrics["warnings"] == []


def test_xy_90_degree_rotation_allows_dual_nozzle_fit() -> None:
    # 250 mm along X exceeds dual-nozzle X limit (235.5 mm),
    # but rotating 90 deg in XY places 200 mm along X (<= 235.5) and 250 mm along Y (<= 256).
    mesh = _box_on_bed(250.0, 200.0, 10.0)
    metrics = analyze_mesh(mesh)

    assert metrics["fits_x2d_single_nozzle"] is True
    assert metrics["fits_x2d_dual_nozzle"] is True
    assert metrics["warnings"] == []


def test_single_only_part_warns_about_dual_nozzle_volume() -> None:
    # 245 x 245 mm fits single-nozzle (256x256) but exceeds dual-nozzle (235.5x256) in both XY orientations
    mesh = _box_on_bed(245.0, 245.0, 15.0)
    metrics = analyze_mesh(mesh)

    assert metrics["fits_x2d_single_nozzle"] is True
    assert metrics["fits_x2d_dual_nozzle"] is False
    assert any("dual-nozzle" in w for w in metrics["warnings"])


def test_oversized_part_fails_single_nozzle_volume() -> None:
    mesh = _box_on_bed(X2D_SINGLE_NOZZLE_MM[0] + 10.0, 50.0, 20.0)
    metrics = analyze_mesh(mesh)

    assert metrics["fits_x2d_single_nozzle"] is False
    assert metrics["fits_x2d_dual_nozzle"] is False
    assert any("single-nozzle" in w for w in metrics["warnings"])


def test_z_height_exceeding_dual_nozzle_limit() -> None:
    mesh = _box_on_bed(40.0, 40.0, X2D_DUAL_NOZZLE_MM[2] + 2.0)
    metrics = analyze_mesh(mesh)

    assert metrics["fits_x2d_single_nozzle"] is True
    assert metrics["fits_x2d_dual_nozzle"] is False


def test_non_watertight_mesh_flagged() -> None:
    mesh = _box_on_bed(20.0, 20.0, 20.0)
    # Remove one triangle to break watertightness
    open_mesh = trimesh.Trimesh(vertices=mesh.vertices, faces=mesh.faces[:-1], process=False)
    metrics = analyze_mesh(open_mesh)

    assert metrics["is_watertight"] is False
    assert metrics["volume_cm3"] == 0.0
    assert any("NOT watertight" in w for w in metrics["warnings"])


def test_overhang_detection_on_elevated_ledge() -> None:
    stem = _box_on_bed(10.0, 10.0, 20.0)
    cap = _box_on_bed(30.0, 30.0, 5.0, z_offset=20.0)
    combined = trimesh.util.concatenate([stem, cap])
    metrics = analyze_mesh(combined)

    # Cap bottom face is 30x30 = 900 mm^2 at Z=20 (> min_z + 0.4) pointing straight down (-Z)
    assert metrics["overhang_60deg_mm2"] >= 800.0
    assert any("steep overhangs" in w for w in metrics["warnings"])


def test_multi_body_metadata_overrides_seam_watertightness() -> None:
    mesh = _box_on_bed(20.0, 20.0, 10.0)
    mesh.metadata["multi_body_watertight"] = True
    mesh.metadata["multi_body_winding"] = True
    mesh.metadata["multi_body_count"] = 2

    metrics = analyze_mesh(mesh)
    assert metrics["is_watertight"] is True
    assert metrics["body_count"] == 2
    assert isinstance(metrics["triangle_count"], int)
    assert np.isfinite(metrics["volume_cm3"])
