"""Unit tests for `tools/check_3mf.py` using lightweight synthetic `.3mf` and `.gcode` fixtures."""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import trimesh

from tools import check_3mf


# ---------------------------------------------------------------------------
# Synthetic 3MF & G-code Fixture Builders
# ---------------------------------------------------------------------------


def _mesh_to_3mf_xml(objects: list[tuple[str, trimesh.Trimesh, tuple[float, float, float]]]) -> str:
    """Build a minimal valid 3D/3dmodel.model XML string containing given meshes and translations."""
    res_lines: list[str] = []
    build_lines: list[str] = []
    for oid, mesh, offset in objects:
        verts_xml = "\n".join(
            f'          <vertex x="{v[0]:.6f}" y="{v[1]:.6f}" z="{v[2]:.6f}"/>'
            for v in mesh.vertices
        )
        tris_xml = "\n".join(
            f'          <triangle v1="{int(t[0])}" v2="{int(t[1])}" v3="{int(t[2])}"/>'
            for t in mesh.faces
        )
        res_lines.append(
            f'    <object id="{oid}" type="model">\n'
            f"      <mesh>\n"
            f"        <vertices>\n{verts_xml}\n        </vertices>\n"
            f"        <triangles>\n{tris_xml}\n        </triangles>\n"
            f"      </mesh>\n"
            f"    </object>"
        )
        tx, ty, tz = offset
        xform = f"1 0 0 0 1 0 0 0 1 {tx:.6f} {ty:.6f} {tz:.6f}"
        build_lines.append(f'    <item objectid="{oid}" transform="{xform}"/>')

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        "  <resources>\n"
        + "\n".join(res_lines)
        + "\n  </resources>\n"
        "  <build>\n"
        + "\n".join(build_lines)
        + "\n  </build>\n"
        "</model>\n"
    )


def _model_settings_xml(
    parts_meta: list[dict[str, Any]],
    plates: dict[int, list[str]] | None = None,
) -> str:
    """Build a Bambu Studio Metadata/model_settings.config XML string."""
    by_obj: dict[str, list[dict[str, Any]]] = {}
    for p in parts_meta:
        by_obj.setdefault(str(p["object_id"]), []).append(p)

    obj_chunks: list[str] = []
    for oid, plist in by_obj.items():
        obj_meta = plist[0].get("object_metadata", {})
        om_lines = [f'    <metadata key="{k}" value="{v}"/>' for k, v in obj_meta.items()]
        part_lines: list[str] = []
        for p in plist:
            pid = str(p.get("part_id", oid))
            subtype = p.get("subtype", "normal_part")
            pmeta = dict(p.get("metadata", {}))
            if "name" in p:
                pmeta.setdefault("name", p["name"])
            if "extruder" in p and p["extruder"] is not None:
                pmeta.setdefault("extruder", str(p["extruder"]))
            pm_inner = "\n".join(f'      <metadata key="{k}" value="{v}"/>' for k, v in pmeta.items())
            part_lines.append(f'    <part id="{pid}" subtype="{subtype}">\n{pm_inner}\n    </part>')
        obj_chunks.append(
            f'  <object id="{oid}">\n'
            + ("\n".join(om_lines) + "\n" if om_lines else "")
            + "\n".join(part_lines)
            + "\n  </object>"
        )

    plate_chunks: list[str] = []
    for pl_id, oids in (plates or {1: list(by_obj.keys())}).items():
        inst_lines = [
            f'    <model_instance>\n      <metadata key="object_id" value="{oid}"/>\n    </model_instance>'
            for oid in oids
        ]
        plate_chunks.append(
            "  <plate>\n"
            f'    <metadata key="plater_id" value="{pl_id}"/>\n'
            + "\n".join(inst_lines)
            + "\n  </plate>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<config>\n"
        + "\n".join(obj_chunks)
        + "\n"
        + "\n".join(plate_chunks)
        + "\n</config>\n"
    )


