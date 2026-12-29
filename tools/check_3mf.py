"""Local pre-flight .3mf & G-code sanity checker for Bambu Lab X2D slicer and filament gotchas.

Fast static linter (< 1s, pure Python + numpy) for Bambu Studio `.3mf` projects, plus an
optional G-code support-stability & negative-part cavity audit (automatic when inspecting a
`.gcode` or sliced `.gcode.3mf`, or on demand via `--slice` using Bambu Studio CLI).

Usage:
    # Fast static check on a Bambu Studio .3mf (and G-code check if already sliced)
    uv run python tools/check_3mf.py path/to/project.3mf

    # Slice via Bambu Studio CLI first, then run static + G-code support audit
    uv run python tools/check_3mf.py path/to/project.3mf --slice

    # Audit a standalone G-code file directly
    uv run python tools/check_3mf.py path/to/plate_1.gcode

    # Machine-readable JSON output
    uv run python tools/check_3mf.py path/to/project.3mf --json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

# Severity ordering
SEVERITY_ERROR = "ERROR"
SEVERITY_WARN = "WARN"
SEVERITY_INFO = "INFO"

# Thresholds
OVERHANG_MIN_DEG = 25.0
OVERHANG_SLOPED_MAX_DEG = 75.0
OVERHANG_FLAT_MIN_DEG = 85.0
OVERHANG_SIGNIFICANT_MM2 = 50.0

PLA_WOOD_MAX_SUPPORT_SPEED = 100.0
PLA_WOOD_MAX_CURVED_LAYER_HEIGHT = 0.16
CROSSING_INFILL_PATTERNS = frozenset(
    {
        "grid",
        "triangles",
        "tri-hexagon",
        "cubic",
        "adaptivecubic",
        "stars",
    }
)

PACKED_PLATE_MAX_HOURS = 14.0
PACKED_PLATE_TALL_PART_MM = 60.0

SPIRE_PLATE_MAX_ASPECT = 10.0
SPIRE_MODEL_MAX_ASPECT = 6.0
SPIRE_MIN_HEIGHT_MM = 15.0

FLOATING_TREE_MIN_Z_MM = 0.5
FLOATING_TREE_MAX_WIDTH_MM = 12.0
FLOATING_TREE_MAX_AREA_MM2 = 100.0

NEGATIVE_PART_INSET_MM = 0.2

# 3MF XML namespaces
NS_3MF_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_3MF_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"


@dataclass
class Finding:
    rule: str
    severity: str  # ERROR, WARN, INFO
    title: str
    detail: str
    fix: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class PartMesh:
    object_id: str
    part_id: str
    name: str
    subtype: str  # normal_part, negative_part, support_blocker, modifier_part
    plate_id: int
    extruder: int | None
    vertices: np.ndarray  # shape (N, 3) world coordinates in mm
    triangles: np.ndarray  # shape (M, 3) int indices
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        if len(self.vertices) == 0:
            z = np.zeros(3, dtype=float)
            return z, z
        return self.vertices.min(axis=0), self.vertices.max(axis=0)

    @property
    def extents(self) -> np.ndarray:
        bmin, bmax = self.bounds
        return bmax - bmin


@dataclass
class SupportColumn:
    column_id: int
    plate_name: str
    z_start: float
    z_end: float
    height: float
    base_width_mm: float
    narrow_width_mm: float
    base_area_mm2: float
    centroid_xy: tuple[float, float]
    starts_on_model: bool
    underlying_model_z: float | None
    air_gap_mm: float | None
    has_bottom_interface: bool
    aspect_ratio: float


@dataclass
class CheckReport:
    target: str
    file_kind: str  # "3mf", "gcode.3mf", "gcode"
    verdict: str  # "PASS", "WARN", "FAIL"
    static_checked: bool
    gcode_checked: bool
    summary: dict[str, Any] = field(default_factory=dict)
    passed_checks: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "file_kind": self.file_kind,
            "verdict": self.verdict,
            "static_checked": self.static_checked,
            "gcode_checked": self.gcode_checked,
            "counts": {
                "errors": self.count(SEVERITY_ERROR),
                "warnings": self.count(SEVERITY_WARN),
                "info": self.count(SEVERITY_INFO),
                "passed": len(self.passed_checks),
            },
            "summary": self.summary,
            "passed_checks": self.passed_checks,
            "findings": [asdict(f) for f in self.findings],
        }


# ---------------------------------------------------------------------------
# Scalar & Bambu Studio config helpers
# ---------------------------------------------------------------------------


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    return [val]


def _as_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    s = str(val).strip().lower()
    if s in {"1", "true", "yes", "on"}:
        return True
    if s in {"0", "false", "no", "off", ""}:
        return False
    return default


def _as_float(val: Any, default: float | None = None) -> float | None:
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s.lower() == "nil" or s.endswith("%"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def _as_int(val: Any, default: int | None = None) -> int | None:
    f = _as_float(val, None)
    if f is None:
        return default
    return int(round(f))


def _as_str(val: Any, default: str = "") -> str:
    if isinstance(val, list):
        val = val[0] if val else None
    if val is None:
        return default
    return str(val).strip()


def _parse_speed_array(val: Any) -> list[float]:
    out: list[float] = []
    for item in _as_list(val):
        f = _as_float(item, None)
        if f is not None:
            out.append(f)
    return out


def _left_right_speeds(val: Any) -> tuple[float | None, float | None, str]:
    """Extract (left_speed, right_speed, layout_label) from a Bambu Studio speed value.

    On Bambu Lab X2D, speed arrays have 6 entries:
      indices 0,1,2 = Left (Direct Drive: Standard / High Flow / E3D High Flow)
      indices 3,4,5 = Right (Bowden: Standard / High Flow / E3D High Flow)
    2-element arrays represent [Left, Right]. Scalar values apply to both nozzles.
    """
    speeds = _parse_speed_array(val)
    if not speeds:
        return None, None, "none"
    if len(speeds) >= 4:
        return speeds[0], speeds[3], "x2d-6slot (idx 0 vs idx 3)"
    if len(speeds) >= 2:
        return speeds[0], speeds[1], "dual (idx 0 vs idx 1)"
    return speeds[0], speeds[0], "scalar"


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_3mf_transform(attr: str | None) -> np.ndarray:
    """Parse a 3MF 12-float row-vector transform into a 4x4 row-vector matrix."""
    mat = np.eye(4, dtype=float)
    if not attr:
        return mat
    parts = [float(x) for x in attr.strip().split()]
    if len(parts) == 12:
        mat[0, :3] = parts[0:3]
        mat[1, :3] = parts[3:6]
        mat[2, :3] = parts[6:9]
        mat[3, :3] = parts[9:12]
    elif len(parts) == 16:
        # Row-major 4x4 column-vector matrix -> transpose to row-vector convention
        mat = np.array(parts, dtype=float).reshape(4, 4).T
    return mat


def _apply_row_transform(verts: np.ndarray, mat: np.ndarray) -> np.ndarray:
    if len(verts) == 0:
        return verts
    return verts @ mat[:3, :3] + mat[3, :3]


def _format_duration(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, _ = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02d}m"
    return f"{m}m"


def _parse_gcode_time_seconds(text: str) -> float | None:
    """Parse `; total estimated time: 16h 23m 45s` or `; estimated printing time ...`."""
    patterns = [
        r";\s*total estimated time:\s*([^\r\n;]+)",
        r";\s*estimated printing time[^:]*:\s*([^\r\n;]+)",
        r";\s*model printing time:\s*([^\r\n;]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if not m:
            continue
        raw = m.group(1)
        sec = 0.0
        matched = False
        for unit_pat, mult in (
            (r"(\d+)\s*d", 86400.0),
            (r"(\d+)\s*h", 3600.0),
            (r"(\d+)\s*m", 60.0),
            (r"(\d+)\s*s", 1.0),
        ):
            um = re.search(unit_pat, raw, re.IGNORECASE)
            if um:
                sec += float(um.group(1)) * mult
                matched = True
        if matched:
            return sec
    return None


# ---------------------------------------------------------------------------
# 3MF Archive Parsing
# ---------------------------------------------------------------------------


@dataclass
class Parsed3MF:
    project_settings: dict[str, Any] | None
    model_objects: dict[str, dict[str, Any]]  # obj_id -> {metadata, parts: {part_id: {subtype, metadata}}}
    plate_objects: dict[int, list[str]]  # plate_id -> list of object_ids
    plate_predictions_s: dict[int, float]  # plate_id -> predicted print time in seconds
    parts: list[PartMesh]
    gcode_files: dict[str, str]  # archive member name -> gcode text


def _parse_model_settings(xml_bytes: bytes) -> tuple[dict[str, dict[str, Any]], dict[int, list[str]]]:
    root = ET.fromstring(xml_bytes)
    objects: dict[str, dict[str, Any]] = {}
    plate_objects: dict[int, list[str]] = {}

    for elem in root:
        tag = _strip_ns(elem.tag)
        if tag == "object":
            obj_id = elem.attrib.get("id", "")
            obj_meta: dict[str, str] = {}
            parts: dict[str, dict[str, Any]] = {}
            for child in elem:
                ctag = _strip_ns(child.tag)
                if ctag == "metadata":
                    k = child.attrib.get("key")
                    v = child.attrib.get("value", "")
                    if k:
                        obj_meta[k] = v
                elif ctag == "part":
                    pid = child.attrib.get("id", "")
                    subtype = child.attrib.get("subtype", "normal_part")
                    pmeta: dict[str, str] = {}
                    for pchild in child:
                        if _strip_ns(pchild.tag) == "metadata":
                            pk = pchild.attrib.get("key")
                            pv = pchild.attrib.get("value", "")
                            if pk:
                                pmeta[pk] = pv
                    parts[pid] = {"subtype": subtype, "metadata": pmeta}
            objects[obj_id] = {"metadata": obj_meta, "parts": parts}
        elif tag == "plate":
            pl_id = 1
            obj_ids: list[str] = []
            for child in elem:
                ctag = _strip_ns(child.tag)
                if ctag == "metadata" and child.attrib.get("key") == "plater_id":
                    pl_id = _as_int(child.attrib.get("value"), 1) or 1
                elif ctag == "model_instance":
                    for mchild in child:
                        if _strip_ns(mchild.tag) == "metadata" and mchild.attrib.get("key") == "object_id":
                            oid = mchild.attrib.get("value", "")
                            if oid and oid not in obj_ids:
                                obj_ids.append(oid)
            plate_objects[pl_id] = obj_ids

    return objects, plate_objects


def _parse_slice_info(xml_bytes: bytes) -> dict[int, float]:
    root = ET.fromstring(xml_bytes)
    predictions: dict[int, float] = {}
    for plate in root:
        if _strip_ns(plate.tag) != "plate":
            continue
        pl_id = 1
        pred: float | None = None
        for child in plate:
            if _strip_ns(child.tag) != "metadata":
                continue
            k = child.attrib.get("key", "")
            v = child.attrib.get("value", "")
            if k == "index":
                pl_id = _as_int(v, 1) or 1
            elif k == "prediction":
                pred = _as_float(v, None)
        if pred is not None:
            predictions[pl_id] = pred
    return predictions


def _parse_model_xml_meshes(xml_bytes: bytes) -> tuple[dict[str, tuple[np.ndarray, np.ndarray]], dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Parse a 3MF .model file into (meshes_by_id, components_by_id, build_items)."""
    root = ET.fromstring(xml_bytes)
    meshes: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    components: dict[str, list[dict[str, Any]]] = {}
    build_items: list[dict[str, Any]] = []

    for elem in root:
        tag = _strip_ns(elem.tag)
        if tag == "resources":
            for obj in elem:
                if _strip_ns(obj.tag) != "object":
                    continue
                oid = obj.attrib.get("id", "")
                for child in obj:
                    ctag = _strip_ns(child.tag)
                    if ctag == "mesh":
                        verts: list[tuple[float, float, float]] = []
                        tris: list[tuple[int, int, int]] = []
                        for mchild in child:
                            mtag = _strip_ns(mchild.tag)
                            if mtag == "vertices":
                                for v in mchild:
                                    if _strip_ns(v.tag) == "vertex":
                                        verts.append(
                                            (
                                                float(v.attrib["x"]),
                                                float(v.attrib["y"]),
                                                float(v.attrib["z"]),
                                            )
                                        )
                            elif mtag == "triangles":
                                for t in mchild:
                                    if _strip_ns(t.tag) == "triangle":
                                        tris.append(
                                            (
                                                int(t.attrib["v1"]),
                                                int(t.attrib["v2"]),
                                                int(t.attrib["v3"]),
                                            )
                                        )
                        v_arr = np.array(verts, dtype=float) if verts else np.zeros((0, 3), dtype=float)
                        t_arr = np.array(tris, dtype=np.int64) if tris else np.zeros((0, 3), dtype=np.int64)
                        meshes[oid] = (v_arr, t_arr)
                    elif ctag == "components":
                        comp_list: list[dict[str, Any]] = []
                        for comp in child:
                            if _strip_ns(comp.tag) != "component":
                                continue
                            path_attr = comp.attrib.get(f"{{{NS_3MF_PROD}}}path") or comp.attrib.get("path")
                            comp_list.append(
                                {
                                    "objectid": comp.attrib.get("objectid", ""),
                                    "path": path_attr.lstrip("/") if path_attr else None,
                                    "transform": _parse_3mf_transform(comp.attrib.get("transform")),
                                }
                            )
                        components[oid] = comp_list
        elif tag == "build":
            for item in elem:
                if _strip_ns(item.tag) == "item":
                    build_items.append(
                        {
                            "objectid": item.attrib.get("objectid", ""),
                            "transform": _parse_3mf_transform(item.attrib.get("transform")),
                        }
                    )
    return meshes, components, build_items


