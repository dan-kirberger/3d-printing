"""Filament inventory store and CSV importer/exporter for Studio.

Stores a lightweight catalog of filaments (brand, material, subtype, color, spool count, notes,
and optional Bambu RFID tag UIDs for idempotent rescans) as plain JSON — in the mounted `studio`
library share (`filaments.json`, SMB-editable) when available, or in `STUDIO_DATA` otherwise.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from studio import filament_pairing, library

SCHEMA_VERSION = 1
FILENAME = "filaments.json"

COMMON_BRANDS = (
    "Bambu Lab",
    "Polymaker",
    "eSUN",
    "Overture",
    "SUNLU",
    "Elegoo",
    "Prusament",
    "Hatchbox",
    "Inland",
    "Insignia",
    "Creality",
    "VoxelPLA",
)

COMMON_MATERIALS = (
    "PLA",
    "PETG",
    "TPU",
    "ABS",
    "ASA",
    "PA",
    "PA-CF",
    "PC",
    "Support",
    "PVA",
)

COMMON_SUBTYPES = (
    "Basic",
    "Matte",
    "Silk",
    "Silk+",
    "Silk Multi-Color",
    "Gradient",
    "Translucent",
    "HF",
    "CF",
    "GF",
    "Sparkle",
    "Galaxy",
    "Marble",
    "Metal",
    "Glow",
    "Wood",
    "Aero",
    "Tough",
    "Tough+",
    "Lite",
    "95A",
    "95A HF",
)

# Longest prefixes first so e.g. "Support for PLA" or "PA-CF" matches cleanly.
_MATERIAL_PREFIXES = (
    "Support for PLA/PETG",
    "Support for PLA",
    "Support for PETG",
    "Support",
    "PETG-CF",
    "PETG-GF",
    "PLA-CF",
    "ABS-GF",
    "ASA-CF",
    "PAHT-CF",
    "PA6-CF",
    "PA6-GF",
    "PA-CF",
    "PET-CF",
    "PETG",
    "PLA+",
    "PLA",
    "TPU",
    "ABS",
    "ASA",
    "PVA",
    "HIPS",
    "PCTG",
    "PC",
    "PA",
)

# Canonical column aliases (normalized to lowercase alphanumeric with underscores).
_COL_ALIASES: dict[str, tuple[str, ...]] = {
    "brand": ("brand", "vendor", "manufacturer", "maker", "company"),
    "material": ("material", "filament_type", "material_type", "type", "polymer"),
    "subtype": ("subtype", "sub_type", "finish", "series", "variant", "line", "product_line", "sub_brand"),
    "color_name": ("color_name", "color", "colour_name", "colour", "name", "filament_name"),
    "color_hex": ("rgba", "color_hex", "hex", "color_code", "colour_hex", "hex_code", "rgb"),
    "extra_colors": ("extra_colors", "multi_color_hexes", "secondary_colors"),
    "spools": ("spools", "quantity", "qty", "count", "spool_count"),
    "location": ("location", "shelf", "bin", "storage", "storage_location"),
    "material_number": ("material_number", "filament_code", "article_number", "sku", "part_number", "code"),
    "rfid_uid": ("tray_uid", "tray_uuid", "tag_uid", "rfid_uid", "rfid", "tag", "uid", "nfc_uid"),
    "notes": ("note", "notes", "comment", "comments", "description"),
}

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_SPLIT_HEX_RE = re.compile(r"[\s,;|/]+")


class FilamentError(ValueError):
    """Raised on invalid filament input or malformed CSV."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_text(value: Any, *, max_len: int = 200) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())[:max_len]


