"""X2D dual-nozzle pairing rules: which owned filament to load as support interface for another.

The main nozzle (direct drive) prints the part; the auxiliary nozzle (Bowden) prints only the thin
interface layer between part and supports. Filaments that don't bond to the part can touch it with
no air gap, so flat overhangs come out clean. Dedicated support filament ranks first, then the
PETG-under-PLA (or PLA-under-PETG) trick. Pure functions over catalog items, shared by the UI
payload and `GET /api/filaments/plan`.
"""

from __future__ import annotations

import colorsys
import re
from typing import Any

PRINTER = {
    "name": "Bambu Lab X2D",
    "main_nozzle": "prints the part (direct drive, any material)",
    "aux_nozzle": "prints the support interface (Bowden feed, no TPU)",
    "dual_nozzle_volume_mm": [235.5, 256, 256],
    "single_nozzle_volume_mm": [256, 256, 260],
}

# Slicer settings that make a non-bonding interface worthwhile (see the bambu-x2d-slicing skill).
INTERFACE_SETTINGS = {
    "use_for": "support/raft interface only, not the support base",
    "top_z_distance_mm": 0,
    "top_interface_spacing_mm": 0,
}

MAX_OPTIONS = 6

_SUPPORT_TARGETS = {"PLA", "PETG", "ABS", "ASA", "PA", "PET", "PC"}

_FAMILIES = ("PLA", "PETG", "PCTG", "PET", "ABS", "ASA", "TPU", "PVA", "HIPS", "PC", "PAHT", "PA")
_FILLED_RE = re.compile(r"\b(cf|gf|carbon|glass|wood|metal|glow|marble|sparkle|galaxy)\b")
_PLAIN_SUBTYPES = {"", "basic", "matte", "hf", "lite", "tough", "tough+", "translucent"}

# Fallback interface material per part family, with the caveat worth knowing before using it.
_FALLBACKS: dict[str, tuple[str, str]] = {
    "PLA": ("PETG", "PETG doesn't bond to PLA, so it peels off cleanly."),
    "PETG": ("PLA", "PLA doesn't bond to PETG, but PETG can lift off large PLA interfaces. Best for small overhangs."),
}


def _text(item: dict[str, Any]) -> str:
    return f"{item.get('material', '')} {item.get('subtype', '')}".lower()


def in_stock(item: dict[str, Any]) -> bool:
    return (item.get("spools") or 0) > 0


def is_support(item: dict[str, Any]) -> bool:
    return bool(re.search(r"\bsupport\b", _text(item))) or family(item) in {"PVA", "HIPS"}


def family(item: dict[str, Any]) -> str:
    """Base polymer: 'PLA+' and 'PLA-CF' are PLA, 'PA6-CF' is PA, 'PCTG' behaves like PETG."""
    mat = str(item.get("material") or "").upper()
    if mat.startswith("SUPPORT"):
        return "SUPPORT"
    for fam in _FAMILIES:
        if mat.startswith(fam):
            return {"PCTG": "PETG", "PAHT": "PA"}.get(fam, fam)
    return mat


def _support_targets(item: dict[str, Any]) -> set[str]:
    """Part families a dedicated support filament works for (empty when the label doesn't say)."""
    fam = family(item)
    if fam == "PVA":
        return {"PLA", "PETG"}
    if fam == "HIPS":
        return {"ABS", "ASA"}
    # "Support for PLA/PETG" names its targets; a bare "Support" may name them in the color or notes.
    words = re.findall(r"[A-Z]+", _text(item).upper())
    if not _SUPPORT_TARGETS & set(words):
        rest = f"{item.get('color_name', '')} {item.get('notes', '')}".upper()
        words = [w for m in re.findall(r"\bFOR ([A-Z]+(?:\s*/\s*[A-Z]+)*)", rest) for w in re.split(r"\s*/\s*", m)]
    targets = _SUPPORT_TARGETS & set(words)
    if "ABS" in targets:
        targets.add("ASA")
    return targets


