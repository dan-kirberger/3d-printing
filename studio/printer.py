"""Live Bambu Lab printer telemetry over local read-only MQTT (TLS port 8883).

Connects directly to the printer on the LAN using username ``bblp`` and the printer's local
Access Code, subscribes to ``device/<serial>/report``, and sends read-only ``pushall`` refresh
requests to ``device/<serial>/request``. This works even while the printer stays in Bambu Cloud
mode with Bambu Handy / Bambu Studio enabled (no LAN-Only Mode required for status reads).

Supports both dual-nozzle (X2D / H2D ``device.extruder.info``, ``device.ctc``, ``vir_slot``)
and classic single-nozzle (``nozzle_temper``, ``vt_tray``) report payloads, plus AMS / AMS 2 Pro /
AMS HT slot inventory cross-referenced against Studio's filament catalog.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import re
import ssl
import threading
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any

import paho.mqtt.client as mqtt

from studio import filaments
from studio.config import Settings

# Bambu Lab stg_cur (current print sub-stage) codes.
STAGE_NAMES: dict[int, str] = {
    -1: "Idle",
    0: "Printing",
    1: "Auto bed leveling",
    2: "Preheating heatbed",
    3: "Vibration compensation",
    4: "Changing filament",
    5: "M400 pause",
    6: "Paused: filament runout",
    7: "Heating hotend",
    8: "Calibrating extrusion",
    9: "Scanning bed surface",
    10: "Inspecting first layer",
    11: "Identifying build plate",
    12: "Calibrating micro lidar",
    13: "Homing toolhead",
    14: "Cleaning nozzle tip",
    15: "Checking extruder temp",
    16: "Paused by user",
    17: "Paused: front cover open",
    18: "Calibrating micro lidar",
    19: "Calibrating extrusion flow",
    20: "Paused: nozzle temp malfunction",
    21: "Paused: heatbed temp malfunction",
    22: "Unloading filament",
    23: "Paused: skipped step",
    24: "Loading filament",
    25: "Calibrating motor noise",
    26: "Paused: AMS lost",
    27: "Paused: low fan speed",
    28: "Paused: chamber temp error",
    29: "Cooling chamber",
    30: "Paused by G-code",
    31: "Motor noise calibration",
    32: "Paused: nozzle filament covered",
    33: "Paused: cutter error",
    34: "Paused: first layer error",
    35: "Paused: nozzle clog",
    255: "Idle",
}

SPEED_PROFILES: dict[int, str] = {
    1: "Silent",
    2: "Standard",
    3: "Sport",
    4: "Ludicrous",
}

# Keys under `print` whose dict value should be replaced wholesale rather than deep-merged
# (e.g., vt_tray omits tray_type when unloaded; replacing avoids stale ghost spools).
_REPLACE_KEYS = {"vt_tray"}

_ZERO_UID_RE = re.compile(r"^0+$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    try:
        s = str(value).strip()
        if not s:
            return None
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        s = str(value).strip()
        if not s:
            return None
        return float(s)
    except (ValueError, TypeError):
        return None


def _unpack_temp(raw: Any) -> tuple[float | None, float | None]:
    """Decode either a plain °C float or Bambu's packed 32-bit `(target << 16) | actual` int."""
    if isinstance(raw, bool) or raw is None:
        return None, None
    if isinstance(raw, int):
        low = raw & 0xFFFF
        high = (raw >> 16) & 0xFFFF
        if low >= 0x8000:
            low -= 0x10000
        if high >= 0x8000:
            high -= 0x10000
        actual = float(low) if -50 <= low <= 500 else None
        target = float(high) if 0 <= high <= 500 else None
        return actual, target
    val = _to_float(raw)
    if val is None or val < -50 or val > 500:
        return None, None
    return round(val, 1), None


def _fan_pct(raw: Any) -> int | None:
    val = _to_int(raw)
    if val is None or val < 0:
        return None
    if val <= 15:
        return round(val * 100 / 15)
    return min(100, val)