def _slice_info_xml(plate_predictions_s: dict[int, float]) -> str:
    plates = []
    for pid, pred in plate_predictions_s.items():
        plates.append(
            "  <plate>\n"
            f'    <metadata key="index" value="{pid}"/>\n'
            f'    <metadata key="prediction" value="{int(round(pred))}"/>\n'
            "  </plate>"
        )
    return '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "\n".join(plates) + "\n</config>\n"


def _base_x2d_settings(**overrides: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "printer_model": "Bambu Lab X2D",
        "printer_settings_id": "Bambu Lab X2D 0.4 nozzle",
        "print_settings_id": "0.20mm Standard @BBL X2D",
        "nozzle_diameter": ["0.4", "0.4"],
        "extruder_type": ["Direct Drive", "Bowden"],
        "layer_height": "0.2",
        "sparse_infill_pattern": "gyroid",
        "bed_temperature_formula": "by_first_filament",
        "filament_type": ["PLA", "PETG"],
        "filament_settings_id": ["Bambu PLA Basic @BBL X2D", "Bambu PETG HF @BBL X2D"],
        "textured_plate_temp_initial_layer": ["55", "70"],
        "enable_support": "0",
        "support_type": "normal(auto)",
        "support_style": "snug",
        "support_filament": "0",
        "support_interface_filament": "0",
        "support_top_z_distance": "0.2",
        "support_bottom_z_distance": "0.2",
        "support_interface_top_layers": "2",
        "support_interface_bottom_layers": "2",
        "support_interface_spacing": "0.5",
        "support_on_build_plate_only": "1",
        "support_speed": ["100", "100", "100", "100", "100", "100"],
        "support_interface_speed": ["60", "60", "60", "60", "60", "60"],
    }
    cfg.update(overrides)
    return cfg


def _box_on_bed(x: float, y: float, z: float, center_xy: tuple[float, float] = (100.0, 100.0)) -> trimesh.Trimesh:
    m = trimesh.creation.box(extents=(x, y, z))
    m.apply_translation((center_xy[0], center_xy[1], z / 2.0))
    return m


def _flat_overhang_part() -> trimesh.Trimesh:
    """T-shaped part with a large flat horizontal overhang (>85 deg) at Z=20 mm."""
    stem = _box_on_bed(12.0, 12.0, 20.0)
    cap = trimesh.creation.box(extents=(40.0, 40.0, 6.0))
    cap.apply_translation((100.0, 100.0, 23.0))
    return trimesh.util.concatenate([stem, cap])


def _curved_overhang_part() -> trimesh.Trimesh:
    """Inverted frustum/cone with large 45-degree sloped underside (25-75 deg)."""
    # Frustum: narrow base radius 6 mm at Z=0, wide top radius 30 mm at Z=24 mm -> 45 deg outward slope
    n_seg = 48
    angles = np.linspace(0.0, 2.0 * math.pi, n_seg, endpoint=False)
    r_bot, r_top, h = 6.0, 30.0, 24.0
    cx, cy = 100.0, 100.0

    verts = [(cx, cy, 0.0), (cx, cy, h)]
    for a in angles:
        verts.append((cx + r_bot * math.cos(a), cy + r_bot * math.sin(a), 0.0))
    for a in angles:
        verts.append((cx + r_top * math.cos(a), cy + r_top * math.sin(a), h))

    faces = []
    for i in range(n_seg):
        j = (i + 1) % n_seg
        b0, b1 = 2 + i, 2 + j
        t0, t1 = 2 + n_seg + i, 2 + n_seg + j
        # Bottom cap (downward -Z)
        faces.append((0, b1, b0))
        # Top cap (upward +Z)
        faces.append((1, t0, t1))
        # Sloped side wall (outward & downward at 45 deg)
        faces.append((b0, b1, t1))
        faces.append((b0, t1, t0))

    return trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)