def is_clear(item: dict[str, Any]) -> bool:
    """Uncolored filament. Bambu tags store it as #000000 with alpha 0, so the hex is meaningless."""
    name = str(item.get("color_name") or "").lower()
    return bool(re.search(r"\b(clear|transparent)\b", name)) and item.get("color_hex") in {"", None, "#000000", "#FFFFFF"}


def _rgb(item: dict[str, Any]) -> tuple[int, int, int] | None:
    hx = str(item.get("color_hex") or "").lstrip("#")
    if len(hx) != 6 or is_clear(item):
        return None
    return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)


def color_distance(part: dict[str, Any], interface: dict[str, Any]) -> float:
    """Rough 0..1 visibility ("redmean") of leftover interface specks on the part. Unknown is mid.

    Clear specks don't show on anything; a clear part shows dark specks most, so treat it as white.
    """
    if is_clear(interface):
        return 0.0
    ca, cb = (255, 255, 255) if is_clear(part) else _rgb(part), _rgb(interface)
    if ca is None or cb is None:
        return 0.5
    rm = (ca[0] + cb[0]) / 2
    dr, dg, db = (x - y for x, y in zip(ca, cb, strict=True))
    dist = ((2 + rm / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rm) / 256) * db * db) ** 0.5
    return round(min(dist / 765, 1.0), 3)


def color_sort_key(item: dict[str, Any]) -> tuple[float, ...]:
    """Color-wall order: clear, then neutrals light to dark, then hues around the wheel."""
    if is_clear(item):
        return (0, 0, 0)
    rgb = _rgb(item)
    if rgb is None:
        return (3, 0, 0)
    h, light, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    chroma = (max(rgb) - min(rgb)) / 255
    if chroma < 0.12 or s < 0.12:
        return (1, 1 - light, 0)
    return (2, h, 1 - light)


def label(item: dict[str, Any]) -> str:
    parts = (item.get("brand"), item.get("material"), item.get("subtype"), item.get("color_name"))
    return " ".join(p for p in parts if p)