def _clean_job_name(subtask: Any, gcode_file: Any) -> str:
    raw = str(subtask or "").strip()
    if not raw:
        raw = str(gcode_file or "").strip()
        if raw:
            raw = raw.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    for suffix in (".gcode.3mf", ".3mf", ".gcode"):
        if raw.lower().endswith(suffix):
            raw = raw[: -len(suffix)]
            break
    return raw


def _clean_rfid(value: Any) -> str:
    s = str(value or "").strip().upper()
    if not s or _ZERO_UID_RE.match(s):
        return ""
    return s


def _parse_rgba(raw: Any) -> tuple[str, int]:
    """Return `(#RRGGBB, alpha_0_255)` from Bambu `RRGGBBAA` or `#RRGGBB`."""
    s = str(raw or "").strip().lstrip("#").upper()
    if len(s) == 8 and all(c in "0123456789ABCDEF" for c in s):
        return f"#{s[:6]}", int(s[6:8], 16)
    hx = filaments.normalize_hex(s)
    return hx, 255


def _decode_snow(raw: Any) -> tuple[int, int] | None:
    """Decode H2D/X2D extruder `snow` (active tray) into `(ams_id, slot_id)` or `None`."""
    val = _to_int(raw)
    if val is None or val < 0:
        return None
    if val in {255, 0xFEFF, 0xFF00, 0xFFFF}:
        return None
    if val > 255:
        ams_id = (val >> 8) & 0xFF
        slot_id = val & 0xFF
        if ams_id == 0xFF or slot_id == 0xFF:
            return None
        return ams_id, slot_id
    if val >= 254:
        return val, 0
    return val // 4, val % 4


def _format_hms_code(attr: Any, code: Any) -> str:
    a = _to_int(attr)
    c = _to_int(code)
    if a is None or c is None:
        return f"{attr}_{code}"
    return f"HMS_{(a >> 16) & 0xFFFF:04X}_{a & 0xFFFF:04X}_{(c >> 16) & 0xFFFF:04X}_{c & 0xFFFF:04X}"


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge an incremental Bambu MQTT dict into `base` in place.

    Nested dicts merge recursively (preserving omitted sibling keys such as `ams.ams` when an
    update only carries `ams.tray_now`), while lists and `_REPLACE_KEYS` replace wholesale so
    unloaded spools or cleared HMS alerts never linger.
    """
    for key, val in patch.items():
        if key in _REPLACE_KEYS:
            base[key] = copy.deepcopy(val)
        elif isinstance(val, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], val)
        else:
            base[key] = copy.deepcopy(val)
    return base


def _match_catalog(
    rfid_uid: str,
    material: str,
    subtype: str,
    color_hex: str,
    catalog_items: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Cross-reference an AMS spool against Studio's FilamentStore catalog."""
    if not catalog_items:
        return None
    if rfid_uid:
        for item in catalog_items:
            if rfid_uid in (item.get("rfid_uids") or []):
                return {
                    "id": item["id"],
                    "brand": item.get("brand", ""),
                    "material": item.get("material", ""),
                    "subtype": item.get("subtype", ""),
                    "color_name": item.get("color_name", ""),
                    "spools": item.get("spools", 0),
                    "match": "rfid",
                }
    if material and color_hex:
        mat_l = material.lower()
        hx_u = color_hex.upper()
        matches = [
            item
            for item in catalog_items
            if str(item.get("material", "")).lower() == mat_l
            and str(item.get("color_hex", "")).upper() == hx_u
        ]
        if len(matches) > 1 and subtype:
            sub_l = subtype.lower()
            narrowed = [m for m in matches if str(m.get("subtype", "")).lower() == sub_l]
            if len(narrowed) == 1:
                matches = narrowed
        if len(matches) == 1:
            item = matches[0]
            return {
                "id": item["id"],
                "brand": item.get("brand", ""),
                "material": item.get("material", ""),
                "subtype": item.get("subtype", ""),
                "color_name": item.get("color_name", ""),
                "spools": item.get("spools", 0),
                "match": "color",
            }
    return None


