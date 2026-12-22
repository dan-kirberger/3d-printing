"""Draft model previews: upload, list, TTL cleanup, delete, and asset serving.

Allows agents and local CAD sessions to upload a zipped model bundle produced by
`tools/studio_export.py` and inspect it in the full Studio 3D viewer at
`#/preview/<slug>` before committing or merging to `main`.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import stat
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")

DEFAULT_TTL_HOURS = 168.0  # 7 days
MAX_TTL_HOURS = 24.0 * 365.0  # 1 year
MAX_ZIP_BYTES = 100 * 1024 * 1024  # 100 MiB compressed upload
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # 200 MiB extracted bundle
MAX_BUNDLE_FILES = 20
CHUNK_SIZE = 1024 * 1024

ALLOWED_JSON_FILES = frozenset({"meta.json", "assembly.json"})
ALLOWED_EXTENSIONS = frozenset({".glb", ".png", ".step", ".3mf", ".stl"})
REQUIRED_FILES = frozenset({"model.glb", "meta.json"})
PREVIEW_META_FILE = "preview.json"

CONTENT_TYPES = {
    ".glb": "model/gltf-binary",
    ".json": "application/json",
    ".png": "image/png",
    ".step": "application/step",
    ".3mf": "model/3mf",
    ".stl": "model/stl",
}


class PreviewError(ValueError):
    """Validation or storage error raised by PreviewStore."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_slug(slug: str) -> str:
    """Validate a draft preview slug (lowercase alnum, `-`, `_`, 1..64 chars)."""
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
        raise PreviewError(
            "Invalid preview slug: use 1–64 lowercase letters, digits, '-' or '_', "
            "starting with a letter or digit."
        )
    return slug


def normalize_slug(raw: str) -> str:
    """Turn a model stem or arbitrary label into a valid preview slug."""
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", (raw or "").strip().lower()).strip("-_")
    cleaned = cleaned[:64].rstrip("-_")
    if not cleaned or not SLUG_RE.fullmatch(cleaned):
        raise PreviewError(f"Cannot normalize {raw!r} into a valid preview slug.")
    return cleaned


def _validate_member_name(name: str) -> str:
    """Ensure a zip member is a plain, allowed flat filename with zero path traversal."""
    if not name or "\x00" in name:
        raise PreviewError("Zip contains an invalid empty or null filename.")
    if "\\" in name or name.startswith("/") or ":" in name:
        raise PreviewError(f"Zip entry {name!r} uses a disallowed path format.")
    p = PurePosixPath(name)
    if p.is_absolute() or len(p.parts) != 1 or p.parts[0] in {".", ".."}:
        raise PreviewError(f"Zip entry {name!r} must be a plain filename at the archive root.")
    fname = p.parts[0]
    if fname == PREVIEW_META_FILE:
        raise PreviewError(f"Zip entry {fname!r} is reserved for server metadata.")
    if not SAFE_FILENAME_RE.fullmatch(fname):
        raise PreviewError(f"Zip entry {fname!r} contains disallowed characters.")
    ext = p.suffix.lower()
    if ext == ".json":
        if fname not in ALLOWED_JSON_FILES:
            raise PreviewError(f"Unsupported JSON file {fname!r} in preview bundle.")
    elif ext not in ALLOWED_EXTENSIONS:
        raise PreviewError(f"Unsupported file type {fname!r} in preview bundle.")
    return fname


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return stat.S_ISLNK(mode)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _parse_ttl_hours(raw: Any) -> float | None:
    if raw is None or raw == "":
        return DEFAULT_TTL_HOURS
    try:
        val = float(raw)
    except (TypeError, ValueError) as exc:
        raise PreviewError("ttl_hours must be a number.") from exc
    if val < 0:
        raise PreviewError("ttl_hours must be >= 0 (use 0 for no expiry).")
    if val > MAX_TTL_HOURS:
        raise PreviewError(f"ttl_hours cannot exceed {int(MAX_TTL_HOURS)} hours.")
    if val == 0:
        return None
    return val


def _clean_text(value: Any, max_len: int) -> str:
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