def parse_3mf(path: Path) -> Parsed3MF:
    """Read Bambu Studio metadata, meshes, and any embedded G-code from a `.3mf` archive."""
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        lower_map = {n.lower(): n for n in names}

        project_settings: dict[str, Any] | None = None
        ps_key = lower_map.get("metadata/project_settings.config")
        if ps_key:
            project_settings = json.loads(zf.read(ps_key).decode("utf-8"))

        model_objects: dict[str, dict[str, Any]] = {}
        plate_objects: dict[int, list[str]] = {}
        ms_key = lower_map.get("metadata/model_settings.config")
        if ms_key:
            model_objects, plate_objects = _parse_model_settings(zf.read(ms_key))

        plate_predictions_s: dict[int, float] = {}
        si_key = lower_map.get("metadata/slice_info.config")
        if si_key:
            plate_predictions_s = _parse_slice_info(zf.read(si_key))

        gcode_files: dict[str, str] = {}
        for name in sorted(names):
            if name.lower().endswith(".gcode"):
                gcode_files[name] = zf.read(name).decode("utf-8", errors="replace")

        # Map object_id -> plate_id
        obj_to_plate: dict[str, int] = {}
        for pid, oids in plate_objects.items():
            for oid in oids:
                obj_to_plate[oid] = pid

        # Cache parsed external .model files
        model_cache: dict[str, tuple[dict[str, tuple[np.ndarray, np.ndarray]], dict[str, list[dict[str, Any]]], list[dict[str, Any]]]] = {}

        def _load_model(member_name: str) -> tuple[dict[str, tuple[np.ndarray, np.ndarray]], dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
            key = lower_map.get(member_name.lower())
            if not key:
                return {}, {}, []
            if key not in model_cache:
                model_cache[key] = _parse_model_xml_meshes(zf.read(key))
            return model_cache[key]

        parts: list[PartMesh] = []
        root_meshes, root_comps, build_items = _load_model("3D/3dmodel.model")

        # If build section is empty, fall back to iterating all resource objects
        if not build_items:
            for oid in list(root_comps.keys()) + [k for k in root_meshes if k not in root_comps]:
                build_items.append({"objectid": oid, "transform": np.eye(4, dtype=float)})

        def _collect_object(
            top_obj_id: str,
            cur_model: str,
            cur_obj_id: str,
            parent_xform: np.ndarray,
        ) -> None:
            meshes, comps, _ = _load_model(cur_model)
            obj_info = model_objects.get(top_obj_id, {})
            obj_meta = obj_info.get("metadata", {})
            obj_parts = obj_info.get("parts", {})
            plate_id = obj_to_plate.get(top_obj_id, 1)

            if cur_obj_id in comps:
                for comp in comps[cur_obj_id]:
                    next_model = comp["path"] or cur_model
                    next_oid = comp["objectid"]
                    combined = comp["transform"] @ parent_xform
                    _collect_object(top_obj_id, next_model, next_oid, combined)
            elif cur_obj_id in meshes:
                verts, tris = meshes[cur_obj_id]
                world_verts = _apply_row_transform(verts, parent_xform)
                part_info = obj_parts.get(cur_obj_id, {})
                pmeta = dict(obj_meta)
                pmeta.update(part_info.get("metadata", {}))
                subtype = part_info.get("subtype", "normal_part")
                name = pmeta.get("name") or obj_meta.get("name") or f"object_{top_obj_id}_part_{cur_obj_id}"
                extruder = _as_int(pmeta.get("extruder"), None)
                parts.append(
                    PartMesh(
                        object_id=top_obj_id,
                        part_id=cur_obj_id,
                        name=name,
                        subtype=subtype,
                        plate_id=plate_id,
                        extruder=extruder,
                        vertices=world_verts,
                        triangles=tris,
                        metadata=pmeta,
                    )
                )

        for item in build_items:
            _collect_object(item["objectid"], "3D/3dmodel.model", item["objectid"], item["transform"])

    return Parsed3MF(
        project_settings=project_settings,
        model_objects=model_objects,
        plate_objects=plate_objects,
        plate_predictions_s=plate_predictions_s,
        parts=parts,
        gcode_files=gcode_files,
    )


# ---------------------------------------------------------------------------
# Overhang Normal Analysis
# ---------------------------------------------------------------------------


def analyze_overhangs(parts: list[PartMesh]) -> dict[str, float]:
    """Analyze downward-facing triangle overhang angles (measured from vertical) on normal parts.

    Angle convention (matching Bambu Studio overhang angle from vertical):
      - 0 deg  = vertical wall
      - 45 deg = 45 deg sloped overhang
      - 90 deg = flat horizontal ceiling (normal pointing straight down -Z)
    """
    sloped_mm2 = 0.0
    steep_mm2 = 0.0
    flat_mm2 = 0.0
    total_overhang_mm2 = 0.0

    for part in parts:
        if part.subtype != "normal_part" or len(part.triangles) == 0 or len(part.vertices) == 0:
            continue
        verts = part.vertices
        tris = part.triangles
        v0 = verts[tris[:, 0]]
        v1 = verts[tris[:, 1]]
        v2 = verts[tris[:, 2]]
        cross = np.cross(v1 - v0, v2 - v0)
        double_areas = np.linalg.norm(cross, axis=1)
        valid = double_areas > 1e-12
        if not np.any(valid):
            continue

        # Flip normals if closed mesh has inverted (negative) signed volume
        signed_vol6 = float(np.sum(np.einsum("ij,ij->i", v0[valid], cross[valid])))
        sign = -1.0 if signed_vol6 < -1e-6 else 1.0

        normals = (cross[valid] / double_areas[valid, None]) * sign
        areas = 0.5 * double_areas[valid]
        centroids_z = (v0[valid, 2] + v1[valid, 2] + v2[valid, 2]) / 3.0
        min_z = float(verts[:, 2].min())

        # Exclude triangles resting on the build plate (within 0.4 mm of part base)
        elevated = centroids_z > (min_z + 0.4)
        nz = normals[:, 2]
        downward = elevated & (nz < 0.0)
        if not np.any(downward):
            continue

        overhang_deg = np.degrees(np.arcsin(np.clip(-nz[downward], 0.0, 1.0)))
        d_areas = areas[downward]

        mask_ge_min = overhang_deg >= OVERHANG_MIN_DEG
        total_overhang_mm2 += float(d_areas[mask_ge_min].sum())
        sloped_mm2 += float(d_areas[(overhang_deg >= OVERHANG_MIN_DEG) & (overhang_deg <= OVERHANG_SLOPED_MAX_DEG)].sum())
        steep_mm2 += float(d_areas[(overhang_deg > OVERHANG_SLOPED_MAX_DEG) & (overhang_deg <= OVERHANG_FLAT_MIN_DEG)].sum())
        flat_mm2 += float(d_areas[overhang_deg > OVERHANG_FLAT_MIN_DEG].sum())

    sloped_pct = (sloped_mm2 / total_overhang_mm2 * 100.0) if total_overhang_mm2 > 0 else 0.0
    flat_pct = (flat_mm2 / total_overhang_mm2 * 100.0) if total_overhang_mm2 > 0 else 0.0
    return {
        "total_overhang_mm2": round(total_overhang_mm2, 1),
        "sloped_25_75_mm2": round(sloped_mm2, 1),
        "steep_75_85_mm2": round(steep_mm2, 1),
        "flat_gt85_mm2": round(flat_mm2, 1),
        "sloped_pct": round(sloped_pct, 1),
        "flat_pct": round(flat_pct, 1),
    }


# ---------------------------------------------------------------------------
# Static .3mf Config & Filament Linter
# ---------------------------------------------------------------------------


def _filament_label(cfg: dict[str, Any], slot_1based: int) -> str:
    idx = slot_1based - 1
    names = _as_list(cfg.get("filament_settings_id"))
    types = _as_list(cfg.get("filament_type"))
    if 0 <= idx < len(names) and str(names[idx]).strip():
        return str(names[idx]).strip()
    if 0 <= idx < len(types) and str(types[idx]).strip():
        return str(types[idx]).strip()
    return f"Slot {slot_1based}"


def _filament_type(cfg: dict[str, Any], slot_1based: int) -> str:
    idx = slot_1based - 1
    types = _as_list(cfg.get("filament_type"))
    if 0 <= idx < len(types) and str(types[idx]).strip():
        return str(types[idx]).strip().upper()
    label = _filament_label(cfg, slot_1based).upper()
    for mat in ("PETG", "PLA", "TPU", "ABS", "ASA", "PVA", "BVOH", "SUPPORT", "PA", "PC"):
        if mat in label:
            return mat
    return ""


def _is_pla_wood(cfg: dict[str, Any], slot_1based: int) -> bool:
    label = _filament_label(cfg, slot_1based).lower()
    ftype = _filament_type(cfg, slot_1based).lower()
    return "wood" in label or "wood" in ftype


def _is_tpu(cfg: dict[str, Any], slot_1based: int) -> bool:
    label = _filament_label(cfg, slot_1based).lower()
    ftype = _filament_type(cfg, slot_1based).lower()
    return "tpu" in label or "tpu" in ftype or "flex" in ftype


def _is_nonstick_interface(cfg: dict[str, Any], part_slots: set[int], iface_slot: int) -> bool:
    """Return True if the support interface filament is a dissimilar / non-stick material (e.g. PETG on PLA)."""
    if iface_slot <= 0:
        return False
    iface_label = _filament_label(cfg, iface_slot).lower()
    iface_type = _filament_type(cfg, iface_slot)
    if "support" in iface_label or iface_type in {"PVA", "BVOH", "HIPS"}:
        return True
    part_types = {_filament_type(cfg, s) for s in part_slots if _filament_type(cfg, s)}
    if not part_types:
        # Assume non-stick if interface slot is explicitly dedicated and PETG/dissimilar
        return iface_type == "PETG"
    if not iface_type:
        return iface_slot not in part_slots
    return any(pt != iface_type for pt in part_types)


def _bowden_extruder_ids(cfg: dict[str, Any]) -> set[int]:
    """Return 1-based extruder IDs that are Bowden-fed (e.g., {2} on Bambu Lab X2D)."""
    ext_types = _as_list(cfg.get("extruder_type"))
    bowden: set[int] = set()
    for idx, et in enumerate(ext_types, start=1):
        if "bowden" in str(et).lower():
            bowden.add(idx)
    if bowden:
        return bowden
    # Fallback for X2D configs that omit extruder_type
    printer = (_as_str(cfg.get("printer_model")) + " " + _as_str(cfg.get("printer_settings_id"))).lower()
    nozzles = _as_list(cfg.get("nozzle_diameter"))
    if "x2d" in printer or len(nozzles) >= 2:
        return {2}
    return set()


def _slot_to_extruder_id(cfg: dict[str, Any], slot_1based: int) -> int | None:
    """Determine which 1-based extruder (1 = Left, 2 = Right on X2D) prints a given filament slot."""
    idx = slot_1based - 1
    for key in ("filament_extruder_id", "extruder_id", "filament_nozzle_map"):
        arr = _as_list(cfg.get(key))
        if 0 <= idx < len(arr):
            eid = _as_int(arr[idx], None)
            if eid is not None and eid >= 1:
                return eid
    # Standard Bambu dual-nozzle default when explicit map is absent: slot 1 -> ext 1, slot 2 -> ext 2
    nozzles = _as_list(cfg.get("nozzle_diameter"))
    ext_types = _as_list(cfg.get("extruder_type"))
    num_ext = max(len(nozzles), len(ext_types))
    if num_ext >= 2 and 1 <= slot_1based <= num_ext:
        return slot_1based
    return 1


def _effective_support_contexts(parsed: Parsed3MF) -> list[tuple[str, dict[str, Any]]]:
    """Return effective support settings per context (global + any object overriding support settings)."""
    cfg = parsed.project_settings or {}
    contexts: list[tuple[str, dict[str, Any]]] = []
    global_enabled = _as_bool(cfg.get("enable_support"), False)

    support_keys = {
        "enable_support",
        "support_type",
        "support_style",
        "support_filament",
        "support_interface_filament",
        "support_top_z_distance",
        "support_bottom_z_distance",
        "support_interface_top_layers",
        "support_interface_bottom_layers",
        "support_interface_spacing",
        "support_on_build_plate_only",
        "support_speed",
        "support_interface_speed",
    }

    if global_enabled:
        contexts.append(("project", dict(cfg)))

    for oid, obj_info in parsed.model_objects.items():
        ometa = obj_info.get("metadata", {})
        if not any(k in ometa for k in support_keys):
            continue
        merged = dict(cfg)
        merged.update(ometa)
        if _as_bool(merged.get("enable_support"), False):
            # Only add separate context if it differs from global or global was disabled
            if not global_enabled or any(str(ometa[k]) != str(cfg.get(k, "")) for k in ometa if k in support_keys):
                label = ometa.get("name") or f"object {oid}"
                contexts.append((f"object '{label}'", merged))

    return contexts


def run_static_checks(parsed: Parsed3MF, findings: list[Finding], passed: list[str]) -> dict[str, Any]:
    """Run all static .3mf config, filament, overhang, and packed-plate checks."""
    cfg = parsed.project_settings
    overhangs = analyze_overhangs(parsed.parts)
    normal_parts = [p for p in parsed.parts if p.subtype == "normal_part"]
    neg_parts = [p for p in parsed.parts if p.subtype == "negative_part"]
    blockers = [p for p in parsed.parts if p.subtype == "support_blocker"]

    summary: dict[str, Any] = {
        "has_slicer_settings": cfg is not None,
        "normal_part_count": len(normal_parts),
        "negative_part_count": len(neg_parts),
        "support_blocker_count": len(blockers),
        "overhangs": overhangs,
    }

    if cfg is None:
        findings.append(
            Finding(
                rule="no-slicer-settings",
                severity=SEVERITY_INFO,
                title="Geometry-only .3mf (no Bambu Studio slicer profile embedded)",
                detail=(
                    "Metadata/project_settings.config is absent — only mesh geometry was checked. "
                    f"Overhangs: {overhangs['total_overhang_mm2']:.0f} mm^2 "
                    f"({overhangs['sloped_pct']:.0f}% sloped 25-75 deg, {overhangs['flat_pct']:.0f}% flat >85 deg)."
                ),
                fix="Package with an X2D template from <library>/templates/ or save from Bambu Studio to lint slicer/filament settings.",
            )
        )
        return summary

    # Extract active filament slots
    num_filaments = max(
        len(_as_list(cfg.get("filament_type"))),
        len(_as_list(cfg.get("filament_settings_id"))),
    )
    part_slots: set[int] = set()
    for p in normal_parts:
        if p.extruder is not None and p.extruder >= 1:
            part_slots.add(p.extruder)
    if not part_slots and num_filaments >= 1:
        part_slots.add(1)

    support_contexts = _effective_support_contexts(parsed)
    support_enabled = len(support_contexts) > 0

    support_slots: set[int] = set()
    iface_slots: set[int] = set()
    for _, scfg in support_contexts:
        sf = _as_int(scfg.get("support_filament"), 0) or 0
        sif = _as_int(scfg.get("support_interface_filament"), 0) or 0
        if sf > 0:
            support_slots.add(sf)
        if sif > 0:
            iface_slots.add(sif)

    active_slots = set(part_slots) | support_slots | iface_slots
    if not active_slots and num_filaments >= 1:
        active_slots = set(range(1, num_filaments + 1))

    # Populate high-level profile summary
    layer_height = _as_float(cfg.get("layer_height"), None)
    infill_pattern = _as_str(cfg.get("sparse_infill_pattern"), "")
    support_type_str = _as_str(cfg.get("support_type"), "") if support_enabled else "off"
    support_style_str = _as_str(cfg.get("support_style"), "") if support_enabled else ""
    filaments_summary = [
        {
            "slot": s,
            "name": _filament_label(cfg, s),
            "type": _filament_type(cfg, s),
            "extruder": _slot_to_extruder_id(cfg, s),
        }
        for s in sorted(active_slots)
    ]
    summary.update(
        {
            "printer": _as_str(cfg.get("printer_settings_id")) or _as_str(cfg.get("printer_model")) or "unknown",
            "process": _as_str(cfg.get("print_settings_id")) or "unknown",
            "layer_height_mm": layer_height,
            "sparse_infill_pattern": infill_pattern,
            "support_enabled": support_enabled,
            "support_type": support_type_str,
            "support_style": support_style_str,
            "filaments": filaments_summary,
        }
    )

    # ------------------------------------------------------------------
    # Rule 1: Multi-material support interface completeness
    # ------------------------------------------------------------------
    interface_issues = False
    for ctx_name, scfg in support_contexts:
        iface_fil = _as_int(scfg.get("support_interface_filament"), 0) or 0
        sup_type = _as_str(scfg.get("support_type"), "normal(auto)").lower()
        top_z = _as_float(scfg.get("support_top_z_distance"), 0.2)
        bot_z = _as_float(scfg.get("support_bottom_z_distance"), 0.2)
        iface_spacing = _as_float(scfg.get("support_interface_spacing"), 0.5)
        iface_top_layers = _as_int(scfg.get("support_interface_top_layers"), 0) or 0
        iface_bot_layers = _as_int(scfg.get("support_interface_bottom_layers"), 0) or 0
        on_plate_only = _as_bool(scfg.get("support_on_build_plate_only"), False)
        is_tree = sup_type.startswith("tree")

        if iface_fil != 0:
            iface_name = _filament_label(scfg, iface_fil)
            if top_z is not None and abs(top_z) > 1e-4:
                interface_issues = True
                findings.append(
                    Finding(
                        rule="support-interface-top-z",
                        severity=SEVERITY_ERROR,
                        title="Dedicated support interface has non-zero Top Z distance",
                        detail=(
                            f"[{ctx_name}] support_interface_filament={iface_fil} ({iface_name}) "
                            f"with support_top_z_distance={top_z:g} mm — the part will print in mid-air "
                            "over non-stick interface material."
                        ),
                        fix="Set support_top_z_distance = 0 mm for multi-material support interfaces.",
                        context={"scope": ctx_name, "support_top_z_distance": top_z},
                    )
                )
            if iface_spacing is not None and abs(iface_spacing) > 1e-4:
                interface_issues = True
                findings.append(
                    Finding(
                        rule="support-interface-spacing",
                        severity=SEVERITY_ERROR,
                        title="Dedicated support interface has non-zero interface spacing",
                        detail=(
                            f"[{ctx_name}] support_interface_filament={iface_fil} ({iface_name}) "
                            f"with support_interface_spacing={iface_spacing:g} mm — gaps leave sagging "
                            "undersides instead of a solid release shelf."
                        ),
                        fix="Set support_interface_spacing = 0 mm (and support_interface_top_layers = 3).",
                        context={"scope": ctx_name, "support_interface_spacing": iface_spacing},
                    )
                )
            if iface_top_layers < 2:
                interface_issues = True
                findings.append(
                    Finding(
                        rule="support-interface-top-layers",
                        severity=SEVERITY_WARN,
                        title="Dedicated support interface has too few top interface layers",
                        detail=(
                            f"[{ctx_name}] support_interface_top_layers={iface_top_layers} with "
                            f"support_interface_filament={iface_fil} ({iface_name})."
                        ),
                        fix="Set support_interface_top_layers = 3 for a clean, peelable multi-material shelf.",
                        context={"scope": ctx_name, "support_interface_top_layers": iface_top_layers},
                    )
                )
            if is_tree and not on_plate_only:
                interface_issues = True
                findings.append(
                    Finding(
                        rule="tree-support-bottom-interface",
                        severity=SEVERITY_WARN,
                        title="Tree supports on model surfaces lack PETG bottom interface layers",
                        detail=(
                            f"[{ctx_name}] support_type={sup_type} with support_on_build_plate_only=0 and "
                            f"dedicated interface filament {iface_fil} ({iface_name}). Bambu Studio does not "
                            "generate multi-material bottom interface layers under Tree supports — trunks "
                            "either hover over an un-brimmed air gap or weld to the visible deck."
                        ),
                        fix=(
                            "Enable support_on_build_plate_only = 1, or switch to Normal (auto) + Snug/Grid "
                            "with support_bottom_z_distance = 0 mm and support_interface_bottom_layers = 2."
                        ),
                        context={"scope": ctx_name, "support_type": sup_type},
                    )
                )
            elif not is_tree and not on_plate_only and (
                (bot_z is not None and abs(bot_z) > 1e-4) or iface_bot_layers == 0
            ):
                interface_issues = True
                findings.append(
                    Finding(
                        rule="normal-support-bottom-interface",
                        severity=SEVERITY_WARN,
                        title="Normal on-model supports missing clean bottom interface settings",
                        detail=(
                            f"[{ctx_name}] support_on_build_plate_only=0 with dedicated interface filament "
                            f"{iface_fil} ({iface_name}), but support_bottom_z_distance={bot_z} mm and "
                            f"support_interface_bottom_layers={iface_bot_layers}."
                        ),
                        fix="Set support_bottom_z_distance = 0 mm and support_interface_bottom_layers = 2 for clean peel-off.",
                        context={"scope": ctx_name},
                    )
                )

    if support_enabled and not interface_issues:
        passed.append("Support interface settings")

    # ------------------------------------------------------------------
    # Rule 2: Curved organic overhangs vs. PETG / non-stick interface
    # ------------------------------------------------------------------
    curved_issue = False
    if support_enabled and overhangs["total_overhang_mm2"] >= OVERHANG_SIGNIFICANT_MM2:
        has_nonstick = any(_is_nonstick_interface(cfg, part_slots, s) for s in iface_slots)
        sloped_area = overhangs["sloped_25_75_mm2"]
        flat_area = overhangs["flat_gt85_mm2"]
        total_ov = overhangs["total_overhang_mm2"]
        sloped_ratio = sloped_area / total_ov if total_ov > 0 else 0.0
        if has_nonstick and sloped_ratio >= 0.60 and sloped_area > flat_area * 1.5:
            curved_issue = True
            findings.append(
                Finding(
                    rule="curved-overhang-petg-interface",
                    severity=SEVERITY_WARN,
                    title="Curved/sloped overhangs paired with non-stick support interface",
                    detail=(
                        f"{overhangs['sloped_pct']:.0f}% of overhang area ({sloped_area:.0f} mm^2) is sloped "
                        f"25-75 deg vs. only {overhangs['flat_pct']:.0f}% ({flat_area:.0f} mm^2) flat >85 deg. "
                        "Curved perimeters tend to bowstring/pull off non-stick PETG interface shelves."
                    ),
                    fix=(
                        "Use same-material breakaway supports (support_interface_filament = 0, "
                        "support_top_z_distance = 0.20 mm); reserve PETG interface for flat >85 deg overhangs."
                    ),
                    context=overhangs,
                )
            )
    if support_enabled and not curved_issue:
        passed.append("Overhang geometry vs. support interface")

    # ------------------------------------------------------------------
    # Rule 3: X2D dual-nozzle speed array mismatch (Left Direct Drive vs Right Bowden)
    # ------------------------------------------------------------------
    speed_mismatch = False
    if support_enabled:
        for key in ("support_speed", "support_interface_speed"):
            left_v, right_v, layout = _left_right_speeds(cfg.get(key))
            if left_v is not None and right_v is not None and abs(left_v - right_v) >= 15.0:
                speed_mismatch = True
                findings.append(
                    Finding(
                        rule="x2d-speed-array-mismatch",
                        severity=SEVERITY_WARN,
                        title=f"X2D Left vs Right nozzle {key} mismatch",
                        detail=(
                            f"{key} diverges between Left Direct Drive ({left_v:g} mm/s) and Right Bowden "
                            f"({right_v:g} mm/s) [{layout}]. Slowing only the Right nozzle leaves primary "
                            "Left-nozzle supports running at the higher speed."
                        ),
                        fix=f"Set {key} to the same target value on both Left (idx 0) and Right (idx 3) extruders.",
                        context={"key": key, "left_mm_s": left_v, "right_mm_s": right_v},
                    )
                )
        if not speed_mismatch:
            passed.append("X2D dual-nozzle support speed symmetry")

    # ------------------------------------------------------------------
    # Rule 4: Filament-specific guardrails
    # ------------------------------------------------------------------
    filament_issues = False

    # 4a. PLA Wood guardrails
    wood_slots = [s for s in sorted(active_slots) if _is_pla_wood(cfg, s)]
    if wood_slots:
        wood_names = ", ".join(_filament_label(cfg, s) for s in wood_slots)
        if support_enabled:
            left_sup, right_sup, _ = _left_right_speeds(cfg.get("support_speed"))
            max_sup = max((v for v in (left_sup, right_sup) if v is not None), default=None)
            if max_sup is not None and max_sup > PLA_WOOD_MAX_SUPPORT_SPEED:
                filament_issues = True
                left_s = f"{left_sup:g}" if left_sup is not None else "n/a"
                right_s = f"{right_sup:g}" if right_sup is not None else "n/a"
                findings.append(
                    Finding(
                        rule="pla-wood-support-speed",
                        severity=SEVERITY_WARN,
                        title="PLA Wood support speed exceeds 100 mm/s",
                        detail=(
                            f"Active PLA Wood ({wood_names}) with support_speed up to {max_sup:g} mm/s "
                            f"(Left={left_s}, Right={right_s}). Wood-filled PLA is brittle and prone "
                            "to nozzle knockdowns on fast support moves."
                        ),
                        fix="Lower support_speed to 80-100 mm/s on both Left and Right extruders.",
                        context={"max_support_speed": max_sup, "left": left_sup, "right": right_sup},
                    )
                )
        if infill_pattern.lower() in CROSSING_INFILL_PATTERNS:
            filament_issues = True
            findings.append(
                Finding(
                    rule="pla-wood-crossing-infill",
                    severity=SEVERITY_WARN,
                    title=f"PLA Wood paired with crossing infill ({infill_pattern})",
                    detail=(
                        f"Active PLA Wood ({wood_names}) uses sparse_infill_pattern='{infill_pattern}', "
                        "which crosses itself on every layer and causes nozzle rubs/knockdowns."
                    ),
                    fix="Switch sparse_infill_pattern to 'gyroid' or 'crosshatch'.",
                    context={"sparse_infill_pattern": infill_pattern},
                )
            )
        if (
            layer_height is not None
            and layer_height > PLA_WOOD_MAX_CURVED_LAYER_HEIGHT + 1e-6
            and overhangs["sloped_25_75_mm2"] >= OVERHANG_SIGNIFICANT_MM2
        ):
            filament_issues = True
            findings.append(
                Finding(
                    rule="pla-wood-curved-layer-height",
                    severity=SEVERITY_WARN,
                    title=f"PLA Wood layer height ({layer_height:g} mm) is coarse for curved overhangs",
                    detail=(
                        f"Active PLA Wood ({wood_names}) with layer_height={layer_height:g} mm over "
                        f"{overhangs['sloped_25_75_mm2']:.0f} mm^2 of curved/sloped (25-75 deg) overhangs."
                    ),
                    fix="Use layer_height <= 0.16 mm (or adaptive layer height) for cleaner curved PLA Wood overhangs.",
                    context={"layer_height": layer_height, "sloped_25_75_mm2": overhangs["sloped_25_75_mm2"]},
                )
            )

    # 4b. PETG / PLA mix bed temperature formula check
    active_types = {_filament_type(cfg, s) for s in active_slots}
    part_types = {_filament_type(cfg, s) for s in part_slots}
    if "PLA" in part_types and "PETG" in active_types:
        bed_formula = _as_str(cfg.get("bed_temperature_formula"), "").lower()
        petg_slots = [s for s in active_slots if _filament_type(cfg, s) == "PETG"]
        petg_bed_temps: list[float] = []
        for temp_key in ("textured_plate_temp_initial_layer", "hot_plate_temp_initial_layer", "eng_plate_temp_initial_layer"):
            arr = _as_list(cfg.get(temp_key))
            for ps in petg_slots:
                if 0 <= ps - 1 < len(arr):
                    t = _as_float(arr[ps - 1], None)
                    if t is not None:
                        petg_bed_temps.append(t)
        max_petg_bed = max(petg_bed_temps) if petg_bed_temps else 70.0
        if bed_formula == "by_highest_temp" and max_petg_bed >= 65.0:
            filament_issues = True
            findings.append(
                Finding(
                    rule="pla-petg-bed-temp-formula",
                    severity=SEVERITY_WARN,
                    title="PLA + PETG mix elevates PLA first-layer bed temperature",
                    detail=(
                        f"bed_temperature_formula='by_highest_temp' raises the bed to PETG's "
                        f"{max_petg_bed:g} C while printing a PLA first layer (risk of elephant's foot, "
                        "curling, or heat creep)."
                    ),
                    fix="Set bed_temperature_formula = 'by_first_filament' (with PLA printing first at ~55 C).",
                    context={"bed_temperature_formula": bed_formula, "petg_bed_temp_c": max_petg_bed},
                )
            )

    # 4c. TPU assigned to Right (Bowden) nozzle
    bowden_ids = _bowden_extruder_ids(cfg)
    for slot in sorted(active_slots):
        if not _is_tpu(cfg, slot):
            continue
        ext_id = _slot_to_extruder_id(cfg, slot)
        if ext_id in bowden_ids:
            filament_issues = True
            findings.append(
                Finding(
                    rule="tpu-bowden-nozzle",
                    severity=SEVERITY_ERROR,
                    title="TPU assigned to X2D Right (Bowden) nozzle",
                    detail=(
                        f"Slot {slot} ({_filament_label(cfg, slot)}) is mapped to Extruder {ext_id} "
                        "(Bowden). Flexible TPU jams in the X2D's Bowden-fed right nozzle."
                    ),
                    fix="Move TPU to the Left (Direct Drive, Extruder 1) nozzle.",
                    context={"slot": slot, "extruder": ext_id},
                )
            )

    if not filament_issues:
        passed.append("Filament guardrails (PLA Wood / PLA+PETG / TPU)")

    # ------------------------------------------------------------------
    # Rule 5: Packed-plate risk
    # ------------------------------------------------------------------
    packed_issue = False
    plate_ids = sorted({p.plate_id for p in normal_parts} | set(parsed.plate_predictions_s.keys()))
    if not plate_ids:
        plate_ids = [1]

    # Collect per-plate predicted time from slice_info.config or embedded G-code
    plate_times_s: dict[int, float] = dict(parsed.plate_predictions_s)
    for gname, gtext in parsed.gcode_files.items():
        pm = re.search(r"plate_(\d+)\.gcode$", gname, re.IGNORECASE)
        pid = int(pm.group(1)) if pm else 1
        if pid not in plate_times_s:
            parsed_sec = _parse_gcode_time_seconds(gtext)
            if parsed_sec is not None:
                plate_times_s[pid] = parsed_sec

    if plate_times_s:
        summary["predicted_time_s"] = round(sum(plate_times_s.values()), 1)
        summary["predicted_time_human"] = _format_duration(sum(plate_times_s.values()))

    for pid in plate_ids:
        plate_parts = [p for p in normal_parts if p.plate_id == pid]
        # Group by object_id so multi-body parts count as one logical object
        obj_heights: dict[str, float] = {}
        for p in plate_parts:
            h = float(p.extents[2])
            obj_heights[p.object_id] = max(obj_heights.get(p.object_id, 0.0), h)
        tall_count = sum(1 for h in obj_heights.values() if h >= PACKED_PLATE_TALL_PART_MM)
        pred_s = plate_times_s.get(pid)
        if support_enabled and tall_count >= 2 and pred_s is not None and pred_s > PACKED_PLATE_MAX_HOURS * 3600.0:
            packed_issue = True
            findings.append(
                Finding(
                    rule="packed-plate-risk",
                    severity=SEVERITY_WARN,
                    title=f"Packed plate {pid} combines {tall_count} tall supported parts ({_format_duration(pred_s)})",
                    detail=(
                        f"Plate {pid} packs {tall_count} tall supported objects (>={PACKED_PLATE_TALL_PART_MM:g} mm) "
                        f"into a {_format_duration(pred_s)} print (> {PACKED_PLATE_MAX_HOURS:g}h threshold). "
                        "A single late support failure ruins every part on the plate."
                    ),
                    fix="Split tall supported parts into standalone per-part .3mf plates.",
                    context={"plate": pid, "tall_parts": tall_count, "predicted_hours": round(pred_s / 3600.0, 2)},
                )
            )
    if not packed_issue:
        passed.append("Plate packing & print-time risk")

    return summary


# ---------------------------------------------------------------------------
# G-Code Support-Stability & Negative-Part Cavity Audit
# ---------------------------------------------------------------------------


def _classify_feature(feature_name: str) -> str:
    f = feature_name.strip().lower()
    if not f:
        return "other"
    if "support" in f and "interface" in f:
        return "support_interface"
    if "support" in f:
        return "support"
    if any(k in f for k in ("prime tower", "wipe tower", "skirt", "brim", "custom")):
        return "other"
    return "model"


def _segment_samples(x0: float, y0: float, x1: float, y1: float, step: float = 1.2) -> list[tuple[float, float]]:
    dx = x1 - x0
    dy = y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return [(x0, y0)]
    n = max(1, int(math.ceil(dist / step)))
    return [(x0 + dx * (i / n), y0 + dy * (i / n)) for i in range(n + 1)]


def _point_in_negative_part(pt: tuple[float, float, float], part: PartMesh, bmin: np.ndarray, bmax: np.ndarray) -> bool:
    """Return True if 3D point lies strictly inside a negative_part volume (with small inward margin)."""
    x, y, z = pt
    eps = NEGATIVE_PART_INSET_MM
    if not (
        bmin[0] + eps < x < bmax[0] - eps
        and bmin[1] + eps < y < bmax[1] - eps
        and bmin[2] + eps < z < bmax[2] - eps
    ):
        return False

    # Fast exact check: if mesh is an axis-aligned box (all vertices lie on AABB boundary), AABB is exact
    verts = part.vertices
    tris = part.triangles
    if len(tris) == 0 or len(verts) <= 12:
        return True

    # General ray-casting parity test along +X for arbitrary closed meshes
    v0 = verts[tris[:, 0]]
    v1 = verts[tris[:, 1]]
    v2 = verts[tris[:, 2]]

    # Quick triangle YZ-bbox filter
    ty_min = np.minimum(np.minimum(v0[:, 1], v1[:, 1]), v2[:, 1])
    ty_max = np.maximum(np.maximum(v0[:, 1], v1[:, 1]), v2[:, 1])
    tz_min = np.minimum(np.minimum(v0[:, 2], v1[:, 2]), v2[:, 2])
    tz_max = np.maximum(np.maximum(v0[:, 2], v1[:, 2]), v2[:, 2])
    cand = (ty_min <= y) & (ty_max >= y) & (tz_min <= z) & (tz_max >= z)
    if not np.any(cand):
        return False

    # Perturb ray slightly in Y/Z to avoid hitting shared triangle edges
    origin = np.array([x, y + 1.37e-5, z + 2.91e-5], dtype=float)
    e1 = v1[cand] - v0[cand]
    e2 = v2[cand] - v0[cand]
    # Ray dir = (1, 0, 0): h = dir x e2 = (0, -e2_z, e2_y)
    h = np.column_stack((np.zeros(len(e2)), -e2[:, 2], e2[:, 1]))
    a = np.einsum("ij,ij->i", e1, h)
    non_par = np.abs(a) > 1e-10
    if not np.any(non_par):
        return False
    f_inv = 1.0 / a[non_par]
    s = origin - v0[cand][non_par]
    u = f_inv * np.einsum("ij,ij->i", s, h[non_par])
    q = np.cross(s, e1[non_par])
    v = f_inv * q[:, 0]  # dot(dir=(1,0,0), q) = q_x
    t = f_inv * np.einsum("ij,ij->i", e2[non_par], q)
    hits = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 0.0)
    return bool(int(np.sum(hits)) % 2 == 1)