def _parse_tray(
    tray: dict[str, Any],
    *,
    ams_id: int,
    slot_index: int,
    label: str,
    global_id: int,
    active_map: dict[tuple[int, int], str],
    active_global: int | None,
    catalog_items: list[dict[str, Any]],
) -> dict[str, Any]:
    tray_type = str(tray.get("tray_type") or "").strip()
    sub_brands = str(tray.get("tray_sub_brands") or "").strip()
    color_hex, alpha = _parse_rgba(tray.get("tray_color"))
    extra_colors: list[str] = []
    raw_cols = tray.get("cols")
    if isinstance(raw_cols, list):
        for col in raw_cols:
            hx, _ = _parse_rgba(col)
            if hx and hx != color_hex and hx not in extra_colors:
                extra_colors.append(hx)

    rfid_uid = _clean_rfid(tray.get("tray_uuid")) or _clean_rfid(tray.get("tag_uid"))
    info_idx = str(tray.get("tray_info_idx") or "").strip()
    is_bambu = bool(rfid_uid)

    remain_raw = _to_int(tray.get("remain"))
    remain = remain_raw if remain_raw is not None and 0 <= remain_raw <= 100 else None
    # Non-RFID external/generic trays often report 0 instead of -1 when remaining level isn't tracked.
    if not is_bambu and remain == 0:
        remain = None

    # Derive clean material + subtype (e.g. "PLA" + "Matte" from tray_type="PLA", sub_brands="PLA Matte")
    mat, sub = filaments.split_material_subtype(sub_brands or tray_type)
    if tray_type and not mat:
        mat = tray_type
    elif tray_type and mat.lower() != tray_type.lower() and not sub:
        mat, sub = tray_type, sub_brands

    empty = not bool(tray_type)
    active_nozzle = active_map.get((ams_id, slot_index))
    if active_nozzle is None and active_global is not None and active_global == global_id:
        active_nozzle = "active"

    translucent = (alpha < 224) or any(
        w in f"{sub_brands} {sub}".lower() for w in ("translucent", "transparent", "clear")
    )

    catalog_match = None
    if not empty:
        catalog_match = _match_catalog(rfid_uid, mat, sub, color_hex, catalog_items)

    return {
        "ams_id": ams_id,
        "tray_id": slot_index,
        "slot": slot_index + 1,
        "label": label,
        "global_id": global_id,
        "empty": empty,
        "material": "" if empty else mat,
        "subtype": "" if empty else sub,
        "sub_brand": "" if empty else sub_brands,
        "color_hex": "" if empty else color_hex,
        "extra_colors": [] if empty else extra_colors,
        "alpha": 255 if empty else alpha,
        "translucent": False if empty else translucent,
        "remain": None if empty else remain,
        "nozzle_temp_min": None if empty else _to_int(tray.get("nozzle_temp_min")),
        "nozzle_temp_max": None if empty else _to_int(tray.get("nozzle_temp_max")),
        "tray_info_idx": "" if empty else info_idx,
        "rfid_uid": "" if empty else rfid_uid,
        "is_bambu": False if empty else is_bambu,
        "active": bool(active_nozzle and not empty),
        "active_nozzle": active_nozzle if not empty else None,
        "catalog_match": catalog_match,
    }


def _unit_nozzle(raw_unit: dict[str, Any], is_ht: bool) -> str:
    """Which X2D nozzle an AMS unit feeds: "main" (left, extruder 1) or "second" (right, extruder 0).

    Bits 8-11 of the unit's hex `info` hold the bound extruder (same decoding as Bambu Studio). Without
    them, assume this printer's setup: the AMS HT feeds the second nozzle and a regular AMS the main one.
    """
    try:
        extruder = (int(str(raw_unit.get("info")), 16) >> 8) & 0xF
    except ValueError:
        extruder = None
    return {0: "second", 1: "main"}.get(extruder, "second" if is_ht else "main")