def _write_3mf(
    path: Path,
    *,
    project_settings: dict[str, Any] | None = None,
    objects: list[tuple[str, trimesh.Trimesh, tuple[float, float, float]]] | None = None,
    parts_meta: list[dict[str, Any]] | None = None,
    plates: dict[int, list[str]] | None = None,
    plate_predictions_s: dict[int, float] | None = None,
    gcodes: dict[str, str] | None = None,
) -> Path:
    objs = objects if objects is not None else [("1", _box_on_bed(30.0, 30.0, 20.0), (0.0, 0.0, 0.0))]
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("3D/3dmodel.model", _mesh_to_3mf_xml(objs))
        if project_settings is not None:
            zf.writestr("Metadata/project_settings.config", json.dumps(project_settings, indent=2))
        if parts_meta is not None:
            zf.writestr("Metadata/model_settings.config", _model_settings_xml(parts_meta, plates=plates))
        if plate_predictions_s:
            zf.writestr("Metadata/slice_info.config", _slice_info_xml(plate_predictions_s))
        for gname, gtext in (gcodes or {}).items():
            zf.writestr(gname, gtext)
    return path


def _rect_gcode_moves(x0: float, y0: float, x1: float, y1: float) -> list[str]:
    return [
        f"G0 X{x0:.2f} Y{y0:.2f}",
        f"G1 X{x1:.2f} Y{y0:.2f} E1.0",
        f"G1 X{x1:.2f} Y{y1:.2f} E1.0",
        f"G1 X{x0:.2f} Y{y1:.2f} E1.0",
        f"G1 X{x0:.2f} Y{y0:.2f} E1.0",
    ]


def _make_gcode_layers(layers: list[tuple[float, list[tuple[str, list[str]]]]]) -> str:
    """Assemble synthetic Bambu Studio G-code with M83 relative extrusion."""
    out = ["; generated by synthetic test fixture", "M83", "G90", "; LAYER_HEIGHT: 0.2"]
    for z, sections in layers:
        out.append("; CHANGE_LAYER")
        out.append(f"; Z_HEIGHT: {z:.2f}")
        out.append(f"G0 Z{z:.2f}")
        for feat, cmds in sections:
            out.append(f"; FEATURE: {feat}")
            out.extend(cmds)
    return "\n".join(out) + "\n"


def _rules(report: check_3mf.CheckReport) -> set[str]:
    return {f.rule for f in report.findings}


# ---------------------------------------------------------------------------
# Static Linter Tests
# ---------------------------------------------------------------------------