def _cluster_cells(
    cell_bounds: dict[tuple[int, int], list[float]],
) -> list[dict[str, Any]]:
    """Group occupied 2D grid cells (8-connected) into support islands with exact XY bounds."""
    visited: set[tuple[int, int]] = set()
    islands: list[dict[str, Any]] = []
    for cell in cell_bounds:
        if cell in visited:
            continue
        stack = [cell]
        visited.add(cell)
        comp_cells: set[tuple[int, int]] = set()
        min_x = float("inf")
        min_y = float("inf")
        max_x = float("-inf")
        max_y = float("-inf")
        while stack:
            cx, cy = stack.pop()
            comp_cells.add((cx, cy))
            b = cell_bounds[(cx, cy)]
            if b[0] < min_x:
                min_x = b[0]
            if b[1] < min_y:
                min_y = b[1]
            if b[2] > max_x:
                max_x = b[2]
            if b[3] > max_y:
                max_y = b[3]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nb = (cx + dx, cy + dy)
                    if nb in cell_bounds and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)

        line_w = 0.4
        wx = max(line_w, (max_x - min_x) + line_w)
        wy = max(line_w, (max_y - min_y) + line_w)
        islands.append(
            {
                "cells": comp_cells,
                "min_x": min_x,
                "min_y": min_y,
                "max_x": max_x,
                "max_y": max_y,
                "width_x": wx,
                "width_y": wy,
                "min_dim": min(wx, wy),
                "area_mm2": wx * wy,
                "centroid": ((min_x + max_x) * 0.5, (min_y + max_y) * 0.5),
            }
        )
    return islands