def _parse_extruders(p: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[tuple[int, int], str]]:
    """Extract nozzle/extruder telemetry and a map of `(ams_id, slot_id) -> nozzle_label`."""
    device = p.get("device") if isinstance(p.get("device"), dict) else {}
    ext_block = device.get("extruder") if isinstance(device.get("extruder"), dict) else {}
    ext_list = ext_block.get("info") if isinstance(ext_block.get("info"), list) else []
    noz_block = device.get("nozzle") if isinstance(device.get("nozzle"), dict) else {}
    noz_list = noz_block.get("info") if isinstance(noz_block.get("info"), list) else []
    noz_by_id = {
        _to_int(item.get("id")): item for item in noz_list if isinstance(item, dict) and _to_int(item.get("id")) is not None
    }

    active_ext_id: int | None = None
    ext_state = _to_int(ext_block.get("state"))
    if ext_state is not None:
        active_ext_id = (ext_state >> 4) & 0xF

    extruders: list[dict[str, Any]] = []
    active_trays: dict[tuple[int, int], str] = {}

    if ext_list:
        dual = len(ext_list) > 1
        for idx, item in enumerate(ext_list):
            if not isinstance(item, dict):
                continue
            eid = _to_int(item.get("id"))
            if eid is None:
                eid = idx
            label = ("Right" if eid == 0 else "Left") if dual else "Nozzle"
            actual, target = _unpack_temp(item.get("temp"))
            noz_meta = noz_by_id.get(eid) or {}
            diameter = _to_float(noz_meta.get("diameter")) or _to_float(p.get("nozzle_diameter"))
            noz_type = str(noz_meta.get("type") or p.get("nozzle_type") or "").strip()

            snow = _decode_snow(item.get("snow"))
            if snow is not None:
                active_trays[snow] = label.lower()

            extruders.append(
                {
                    "id": eid,
                    "label": label,
                    "temp_c": actual,
                    "target_c": target,
                    "diameter_mm": diameter,
                    "nozzle_type": noz_type,
                    "active": (active_ext_id == eid) if (dual and active_ext_id is not None) else (idx == 0),
                }
            )
        # Display Left before Right in the UI if dual-nozzle (matches physical front view of X2D/H2D)
        if len(extruders) == 2 and {e["id"] for e in extruders} == {0, 1}:
            extruders.sort(key=lambda e: 0 if e["id"] == 1 else 1)
        return extruders, active_trays

    # Classic single-nozzle telemetry
    actual = _to_float(p.get("nozzle_temper"))
    target = _to_float(p.get("nozzle_target_temper"))
    if actual is not None or target is not None:
        extruders.append(
            {
                "id": 0,
                "label": "Nozzle",
                "temp_c": round(actual, 1) if actual is not None else None,
                "target_c": round(target, 1) if target is not None else None,
                "diameter_mm": _to_float(p.get("nozzle_diameter")),
                "nozzle_type": str(p.get("nozzle_type") or "").strip(),
                "active": True,
            }
        )
    return extruders, active_trays


