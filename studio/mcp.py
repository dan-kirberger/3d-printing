"""MCP (Model Context Protocol) Streamable HTTP server for Studio.

Exposes Studio's catalog, filament inventory, live Bambu Lab printer/AMS telemetry, library share,
and draft 3D previews directly over JSON-RPC 2.0 at ``/mcp`` with zero extra runtime dependencies.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import shutil
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from studio import library

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-03-26"

SERVER_INSTRUCTIONS = (
    "Studio MCP server for Bambu Lab X2D parametric CAD models, owned filament inventory, "
    "live printer/AMS status, Studio library share files, and draft 3D previews."
)

# Safe read bounds for read_library_file
DEFAULT_TEXT_MAX_BYTES = 64 * 1024
MAX_TEXT_BYTES = 256 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024

_TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".csv",
    ".tsv",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".py",
    ".ini",
    ".cfg",
    ".log",
    ".svg",
    ".xml",
    ".html",
    ".css",
    ".js",
}

_PREVIEW_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class McpToolError(ValueError):
    """Domain or input error returned as an MCP tool error (`isError: true`)."""


class _JsonRpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


# ---------------------------------------------------------------------------
# Tool JSON Schemas
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_models",
        "description": (
            "List CAD models and projects in Studio's built catalog with dimensions, "
            "printability status (PASS/WARN/FAIL/ERROR), X2D fit, and simulation availability."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Filter models by project ID or title substring (case-insensitive).",
                },
                "status": {
                    "type": "string",
                    "enum": ["PASS", "WARN", "FAIL", "ERROR"],
                    "description": "Filter models by printability check status.",
                },
                "search": {
                    "type": "string",
                    "description": "Case-insensitive substring search across model name, summary, and path.",
                },
                "include_projects": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include parsed MODELS.md project groupings in the result.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "get_model_meta",
        "description": (
            "Get full metadata for a specific CAD model: dimensions, bounds, X2D single/dual nozzle fit, "
            "printability warnings/errors, parts, simulation results, assembly phases, and download URLs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Model stem name (e.g. 'desk_cable_clip' or 'llm_deck_assembly').",
                },
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "list_filaments",
        "description": (
            "Query Studio's owned filament inventory (filterable by material, brand, finish/subtype, "
            "in-stock, or currently loaded AMS spools), with optional X2D dual-nozzle pairing hints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "material": {
                    "type": "string",
                    "description": "Filter by material (e.g. 'PLA', 'PETG', 'TPU', 'Support').",
                },
                "brand": {
                    "type": "string",
                    "description": "Filter by brand substring (case-insensitive, e.g. 'Bambu Lab').",
                },
                "subtype": {
                    "type": "string",
                    "description": "Filter by finish/subtype substring (case-insensitive, e.g. 'Matte', 'HF').",
                },
                "in_stock_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "Return only filaments with spools > 0.",
                },
                "loaded_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "Return only filaments currently loaded in the printer AMS/external slots.",
                },
                "include_plan": {
                    "type": "boolean",
                    "default": False,
                    "description": "Include X2D dual-nozzle color & support-interface pairing recommendations.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "get_printer_status",
        "description": (
            "Get live Bambu Lab X2D printer status: connection state, print job progress/ETA/layer, "
            "dual-nozzle/bed/chamber temperatures, fans, HMS alerts, and loaded AMS/external spools "
            "cross-referenced against Studio's filament catalog."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "list_library",
        "description": (
            "Browse folders and files in the Studio library share (e.g. 'projects/<project>') "
            "without needing a local SMB mount."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "default": "",
                    "description": "Library-relative folder path (default '' for root).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "read_library_file",
        "description": (
            "Read a text note/CSV/JSON file or inspect image/binary metadata from the Studio library share "
            "with safe size limits. Set include_image_data=true to attach an image block for images <= 2 MB."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Library-relative file path (e.g. 'projects/studio/NOTES.md').",
                },
                "max_bytes": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_TEXT_BYTES,
                    "default": DEFAULT_TEXT_MAX_BYTES,
                    "description": f"Maximum bytes to read for text files (default {DEFAULT_TEXT_MAX_BYTES}, max {MAX_TEXT_BYTES}).",
                },
                "include_image_data": {
                    "type": "boolean",
                    "default": False,
                    "description": "For image files up to 2 MB, include base64 MCP image content for visual inspection.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "list_previews",
        "description": (
            "List active draft 3D previews in Studio (STUDIO_DATA/previews/), returning metadata, "
            "status, metrics, and viewer routes. Returns an empty list if no draft previews exist."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {
                    "type": "string",
                    "description": "Optional case-insensitive substring filter on preview project.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "delete_preview",
        "description": "Delete a draft 3D preview by slug from STUDIO_DATA/previews/<slug>.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {
                    "type": "string",
                    "description": "Draft preview slug identifier (letters, digits, '.', '_', '-').",
                },
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _read_json_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _load_catalog(app: FastAPI) -> dict[str, Any]:
    path = app.state.settings.out / "catalog.json"
    data = _read_json_file(path)
    if data is None:
        return {"models": [], "projects": [], "commit": None, "built_at": None}
    return data


def _require_library_root(app: FastAPI) -> Path:
    root = app.state.settings.library
    if root is None or not root.is_dir():
        raise McpToolError("No library share is mounted (STUDIO_LIBRARY is not configured).")
    return root


def _opt_str(args: dict[str, Any], key: str) -> str:
    val = args.get(key)
    if val is None:
        return ""
    if not isinstance(val, str):
        raise McpToolError(f"Parameter '{key}' must be a string.")
    return val.strip()


def _opt_bool(args: dict[str, Any], key: str, default: bool = False) -> bool:
    val = args.get(key)
    if val is None:
        return default
    if not isinstance(val, bool):
        raise McpToolError(f"Parameter '{key}' must be a boolean.")
    return val


def _opt_int(args: dict[str, Any], key: str, default: int, *, lo: int, hi: int) -> int:
    val = args.get(key)
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise McpToolError(f"Parameter '{key}' must be an integer.")
    if val < lo or val > hi:
        raise McpToolError(f"Parameter '{key}' must be between {lo} and {hi}.")
    return val


def _model_projects_map(projects: list[dict[str, Any]]) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for proj in projects:
        pid = str(proj.get("id") or "")
        for stem in proj.get("models") or []:
            mapping.setdefault(str(stem), []).append(pid)
    return mapping


def _validate_preview_slug(slug: str) -> str:
    cleaned = slug.strip()
    if not cleaned or not _PREVIEW_SLUG_RE.fullmatch(cleaned) or ".." in cleaned:
        raise McpToolError(
            "Invalid preview slug. Use 1-128 characters starting with a letter or digit "
            "(letters, digits, '.', '_', '-')."
        )
    return cleaned


def _iso_mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")


def _scan_previews_dir(previews_dir: Path) -> list[dict[str, Any]]:
    if not previews_dir.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for child in previews_dir.iterdir():
        if child.name.startswith(".") or not child.is_dir():
            continue
        if not _PREVIEW_SLUG_RE.fullmatch(child.name):
            continue
        slug = child.name
        preview_meta = _read_json_file(child / "preview.json") or {}
        model_meta = _read_json_file(child / "meta.json") or {}
        files = sorted(f.name for f in child.iterdir() if f.is_file() and not f.name.startswith("."))
        metrics = model_meta.get("metrics") if isinstance(model_meta.get("metrics"), dict) else None
        created_at = preview_meta.get("created_at") or _iso_mtime(child)
        entry: dict[str, Any] = {
            "slug": slug,
            "title": preview_meta.get("title") or model_meta.get("name") or slug,
            "project": preview_meta.get("project") or "",
            "branch": preview_meta.get("branch") or "",
            "pr": preview_meta.get("pr"),
            "notes": preview_meta.get("notes") or "",
            "created_by": preview_meta.get("created_by") or "",
            "created_at": created_at,
            "expires_at": preview_meta.get("expires_at"),
            "status": model_meta.get("status") or preview_meta.get("status"),
            "is_assembly": bool(model_meta.get("is_assembly", False)),
            "extents_mm": metrics.get("extents_mm") if metrics else None,
            "warnings_count": len(model_meta.get("warnings") or []),
            "errors_count": len(model_meta.get("errors") or []),
            "files": files,
            "viewer_route": f"#/preview/{slug}",
            "bundle_url": f"/preview-bundle/{slug}/",
        }
        entries.append(entry)
    entries.sort(key=lambda e: str(e.get("created_at") or ""), reverse=True)
    return entries


# ---------------------------------------------------------------------------
# Tool handlers -> return (payload_dict, extra_content_blocks)
# ---------------------------------------------------------------------------


def _tool_list_models(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    catalog = _load_catalog(app)
    all_models = catalog.get("models") or []
    projects = catalog.get("projects") or []
    model_to_projects = _model_projects_map(projects)

    project_filter = _opt_str(args, "project").lower()
    status_filter = _opt_str(args, "status").upper()
    search_filter = _opt_str(args, "search").lower()
    include_projects = _opt_bool(args, "include_projects", True)

    if status_filter and status_filter not in {"PASS", "WARN", "FAIL", "ERROR"}:
        raise McpToolError("Parameter 'status' must be one of: PASS, WARN, FAIL, ERROR.")

    allowed_stems: set[str] | None = None
    filtered_projects = projects
    if project_filter:
        matched_projects = [
            p
            for p in projects
            if project_filter in str(p.get("id") or "").lower()
            or project_filter in str(p.get("title") or "").lower()
        ]
        filtered_projects = matched_projects
        allowed_stems = {str(s) for p in matched_projects for s in (p.get("models") or [])}

    summaries: list[dict[str, Any]] = []
    for m in all_models:
        name = str(m.get("name") or "")
        if allowed_stems is not None and name not in allowed_stems:
            continue
        m_status = str(m.get("status") or "").upper()
        if status_filter and m_status != status_filter:
            continue
        if search_filter:
            haystack = f"{name} {m.get('summary') or ''} {m.get('path') or ''}".lower()
            if search_filter not in haystack:
                continue
        metrics = m.get("metrics") if isinstance(m.get("metrics"), dict) else {}
        summaries.append(
            {
                "name": name,
                "path": m.get("path") or "",
                "summary": m.get("summary") or "",
                "status": m_status,
                "is_assembly": bool(m.get("is_assembly", False)),
                "errors_count": len(m.get("errors") or []),
                "warnings_count": len(m.get("warnings") or []),
                "extents_mm": metrics.get("extents_mm"),
                "est_pla_grams_typical": metrics.get("est_pla_grams_typical"),
                "fits_x2d_single_nozzle": metrics.get("fits_x2d_single_nozzle"),
                "fits_x2d_dual_nozzle": metrics.get("fits_x2d_dual_nozzle"),
                "has_simulation": m.get("simulation") is not None,
                "projects": model_to_projects.get(name, []),
                "viewer_route": f"#/model/{name}",
            }
        )

    result: dict[str, Any] = {
        "commit": catalog.get("commit"),
        "built_at": catalog.get("built_at"),
        "total_models": len(all_models),
        "returned_models": len(summaries),
        "models": summaries,
    }
    if include_projects:
        result["projects"] = filtered_projects
    return result, []


def _tool_get_model_meta(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw_name = _opt_str(args, "name")
    if not raw_name:
        raise McpToolError("Parameter 'name' is required.")
    stem = raw_name.replace("\\", "/")
    if stem.startswith("models/"):
        stem = stem[len("models/") :]
    if stem.endswith(".py"):
        stem = stem[:-3]

    catalog = _load_catalog(app)
    models = catalog.get("models") or []
    projects = catalog.get("projects") or []
    match = next((m for m in models if m.get("name") == stem), None)
    if match is None:
        raise McpToolError(f"Model {stem!r} not found in Studio catalog ({len(models)} built models).")

    base = str(match.get("base") or "")
    files = match.get("files") if isinstance(match.get("files"), dict) else {}
    download_urls = {kind: f"/bundle/{base}{fname}" for kind, fname in files.items()} if base else {}

    assembly_summary = None
    if base and files.get("assembly"):
        asm_path = app.state.settings.out / base / str(files["assembly"])
        asm_data = _read_json_file(asm_path)
        if asm_data is not None:
            phases = asm_data.get("phases") if isinstance(asm_data.get("phases"), list) else []
            cables = asm_data.get("cables") if isinstance(asm_data.get("cables"), list) else []
            assembly_summary = {
                "phase_count": len(phases),
                "phases": [
                    {
                        "label": ph.get("label") or "",
                        "carrier_ids": ph.get("carrier_ids") or [],
                        "part_ids": ph.get("part_ids") or [],
                        "expect_detent": bool(ph.get("expect_detent", False)),
                    }
                    for ph in phases
                    if isinstance(ph, dict)
                ],
                "cable_count": len(cables),
            }

    model_projects = _model_projects_map(projects).get(stem, [])
    result = {
        "name": match.get("name"),
        "path": match.get("path"),
        "summary": match.get("summary") or "",
        "status": match.get("status"),
        "is_assembly": bool(match.get("is_assembly", False)),
        "projects": model_projects,
        "errors": match.get("errors") or [],
        "warnings": match.get("warnings") or [],
        "metrics": match.get("metrics"),
        "parts": match.get("parts") or [],
        "simulation": match.get("simulation"),
        "assembly_summary": assembly_summary,
        "files": files,
        "download_urls": download_urls,
        "last_change": match.get("last_change"),
        "timing_s": match.get("timing_s"),
        "viewer_route": f"#/model/{stem}",
    }
    return result, []


def _tool_list_filaments(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    material_filter = _opt_str(args, "material")
    brand_filter = _opt_str(args, "brand").lower()
    subtype_filter = _opt_str(args, "subtype").lower()
    in_stock_only = _opt_bool(args, "in_stock_only", False)
    loaded_only = _opt_bool(args, "loaded_only", False)
    include_plan = _opt_bool(args, "include_plan", False)

    loaded = app.state.printer.loaded_filaments()
    payload = app.state.filaments.list_payload(loaded)
    all_items = payload.get("items") or []

    mat_low = material_filter.lower()
    filtered: list[dict[str, Any]] = []
    for item in all_items:
        if in_stock_only and (item.get("spools") or 0) <= 0:
            continue
        item_loaded = loaded.get(item.get("id") or "", [])
        if loaded_only and not item_loaded:
            continue
        if mat_low:
            item_mat = str(item.get("material") or "").lower()
            if item_mat != mat_low and not item_mat.startswith(mat_low):
                continue
        if brand_filter and brand_filter not in str(item.get("brand") or "").lower():
            continue
        if subtype_filter and subtype_filter not in str(item.get("subtype") or "").lower():
            continue
        filtered.append({**item, "loaded_slots": item_loaded})

    result: dict[str, Any] = {
        "count": len(filtered),
        "total_count": len(all_items),
        "storage": payload.get("storage"),
        "updated_at": payload.get("updated_at"),
        "facets": payload.get("facets"),
        "items": filtered,
    }
    if include_plan:
        result["plan"] = app.state.filaments.plan_payload(material_filter, loaded)
    return result, []


def _tool_get_printer_status(app: FastAPI, _args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return app.state.printer.snapshot(), []


def _tool_list_library(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root = _require_library_root(app)
    rel = _opt_str(args, "path")
    try:
        data = library.listing(root, rel)
    except library.LibraryError as exc:
        raise McpToolError(str(exc)) from exc

    entries = []
    for entry in data.get("entries") or []:
        enriched = dict(entry)
        if not enriched.get("dir"):
            enriched["url"] = f"/library/{enriched['path']}"
        entries.append(enriched)
    return {"path": data.get("path", ""), "count": len(entries), "entries": entries}, []


def _tool_read_library_file(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root = _require_library_root(app)
    rel = _opt_str(args, "path")
    if not rel:
        raise McpToolError("Parameter 'path' is required.")
    max_bytes = _opt_int(args, "max_bytes", DEFAULT_TEXT_MAX_BYTES, lo=1, hi=MAX_TEXT_BYTES)
    include_image_data = _opt_bool(args, "include_image_data", False)

    try:
        target = library.resolve(root, rel)
    except library.LibraryError as exc:
        raise McpToolError(str(exc)) from exc

    if not target.exists():
        raise McpToolError(f"Library file not found: {rel!r}.")
    if not target.is_file():
        raise McpToolError(f"Library path is a folder, not a file: {rel!r}. Use list_library instead.")

    st = target.stat()
    rel_clean = library.rel_of(root, target)
    kind = library.kind_of(target.name)
    ext = target.suffix.lower()
    mime_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"

    meta: dict[str, Any] = {
        "path": rel_clean,
        "name": target.name,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "kind": kind,
        "mime_type": mime_type,
        "viewable": ext in library.VIEWABLE,
        "url": f"/library/{rel_clean}",
    }

    extra_blocks: list[dict[str, Any]] = []

    is_text = ext in _TEXT_EXTENSIONS or mime_type.startswith("text/")
    if is_text:
        with open(target, "rb") as fh:
            chunk = fh.read(max_bytes + 1)
        truncated = len(chunk) > max_bytes
        raw = chunk[:max_bytes]
        meta["is_binary"] = False
        meta["bytes_read"] = len(raw)
        meta["truncated"] = truncated
        meta["content"] = raw.decode("utf-8", errors="replace")
        return meta, extra_blocks

    meta["is_binary"] = True
    if kind == "image":
        image_info: dict[str, Any] = {}
        try:
            from PIL import Image

            with Image.open(target) as img:
                image_info = {
                    "width": img.width,
                    "height": img.height,
                    "format": img.format or "",
                    "mode": img.mode,
                }
        except Exception:
            image_info = {}
        meta["image"] = image_info
        if include_image_data:
            if st.st_size <= MAX_IMAGE_BYTES:
                encoded = base64.b64encode(target.read_bytes()).decode("ascii")
                extra_blocks.append({"type": "image", "data": encoded, "mimeType": mime_type})
                meta["image_included"] = True
            else:
                meta["image_included"] = False
                meta["image_skip_reason"] = (
                    f"Image is {st.st_size} bytes, exceeding the {MAX_IMAGE_BYTES}-byte MCP image limit."
                )
        else:
            meta["image_included"] = False
        return meta, extra_blocks

    meta["note"] = "Binary file; metadata returned without inline content."
    return meta, extra_blocks


def _summarize_store_preview(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize a PreviewStore record into a compact MCP preview summary."""
    slug = str(record.get("slug") or "")
    model_meta = record.get("meta") if isinstance(record.get("meta"), dict) else {}
    metrics = model_meta.get("metrics") if isinstance(model_meta.get("metrics"), dict) else None
    raw_files = model_meta.get("files") if isinstance(model_meta.get("files"), dict) else {}
    return {
        "slug": slug,
        "title": record.get("title") or model_meta.get("name") or slug,
        "project": record.get("project") or "",
        "branch": record.get("branch") or "",
        "pr": record.get("pr"),
        "notes": record.get("notes") or "",
        "created_by": record.get("created_by") or "",
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
        "expires_at": record.get("expires_at"),
        "status": model_meta.get("status") or record.get("status"),
        "is_assembly": bool(model_meta.get("is_assembly", False)),
        "extents_mm": metrics.get("extents_mm") if metrics else None,
        "warnings_count": len(model_meta.get("warnings") or []),
        "errors_count": len(model_meta.get("errors") or []),
        "files": sorted(str(v) for v in raw_files.values()) if raw_files else record.get("files") or [],
        "viewer_route": record.get("viewer_url") or record.get("viewer_route") or f"#/preview/{slug}",
        "bundle_url": record.get("bundle_base") or record.get("bundle_url") or f"/preview-bundle/{slug}/",
    }