def normalize_hex(value: Any) -> str:
    """Normalize `#RGB`, `RRGGBB`, or Bambuddy `RRGGBBAA` hex into `#RRGGBB` (or `""`)."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    m = _HEX_RE.match(raw)
    if not m:
        return ""
    digits = m.group(1).upper()
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    elif len(digits) == 8:
        digits = digits[:6]  # strip alpha byte from Bambu/Bambuddy RGBA
    return f"#{digits}"


def normalize_extra_colors(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        tokens = [t for t in _SPLIT_HEX_RE.split(value.strip()) if t]
    elif isinstance(value, (list, tuple)):
        tokens = [str(t) for t in value]
    else:
        return []
    out: list[str] = []
    for tok in tokens:
        hx = normalize_hex(tok)
        if hx and hx not in out:
            out.append(hx)
    return out[:6]


def split_material_subtype(material: str, subtype: str = "") -> tuple[str, str]:
    """Split combined strings like 'PLA Matte' or 'PETG HF' when subtype is blank."""
    mat = _clean_text(material, max_len=80)
    sub = _clean_text(subtype, max_len=80)
    if not mat or sub:
        return mat, sub
    low = mat.lower()
    for prefix in _MATERIAL_PREFIXES:
        pl = prefix.lower()
        if low == pl:
            return prefix, ""
        if low.startswith(pl) and len(mat) > len(prefix) and mat[len(prefix)] in {" ", "-", "_", "/"}:
            rest = mat[len(prefix) :].lstrip(" -_/")
            if rest:
                return prefix, rest
    return mat, sub


def _normalize_uid(value: Any) -> str:
    return _clean_text(value, max_len=120).upper()


def _normalize_uids(values: Any) -> list[str]:
    if not values:
        return []
    raw_list = re.split(r"[,;\s]+", values) if isinstance(values, str) else list(values)
    out: list[str] = []
    for v in raw_list:
        uid = _normalize_uid(v)
        if uid and uid not in out:
            out.append(uid)
    return out


def _coerce_spools(value: Any, *, default: int = 1) -> int:
    if value is None or value == "":
        return default
    try:
        n = int(float(str(value).strip()))
    except (TypeError, ValueError) as exc:
        raise FilamentError(f"Invalid spool count: {value!r}") from exc
    if n < 0 or n > 999:
        raise FilamentError("Spool count must be between 0 and 999.")
    return n


def _dedupe_key(item: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        item.get("brand", "").strip().lower(),
        item.get("material", "").strip().lower(),
        item.get("subtype", "").strip().lower(),
        item.get("color_name", "").strip().lower(),
    )


def _normalize_item(data: dict[str, Any], *, existing: dict[str, Any] | None = None) -> dict[str, Any]:
    now = _now_iso()
    base = dict(existing) if existing else {}

    def pick(field: str, default: Any = "") -> Any:
        return data[field] if field in data else base.get(field, default)

    brand = _clean_text(pick("brand"), max_len=100)
    raw_material = _clean_text(pick("material"), max_len=80)
    raw_subtype = _clean_text(pick("subtype"), max_len=80)
    material, subtype = split_material_subtype(raw_material, raw_subtype)
    color_name = _clean_text(pick("color_name"), max_len=100)

    if not material:
        raise FilamentError("Material is required (e.g. PLA, PETG, TPU).")
    if not color_name:
        raise FilamentError("Color name is required.")

    raw_hex = pick("color_hex")
    color_hex = normalize_hex(raw_hex)
    if str(raw_hex or "").strip() and not color_hex:
        raise FilamentError(f"Invalid hex color: {raw_hex!r}. Use #RRGGBB or RRGGBB.")

    extra_colors = normalize_extra_colors(pick("extra_colors", []))
    spools = _coerce_spools(pick("spools", 1), default=1)
    location = _clean_text(pick("location"), max_len=100)
    material_number = _clean_text(pick("material_number"), max_len=80)
    notes = _clean_text(pick("notes"), max_len=500)
    rfid_uids = _normalize_uids(pick("rfid_uids", []))

    return {
        "id": base.get("id") or uuid.uuid4().hex[:10],
        "brand": brand,
        "material": material,
        "subtype": subtype,
        "color_name": color_name,
        "color_hex": color_hex,
        "extra_colors": extra_colors,
        "spools": spools,
        "location": location,
        "material_number": material_number,
        "rfid_uids": rfid_uids,
        "notes": notes,
        "created_at": base.get("created_at") or now,
        "updated_at": now,
    }


def _sort_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda x: (
            0 if x.get("spools", 0) > 0 else 1,
            x.get("material", "").lower(),
            x.get("brand", "").lower(),
            x.get("subtype", "").lower(),
            x.get("color_name", "").lower(),
        ),
    )


def _norm_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def parse_csv_rows(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse a BambuMan/Bambuddy or generic filament CSV into normalized candidate records."""
    cleaned = (text or "").lstrip("\ufeff")
    if not cleaned.strip():
        raise FilamentError("CSV is empty.")

    sample = cleaned[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(cleaned), delimiter=delimiter)
    if not reader.fieldnames:
        raise FilamentError("CSV is missing a header row.")

    header_map: dict[str, str] = {}
    norm_to_raw = {_norm_header(h): h for h in reader.fieldnames if h and h.strip()}
    for canonical, aliases in _COL_ALIASES.items():
        for alias in aliases:
            if alias in norm_to_raw:
                header_map[canonical] = norm_to_raw[alias]
                break

    if "material" not in header_map and "color_name" not in header_map:
        raise FilamentError(
            "Could not find filament columns in CSV header. Expected columns like "
            "'brand', 'material', 'subtype', 'color_name', 'rgba' (or 'color_hex')."
        )

    rows: list[dict[str, Any]] = []
    warnings: list[str] = []

    for row_num, raw in enumerate(reader, start=2):
        if not any(str(v or "").strip() for v in raw.values()):
            continue

        def get(key: str, _raw: dict[str, Any] = raw) -> str:
            col = header_map.get(key)
            return str(_raw.get(col) or "").strip() if col else ""

        brand = _clean_text(get("brand"), max_len=100)
        raw_mat = _clean_text(get("material"), max_len=80)
        raw_sub = _clean_text(get("subtype"), max_len=80)
        material, subtype = split_material_subtype(raw_mat, raw_sub)
        color_name = _clean_text(get("color_name"), max_len=100)
        color_hex = normalize_hex(get("color_hex"))
        extra_colors = normalize_extra_colors(get("extra_colors"))
        location = _clean_text(get("location"), max_len=100)
        material_number = _clean_text(get("material_number"), max_len=80)
        rfid_uids = _normalize_uids(get("rfid_uid"))
        notes = _clean_text(get("notes"), max_len=500)

        raw_spools = get("spools")
        spools_explicit = bool(raw_spools)
        if spools_explicit:
            try:
                spools = _coerce_spools(raw_spools, default=1)
            except FilamentError:
                warnings.append(f"Row {row_num}: invalid quantity {raw_spools!r}, defaulting to 1.")
                spools = 1
                spools_explicit = False
        else:
            spools = 1

        if not material:
            warnings.append(f"Row {row_num}: skipped (missing material).")
            continue

        # Bambu RFID tags occasionally lack a resolved color name; fall back to hex so the row isn't lost.
        if not color_name:
            if color_hex:
                color_name = color_hex
                warnings.append(f"Row {row_num}: missing color name, using {color_hex}.")
            else:
                warnings.append(f"Row {row_num}: skipped (missing color name and hex).")
                continue

        # BambuMan RFID rows without an explicit brand are Bambu Lab spools when a tag UID is present.
        if not brand and rfid_uids:
            brand = "Bambu Lab"

        rows.append(
            {
                "row": row_num,
                "brand": brand,
                "material": material,
                "subtype": subtype,
                "color_name": color_name,
                "color_hex": color_hex,
                "extra_colors": extra_colors,
                "spools": spools,
                "spools_explicit": spools_explicit,
                "location": location,
                "material_number": material_number,
                "rfid_uids": rfid_uids,
                "notes": notes,
            }
        )

    return rows, warnings