def audit_gcode(
    gcode_text: str,
    plate_name: str,
    project_settings: dict[str, Any] | None,
    negative_parts: list[PartMesh],
    support_blockers: list[PartMesh],
    findings: list[Finding],
    passed: list[str],
) -> dict[str, Any]:
    """Audit G-code for tall skinny support spires, floating on-model tree trunks, and negative-part intrusions."""
    grid_mm = 2.5
    inv_grid = 1.0 / grid_mm

    relative_e = True  # Bambu Studio uses M83 relative extrusion by default
    abs_xyz = True
    cur_x = 0.0
    cur_y = 0.0
    cur_z = 0.0
    cur_e = 0.0
    layer_height = _as_float((project_settings or {}).get("layer_height"), 0.2) or 0.2
    feature = "model"

    # Per-layer support cells: z_key -> dict[cell, [min_x, min_y, max_x, max_y]]
    layer_support_cells: dict[float, dict[tuple[int, int], list[float]]] = {}
    layer_iface_cells: dict[float, set[tuple[int, int]]] = {}
    model_cell_max_z: dict[tuple[int, int], float] = {}

    # Precompute negative-part bounds for fast cavity checks
    neg_boxes = [(np_part, *np_part.bounds) for np_part in negative_parts if len(np_part.vertices) > 0]
    neg_intrusions: dict[str, dict[str, Any]] = {}

    move_re = re.compile(r"([XYZEF])(-?\d+(?:\.\d+)?)")

    for raw_line in gcode_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(";"):
            upper = line.upper()
            if upper.startswith("; FEATURE:"):
                feature = _classify_feature(line.split(":", 1)[1])
            elif upper.startswith(";TYPE:"):
                feature = _classify_feature(line.split(":", 1)[1])
            elif upper.startswith("; Z_HEIGHT:"):
                z_val = _as_float(line.split(":", 1)[1], None)
                if z_val is not None:
                    cur_z = z_val
            elif upper.startswith("; LAYER_HEIGHT:"):
                lh_val = _as_float(line.split(":", 1)[1], None)
                if lh_val is not None and lh_val > 0:
                    layer_height = lh_val
            continue

        # Strip inline comment
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        cmd = code.split(None, 1)[0].upper()
        if cmd == "M82":
            relative_e = False
            continue
        if cmd == "M83":
            relative_e = True
            continue
        if cmd == "G90":
            abs_xyz = True
            continue
        if cmd == "G91":
            abs_xyz = False
            continue
        if cmd == "G92":
            for axis, val_s in move_re.findall(code):
                if axis == "E":
                    cur_e = float(val_s)
            continue
        if cmd not in {"G0", "G1"}:
            continue

        nx, ny, nz = cur_x, cur_y, cur_z
        de = 0.0
        for axis, val_s in move_re.findall(code):
            val = float(val_s)
            if axis == "X":
                nx = val if abs_xyz else cur_x + val
            elif axis == "Y":
                ny = val if abs_xyz else cur_y + val
            elif axis == "Z":
                nz = val if abs_xyz else cur_z + val
            elif axis == "E":
                if relative_e:
                    de = val
                    cur_e += val
                else:
                    de = val - cur_e
                    cur_e = val

        xy_moved = (nx != cur_x) or (ny != cur_y)
        if de > 1e-6 and xy_moved and nz > 0.0:
            z_key = round(nz, 3)
            if feature == "support":
                cmap = layer_support_cells.setdefault(z_key, {})
                for sx, sy in _segment_samples(cur_x, cur_y, nx, ny, step=1.5):
                    cell = (int(math.floor(sx * inv_grid)), int(math.floor(sy * inv_grid)))
                    if cell in cmap:
                        b = cmap[cell]
                        if sx < b[0]:
                            b[0] = sx
                        if sy < b[1]:
                            b[1] = sy
                        if sx > b[2]:
                            b[2] = sx
                        if sy > b[3]:
                            b[3] = sy
                    else:
                        cmap[cell] = [sx, sy, sx, sy]
            elif feature == "support_interface":
                iset = layer_iface_cells.setdefault(z_key, set())
                for sx, sy in _segment_samples(cur_x, cur_y, nx, ny, step=1.5):
                    iset.add((int(math.floor(sx * inv_grid)), int(math.floor(sy * inv_grid))))
            elif feature == "model":
                for sx, sy in _segment_samples(cur_x, cur_y, nx, ny, step=1.5):
                    cell = (int(math.floor(sx * inv_grid)), int(math.floor(sy * inv_grid)))
                    prev_z = model_cell_max_z.get(cell, -1.0)
                    if z_key > prev_z:
                        model_cell_max_z[cell] = z_key

            # Negative-part cavity check for both support body and support interface extrusions
            if neg_boxes and feature in {"support", "support_interface"}:
                mx, my = (cur_x + nx) * 0.5, (cur_y + ny) * 0.5
                for np_part, bmin, bmax in neg_boxes:
                    if _point_in_negative_part((mx, my, z_key), np_part, bmin, bmax):
                        rec = neg_intrusions.setdefault(
                            np_part.name,
                            {"count": 0, "min_z": z_key, "max_z": z_key, "part": np_part},
                        )
                        rec["count"] += 1
                        rec["min_z"] = min(rec["min_z"], z_key)
                        rec["max_z"] = max(rec["max_z"], z_key)

        cur_x, cur_y, cur_z = nx, ny, nz

    # Track support islands vertically across Z
    sorted_zs = sorted(layer_support_cells.keys())
    active_tracks: list[dict[str, Any]] = []
    finished_tracks: list[dict[str, Any]] = []

    def _cells_overlap_dilated(c1: set[tuple[int, int]], c2: set[tuple[int, int]]) -> bool:
        for cx, cy in c1:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (cx + dx, cy + dy) in c2:
                        return True
        return False

    for z in sorted_zs:
        islands = _cluster_cells(layer_support_cells[z])
        used_tracks: set[int] = set()
        next_active: list[dict[str, Any]] = []

        for isl in islands:
            matched_idx: int | None = None
            best_dist = float("inf")
            for idx, tr in enumerate(active_tracks):
                if z - tr["last_z"] > max(layer_height * 4.0, 1.2):
                    continue
                if _cells_overlap_dilated(isl["cells"], tr["last_cells"]):
                    dist = math.hypot(
                        isl["centroid"][0] - tr["last_centroid"][0],
                        isl["centroid"][1] - tr["last_centroid"][1],
                    )
                    if dist < best_dist:
                        best_dist = dist
                        matched_idx = idx

            if matched_idx is not None:
                tr = active_tracks[matched_idx]
                used_tracks.add(matched_idx)
                tr["last_z"] = z
                tr["last_cells"] = isl["cells"]
                tr["last_centroid"] = isl["centroid"]
                tr["widths"].append(isl["min_dim"])
                if tr not in next_active:
                    next_active.append(tr)
            else:
                # New column starting at z: check underlying model geometry & bottom interface
                under_zs: list[float] = []
                has_bot_iface = False
                for cx, cy in isl["cells"]:
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            mz = model_cell_max_z.get((cx + dx, cy + dy))
                            if mz is not None and mz < z - 1e-4:
                                under_zs.append(mz)
                for iz, icells in layer_iface_cells.items():
                    if abs(iz - z) <= max(layer_height * 2.5, 0.6) and _cells_overlap_dilated(isl["cells"], icells):
                        has_bot_iface = True
                        break
                starts_on_model = z > 0.6
                max_under_z = max(under_zs) if under_zs else None
                air_gap = (z - max_under_z) if (starts_on_model and max_under_z is not None) else None
                next_active.append(
                    {
                        "z_start": z,
                        "last_z": z,
                        "last_cells": isl["cells"],
                        "last_centroid": isl["centroid"],
                        "base_centroid": isl["centroid"],
                        "base_width": isl["min_dim"],
                        "base_area": isl["area_mm2"],
                        "widths": [isl["min_dim"]],
                        "starts_on_model": starts_on_model,
                        "underlying_model_z": max_under_z,
                        "air_gap": air_gap,
                        "has_bottom_interface": has_bot_iface,
                    }
                )

        for idx, tr in enumerate(active_tracks):
            if idx not in used_tracks:
                if z - tr["last_z"] > max(layer_height * 4.0, 1.2):
                    finished_tracks.append(tr)
                else:
                    next_active.append(tr)
        active_tracks = next_active

    finished_tracks.extend(active_tracks)

    columns: list[SupportColumn] = []
    for cid, tr in enumerate(finished_tracks, start=1):
        height = tr["last_z"] - tr["z_start"]
        narrow_w = float(np.percentile(tr["widths"], 25))
        eff_w = max(0.8, narrow_w)
        aspect = height / eff_w if height > 0 else 0.0
        columns.append(
            SupportColumn(
                column_id=cid,
                plate_name=plate_name,
                z_start=round(tr["z_start"], 2),
                z_end=round(tr["last_z"], 2),
                height=round(height, 2),
                base_width_mm=round(tr["base_width"], 2),
                narrow_width_mm=round(narrow_w, 2),
                base_area_mm2=round(tr["base_area"], 1),
                centroid_xy=(round(tr["base_centroid"][0], 1), round(tr["base_centroid"][1], 1)),
                starts_on_model=tr["starts_on_model"],
                underlying_model_z=round(tr["underlying_model_z"], 2) if tr["underlying_model_z"] is not None else None,
                air_gap_mm=round(tr["air_gap"], 2) if tr["air_gap"] is not None else None,
                has_bottom_interface=tr["has_bottom_interface"],
                aspect_ratio=round(aspect, 1),
            )
        )

    # ------------------------------------------------------------------
    # G-code Rule 1: Tall skinny support spire detector
    # ------------------------------------------------------------------
    spire_found = False
    for col in columns:
        if col.height < SPIRE_MIN_HEIGHT_MM:
            continue
        limit = SPIRE_MODEL_MAX_ASPECT if col.starts_on_model else SPIRE_PLATE_MAX_ASPECT
        if col.aspect_ratio > limit:
            spire_found = True
            origin = "on model surface" if col.starts_on_model else "from build plate"
            findings.append(
                Finding(
                    rule="tall-skinny-support-spire",
                    severity=SEVERITY_WARN,
                    title=f"Tall skinny support spire ({col.aspect_ratio:.1f}:1 {origin})",
                    detail=(
                        f"[{plate_name}] Support column at XY=({col.centroid_xy[0]:.1f}, {col.centroid_xy[1]:.1f}) "
                        f"runs Z={col.z_start:.1f}..{col.z_end:.1f} mm (height {col.height:.1f} mm, "
                        f"narrow width {col.narrow_width_mm:.1f} mm -> {col.aspect_ratio:.1f}:1 > {limit:g}:1 limit)."
                    ),
                    fix=(
                        "Switch Normal (Snug) toothpicks to Normal (Grid) + support_expansion, "
                        "or widen/brace tree trunks (or enable support_on_build_plate_only)."
                    ),
                    context=asdict(col),
                )
            )
    if not spire_found:
        passed.append(f"G-code support spire stability ({plate_name})")

    # ------------------------------------------------------------------
    # G-code Rule 2: Floating on-model tree trunk detector
    # ------------------------------------------------------------------
    sup_type = _as_str((project_settings or {}).get("support_type"), "").lower()
    is_tree_cfg = sup_type.startswith("tree") or project_settings is None
    bot_z_cfg = _as_float((project_settings or {}).get("support_bottom_z_distance"), None)
    floating_found = False

    if is_tree_cfg:
        for col in columns:
            if not col.starts_on_model or col.z_start <= FLOATING_TREE_MIN_Z_MM:
                continue
            narrow_footprint = (
                col.base_width_mm <= FLOATING_TREE_MAX_WIDTH_MM
                or col.base_area_mm2 <= FLOATING_TREE_MAX_AREA_MM2
            )
            has_air_gap = (
                (bot_z_cfg is not None and bot_z_cfg > 1e-4)
                or (
                    col.air_gap_mm is not None
                    and col.air_gap_mm > layer_height * 1.1
                    and not col.has_bottom_interface
                )
            )
            if narrow_footprint and has_air_gap and not col.has_bottom_interface:
                floating_found = True
                sev = SEVERITY_ERROR if sup_type.startswith("tree") else SEVERITY_WARN
                gap_str = (
                    f"{col.air_gap_mm:.2f} mm observed"
                    if col.air_gap_mm is not None
                    else f"Bottom Z={bot_z_cfg} mm"
                )
                findings.append(
                    Finding(
                        rule="floating-on-model-tree",
                        severity=sev,
                        title="Floating narrow on-model tree trunk over air gap",
                        detail=(
                            f"[{plate_name}] Narrow trunk at XY=({col.centroid_xy[0]:.1f}, {col.centroid_xy[1]:.1f}) "
                            f"starts at Z={col.z_start:.2f} mm on top of model geometry "
                            f"(base {col.base_width_mm:.1f} mm / {col.base_area_mm2:.0f} mm^2, gap {gap_str}, "
                            "no bottom support interface)."
                        ),
                        fix=(
                            "Enable support_on_build_plate_only = 1, or switch to Normal (auto) + "
                            "Bottom Z = 0 mm + Bottom interface layers = 2."
                        ),
                        context=asdict(col),
                    )
                )
    if not floating_found:
        passed.append(f"G-code floating on-model tree check ({plate_name})")

    # ------------------------------------------------------------------
    # G-code Rule 3: Negative-part cavity support intrusion check
    # ------------------------------------------------------------------
    if neg_boxes:
        if neg_intrusions:
            blocker_note = (
                f"{len(support_blockers)} support_blocker(s) present, check alignment."
                if support_blockers
                else "No support_blocker found in model_settings.config."
            )
            for name, rec in sorted(neg_intrusions.items()):
                findings.append(
                    Finding(
                        rule="negative-part-support-intrusion",
                        severity=SEVERITY_ERROR,
                        title=f"Support extrusions intrude into negative_part cavity '{name}'",
                        detail=(
                            f"[{plate_name}] {rec['count']} support extrusion segment(s) landed inside "
                            f"negative_part '{name}' across Z={rec['min_z']:.2f}..{rec['max_z']:.2f} mm. "
                            f"{blocker_note}"
                        ),
                        fix=f"Add or expand a support_blocker covering negative_part '{name}' and re-slice.",
                        context={
                            "negative_part": name,
                            "segment_count": rec["count"],
                            "min_z": rec["min_z"],
                            "max_z": rec["max_z"],
                        },
                    )
                )
        else:
            passed.append(f"G-code negative_part cavities clear of supports ({len(neg_boxes)} checked)")

    return {
        "plate": plate_name,
        "support_layers": len(sorted_zs),
        "support_columns": len(columns),
        "max_aspect_ratio": round(max((c.aspect_ratio for c in columns), default=0.0), 1),
        "negative_part_intrusions": sum(r["count"] for r in neg_intrusions.values()),
    }