def parse_report(
    raw: dict[str, Any],
    *,
    catalog_items: list[dict[str, Any]] | None = None,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Normalize merged Bambu MQTT payload into a stable UI-ready dict."""
    p = raw.get("print") if isinstance(raw.get("print"), dict) else {}
    items = catalog_items or []
    now = now_dt or datetime.now(timezone.utc)

    gcode_state = str(p.get("gcode_state") or "").strip().upper() or "IDLE"
    stage_code = _to_int(p.get("stg_cur"))
    stage_label = STAGE_NAMES.get(stage_code, f"Stage {stage_code}") if stage_code is not None else ""
    if gcode_state == "IDLE" and stage_code in {None, -1, 0, 255}:
        stage_label = "Idle"
    elif gcode_state == "FINISH":
        stage_label = "Print complete"
    elif gcode_state == "FAILED":
        stage_label = "Print failed"
    elif gcode_state == "PAUSE" and (not stage_label or stage_label == "Printing"):
        stage_label = "Paused"

    progress_pct = _to_int(p.get("mc_percent"))
    if progress_pct is not None:
        progress_pct = max(0, min(100, progress_pct))
    remaining_min = _to_int(p.get("mc_remaining_time"))
    if remaining_min is not None and remaining_min < 0:
        remaining_min = None
    eta_iso = (
        (now + timedelta(minutes=remaining_min)).isoformat(timespec="seconds")
        if remaining_min is not None and gcode_state in {"RUNNING", "PREPARE", "PAUSE"}
        else None
    )

    layer_num = _to_int(p.get("layer_num"))
    total_layers = _to_int(p.get("total_layer_num"))
    job_name = _clean_job_name(p.get("subtask_name"), p.get("gcode_file"))

    spd_lvl = _to_int(p.get("spd_lvl"))
    spd_mag = _to_int(p.get("spd_mag"))

    # Temperatures
    extruders, active_trays = _parse_extruders(p)

    device = p.get("device") if isinstance(p.get("device"), dict) else {}
    bed_c = _to_float(p.get("bed_temper"))
    bed_target = _to_float(p.get("bed_target_temper"))
    if bed_c is None and isinstance(device.get("bed"), dict):
        bed_info = device["bed"].get("info")
        if isinstance(bed_info, dict):
            bed_c, bed_t2 = _unpack_temp(bed_info.get("temp"))
            if bed_target is None:
                bed_target = bed_t2

    chamber_c = _to_float(p.get("chamber_temper"))
    chamber_target: float | None = None
    if isinstance(device.get("ctc"), dict):
        ctc_info = device["ctc"].get("info")
        if isinstance(ctc_info, dict):
            ctc_a, ctc_t = _unpack_temp(ctc_info.get("temp"))
            if ctc_a is not None:
                chamber_c = ctc_a
            if ctc_t is not None:
                chamber_target = ctc_t

    fans = {
        "part_pct": _fan_pct(p.get("cooling_fan_speed")),
        "aux_pct": _fan_pct(p.get("big_fan1_speed")),
        "chamber_pct": _fan_pct(p.get("big_fan2_speed")),
        "heatbreak_pct": _fan_pct(p.get("heatbreak_fan_speed")),
    }

    # AMS units
    ams_block = p.get("ams") if isinstance(p.get("ams"), dict) else {}
    tray_now = _to_int(ams_block.get("tray_now"))
    if tray_now == 255:
        tray_now = None
    ams_units_raw = ams_block.get("ams") if isinstance(ams_block.get("ams"), list) else []

    dual = len(extruders) > 1
    ams_units: list[dict[str, Any]] = []
    std_idx = 0
    ht_idx = 0
    for raw_unit in ams_units_raw:
        if not isinstance(raw_unit, dict):
            continue
        uid = _to_int(raw_unit.get("id"))
        if uid is None:
            uid = len(ams_units)
        raw_trays = raw_unit.get("tray") if isinstance(raw_unit.get("tray"), list) else []
        is_ht = uid >= 128 or len(raw_trays) == 1
        if is_ht:
            ht_idx += 1
            unit_name = f"AMS HT {ht_idx}"
            prefix = f"H{ht_idx}-"
        else:
            std_idx += 1
            unit_name = f"AMS {std_idx}"
            prefix = chr(ord("A") + min(std_idx - 1, 25))

        hum_idx = _to_int(raw_unit.get("humidity"))
        hum_raw = _to_int(raw_unit.get("humidity_raw"))
        hum_pct = hum_raw if hum_raw is not None and 0 <= hum_raw <= 100 else None
        if hum_idx is not None and 1 <= hum_idx <= 5:
            hum_label = "Dry" if hum_idx >= 4 else ("Moderate" if hum_idx == 3 else "Wet")
        elif hum_pct is not None:
            hum_label = "Dry" if hum_pct <= 25 else ("Moderate" if hum_pct <= 45 else "Wet")
        else:
            hum_label = ""

        temp_c = _to_float(raw_unit.get("temp"))
        dry_time = _to_int(raw_unit.get("dry_time"))
        if dry_time is not None and dry_time <= 0:
            dry_time = None

        parsed_trays: list[dict[str, Any]] = []
        for t_i, raw_tray in enumerate(raw_trays):
            if not isinstance(raw_tray, dict):
                continue
            tid = _to_int(raw_tray.get("id"))
            if tid is None:
                tid = t_i
            global_id = uid if is_ht else (uid * 4 + tid)
            label = f"{prefix}{tid + 1}"
            parsed_trays.append(
                _parse_tray(
                    raw_tray,
                    ams_id=uid,
                    slot_index=tid,
                    label=label,
                    global_id=global_id,
                    active_map=active_trays,
                    active_global=tray_now,
                    catalog_items=items,
                )
            )
        parsed_trays.sort(key=lambda t: t["tray_id"])

        ams_units.append(
            {
                "id": uid,
                "name": unit_name,
                "unit_type": "AMS HT" if is_ht else "AMS",
                "nozzle": _unit_nozzle(raw_unit, is_ht) if dual else "",
                "humidity_index": hum_idx if hum_idx is not None and 1 <= hum_idx <= 5 else None,
                "humidity_pct": hum_pct,
                "humidity_label": hum_label,
                "temp_c": round(temp_c, 1) if temp_c is not None else None,
                "dry_time_min": dry_time,
                "trays": parsed_trays,
            }
        )

    # External spool(s): dual-nozzle `vir_slot` or classic `vt_tray`
    external_trays: list[dict[str, Any]] = []
    seen_ext: set[int] = set()
    vir_slots = p.get("vir_slot") if isinstance(p.get("vir_slot"), list) else []
    for idx, raw_vs in enumerate(vir_slots):
        if not isinstance(raw_vs, dict):
            continue
        vid = _to_int(raw_vs.get("id"))
        if vid is None:
            vid = 254 + idx
        if vid in seen_ext:
            continue
        seen_ext.add(vid)
        ext_label = (
            "External (L)" if len(vir_slots) > 1 and vid == 254
            else ("External (R)" if len(vir_slots) > 1 and vid == 255 else "External")
        )
        external_trays.append(
            _parse_tray(
                raw_vs,
                ams_id=vid,
                slot_index=0,
                label=ext_label,
                global_id=vid,
                active_map=active_trays,
                active_global=tray_now,
                catalog_items=items,
            )
        )

    vt_tray = p.get("vt_tray") if isinstance(p.get("vt_tray"), dict) else None
    if vt_tray and not external_trays:
        vid = _to_int(vt_tray.get("id"))
        if vid is None:
            vid = 254
        external_trays.append(
            _parse_tray(
                vt_tray,
                ams_id=vid,
                slot_index=0,
                label="External",
                global_id=vid,
                active_map=active_trays,
                active_global=tray_now,
                catalog_items=items,
            )
        )

    # The external holders are wired like the extruders: 254 is left (main), 255 is right (second).
    for tray in external_trays:
        tray["nozzle"] = {254: "main", 255: "second"}.get(tray["ams_id"], "") if dual else ""

    # HMS / alerts
    alerts: list[dict[str, Any]] = []
    raw_hms = p.get("hms") if isinstance(p.get("hms"), list) else []
    for entry in raw_hms:
        if not isinstance(entry, dict):
            continue
        alerts.append(
            {
                "code": _format_hms_code(entry.get("attr"), entry.get("code")),
                "attr": entry.get("attr"),
                "raw_code": entry.get("code"),
            }
        )
    print_error = _to_int(p.get("print_error")) or 0

    return {
        "job": {
            "state": gcode_state,
            "stage_code": stage_code,
            "stage": stage_label,
            "name": job_name,
            "progress_pct": progress_pct,
            "remaining_min": remaining_min,
            "eta": eta_iso,
            "layer": layer_num,
            "total_layers": total_layers,
            "speed_level": spd_lvl,
            "speed_profile": SPEED_PROFILES.get(spd_lvl, "") if spd_lvl is not None else "",
            "speed_pct": spd_mag,
            "print_error": print_error,
        },
        "temperatures": {
            "extruders": extruders,
            "bed_c": round(bed_c, 1) if bed_c is not None else None,
            "bed_target_c": round(bed_target, 1) if bed_target is not None else None,
            "chamber_c": round(chamber_c, 1) if chamber_c is not None else None,
            "chamber_target_c": round(chamber_target, 1) if chamber_target is not None else None,
        },
        "fans": fans,
        "ams": {
            "units": ams_units,
            "external": external_trays,
            "tray_now": tray_now,
        },
        "wifi_signal": str(p.get("wifi_signal") or "").strip(),
        "alerts": alerts,
    }


class PrinterMonitor:
    """Maintains a live local MQTT subscription to a Bambu Lab printer and fans out SSE updates."""

    def __init__(
        self,
        settings: Settings,
        filament_store: filaments.FilamentStore | None = None,
    ) -> None:
        self.s = settings
        self._filaments = filament_store
        self._lock = threading.Lock()
        self._raw: dict[str, Any] = {}
        self._client: mqtt.Client | None = None
        self._started = False
        self._connected = False
        self._connection_state = "unconfigured" if not settings.printer_configured else "disconnected"
        self._last_error: str = ""
        self._last_message_at: str | None = None
        self._last_pushall_ts: float = 0.0
        self._message_count: int = 0
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()

    @property
    def configured(self) -> bool:
        return self.s.printer_configured

    # ---- lifecycle ------------------------------------------------------------

    def start(self) -> None:
        """Start the background MQTT client if printer credentials are configured."""
        if not self.configured:
            return
        with self._lock:
            if self._started:
                return
            self._started = True
            self._connection_state = "connecting"
            self._last_error = ""

        client_id = f"studio-{int(time.time()) % 100000}"
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            protocol=mqtt.MQTTv311,
        )
        client.username_pw_set("bblp", self.s.printer_access_code)

        # Bambu Lab printers serve a self-signed TLS certificate on port 8883.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        client.tls_set_context(ctx)
        client.reconnect_delay_set(min_delay=2, max_delay=30)

        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

        with self._lock:
            self._client = client

        try:
            client.connect_async(self.s.printer_host, self.s.printer_port, keepalive=60)
            client.loop_start()
        except Exception as exc:
            with self._lock:
                self._connection_state = "error"
                self._last_error = f"{type(exc).__name__}: {exc}"
            self._notify()

    def stop(self) -> None:
        """Stop the MQTT loop and disconnect cleanly."""
        with self._lock:
            client = self._client
            self._client = None
            self._started = False
            self._connected = False
        if client is not None:
            with contextlib.suppress(Exception):
                client.disconnect()
            with contextlib.suppress(Exception):
                client.loop_stop()

    def request_pushall(self, *, force: bool = False) -> bool:
        """Ask the printer to publish its full state immediately (read-only command)."""
        now = time.monotonic()
        with self._lock:
            client = self._client
            connected = self._connected
            if not force and (now - self._last_pushall_ts) < 5.0:
                return False
            if client is None or not connected:
                return False
            self._last_pushall_ts = now
        payload = json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}})
        topic = f"device/{self.s.printer_serial}/request"
        try:
            info = client.publish(topic, payload)
            return info.rc == mqtt.MQTT_ERR_SUCCESS
        except Exception:
            return False

    # ---- MQTT callbacks -------------------------------------------------------

    def _on_connect(
        self,
        client: mqtt.Client,
        _userdata: Any,
        _flags: Any,
        reason_code: Any,
        _properties: Any,
    ) -> None:
        is_err = getattr(reason_code, "is_failure", False)
        if is_err:
            with self._lock:
                self._connected = False
                self._connection_state = "error"
                self._last_error = f"MQTT connect refused: {reason_code}"
            self._notify()
            return

        topic = f"device/{self.s.printer_serial}/report"
        client.subscribe(topic)
        with self._lock:
            self._connected = True
            self._connection_state = "connected"
            self._last_error = ""
        self._notify()
        self.request_pushall(force=True)

    def _on_disconnect(
        self,
        _client: mqtt.Client,
        _userdata: Any,
        _flags: Any,
        reason_code: Any,
        _properties: Any,
    ) -> None:
        with self._lock:
            was_started = self._started
            self._connected = False
            if was_started:
                self._connection_state = "reconnecting"
                if getattr(reason_code, "is_failure", False):
                    self._last_error = f"Disconnected: {reason_code}"
            else:
                self._connection_state = "disconnected"
        self._notify()

    def _on_message(self, _client: mqtt.Client, _userdata: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            payload = json.loads(msg.payload.decode("utf-8", errors="replace"))
        except ValueError:
            return
        if isinstance(payload, dict):
            self.ingest_message(payload)

    # ---- state ingestion & snapshot -------------------------------------------

    def ingest_message(self, payload: dict[str, Any], *, connected: bool | None = None) -> dict[str, Any]:
        """Merge a decoded Bambu MQTT JSON dict into state and push an update to SSE clients."""
        with self._lock:
            deep_merge(self._raw, payload)
            self._last_message_at = _now_iso()
            self._message_count += 1
            if connected is not None:
                self._connected = connected
                self._connection_state = "connected" if connected else "disconnected"
        snap = self.snapshot()
        self._notify(snap)
        return snap

    def _catalog_items(self) -> list[dict[str, Any]]:
        if self._filaments is None:
            return []
        try:
            return list(self._filaments.list_payload().get("items") or [])
        except Exception:
            return []

    def notify(self) -> None:
        """Push a fresh snapshot to SSE subscribers (e.g. after filament catalog edits)."""
        self._notify()

    def snapshot(self) -> dict[str, Any]:
        """Return the current normalized printer status payload (never includes access_code)."""
        with self._lock:
            raw_copy = copy.deepcopy(self._raw)
            connected = self._connected
            conn_state = self._connection_state
            last_error = self._last_error
            last_msg = self._last_message_at
            msg_count = self._message_count

        has_data = bool(raw_copy.get("print"))
        parsed = parse_report(raw_copy, catalog_items=self._catalog_items()) if has_data else None
        return {
            "configured": self.configured or has_data,
            "name": self.s.printer_name,
            "connected": connected,
            "connection_state": conn_state,
            "error": last_error,
            "last_message_at": last_msg,
            "message_count": msg_count,
            "has_data": has_data,
            "telemetry": parsed,
        }

    def loaded_filaments(self) -> dict[str, list[dict[str, str]]]:
        """Catalog filaments in the AMS or on external spools right now, as `{id: [{slot, nozzle}]}`."""
        snap = self.snapshot()
        ams = (snap["telemetry"] or {}).get("ams") if snap["connected"] else None
        if not ams:
            return {}
        trays = [(t, unit["nozzle"]) for unit in ams["units"] for t in unit["trays"]]
        trays += [(t, t["nozzle"]) for t in ams["external"]]
        loaded: dict[str, list[dict[str, str]]] = {}
        for tray, nozzle in trays:
            if tray["catalog_match"]:
                loaded.setdefault(tray["catalog_match"]["id"], []).append({"slot": tray["label"], "nozzle": nozzle})
        return loaded

    # ---- SSE pub/sub ----------------------------------------------------------

    @contextlib.contextmanager
    def subscribe(self) -> Iterator[asyncio.Queue[dict[str, Any]]]:
        """Register an async queue for live snapshot updates (coalescing latest state)."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1)
        entry = (loop, queue)
        with self._lock:
            self._subscribers.add(entry)
        try:
            yield queue
        finally:
            with self._lock:
                self._subscribers.discard(entry)

    def _notify(self, snap: dict[str, Any] | None = None) -> None:
        with self._lock:
            subs = list(self._subscribers)
        if not subs:
            return
        payload = snap if snap is not None else self.snapshot()
        for loop, queue in subs:
            if loop.is_closed():
                continue
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(_put_latest, queue, payload)


def _put_latest(queue: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
    if queue.full():
        with contextlib.suppress(asyncio.QueueEmpty):
            queue.get_nowait()
    with contextlib.suppress(asyncio.QueueFull):
        queue.put_nowait(item)