def export_csv(items: list[dict[str, Any]]) -> str:
    """Serialize filaments as a clean Bambuddy-compatible CSV."""
    buf = io.StringIO()
    fieldnames = [
        "brand",
        "material",
        "subtype",
        "color_name",
        "rgba",
        "extra_colors",
        "spools",
        "location",
        "material_number",
        "tray_uid",
        "note",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for item in _sort_items(items):
        hx = item.get("color_hex", "").lstrip("#")
        rgba = f"{hx}FF" if len(hx) == 6 else ""
        writer.writerow(
            {
                "brand": item.get("brand", ""),
                "material": item.get("material", ""),
                "subtype": item.get("subtype", ""),
                "color_name": item.get("color_name", ""),
                "rgba": rgba,
                "extra_colors": ",".join(c.lstrip("#") for c in item.get("extra_colors", [])),
                "spools": item.get("spools", 0),
                "location": item.get("location", ""),
                "material_number": item.get("material_number", ""),
                "tray_uid": ",".join(item.get("rfid_uids", [])),
                "note": item.get("notes", ""),
            }
        )
    return buf.getvalue()


def _fill_missing(existing: dict[str, Any], row: dict[str, Any]) -> bool:
    """Copy details the catalog entry lacks from an imported row, never overwriting what's there."""
    changed = False
    for fld in ("color_hex", "extra_colors", "location", "material_number", "notes"):
        if row[fld] and not existing.get(fld):
            existing[fld] = row[fld]
            changed = True
    return changed


class FilamentStore:
    """Thread-safe JSON-backed filament catalog stored on the library share (or data dir)."""

    def __init__(self, data_dir: Path, library_dir: Path | None = None) -> None:
        self._data_dir = data_dir
        self._library_dir = library_dir
        self._lock = threading.Lock()

    def _resolve_path(self) -> tuple[Path, str]:
        if self._library_dir is not None and self._library_dir.is_dir():
            return self._library_dir / FILENAME, "library"
        return self._data_dir / FILENAME, "data"

    def _read_unlocked(self) -> tuple[dict[str, Any], str]:
        path, storage = self._resolve_path()
        if not path.exists():
            return {"version": SCHEMA_VERSION, "updated_at": None, "items": []}, storage
        try:
            raw = json.loads(path.read_text("utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise FilamentError(f"Could not read {FILENAME}: {exc}") from exc
        if isinstance(raw, list):
            raw = {"version": SCHEMA_VERSION, "updated_at": None, "items": raw}
        items = raw.get("items") if isinstance(raw, dict) else []
        if not isinstance(items, list):
            items = []
        return {
            "version": SCHEMA_VERSION,
            "updated_at": raw.get("updated_at") if isinstance(raw, dict) else None,
            "items": items,
        }, storage

    def _write_unlocked(self, doc: dict[str, Any]) -> tuple[Path, str]:
        path, storage = self._resolve_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        doc["version"] = SCHEMA_VERSION
        doc["updated_at"] = _now_iso()
        doc["items"] = _sort_items(doc["items"])
        tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        if storage == "library":
            library.give_to_share_owner(tmp)
        os.replace(tmp, path)
        if storage == "library":
            library.give_to_share_owner(path)
        return path, storage

    def list_payload(self, loaded: filament_pairing.Loaded | None = None) -> dict[str, Any]:
        """Catalog plus pairings. `loaded` maps catalog ids to the slots (and nozzles) they are in right now."""
        with self._lock:
            doc, storage = self._read_unlocked()
            items = _sort_items(list(doc["items"]))
        brands = sorted({i["brand"] for i in items if i.get("brand")}, key=str.lower)
        materials = sorted({i["material"] for i in items if i.get("material")}, key=str.lower)
        subtypes = sorted({i["subtype"] for i in items if i.get("subtype")}, key=str.lower)
        locations = sorted({i["location"] for i in items if i.get("location")}, key=str.lower)
        return {
            "items": items,
            "updated_at": doc.get("updated_at"),
            "storage": storage,
            "facets": {"brands": brands, "materials": materials, "subtypes": subtypes, "locations": locations},
            "suggestions": {
                "brands": list(COMMON_BRANDS),
                "materials": list(COMMON_MATERIALS),
                "subtypes": list(COMMON_SUBTYPES),
            },
            "pairings": filament_pairing.pairings(items, loaded),
            "color_order": filament_pairing.color_order(items),
            "loaded": loaded or {},
            "test_run": filament_pairing.plan(items, loaded=loaded)["test_run"],
        }

    def plan_payload(self, material: str = "", loaded: filament_pairing.Loaded | None = None) -> dict[str, Any]:
        with self._lock:
            doc, _ = self._read_unlocked()
        return filament_pairing.plan(_sort_items(list(doc["items"])), material, loaded)

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            doc, _ = self._read_unlocked()
            item = _normalize_item(payload)
            doc["items"].append(item)
            self._write_unlocked(doc)
            return item

    def update(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            doc, _ = self._read_unlocked()
            for idx, existing in enumerate(doc["items"]):
                if existing.get("id") == item_id:
                    updated = _normalize_item(payload, existing=existing)
                    doc["items"][idx] = updated
                    self._write_unlocked(doc)
                    return updated
            return None

    def delete(self, item_id: str) -> bool:
        with self._lock:
            doc, _ = self._read_unlocked()
            before = len(doc["items"])
            doc["items"] = [i for i in doc["items"] if i.get("id") != item_id]
            if len(doc["items"]) == before:
                return False
            self._write_unlocked(doc)
            return True

    def export_csv_text(self) -> str:
        with self._lock:
            doc, _ = self._read_unlocked()
            return export_csv(doc["items"])

    def import_csv(self, csv_text: str, *, dry_run: bool = False) -> dict[str, Any]:
        """Parse and merge a CSV into the catalog.

        - Rows with an RFID/tray UID that is already stored never change the spool count (idempotent
          rescans); they only fill in details the entry is missing.
        - Rows with a new RFID UID matching an existing (brand, material, subtype, color_name)
          increment that entry's spool count and append the UID.
        - Rows without an RFID UID matching an existing entry fill in any missing fields (and
          update spool count only if the CSV explicitly specifies a quantity).
        """
        rows, warnings = parse_csv_rows(csv_text)

        with self._lock:
            doc, _ = self._read_unlocked()
            # Work on a deep copy so dry_run never mutates persisted state.
            working: list[dict[str, Any]] = json.loads(json.dumps(doc["items"]))
            by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}
            seen_uids: dict[str, dict[str, Any]] = {}
            for item in working:
                by_key[_dedupe_key(item)] = item
                for uid in item.get("rfid_uids", []):
                    seen_uids[_normalize_uid(uid)] = item

            added = 0
            merged = 0
            updated = 0
            skipped = 0
            preview: list[dict[str, Any]] = []

            for r in rows:
                row_uids = list(r["rfid_uids"])
                new_uids = [u for u in row_uids if u not in seen_uids]
                if row_uids and not new_uids:
                    known = seen_uids[row_uids[0]]
                    if _fill_missing(known, r):
                        known["updated_at"] = _now_iso()
                        updated += 1
                        preview.append({**r, "action": "update", "reason": "Filled missing details"})
                        continue
                    skipped += 1
                    preview.append({**r, "action": "skip", "reason": "RFID already imported"})
                    continue

                key = _dedupe_key(r)
                existing = by_key.get(key)
                if existing is None:
                    new_item = _normalize_item(
                        {
                            "brand": r["brand"],
                            "material": r["material"],
                            "subtype": r["subtype"],
                            "color_name": r["color_name"],
                            "color_hex": r["color_hex"],
                            "extra_colors": r["extra_colors"],
                            "spools": r["spools"],
                            "location": r["location"],
                            "material_number": r["material_number"],
                            "rfid_uids": new_uids,
                            "notes": r["notes"],
                        }
                    )
                    working.append(new_item)
                    by_key[key] = new_item
                    seen_uids.update(dict.fromkeys(new_uids, new_item))
                    added += 1
                    preview.append({**r, "action": "add", "reason": "New filament"})
                    continue

                # Matches an existing catalog entry.
                changed = False
                if new_uids:
                    existing.setdefault("rfid_uids", []).extend(new_uids)
                    seen_uids.update(dict.fromkeys(new_uids, existing))
                    bump = max(len(new_uids), r["spools"]) if not r["spools_explicit"] else max(1, r["spools"])
                    existing["spools"] = min(999, int(existing.get("spools", 0)) + bump)
                    changed = True
                    action = "merge"
                    reason = f"+{bump} spool{'s' if bump != 1 else ''} (new RFID)"
                else:
                    action = "skip"
                    reason = "Already in catalog"
                    if r["spools_explicit"] and r["spools"] != existing.get("spools"):
                        existing["spools"] = r["spools"]
                        changed = True
                        action = "update"
                        reason = f"Updated spools to {r['spools']}"

                if _fill_missing(existing, r):
                    changed = True
                    if action == "skip":
                        action = "update"
                        reason = "Filled missing details"

                if changed:
                    existing["updated_at"] = _now_iso()
                if action == "merge":
                    merged += 1
                elif action == "update":
                    updated += 1
                else:
                    skipped += 1
                preview.append({**r, "action": action, "reason": reason})

            if not dry_run and (added or merged or updated):
                doc["items"] = working
                self._write_unlocked(doc)

        return {
            "dry_run": dry_run,
            "total_rows": len(rows),
            "added": added,
            "merged": merged,
            "updated": updated,
            "skipped": skipped,
            "warnings": warnings,
            "preview": preview,
        }
