"""The print queue: a small ordered to-do list of things to print.

It's a reminder, not a scheduler, so nothing here talks to the printer. Stored as plain JSON in the
mounted `studio` library share (`print-queue.json`) when available, or in `STUDIO_DATA` otherwise,
like the filament catalog.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from studio import library

FILENAME = "print-queue.json"
PRINTS_DIR = "prints"  # print-ready files on the library share, one folder per project
PRINT_EXTS = (".3mf", ".step", ".stl")


class QueueError(RuntimeError):
    """Raised when the queue file can't be read."""


class Ref(BaseModel):
    """The project (id from MODELS.md) or model (script name) a job is about."""

    kind: Literal["project", "model"]
    id: str = Field(min_length=1, max_length=200)


class JobFilament(BaseModel):
    id: str = Field(min_length=1, max_length=40)  # filament catalog id
    nozzle: Literal["main", "second"] = "main"


class Job(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    ref: Ref | None = None
    file: str = Field("", max_length=500)  # library path of the file to print
    note: str = Field("", max_length=2000)
    filaments: list[JobFilament] = Field([], max_length=16)


class JobCreate(Job):
    index: int | None = Field(None, ge=0)  # where to insert it; the end if unset


class OrderBody(BaseModel):
    ids: list[str]


def _has_settings(path: Path) -> bool:
    """Whether a 3MF was saved as a Bambu Studio project, so it opens with its print settings.

    The ones our CAD scripts export hold only geometry, and open with whatever presets were last used.
    """
    try:
        with zipfile.ZipFile(path) as zf:
            return "Metadata/project_settings.config" in zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def print_files(library_dir: Path | None) -> list[dict[str, Any]]:
    """Print-ready files on the share, by folder, with 3MF before STEP and STL."""
    root = library_dir / PRINTS_DIR if library_dir is not None else None
    if root is None or not root.is_dir():
        return []
    found = [
        p for p in root.rglob("*") if p.suffix.lower() in PRINT_EXTS and not p.name.startswith(".") and p.is_file()
    ]
    found.sort(key=lambda p: (p.parent.as_posix().lower(), PRINT_EXTS.index(p.suffix.lower()), p.name.lower()))
    return [
        {
            "path": p.relative_to(library_dir).as_posix(),
            "name": p.name,
            "folder": p.parent.relative_to(root).as_posix(),
            "settings": p.suffix.lower() == ".3mf" and _has_settings(p),
        }
        for p in found
    ]


class QueueStore:
    """Thread-safe ordered list of jobs in one JSON file."""

    def __init__(self, data_dir: Path, library_dir: Path | None = None) -> None:
        self._data_dir = data_dir
        self.library_dir = library_dir
        self._lock = threading.Lock()

    def _path(self) -> tuple[Path, bool]:
        if self.library_dir is not None and self.library_dir.is_dir():
            return self.library_dir / FILENAME, True
        return self._data_dir / FILENAME, False

    def _read(self) -> list[dict[str, Any]]:
        path, _ = self._path()
        if not path.exists():
            return []
        try:
            return list(json.loads(path.read_text("utf-8"))["items"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise QueueError(f"Could not read {FILENAME}: {exc}") from exc

    def _write(self, items: list[dict[str, Any]]) -> None:
        path, shared = self._path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_text(json.dumps({"version": 1, "items": items}, indent=2) + "\n", encoding="utf-8")
        if shared:
            library.give_to_share_owner(tmp)
        os.replace(tmp, path)

    def items(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def create(self, job: Job, index: int | None = None) -> dict[str, Any]:
        item = {
            "id": uuid.uuid4().hex[:10],
            **job.model_dump(include=set(Job.model_fields)),
            "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with self._lock:
            items = self._read()
            items.insert(len(items) if index is None else index, item)
            self._write(items)
        return item

    def update(self, item_id: str, job: Job) -> dict[str, Any] | None:
        with self._lock:
            items = self._read()
            for item in items:
                if item["id"] == item_id:
                    item.update(job.model_dump())
                    self._write(items)
                    return item
        return None

    def delete(self, item_id: str) -> bool:
        with self._lock:
            items = self._read()
            kept = [i for i in items if i["id"] != item_id]
            if len(kept) == len(items):
                return False
            self._write(kept)
        return True

    def reorder(self, ids: list[str]) -> list[dict[str, Any]]:
        """Sort by `ids`. Jobs it doesn't mention (added on another device meanwhile) go last."""
        rank = {item_id: n for n, item_id in enumerate(ids)}
        with self._lock:
            items = sorted(self._read(), key=lambda i: rank.get(i["id"], len(rank)))
            self._write(items)
        return items


def make_router(store: QueueStore) -> APIRouter:
    router = APIRouter()

    def payload(items: list[dict[str, Any]]) -> JSONResponse:
        return JSONResponse({"items": items}, headers={"Cache-Control": "no-cache"})

    @router.get("/api/queue")
    def queue_list() -> JSONResponse:
        try:
            items = store.items()
        except QueueError as exc:
            raise HTTPException(500, str(exc)) from exc
        return JSONResponse(
            {"items": items, "files": print_files(store.library_dir)}, headers={"Cache-Control": "no-cache"}
        )

    @router.post("/api/queue", status_code=201)
    def queue_create(body: JobCreate) -> dict:
        try:
            return store.create(body, body.index)
        except QueueError as exc:
            raise HTTPException(500, str(exc)) from exc

    @router.put("/api/queue/order")
    def queue_reorder(body: OrderBody) -> JSONResponse:
        try:
            return payload(store.reorder(body.ids))
        except QueueError as exc:
            raise HTTPException(500, str(exc)) from exc

    @router.put("/api/queue/{item_id}")
    def queue_update(item_id: str, body: Job) -> dict:
        try:
            updated = store.update(item_id, body)
        except QueueError as exc:
            raise HTTPException(500, str(exc)) from exc
        if updated is None:
            raise HTTPException(404, "That job is no longer in the queue.")
        return updated

    @router.delete("/api/queue/{item_id}")
    def queue_delete(item_id: str) -> dict:
        try:
            deleted = store.delete(item_id)
        except QueueError as exc:
            raise HTTPException(500, str(exc)) from exc
        if not deleted:
            raise HTTPException(404, "That job is no longer in the queue.")
        return {"deleted": item_id}

    return router