# ---------------------------------------------------------------------------
# Bambu Studio CLI Slicing Integration
# ---------------------------------------------------------------------------


def slice_3mf_with_bambu(input_3mf: Path, output_3mf: Path, plate: int = 0) -> Path:
    """Slice a `.3mf` headlessly using Bambu Studio CLI and return the sliced `.3mf` path."""
    from tools.bambu_studio import find_bambu_studio

    exe = find_bambu_studio()
    output_3mf.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(exe),
        "--slice",
        str(plate),
        "--export-3mf",
        str(output_3mf.resolve()),
        str(input_3mf.resolve()),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not output_3mf.exists():
        msg = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Bambu Studio CLI slicing failed (exit {result.returncode}): {msg}")
    return output_3mf


# ---------------------------------------------------------------------------
# Top-Level Entrypoint
# ---------------------------------------------------------------------------


def check_file(
    target: Path,
    *,
    do_slice: bool = False,
    plate: int = 0,
    sliced_output: Path | None = None,
) -> CheckReport:
    """Run pre-flight checks on a `.3mf`, `.gcode.3mf`, or `.gcode` file."""
    if not target.exists():
        raise FileNotFoundError(f"File not found: {target}")

    findings: list[Finding] = []
    passed: list[str] = []
    suffix = target.suffix.lower()

    if suffix == ".gcode":
        gcode_text = target.read_text(encoding="utf-8", errors="replace")
        gcode_stats = audit_gcode(
            gcode_text,
            plate_name=target.name,
            project_settings=None,
            negative_parts=[],
            support_blockers=[],
            findings=findings,
            passed=passed,
        )
        pred_s = _parse_gcode_time_seconds(gcode_text)
        summary: dict[str, Any] = {"gcode": [gcode_stats]}
        if pred_s is not None:
            summary["predicted_time_s"] = round(pred_s, 1)
            summary["predicted_time_human"] = _format_duration(pred_s)
        verdict = _compute_verdict(findings)
        return CheckReport(
            target=str(target),
            file_kind="gcode",
            verdict=verdict,
            static_checked=False,
            gcode_checked=True,
            summary=summary,
            passed_checks=passed,
            findings=findings,
        )

    if suffix != ".3mf":
        raise ValueError(f"Unsupported file type '{target.suffix}'. Expected .3mf, .gcode.3mf, or .gcode.")

    parsed = parse_3mf(target)
    sliced_parsed: Parsed3MF | None = None

    if do_slice:
        if sliced_output is not None:
            sliced_path = slice_3mf_with_bambu(target, sliced_output, plate=plate)
            sliced_parsed = parse_3mf(sliced_path)
        else:
            with tempfile.TemporaryDirectory() as td:
                tmp_out = Path(td) / f"{target.stem}.sliced.3mf"
                sliced_path = slice_3mf_with_bambu(target, tmp_out, plate=plate)
                sliced_parsed = parse_3mf(sliced_path)

        # Merge slice_info predictions, generated G-code, and sliced plate transforms back onto parsed context
        if sliced_parsed.plate_predictions_s:
            parsed.plate_predictions_s.update(sliced_parsed.plate_predictions_s)
        if sliced_parsed.gcode_files:
            parsed.gcode_files.update(sliced_parsed.gcode_files)
        if sliced_parsed.parts:
            parsed.parts = sliced_parsed.parts

    summary = run_static_checks(parsed, findings, passed)

    gcode_checked = False
    if parsed.gcode_files:
        gcode_checked = True
        neg_parts = [p for p in parsed.parts if p.subtype == "negative_part"]
        blockers = [p for p in parsed.parts if p.subtype == "support_blocker"]
        gcode_summaries: list[dict[str, Any]] = []
        for gname, gtext in sorted(parsed.gcode_files.items()):
            gcode_summaries.append(
                audit_gcode(
                    gtext,
                    plate_name=Path(gname).name,
                    project_settings=parsed.project_settings,
                    negative_parts=neg_parts,
                    support_blockers=blockers,
                    findings=findings,
                    passed=passed,
                )
            )
        summary["gcode"] = gcode_summaries

    file_kind = "gcode.3mf" if (target.name.lower().endswith(".gcode.3mf") or gcode_checked) else "3mf"
    verdict = _compute_verdict(findings)
    return CheckReport(
        target=str(target),
        file_kind=file_kind,
        verdict=verdict,
        static_checked=True,
        gcode_checked=gcode_checked,
        summary=summary,
        passed_checks=passed,
        findings=findings,
    )