def test_clean_single_material_3mf_passes(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "clean.3mf",
        project_settings=_base_x2d_settings(enable_support="0"),
        parts_meta=[{"object_id": "1", "name": "box", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "PASS"
    assert report.findings == []
    assert report.static_checked is True
    assert report.gcode_checked is False


def test_clean_dual_nozzle_flat_overhang_petg_interface_passes(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "clean_dual.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="normal(auto)",
            support_style="snug",
            support_interface_filament="2",
            support_top_z_distance="0",
            support_bottom_z_distance="0",
            support_interface_top_layers="3",
            support_interface_bottom_layers="2",
            support_interface_spacing="0",
            support_on_build_plate_only="1",
        ),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "bracket", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "PASS"
    assert report.findings == []
    assert report.summary["overhangs"]["flat_pct"] > 90.0


def test_geometry_only_3mf_reports_info_without_crashing(tmp_path: Path) -> None:
    path = _write_3mf(tmp_path / "geom_only.3mf", project_settings=None)
    report = check_3mf.check_file(path)

    assert report.verdict == "PASS"
    assert "no-slicer-settings" in _rules(report)
    assert report.findings[0].severity == check_3mf.SEVERITY_INFO


def test_support_interface_errors_on_nonzero_top_z_and_spacing(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "bad_iface.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="normal(auto)",
            support_interface_filament="2",
            support_top_z_distance="0.2",
            support_interface_spacing="0.5",
            support_interface_top_layers="3",
            support_on_build_plate_only="1",
        ),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "bracket", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "FAIL"
    rules = _rules(report)
    assert "support-interface-top-z" in rules
    assert "support-interface-spacing" in rules
    assert all(
        f.severity == check_3mf.SEVERITY_ERROR
        for f in report.findings
        if f.rule in {"support-interface-top-z", "support-interface-spacing"}
    )


def test_tree_support_on_model_surfaces_warns_about_missing_petg_bottom_interface(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "tree_on_model.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="tree(auto)",
            support_interface_filament="2",
            support_top_z_distance="0",
            support_interface_spacing="0",
            support_interface_top_layers="3",
            support_on_build_plate_only="0",
        ),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "part", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    assert "tree-support-bottom-interface" in _rules(report)


def test_curved_organic_overhang_with_petg_interface_warns(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "curved_petg.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="normal(auto)",
            support_interface_filament="2",
            support_top_z_distance="0",
            support_interface_spacing="0",
            support_interface_top_layers="3",
            support_on_build_plate_only="1",
        ),
        objects=[("1", _curved_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "organic_bust", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    assert "curved-overhang-petg-interface" in _rules(report)
    assert report.summary["overhangs"]["sloped_pct"] > 90.0


def test_x2d_left_right_speed_array_mismatch_warns(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "speed_mismatch.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_speed=["150", "150", "150", "80", "80", "80"],
            support_interface_speed=["80", "80", "80", "50", "50", "50"],
        ),
        parts_meta=[{"object_id": "1", "name": "part", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    mismatch_findings = [f for f in report.findings if f.rule == "x2d-speed-array-mismatch"]
    assert len(mismatch_findings) == 2


def test_pla_wood_guardrails_trigger_all_three_warnings(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "pla_wood_bad.3mf",
        project_settings=_base_x2d_settings(
            filament_type=["PLA"],
            filament_settings_id=["Bambu PLA Wood @BBL X2D 0.4 nozzle"],
            enable_support="1",
            support_speed=["150", "150", "150", "150", "150", "150"],
            sparse_infill_pattern="grid",
            layer_height="0.20",
        ),
        objects=[("1", _curved_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "wood_statue", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    rules = _rules(report)
    assert "pla-wood-support-speed" in rules
    assert "pla-wood-crossing-infill" in rules
    assert "pla-wood-curved-layer-height" in rules


def test_pla_wood_clean_profile_passes(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "pla_wood_good.3mf",
        project_settings=_base_x2d_settings(
            filament_type=["PLA"],
            filament_settings_id=["Bambu PLA Wood @BBL X2D 0.4 nozzle"],
            enable_support="1",
            support_speed=["85", "85", "85", "85", "85", "85"],
            sparse_infill_pattern="gyroid",
            layer_height="0.16",
        ),
        objects=[("1", _curved_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "wood_statue", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "PASS"
    assert report.findings == []


def test_pla_petg_mix_high_bed_temp_formula_warns(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "pla_petg_bed.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_interface_filament="2",
            support_top_z_distance="0",
            support_interface_spacing="0",
            support_interface_top_layers="3",
            bed_temperature_formula="by_highest_temp",
        ),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "pla_part", "extruder": 1}],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    assert "pla-petg-bed-temp-formula" in _rules(report)


def test_tpu_on_bowden_right_nozzle_errors_while_left_direct_drive_passes(tmp_path: Path) -> None:
    bad_path = _write_3mf(
        tmp_path / "tpu_right.3mf",
        project_settings=_base_x2d_settings(
            filament_type=["PLA", "TPU"],
            filament_settings_id=["Bambu PLA Basic", "Bambu TPU 95A HF"],
        ),
        parts_meta=[{"object_id": "1", "name": "gasket", "extruder": 2}],
    )
    bad_report = check_3mf.check_file(bad_path)
    assert bad_report.verdict == "FAIL"
    assert "tpu-bowden-nozzle" in _rules(bad_report)

    good_path = _write_3mf(
        tmp_path / "tpu_left.3mf",
        project_settings=_base_x2d_settings(
            filament_type=["TPU", "PLA"],
            filament_settings_id=["Bambu TPU 95A HF", "Bambu PLA Basic"],
        ),
        parts_meta=[{"object_id": "1", "name": "gasket", "extruder": 1}],
    )
    good_report = check_3mf.check_file(good_path)
    assert good_report.verdict == "PASS"
    assert "tpu-bowden-nozzle" not in _rules(good_report)


def test_packed_plate_long_print_warns(tmp_path: Path) -> None:
    tall_a = _box_on_bed(50.0, 50.0, 120.0, center_xy=(60.0, 120.0))
    tall_b = _box_on_bed(50.0, 50.0, 110.0, center_xy=(160.0, 120.0))
    path = _write_3mf(
        tmp_path / "packed.3mf",
        project_settings=_base_x2d_settings(enable_support="1"),
        objects=[("1", tall_a, (0.0, 0.0, 0.0)), ("2", tall_b, (0.0, 0.0, 0.0))],
        parts_meta=[
            {"object_id": "1", "name": "bookend_L", "extruder": 1},
            {"object_id": "2", "name": "bookend_R", "extruder": 1},
        ],
        plates={1: ["1", "2"]},
        plate_predictions_s={1: 16.5 * 3600},
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "WARN"
    assert "packed-plate-risk" in _rules(report)


def test_per_object_support_override_is_checked(tmp_path: Path) -> None:
    path = _write_3mf(
        tmp_path / "obj_override.3mf",
        project_settings=_base_x2d_settings(enable_support="0"),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[
            {
                "object_id": "1",
                "name": "overridden_part",
                "extruder": 1,
                "object_metadata": {
                    "enable_support": "1",
                    "support_interface_filament": "2",
                    "support_top_z_distance": "0.2",
                    "support_interface_spacing": "0",
                    "support_interface_top_layers": "3",
                },
            }
        ],
    )
    report = check_3mf.check_file(path)

    assert report.verdict == "FAIL"
    assert "support-interface-top-z" in _rules(report)


# ---------------------------------------------------------------------------
# G-Code Support-Stability & Cavity Audit Tests
# ---------------------------------------------------------------------------


def test_gcode_tall_skinny_support_spire_from_plate_warns(tmp_path: Path) -> None:
    # 2.4 mm x 2.4 mm toothpick spire running Z=0.2..40.0 mm (~14:1 aspect ratio > 10:1)
    layers = [
        (round(0.2 * i, 2), [("Support", _rect_gcode_moves(100.0, 100.0, 102.0, 102.0))])
        for i in range(1, 201)
    ]
    gcode_path = tmp_path / "toothpick.gcode"
    gcode_path.write_text(_make_gcode_layers(layers), encoding="utf-8")

    report = check_3mf.check_file(gcode_path)
    assert report.gcode_checked is True
    assert report.verdict == "WARN"
    assert "tall-skinny-support-spire" in _rules(report)


def test_gcode_wide_stable_support_column_passes(tmp_path: Path) -> None:
    # 20 mm x 20 mm support block running Z=0.2..40.0 mm (~2:1 aspect ratio)
    layers = []
    for i in range(1, 201):
        z = round(0.2 * i, 2)
        cmds = _rect_gcode_moves(90.0, 90.0, 110.0, 110.0)
        # Parallel interior support grid lines every 2 mm
        for y in range(92, 110, 2):
            cmds.extend([f"G0 X90.00 Y{y:.2f}", f"G1 X110.00 Y{y:.2f} E1.0"])
        layers.append((z, [("Support", cmds)]))

    gcode_path = tmp_path / "wide_support.gcode"
    gcode_path.write_text(_make_gcode_layers(layers), encoding="utf-8")

    report = check_3mf.check_file(gcode_path)
    assert report.verdict == "PASS"
    assert "tall-skinny-support-spire" not in _rules(report)


def test_gcode_floating_on_model_tree_trunk_flagged(tmp_path: Path) -> None:
    # Model deck at Z=0.2..10.0 mm (with top surface at Z=10.0), then narrow 4 mm tree trunk
    # starts at Z=10.6 mm (0.6 mm air gap) up to Z=38.0 mm (height 27.4 mm -> ~7:1 on model)
    layers: list[tuple[float, list[tuple[str, list[str]]]]] = []
    for i in range(1, 51):
        z = round(0.2 * i, 2)
        sections = [("Outer wall", _rect_gcode_moves(80.0, 80.0, 120.0, 120.0))]
        if i == 50:
            top_cmds = []
            for y in range(82, 120, 2):
                top_cmds.extend([f"G0 X80.00 Y{y:.2f}", f"G1 X120.00 Y{y:.2f} E1.0"])
            sections.append(("Top surface", top_cmds))
        layers.append((z, sections))
    for i in range(53, 191):
        z = round(0.2 * i, 2)
        layers.append((z, [("Support", _rect_gcode_moves(98.0, 98.0, 101.5, 101.5))]))

    path = _write_3mf(
        tmp_path / "floating_tree.gcode.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="tree(auto)",
            support_bottom_z_distance="0.2",
            support_on_build_plate_only="0",
        ),
        parts_meta=[{"object_id": "1", "name": "deck", "extruder": 1}],
        gcodes={"Metadata/plate_1.gcode": _make_gcode_layers(layers)},
    )
    report = check_3mf.check_file(path)

    assert report.gcode_checked is True
    assert report.verdict == "FAIL"
    rules = _rules(report)
    assert "floating-on-model-tree" in rules
    assert "tall-skinny-support-spire" in rules


def test_gcode_on_model_normal_support_with_bottom_interface_passes(tmp_path: Path) -> None:
    # Model deck at Z=0.2..10.0 mm, bottom PETG interface at Z=10.2..10.4, wide 16 mm support Z=10.6..30.0
    layers: list[tuple[float, list[tuple[str, list[str]]]]] = []
    for i in range(1, 51):
        z = round(0.2 * i, 2)
        sections = [("Outer wall", _rect_gcode_moves(80.0, 80.0, 120.0, 120.0))]
        if i == 50:
            top_cmds = []
            for y in range(82, 120, 2):
                top_cmds.extend([f"G0 X80.00 Y{y:.2f}", f"G1 X120.00 Y{y:.2f} E1.0"])
            sections.append(("Top surface", top_cmds))
        layers.append((z, sections))
    for z in (10.2, 10.4):
        layers.append((z, [("Support interface", _rect_gcode_moves(92.0, 92.0, 108.0, 108.0))]))
    for i in range(53, 151):
        z = round(0.2 * i, 2)
        cmds = _rect_gcode_moves(92.0, 92.0, 108.0, 108.0)
        for y in range(94, 108, 2):
            cmds.extend([f"G0 X92.00 Y{y:.2f}", f"G1 X108.00 Y{y:.2f} E1.0"])
        layers.append((z, [("Support", cmds)]))

    path = _write_3mf(
        tmp_path / "clean_on_model_normal.gcode.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_type="normal(auto)",
            support_style="snug",
            support_interface_filament="2",
            support_top_z_distance="0",
            support_bottom_z_distance="0",
            support_interface_top_layers="3",
            support_interface_bottom_layers="2",
            support_interface_spacing="0",
            support_on_build_plate_only="0",
        ),
        objects=[("1", _flat_overhang_part(), (0.0, 0.0, 0.0))],
        parts_meta=[{"object_id": "1", "name": "deck", "extruder": 1}],
        gcodes={"Metadata/plate_1.gcode": _make_gcode_layers(layers)},
    )
    report = check_3mf.check_file(path)

    assert report.gcode_checked is True
    assert report.verdict == "PASS"
    assert report.findings == []


def test_gcode_negative_part_cavity_intrusion_and_clean_block(tmp_path: Path) -> None:
    body = _box_on_bed(60.0, 60.0, 20.0, center_xy=(100.0, 100.0))
    # Underside weight pocket: X=90..110, Y=90..110, Z=0..6
    cavity = _box_on_bed(20.0, 20.0, 6.0, center_xy=(100.0, 100.0))

    bad_gcode = _make_gcode_layers(
        [
            (2.0, [("Support", _rect_gcode_moves(95.0, 95.0, 105.0, 105.0))]),
            (4.0, [("Support interface", _rect_gcode_moves(95.0, 95.0, 105.0, 105.0))]),
        ]
    )
    bad_path = _write_3mf(
        tmp_path / "cavity_bad.gcode.3mf",
        project_settings=_base_x2d_settings(enable_support="1"),
        objects=[("1", body, (0.0, 0.0, 0.0)), ("2", cavity, (0.0, 0.0, 0.0))],
        parts_meta=[
            {"object_id": "1", "name": "base", "subtype": "normal_part", "extruder": 1},
            {"object_id": "2", "name": "weight_channel", "subtype": "negative_part"},
        ],
        gcodes={"Metadata/plate_1.gcode": bad_gcode},
    )
    bad_report = check_3mf.check_file(bad_path)
    assert bad_report.verdict == "FAIL"
    assert "negative-part-support-intrusion" in _rules(bad_report)

    # Now place support completely outside the cavity -> should pass!
    clean_gcode = _make_gcode_layers(
        [
            (2.0, [("Support", _rect_gcode_moves(140.0, 140.0, 155.0, 155.0))]),
        ]
    )
    clean_path = _write_3mf(
        tmp_path / "cavity_clean.gcode.3mf",
        project_settings=_base_x2d_settings(enable_support="1"),
        objects=[("1", body, (0.0, 0.0, 0.0)), ("2", cavity, (0.0, 0.0, 0.0))],
        parts_meta=[
            {"object_id": "1", "name": "base", "subtype": "normal_part", "extruder": 1},
            {"object_id": "2", "name": "weight_channel", "subtype": "negative_part"},
        ],
        gcodes={"Metadata/plate_1.gcode": clean_gcode},
    )
    clean_report = check_3mf.check_file(clean_path)
    assert clean_report.verdict == "PASS"
    assert "negative-part-support-intrusion" not in _rules(clean_report)


# ---------------------------------------------------------------------------
# CLI, --slice Integration & Summary Output Tests
# ---------------------------------------------------------------------------


def test_slice_flag_merges_gcode_and_slice_info(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    unsliced = _write_3mf(
        tmp_path / "unsliced.3mf",
        project_settings=_base_x2d_settings(enable_support="1"),
        parts_meta=[{"object_id": "1", "name": "part", "extruder": 1}],
    )

    def _fake_slice(input_3mf: Path, output_3mf: Path, plate: int = 0) -> Path:
        layers = [
            (round(0.2 * i, 2), [("Support", _rect_gcode_moves(100.0, 100.0, 101.8, 101.8))])
            for i in range(1, 180)
        ]
        return _write_3mf(
            output_3mf,
            project_settings=_base_x2d_settings(enable_support="1"),
            parts_meta=[{"object_id": "1", "name": "part", "extruder": 1}],
            plate_predictions_s={1: 3600.0},
            gcodes={"Metadata/plate_1.gcode": _make_gcode_layers(layers)},
        )

    monkeypatch.setattr(check_3mf, "slice_3mf_with_bambu", _fake_slice)
    report = check_3mf.check_file(unsliced, do_slice=True)

    assert report.gcode_checked is True
    assert report.summary["predicted_time_human"] == "1h 00m"
    assert "tall-skinny-support-spire" in _rules(report)


def test_cli_human_summary_json_and_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    warn_path = _write_3mf(
        tmp_path / "warn_case.3mf",
        project_settings=_base_x2d_settings(
            enable_support="1",
            support_speed=["150", "150", "150", "80", "80", "80"],
        ),
        parts_meta=[{"object_id": "1", "name": "part", "extruder": 1}],
    )

    rc_default = check_3mf.main([str(warn_path)])
    out_text = capsys.readouterr().out
    assert rc_default == 0
    assert "X2D Pre-Flight [WARN]" in out_text
    assert "Fix:" in out_text

    rc_strict = check_3mf.main([str(warn_path), "--fail-on-warn"])
    capsys.readouterr()
    assert rc_strict == 1

    rc_json = check_3mf.main([str(warn_path), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc_json == 0
    assert payload["verdict"] == "WARN"
    assert payload["counts"]["warnings"] == 1

    rc_summary = check_3mf.main([str(warn_path), "--summary"])
    md_text = capsys.readouterr().out
    assert rc_summary == 0
    assert "### Pre-Flight Check: `warn_case.3mf` — **WARN**" in md_text
    assert "**Fix:**" in md_text


def test_bambu_multifile_component_3mf_resolves_world_transforms_and_negative_part(tmp_path: Path) -> None:
    """Verify real Bambu Studio 3D/Objects/object_*.model p:path component transforms & negative_part detection."""
    body_local = trimesh.creation.box(extents=(40.0, 40.0, 20.0))
    body_local.apply_translation((0.0, 0.0, 10.0))
    cavity_local = trimesh.creation.box(extents=(16.0, 16.0, 6.0))
    cavity_local.apply_translation((0.0, 0.0, 3.0))

    sub_xml = _mesh_to_3mf_xml([("1", body_local, (0.0, 0.0, 0.0)), ("2", cavity_local, (0.0, 0.0, 0.0))])
    root_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter"\n'
        '  xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"\n'
        '  xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06">\n'
        "  <resources>\n"
        '    <object id="10" type="model">\n'
        "      <components>\n"
        '        <component p:path="/3D/Objects/object_1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
        '        <component p:path="/3D/Objects/object_1.model" objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
        "      </components>\n"
        "    </object>\n"
        "  </resources>\n"
        "  <build>\n"
        '    <item objectid="10" transform="1 0 0 0 1 0 0 0 1 120 120 0"/>\n'
        "  </build>\n"
        "</model>\n"
    )
    model_cfg = _model_settings_xml(
        [
            {"object_id": "10", "part_id": "1", "name": "bookend", "subtype": "normal_part", "extruder": 1},
            {"object_id": "10", "part_id": "2", "name": "wheel_weight_slot", "subtype": "negative_part"},
        ],
        plates={1: ["10"]},
    )
    # Place support extrusion inside the world-translated cavity (X=112..128, Y=112..128, Z=0..6)
    gcode = _make_gcode_layers([(2.0, [("Support", _rect_gcode_moves(116.0, 116.0, 124.0, 124.0))])])

    path = tmp_path / "bambu_components.gcode.3mf"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("3D/3dmodel.model", root_xml)
        zf.writestr("3D/Objects/object_1.model", sub_xml)
        zf.writestr("Metadata/project_settings.config", json.dumps(_base_x2d_settings(enable_support="1")))
        zf.writestr("Metadata/model_settings.config", model_cfg)
        zf.writestr("Metadata/plate_1.gcode", gcode)

    report = check_3mf.check_file(path)
    assert report.verdict == "FAIL"
    assert "negative-part-support-intrusion" in _rules(report)