def interface_options(
    part: dict[str, Any], items: list[dict[str, Any]], loaded: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """In-stock filaments to load in the aux nozzle as support interface for `part`, best first.

    `loaded` maps catalog ids to the slot they are in right now (from the live printer, if connected).
    """
    loaded = loaded or {}
    if is_support(part):
        return []
    fam = family(part)
    fallback_fam, fallback_why = _FALLBACKS.get(fam, ("", ""))
    ranked: list[tuple[tuple[float, ...], dict[str, Any]]] = []
    for item in items:
        if item.get("id") == part.get("id") or not in_stock(item):
            continue
        dist = color_distance(part, item)
        if is_support(item):
            if fam not in _support_targets(item):
                continue
            kind, why, tier = "dedicated", f"Made to support {fam} and peel off cleanly.", 0
        elif fallback_fam and family(item) == fallback_fam and not _FILLED_RE.search(_text(item)):
            kind, why, tier = "fallback", fallback_why, 1
        else:
            continue
        odd_finish = 0 if str(item.get("subtype") or "").lower() in _PLAIN_SUBTYPES else 1
        slot = loaded.get(item["id"], "")
        option = {"id": item["id"], "label": label(item), "kind": kind, "why": why, "color_distance": dist}
        option["loaded_in"] = slot
        ranked.append(((tier, 0 if slot else 1, odd_finish, dist, -item["spools"]), option))
    ranked.sort(key=lambda r: r[0])
    return [opt for _, opt in ranked[:MAX_OPTIONS]]


def _usable(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop hand-edited rows (the JSON is editable on the share) that lack an id or material."""
    return [i for i in items if i.get("id") and i.get("material")]


def color_order(items: list[dict[str, Any]]) -> list[str]:
    return [i["id"] for i in sorted(_usable(items), key=color_sort_key)]


def pairings(items: list[dict[str, Any]], loaded: dict[str, str] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Interface options for every in-stock part filament, keyed by catalog id."""
    items = _usable(items)
    return {i["id"]: interface_options(i, items, loaded) for i in items if in_stock(i) and not is_support(i)}


def _brief(item: dict[str, Any], loaded: dict[str, str]) -> dict[str, Any]:
    keys = ("id", "brand", "material", "subtype", "color_name", "color_hex", "extra_colors", "spools", "location")
    return {"label": label(item), **{k: item.get(k) for k in keys}, "loaded_in": loaded.get(item["id"], "")}


def _pick_test_run(
    parts: list[dict[str, Any]], pairs: dict[str, list[dict[str, Any]]], loaded: dict[str, str]
) -> dict[str, Any] | None:
    """Cheapest-to-burn combo: easy material, already loaded, plain finish, most spools, and a match."""
    if not parts:
        return None

    def rank(i: dict[str, Any]) -> tuple[Any, ...]:
        fam = family(i)
        return (
            {"PLA": 0, "PETG": 1}.get(fam, 2),
            1 if _FILLED_RE.search(_text(i)) else 0,
            0 if i["id"] in loaded else 1,
            0 if str(i.get("subtype") or "").lower() in _PLAIN_SUBTYPES else 1,
            0 if pairs.get(i["id"]) else 1,
            -i["spools"],
            pairs[i["id"]][0]["color_distance"] if pairs.get(i["id"]) else 1,
            label(i).lower(),
        )

    part = min(parts, key=rank)
    options = pairs.get(part["id"]) or []
    support = options[0] if options else None
    why = [f"{part['spools']} spool{'s' if part['spools'] != 1 else ''} of {part['material']} in stock"]
    why.append(support["why"] if support else "No matching support interface in stock, so print it support-free")
    ready_now = part["id"] in loaded and bool(support and support["loaded_in"])
    if ready_now:
        why.insert(0, f"Both are loaded now ({loaded[part['id']]} and {support['loaded_in']})")
    return {"part": _brief(part, loaded), "support_interface": support, "ready_now": ready_now, "why": why}


def plan(items: list[dict[str, Any]], material: str = "", loaded: dict[str, str] | None = None) -> dict[str, Any]:
    """What can be printed right now, for design-time decisions (material, color, support strategy)."""
    items = _usable(items)
    loaded = loaded or {}
    pairs = pairings(items, loaded)
    parts = [i for i in items if i["id"] in pairs]
    if material:
        want = material.strip().lower()
        parts = [i for i in parts if want in {str(i.get("material") or "").lower(), family(i).lower()}]

    groups: dict[str, list[dict[str, Any]]] = {}
    for item in parts:
        groups.setdefault(item["material"], []).append(item)

    materials = []
    for name, members in sorted(groups.items(), key=lambda kv: (-sum(i["spools"] for i in kv[1]), kv[0])):
        kinds = {pairs[i["id"]][0]["kind"] for i in members if pairs[i["id"]]}
        support = "dedicated" if "dedicated" in kinds else "fallback" if kinds else "none"
        materials.append(
            {
                "material": name,
                "spools": sum(i["spools"] for i in members),
                "support_interface": support,
                "filaments": [
                    {**_brief(i, loaded), "support_options": pairs[i["id"]]} for i in sorted(members, key=color_sort_key)
                ],
            }
        )

    test_run = _pick_test_run(parts, pairs, loaded)
    if test_run is None:
        summary = f"No {material.strip()} in stock." if material.strip() else "No filament in stock."
    else:
        have = ", ".join(f"{m['material']} ({len(m['filaments'])})" for m in materials)
        summary = f"In stock: {have}. Test run: {test_run['part']['label']}"
        si = test_run["support_interface"]
        summary += f" with {si['label']} as support interface." if si else ", without a support interface."
        if test_run["ready_now"]:
            summary += f" Both are loaded now ({test_run['part']['loaded_in']} and {si['loaded_in']})."
    return {
        "summary": summary,
        "test_run": test_run,
        "materials": materials,
        "interface_settings": INTERFACE_SETTINGS,
        "printer": PRINTER,
    }