def _compute_verdict(findings: list[Finding]) -> str:
    if any(f.severity == SEVERITY_ERROR for f in findings):
        return "FAIL"
    if any(f.severity == SEVERITY_WARN for f in findings):
        return "WARN"
    return "PASS"


# ---------------------------------------------------------------------------
# Human-Readable Summary Formatting
# ---------------------------------------------------------------------------


def format_report(report: CheckReport) -> str:
    """Format a concise, scannable pre-flight report for terminal & agent handoff."""
    n_err = report.count(SEVERITY_ERROR)
    n_warn = report.count(SEVERITY_WARN)
    n_info = report.count(SEVERITY_INFO)
    n_pass = len(report.passed_checks)

    scope_bits: list[str] = []
    if report.static_checked:
        scope_bits.append("static")
    if report.gcode_checked:
        scope_bits.append("G-code")
    scope_label = " + ".join(scope_bits) or "none"

    lines: list[str] = []
    lines.append(
        f"X2D Pre-Flight [{report.verdict}]  {Path(report.target).name}  "
        f"({scope_label}: {n_err} error(s), {n_warn} warning(s), {n_pass} passed)"
    )

    # Compact profile snapshot
    s = report.summary
    snapshot: list[str] = []
    if s.get("layer_height_mm") is not None:
        snapshot.append(f"Layer: {s['layer_height_mm']:g} mm")
    if s.get("sparse_infill_pattern"):
        snapshot.append(f"Infill: {s['sparse_infill_pattern']}")
    if "support_enabled" in s:
        if s["support_enabled"]:
            sup = s.get("support_type", "on")
            if s.get("support_style") and s["support_style"] != "default":
                sup = f"{sup} / {s['support_style']}"
            snapshot.append(f"Supports: {sup}")
        else:
            snapshot.append("Supports: off")
    if s.get("predicted_time_human"):
        snapshot.append(f"Est. time: {s['predicted_time_human']}")
    if snapshot:
        lines.append("  Profile:   " + " | ".join(snapshot))

    if s.get("filaments"):
        fil_bits = [
            f"Slot {f['slot']} (Ext {f['extruder']}): {f['name']}" for f in s["filaments"]
        ]
        lines.append("  Filaments: " + "; ".join(fil_bits))

    ov = s.get("overhangs")
    if ov and ov.get("total_overhang_mm2", 0.0) > 0:
        lines.append(
            f"  Overhangs: {ov['total_overhang_mm2']:.0f} mm^2 "
            f"({ov['sloped_pct']:.0f}% sloped 25-75 deg, {ov['flat_pct']:.0f}% flat >85 deg)"
        )

    if s.get("gcode"):
        gc_bits = [
            f"{g['plate']}: {g['support_columns']} support col(s), max aspect {g['max_aspect_ratio']:.1f}:1"
            for g in s["gcode"]
        ]
        lines.append("  G-code:    " + "; ".join(gc_bits))

    # Findings grouped by severity
    order = {SEVERITY_ERROR: 0, SEVERITY_WARN: 1, SEVERITY_INFO: 2}
    ordered_findings = sorted(report.findings, key=lambda f: order.get(f.severity, 9))
    if ordered_findings:
        lines.append("")
        lines.append("Findings:")
        for f in ordered_findings:
            tag = {"ERROR": "FAIL", "WARN": "WARN", "INFO": "INFO"}.get(f.severity, f.severity)
            lines.append(f"  [{tag}] {f.title} ({f.rule})")
            lines.append(f"         {f.detail}")
            if f.fix:
                lines.append(f"         Fix: {f.fix}")

    if report.passed_checks:
        lines.append("")
        lines.append("Passed:")
        for item in report.passed_checks:
            lines.append(f"  [OK] {item}")

    if not report.gcode_checked and report.static_checked and s.get("support_enabled"):
        lines.append("")
        lines.append("Tip: Re-run with --slice (or pass a .gcode/.gcode.3mf) to audit support spires & cavities.")

    if n_err == 0 and n_warn == 0 and n_info == 0 and not report.passed_checks:
        lines.append("  No issues found.")

    return "\n".join(lines)