class PreviewStore:
    """Thread-safe atomic storage for draft model preview bundles under `STUDIO_DATA/previews/`."""

    def __init__(
        self,
        root: Path,
        *,
        max_zip_bytes: int = MAX_ZIP_BYTES,
        max_uncompressed_bytes: int = MAX_UNCOMPRESSED_BYTES,
        max_files: int = MAX_BUNDLE_FILES,
    ) -> None:
        self.root = root.resolve()
        self.max_zip_bytes = max_zip_bytes
        self.max_uncompressed_bytes = max_uncompressed_bytes
        self.max_files = max_files
        self._lock = threading.RLock()

    def _slug_dir(self, slug: str) -> Path:
        slug = validate_slug(slug)
        target = (self.root / slug).resolve()
        if target.parent != self.root:
            raise PreviewError("Invalid preview path.")
        return target

    def _read_record(self, slug_dir: Path) -> dict[str, Any] | None:
        pmeta_path = slug_dir / PREVIEW_META_FILE
        mmeta_path = slug_dir / "meta.json"
        if not pmeta_path.is_file() or not mmeta_path.is_file():
            return None
        try:
            pmeta = json.loads(pmeta_path.read_text("utf-8"))
            mmeta = json.loads(mmeta_path.read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(pmeta, dict) or not isinstance(mmeta, dict):
            return None
        record = dict(pmeta)
        record["meta"] = mmeta
        return record

    def _is_expired(self, record: dict[str, Any], now: datetime) -> bool:
        exp = _parse_iso(record.get("expires_at"))
        return exp is not None and exp <= now

    def prune_expired(self, now: datetime | None = None) -> list[str]:
        """Remove any draft previews whose TTL has elapsed. Returns pruned slugs."""
        now = now or datetime.now(timezone.utc)
        pruned: list[str] = []
        with self._lock:
            if not self.root.is_dir():
                return pruned
            for child in list(self.root.iterdir()):
                if not child.is_dir() or child.name.startswith("."):
                    continue
                rec = self._read_record(child)
                if rec is not None and self._is_expired(rec, now):
                    shutil.rmtree(child, ignore_errors=True)
                    pruned.append(child.name)
        return pruned

    def list_previews(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """List all active (non-expired) draft previews, newest first."""
        now = now or datetime.now(timezone.utc)
        with self._lock:
            self.prune_expired(now=now)
            if not self.root.is_dir():
                return []
            items: list[dict[str, Any]] = []
            for child in self.root.iterdir():
                if not child.is_dir() or child.name.startswith("."):
                    continue
                if not SLUG_RE.fullmatch(child.name):
                    continue
                rec = self._read_record(child)
                if rec is not None:
                    items.append(rec)
        items.sort(key=lambda r: r.get("updated_at") or r.get("created_at") or "", reverse=True)
        return items

    def get_preview(self, slug: str, now: datetime | None = None) -> dict[str, Any] | None:
        """Return a single active draft preview record, or None if missing/expired."""
        now = now or datetime.now(timezone.utc)
        slug_dir = self._slug_dir(slug)
        with self._lock:
            if not slug_dir.is_dir():
                return None
            rec = self._read_record(slug_dir)
            if rec is None:
                return None
            if self._is_expired(rec, now):
                shutil.rmtree(slug_dir, ignore_errors=True)
                return None
            return rec

    def resolve_asset(self, slug: str, filename: str, now: datetime | None = None) -> Path | None:
        """Resolve a bundle asset file for an active preview, blocking traversal and server metadata."""
        now = now or datetime.now(timezone.utc)
        slug = validate_slug(slug)
        clean = (filename or "").strip()
        if not clean or "/" in clean or "\\" in clean or clean in {".", ".."} or clean == PREVIEW_META_FILE:
            raise PreviewError("Invalid bundle asset filename.")
        if not SAFE_FILENAME_RE.fullmatch(clean):
            raise PreviewError("Invalid bundle asset filename.")
        ext = PurePosixPath(clean).suffix.lower()
        if ext == ".json":
            if clean not in ALLOWED_JSON_FILES:
                return None
        elif ext not in ALLOWED_EXTENSIONS:
            return None

        slug_dir = self._slug_dir(slug)
        with self._lock:
            if not slug_dir.is_dir():
                return None
            rec = self._read_record(slug_dir)
            if rec is None:
                return None
            if self._is_expired(rec, now):
                shutil.rmtree(slug_dir, ignore_errors=True)
                return None
            target = (slug_dir / clean).resolve()
            if target.parent != slug_dir or not target.is_file():
                return None
            return target

    def save_zip_bundle(
        self,
        slug: str,
        zip_path: Path,
        metadata: dict[str, Any] | None = None,
        *,
        now: datetime | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Validate, extract, and atomically install a zipped bundle for `slug`.

        Returns `(record, created)` where `created` is True for a new slug and False when replacing.
        """
        slug = validate_slug(slug)
        now = now or datetime.now(timezone.utc)
        metadata = metadata or {}

        try:
            zip_size = zip_path.stat().st_size
        except OSError as exc:
            raise PreviewError("Uploaded bundle could not be read.") from exc
        if zip_size > self.max_zip_bytes:
            raise PreviewError(
                f"Preview archive exceeds limit ({self.max_zip_bytes // (1024 * 1024)} MB).",
                status_code=413,
            )

        ttl_hours = _parse_ttl_hours(metadata.get("ttl_hours"))

        self.root.mkdir(parents=True, exist_ok=True)
        staging_dir = self.root / f".staging-{slug}-{uuid.uuid4().hex}"
        staging_dir.mkdir(parents=True, exist_ok=False)

        try:
            extracted_files, total_bytes = self._extract_and_validate_zip(zip_path, staging_dir)
            missing = sorted(REQUIRED_FILES - extracted_files)
            if missing:
                raise PreviewError(f"Preview bundle is missing required file(s): {', '.join(missing)}.")

            meta = self._load_json_dict(staging_dir / "meta.json", "meta.json")
            if "assembly.json" in extracted_files:
                self._load_json_dict(staging_dir / "assembly.json", "assembly.json")

            # Ensure meta.files only exposes files actually present in this bundle.
            raw_files = meta.get("files") if isinstance(meta.get("files"), dict) else {}
            clean_files: dict[str, str] = {}
            for kind, fname in raw_files.items():
                if isinstance(kind, str) and isinstance(fname, str) and fname in extracted_files:
                    clean_files[kind] = fname
            clean_files.setdefault("glb", "model.glb")
            if "thumb.png" in extracted_files:
                clean_files.setdefault("thumb", "thumb.png")
            if "assembly.json" in extracted_files:
                clean_files.setdefault("assembly", "assembly.json")
            meta["files"] = clean_files
            _write_json(staging_dir / "meta.json", meta)

            now_iso = now.isoformat(timespec="seconds")
            expires_iso = (
                (now + timedelta(hours=ttl_hours)).isoformat(timespec="seconds")
                if ttl_hours is not None
                else None
            )

            target_dir = self._slug_dir(slug)
            with self._lock:
                existing = self._read_record(target_dir) if target_dir.is_dir() else None
                created = existing is None
                created_at = existing.get("created_at", now_iso) if existing else now_iso

                title = _clean_text(metadata.get("title"), 120) or _clean_text(meta.get("name"), 120) or slug
                preview_meta = {
                    "slug": slug,
                    "title": title,
                    "project": _clean_text(metadata.get("project"), 120),
                    "branch": _clean_text(metadata.get("branch"), 120),
                    "pr": _clean_text(metadata.get("pr"), 120),
                    "notes": _clean_text(metadata.get("notes"), 2000),
                    "created_by": _clean_text(metadata.get("created_by"), 120),
                    "created_at": created_at,
                    "updated_at": now_iso,
                    "ttl_hours": ttl_hours,
                    "expires_at": expires_iso,
                    "viewer_url": f"#/preview/{slug}",
                    "bundle_base": f"/preview-bundle/{slug}/",
                    "size_bytes": total_bytes,
                }
                _write_json(staging_dir / PREVIEW_META_FILE, preview_meta)

                self._atomic_swap(staging_dir, target_dir)

            record = dict(preview_meta)
            record["meta"] = meta
            return record, created
        finally:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)

    def _extract_and_validate_zip(self, zip_path: Path, dest_dir: Path) -> tuple[set[str], int]:
        try:
            zf_ctx = zipfile.ZipFile(zip_path, "r")
        except (zipfile.BadZipFile, OSError) as exc:
            raise PreviewError("Uploaded file is not a valid ZIP archive.") from exc

        extracted: set[str] = set()
        total_bytes = 0
        with zf_ctx as zf:
            infos = zf.infolist()
            if not infos:
                raise PreviewError("Preview archive is empty.")
            file_count = 0
            for info in infos:
                if info.is_dir():
                    raise PreviewError(
                        f"Zip archive must contain flat bundle files only (found directory {info.filename!r})."
                    )
                if _is_symlink(info):
                    raise PreviewError(f"Zip archive may not contain symlinks ({info.filename!r}).")
                fname = _validate_member_name(info.filename)
                if fname in extracted:
                    raise PreviewError(f"Duplicate file {fname!r} in preview archive.")
                file_count += 1
                if file_count > self.max_files:
                    raise PreviewError(f"Preview archive contains too many files (max {self.max_files}).")
                if info.file_size > self.max_uncompressed_bytes:
                    raise PreviewError(
                        f"Extracted bundle exceeds size limit ({self.max_uncompressed_bytes // (1024 * 1024)} MB).",
                        status_code=413,
                    )
                out_path = (dest_dir / fname).resolve()
                if out_path.parent != dest_dir.resolve():
                    raise PreviewError(f"Unsafe zip entry {info.filename!r}.")

                with zf.open(info, "r") as src, open(out_path, "wb") as dst:
                    while True:
                        chunk = src.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > self.max_uncompressed_bytes:
                            raise PreviewError(
                                "Extracted bundle exceeds size limit "
                                f"({self.max_uncompressed_bytes // (1024 * 1024)} MB).",
                                status_code=413,
                            )
                        dst.write(chunk)
                extracted.add(fname)
        return extracted, total_bytes

    def _load_json_dict(self, path: Path, label: str) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as exc:
            raise PreviewError(f"{label} is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise PreviewError(f"{label} must be a JSON object.")
        return data

    def _atomic_swap(self, staging_dir: Path, target_dir: Path) -> None:
        backup_dir: Path | None = None
        if target_dir.exists():
            backup_dir = self.root / f".old-{target_dir.name}-{uuid.uuid4().hex}"
            os.replace(target_dir, backup_dir)
        try:
            os.replace(staging_dir, target_dir)
        except OSError:
            if backup_dir is not None and backup_dir.exists() and not target_dir.exists():
                os.replace(backup_dir, target_dir)
            raise
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

    def delete_preview(self, slug: str) -> bool:
        """Delete a draft preview by slug. Returns True if it existed."""
        slug_dir = self._slug_dir(slug)
        with self._lock:
            if not slug_dir.is_dir():
                return False
            shutil.rmtree(slug_dir)
            return True


def make_router(
    store: PreviewStore,
    who_fn: Callable[[Request], dict[str, str]],
) -> APIRouter:
    """Create the FastAPI router for draft preview CRUD and bundle asset serving."""
    router = APIRouter()

    @router.get("/api/previews")
    def previews_list() -> JSONResponse:
        items = store.list_previews()
        return JSONResponse({"previews": items}, headers={"Cache-Control": "no-cache"})

    @router.get("/api/previews/{slug}")
    def previews_get(slug: str) -> JSONResponse:
        try:
            item = store.get_preview(slug)
        except PreviewError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        if item is None:
            raise HTTPException(404, "No such draft preview.")
        return JSONResponse(item, headers={"Cache-Control": "no-cache"})

    @router.post("/api/previews/{slug}")
    async def previews_upload(slug: str, request: Request) -> JSONResponse:
        try:
            slug = validate_slug(slug)
        except PreviewError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc

        ctype = (request.headers.get("content-type") or "").lower()
        if "multipart/form-data" not in ctype:
            raise HTTPException(400, "Expected multipart/form-data with a 'bundle' zip file.")

        form = await request.form()
        upload = form.get("bundle") or form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(400, "Missing 'bundle' file field in multipart upload.")

        metadata: dict[str, Any] = {}
        raw_meta = form.get("metadata")
        if isinstance(raw_meta, str) and raw_meta.strip():
            try:
                parsed = json.loads(raw_meta)
            except ValueError as exc:
                raise HTTPException(400, "Invalid JSON in 'metadata' field.") from exc
            if not isinstance(parsed, dict):
                raise HTTPException(400, "'metadata' field must be a JSON object.")
            metadata.update(parsed)

        for field in ("title", "project", "branch", "pr", "notes", "created_by", "ttl_hours"):
            val = form.get(field)
            if isinstance(val, str) and val != "":
                metadata[field] = val

        if not metadata.get("created_by"):
            caller = who_fn(request)
            metadata["created_by"] = caller.get("name") or caller.get("login") or ""

        tmp_fd, tmp_name = tempfile.mkstemp(prefix="studio-preview-", suffix=".zip")
        tmp_zip = Path(tmp_name)
        try:
            total = 0
            with os.fdopen(tmp_fd, "wb") as fh:
                while chunk := await upload.read(CHUNK_SIZE):
                    total += len(chunk)
                    if total > store.max_zip_bytes:
                        raise HTTPException(
                            413,
                            f"Preview archive exceeds limit ({store.max_zip_bytes // (1024 * 1024)} MB).",
                        )
                    fh.write(chunk)
            record, created = store.save_zip_bundle(slug, tmp_zip, metadata)
        except PreviewError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        finally:
            tmp_zip.unlink(missing_ok=True)

        return JSONResponse(
            record,
            status_code=201 if created else 200,
            headers={"Cache-Control": "no-cache"},
        )

    @router.delete("/api/previews/{slug}")
    def previews_delete(slug: str) -> dict[str, str]:
        try:
            deleted = store.delete_preview(slug)
        except PreviewError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        if not deleted:
            raise HTTPException(404, "No such draft preview.")
        return {"deleted": slug}

    @router.get("/preview-bundle/{slug}/{filename:path}")
    def preview_bundle_file(slug: str, filename: str) -> Response:
        try:
            target = store.resolve_asset(slug, filename)
        except PreviewError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        if target is None:
            raise HTTPException(404, "No such preview asset.")
        ext = target.suffix.lower()
        media_type = CONTENT_TYPES.get(ext) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        return FileResponse(target, media_type=media_type, headers={"Cache-Control": "no-cache"})

    return router
