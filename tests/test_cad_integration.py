"""End-to-end CAD export, render, and multi-part assembly fit integration tests."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.slow
def test_inspect_part_end_to_end_export_and_render(tmp_path: Path) -> None:
    exports_dir = tmp_path / "exports"
    renders_dir = tmp_path / "renders"

    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "tools" / "inspect_part.py"),
            str(REPO_ROOT / "models" / "desk_cable_clip.py"),
            "--exports-dir",
            str(exports_dir),
            "--renders-dir",
            str(renders_dir),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout)
    metrics = payload["metrics"]

    assert metrics["is_watertight"] is True
    assert metrics["fits_x2d_single_nozzle"] is True
    assert metrics["fits_x2d_dual_nozzle"] is True
    assert (exports_dir / "desk_cable_clip.step").stat().st_size > 0
    assert (exports_dir / "desk_cable_clip.stl").stat().st_size > 0
    assert (exports_dir / "desk_cable_clip.3mf").stat().st_size > 0
    assert (renders_dir / "desk_cable_clip_views.png").stat().st_size > 0


@pytest.mark.slow
def test_bt_gantry_assembly_zero_overlap_play_and_travel_modes() -> None:
    from build123d import Axis, Location

    from models.bt_gantry_tower import build_parts as build_tower_parts
    from models.bt_gantry_tray import build_parts as build_tray_parts
    from models.lib.bt_gantry import SPEC

    t_frame, t_armor = build_tower_parts(SPEC)
    r_frame, r_hex = build_tray_parts(SPEC)
    tower_all = t_frame + t_armor
    tray_all = r_frame + r_hex

    # Play Mode docking check
    y_dock = -SPEC.col_outer_d / 2.0
    tray_docked = tray_all.moved(Location((0.0, y_dock, 0.0)))
    assert (tower_all & tray_docked).volume < 1e-3

    # Travel Mode flat-nesting check
    tower_nested = tower_all.rotate(Axis.X, 90.0)
    bb_tn = tower_nested.bounding_box()
    tray_cy = -SPEC.tray_wall - SPEC.tray_inner_l / 2.0
    dx = -0.5 * (bb_tn.min.X + bb_tn.max.X)
    dy = tray_cy - 0.5 * (bb_tn.min.Y + bb_tn.max.Y)
    dz = SPEC.tray_deck_z - bb_tn.min.Z + 0.05
    tower_nested = tower_nested.moved(Location((dx, dy, dz)))
    assert (tower_nested & tray_all).volume < 1e-3