def _tool_list_previews(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    project_filter = _opt_str(args, "project").lower()

    store = getattr(app.state, "previews", None)
    if store is not None and callable(getattr(store, "list_previews", None)):
        raw = store.list_previews()
        raw_list = list(raw.get("previews", raw) if isinstance(raw, dict) else raw)
        previews = [_summarize_store_preview(item) for item in raw_list if isinstance(item, dict)]
    else:
        previews = _scan_previews_dir(app.state.settings.data / "previews")

    if project_filter:
        previews = [p for p in previews if project_filter in str(p.get("project") or "").lower()]

    return {"count": len(previews), "previews": previews}, []


def _tool_delete_preview(app: FastAPI, args: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    slug = _validate_preview_slug(_opt_str(args, "slug"))

    store = getattr(app.state, "previews", None)
    delete_fn = getattr(store, "delete_preview", None) or getattr(store, "delete", None)
    if store is not None and callable(delete_fn):
        try:
            deleted = delete_fn(slug)
        except ValueError as exc:
            raise McpToolError(str(exc)) from exc
        if not deleted:
            raise McpToolError(f"Draft preview {slug!r} not found.")
        return {"deleted": slug, "removed": True}, []

    previews_dir = (app.state.settings.data / "previews").resolve()
    target = (previews_dir / slug).resolve()
    if previews_dir not in target.parents or not target.is_dir():
        raise McpToolError(f"Draft preview {slug!r} not found.")
    shutil.rmtree(target)
    return {"deleted": slug, "removed": True}, []


ToolHandler = Callable[[FastAPI, dict[str, Any]], tuple[dict[str, Any], list[dict[str, Any]]]]

_TOOL_HANDLERS: dict[str, ToolHandler] = {
    "list_models": _tool_list_models,
    "get_model_meta": _tool_get_model_meta,
    "list_filaments": _tool_list_filaments,
    "get_printer_status": _tool_get_printer_status,
    "list_library": _tool_list_library,
    "read_library_file": _tool_read_library_file,
    "list_previews": _tool_list_previews,
    "delete_preview": _tool_delete_preview,
}


# ---------------------------------------------------------------------------
# JSON-RPC 2.0 / MCP dispatcher
# ---------------------------------------------------------------------------


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _dispatch_message(app: FastAPI, msg: Any) -> dict[str, Any] | None:
    if not isinstance(msg, dict):
        return _rpc_error(None, -32600, "Invalid Request: expected JSON object.")

    is_notification = "id" not in msg
    req_id = msg.get("id")

    if msg.get("jsonrpc") != "2.0":
        return None if is_notification else _rpc_error(req_id, -32600, "Invalid Request: jsonrpc must be '2.0'.")

    method = msg.get("method")
    if not isinstance(method, str) or not method:
        return None if is_notification else _rpc_error(req_id, -32600, "Invalid Request: missing method.")

    params = msg.get("params")
    if params is not None and not isinstance(params, dict):
        return None if is_notification else _rpc_error(req_id, -32602, "Invalid params: expected object.")
    params = params or {}

    # Notifications produce no response body (caller returns 202 Accepted).
    if is_notification or method.startswith("notifications/"):
        return None

    try:
        if method == "initialize":
            client_version = params.get("protocolVersion")
            negotiated = (
                client_version if client_version in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
            )
            return _rpc_result(
                req_id,
                {
                    "protocolVersion": negotiated,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "studio", "version": app.state.settings.version},
                    "instructions": SERVER_INSTRUCTIONS,
                },
            )

        if method == "ping":
            return _rpc_result(req_id, {})

        if method == "tools/list":
            return _rpc_result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            tool_name = params.get("name")
            if not isinstance(tool_name, str) or not tool_name:
                raise _JsonRpcError(-32602, "Invalid params: 'name' must be a non-empty string.")
            handler = _TOOL_HANDLERS.get(tool_name)
            if handler is None:
                raise _JsonRpcError(-32602, f"Unknown tool: {tool_name}")

            tool_args = params.get("arguments")
            if tool_args is None:
                tool_args = {}
            elif not isinstance(tool_args, dict):
                raise _JsonRpcError(-32602, "Invalid params: 'arguments' must be an object.")

            try:
                payload, extra_blocks = handler(app, tool_args)
            except McpToolError as exc:
                return _rpc_result(
                    req_id,
                    {"content": [{"type": "text", "text": str(exc)}], "isError": True},
                )

            blocks: list[dict[str, Any]] = [
                {"type": "text", "text": json.dumps(payload, indent=2)},
                *extra_blocks,
            ]
            return _rpc_result(req_id, {"content": blocks, "isError": False})

        raise _JsonRpcError(-32601, f"Method not found: {method}")
    except _JsonRpcError as exc:
        return _rpc_error(req_id, exc.code, exc.message, exc.data)
    except Exception as exc:  # pragma: no cover - defensive guard
        return _rpc_error(req_id, -32603, f"Internal error: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# FastAPI router / mount
# ---------------------------------------------------------------------------


def create_router(app: FastAPI) -> APIRouter:
    """Create the FastAPI router exposing Studio's Streamable HTTP MCP endpoint at ``/mcp``."""
    router = APIRouter()

    @router.post("/mcp", include_in_schema=False)
    async def mcp_post(request: Request) -> Response:
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse(
                _rpc_error(None, -32700, "Parse error: invalid JSON body."),
                status_code=400,
                headers={"Cache-Control": "no-cache"},
            )

        if isinstance(body, list):
            if not body:
                return JSONResponse(
                    _rpc_error(None, -32600, "Invalid Request: empty JSON-RPC batch."),
                    status_code=400,
                    headers={"Cache-Control": "no-cache"},
                )
            responses = [resp for msg in body if (resp := _dispatch_message(app, msg)) is not None]
            if not responses:
                return Response(status_code=202, headers={"Cache-Control": "no-cache"})
            return JSONResponse(responses, headers={"Cache-Control": "no-cache"})

        resp = _dispatch_message(app, body)
        if resp is None:
            return Response(status_code=202, headers={"Cache-Control": "no-cache"})
        return JSONResponse(resp, headers={"Cache-Control": "no-cache"})

    @router.get("/mcp", include_in_schema=False)
    def mcp_get() -> Response:
        # Stateless Streamable HTTP server: 405 signals no unsolicited SSE stream (per MCP spec).
        return Response(status_code=405, headers={"Allow": "POST, DELETE"})

    @router.delete("/mcp", include_in_schema=False)
    def mcp_delete() -> Response:
        return Response(status_code=204)

    return router


def mount_mcp(app: FastAPI) -> None:
    """Mount Studio's ``/mcp`` Streamable HTTP endpoint onto a FastAPI app."""
    app.include_router(create_router(app))