def format_markdown_summary(report: CheckReport) -> str:
    """Format a compact, easy-to-read Markdown scorecard for chat and PR handoffs."""
    scope_bits: list[str] = []
    if report.static_checked:
        scope_bits.append("Static")
    if report.gcode_checked:
        scope_bits.append("G-code")
    scope_label = " + ".join(scope_bits) or "None"

    s = report.summary
    meta_bits: list[str] = [f"**Audit:** {scope_label}"]

    profile_bits: list[str] = []
    if s.get("layer_height_mm") is not None:
        profile_bits.append(f"`{s['layer_height_mm']:g} mm`")
    if s.get("sparse_infill_pattern"):
        profile_bits.append(f"`{s['sparse_infill_pattern']}`")
    if "support_enabled" in s:
        if s["support_enabled"]:
            sup = s.get("support_type", "on")
            if s.get("support_style") and s["support_style"] != "default":
                sup = f"{sup} / {s['support_style']}"
            profile_bits.append(f"supports `{sup}`")
        else:
            profile_bits.append("supports `off`")
    if profile_bits:
        meta_bits.append("**Profile:** " + ", ".join(profile_bits))

    if s.get("filaments"):
        fil_str = "; ".join(f"Slot {f['slot']} (Ext {f['extruder']}): {f['name']}" for f in s["filaments"])
        meta_bits.append(f"**Filaments:** {fil_str}")

    if s.get("predicted_time_human"):
        meta_bits.append(f"**Est. time:** `{s['predicted_time_human']}`")

    lines = [
        f"### Pre-Flight Check: `{Path(report.target).name}` — **{report.verdict}**",
        "- " + " · ".join(meta_bits),
    ]

    order = {SEVERITY_ERROR: 0, SEVERITY_WARN: 1, SEVERITY_INFO: 2}
    ordered_findings = sorted(report.findings, key=lambda f: order.get(f.severity, 9))
    actionable = [f for f in ordered_findings if f.severity in {SEVERITY_ERROR, SEVERITY_WARN}]
    infos = [f for f in ordered_findings if f.severity == SEVERITY_INFO]

    if actionable:
        lines.append("- **Issues to fix:**")
        for f in actionable:
            tag = "FAIL" if f.severity == SEVERITY_ERROR else "WARN"
            fix_part = f" -> **Fix:** {f.fix}" if f.fix else ""
            lines.append(f"  - **{tag}** — **{f.title}**: {f.detail}{fix_part}")

    if infos:
        lines.append("- **Notes:**")
        for f in infos:
            fix_part = f" -> **Tip:** {f.fix}" if f.fix else ""
            lines.append(f"  - **INFO** — **{f.title}**: {f.detail}{fix_part}")

    if report.passed_checks:
        lines.append("- **Passed:** " + ", ".join(report.passed_checks))

    if not report.gcode_checked and report.static_checked and s.get("support_enabled"):
        lines.append("- **Tip:** Re-run with `--slice` (or a `.gcode`/`.gcode.3mf`) to also audit support spires & cavities.")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Local pre-flight .3mf & G-code sanity checker for Bambu Lab X2D gotchas."
    )
    parser.add_argument(
        "file",
        type=Path,
        help="Path to a .3mf, .gcode.3mf, or .gcode file to audit.",
    )
    parser.add_argument(
        "--slice",
        action="store_true",
        help="Slice the .3mf via Bambu Studio CLI first and run the G-code support-stability audit.",
    )
    parser.add_argument(
        "--plate",
        type=int,
        default=0,
        help="Plate number to slice when using --slice (0 = all plates, 1..N = specific plate).",
    )
    parser.add_argument(
        "--sliced-output",
        type=Path,
        default=None,
        help="Optional path to keep the sliced .3mf when using --slice (default: temporary file).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the full report as JSON.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Emit a compact, easy-to-read Markdown scorecard suitable for chat/handoff.",
    )
    parser.add_argument(
        "--fail-on-warn",
        action="store_true",
        help="Exit with code 1 if any warnings are found (default: exit 1 only on errors).",
    )
    args = parser.parse_args(argv)

    try:
        report = check_file(
            args.file,
            do_slice=args.slice,
            plate=args.plate,
            sliced_output=args.sliced_output,
        )
    except (FileNotFoundError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    elif args.summary:
        print(format_markdown_summary(report))
    else:
        print(format_report(report))

    if report.verdict == "FAIL":
        return 1
    if args.fail_on_warn and report.verdict == "WARN":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
