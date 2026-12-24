"""Studio web app: browse every model in 3D, see its print checks, and manage the library share."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from studio import filaments, library, previews, print_queue
from studio.builder import Builder
from studio.config import Settings, load
from studio.mcp import mount_mcp
from studio.printer import PrinterMonitor

WEB_DIR = Path(__file__).resolve().parent / "web"
CHUNK = 1024 * 1024


def who(request: Request) -> dict[str, str]:
    """Who's calling: Tailscale Serve adds Tailscale-User-* headers; LAN callers are known by IP."""
    login = request.headers.get("tailscale-user-login")
    name = request.headers.get("tailscale-user-name")
    ip = request.client.host if request.client else ""
    return {"login": login or "", "name": name or login or ip, "ip": ip}


class MkdirBody(BaseModel):
    path: str = ""
    name: str


class FilamentCreate(BaseModel):
    brand: str = ""
    material: str
    subtype: str = ""
    color_name: str
    color_hex: str = ""
    extra_colors: list[str] | str = []
    spools: int = 1
    location: str = ""
    material_number: str = ""
    rfid_uids: list[str] = []
    notes: str = ""


class FilamentPatch(BaseModel):
    brand: str | None = None
    material: str | None = None
    subtype: str | None = None
    color_name: str | None = None
    color_hex: str | None = None
    extra_colors: list[str] | str | None = None
    spools: int | None = None
    location: str | None = None
    material_number: str | None = None
    rfid_uids: list[str] | None = None
    notes: str | None = None


class UiFiles(StaticFiles):
    """UI scripts and styles, revalidated on every load.

    Without this header, browsers guess how long to keep each file, so a device could run an old UI (or a
    mix of old and new modules) after an update.
    """

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(settings: Settings | None = None, *, background: bool = True) -> FastAPI:
    s = settings or load()
    builder = Builder(s)
    filament_store = filaments.FilamentStore(s.data, s.library)
    preview_store = previews.PreviewStore(s.previews)
    queue_store = print_queue.QueueStore(s.data, s.library)
    printer_monitor = PrinterMonitor(s, filament_store)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        s.data.mkdir(parents=True, exist_ok=True)
        s.out.mkdir(parents=True, exist_ok=True)
        if background:
            builder.start_background()
            printer_monitor.start()
        yield
        printer_monitor.stop()
        builder.stop()

    app = FastAPI(title="studio", lifespan=lifespan)
    app.state.settings = s
    app.state.builder = builder
    app.state.filaments = filament_store
    app.state.previews = preview_store
    app.state.queue = queue_store
    app.state.printer = printer_monitor

    # ---- app + model bundles --------------------------------------------------

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/ui", UiFiles(directory=WEB_DIR), name="ui")
    s.out.mkdir(parents=True, exist_ok=True)
    app.mount("/bundle", StaticFiles(directory=s.out), name="bundle")
    app.include_router(previews.make_router(preview_store, who))
    app.include_router(print_queue.make_router(queue_store))

    @app.get("/api/info")
    def info(request: Request) -> dict:
        return {
            "version": s.version,
            "commit": s.commit,
            "library": s.library is not None and s.library.is_dir(),
            "managed_clone": bool(s.git_url),
            "branch": s.git_branch,
            "printer": {
                "configured": printer_monitor.configured,
                "name": s.printer_name,
            },
            "you": who(request),
        }

    @app.get("/api/catalog")
    def catalog() -> JSONResponse:
        path = s.out / "catalog.json"
        if not path.exists():
            return JSONResponse({"models": [], "projects": [], "commit": None}, headers={"Cache-Control": "no-cache"})
        return JSONResponse(json.loads(path.read_text("utf-8")), headers={"Cache-Control": "no-cache"})

    @app.get("/api/status")
    def status() -> dict:
        return builder.status()

    @app.get("/api/log", response_class=PlainTextResponse)
    def log() -> str:
        return builder.log_tail()

    @app.post("/api/rebuild")
    def rebuild(request: Request, force: bool = False) -> dict:
        started = builder.start(f"requested by {who(request)['name']}", force=force)
        return {"started": started, "running": builder.running}

    # ---- library --------------------------------------------------------------

    def lib_root() -> Path:
        if s.library is None or not s.library.is_dir():
            raise HTTPException(404, "No library share is mounted (set STUDIO_LIBRARY).")
        return s.library

    def lib_path(rel: str) -> Path:
        try:
            return library.resolve(lib_root(), rel)
        except library.LibraryError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/library")
    def lib_list(path: str = "") -> dict:
        try:
            return library.listing(lib_root(), path)
        except library.LibraryError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/library/{path:path}")
    def lib_file(path: str, download: bool = Query(False)) -> FileResponse:
        target = lib_path(path)
        if not target.is_file():
            raise HTTPException(404, "No such file.")
        return FileResponse(target, filename=target.name if download else None)

    @app.post("/api/library/upload")
    async def lib_upload(request: Request, path: str = "", files: list[UploadFile] = File(...)) -> dict:  # noqa: B008 (FastAPI idiom)
        folder = lib_path(path)
        if not folder.is_dir():
            raise HTTPException(400, "Upload folder doesn't exist.")
        caller = who(request)
        saved = []
        for upload in files:
            try:
                name = library.safe_name(upload.filename or "upload")
            except library.LibraryError as exc:
                raise HTTPException(400, str(exc)) from exc
            target = library.unique_path(folder, name)
            with open(target, "wb") as fh:
                while chunk := await upload.read(CHUNK):
                    fh.write(chunk)
            library.give_to_share_owner(target)
            rel = library.rel_of(lib_root(), target)
            saved.append(rel)
            record = {"path": rel, "by": caller["name"], "login": caller["login"],
                      "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "size": target.stat().st_size}
            with open(s.data / "uploads.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
        return {"saved": saved}

    @app.post("/api/library/mkdir")
    def lib_mkdir(body: MkdirBody) -> dict:
        parent = lib_path(body.path)
        try:
            name = library.safe_name(body.name)
        except library.LibraryError as exc:
            raise HTTPException(400, str(exc)) from exc
        target = parent / name
        if target.exists():
            raise HTTPException(409, "Something with that name already exists.")
        target.mkdir(parents=False)
        library.give_to_share_owner(target)
        return {"path": library.rel_of(lib_root(), target)}

    # ---- filaments ------------------------------------------------------------

    @app.get("/api/filaments")
    def filaments_list() -> JSONResponse:
        try:
            payload = filament_store.list_payload(printer_monitor.loaded_filaments())
        except filaments.FilamentError as exc:
            raise HTTPException(500, str(exc)) from exc
        return JSONResponse(payload, headers={"Cache-Control": "no-cache"})

    @app.get("/api/filaments/plan")
    def filaments_plan(material: str = Query("")) -> JSONResponse:
        """In-stock filaments with X2D second-nozzle pairings, for design-time decisions."""
        try:
            payload = filament_store.plan_payload(material, printer_monitor.loaded_filaments())
        except filaments.FilamentError as exc:
            raise HTTPException(500, str(exc)) from exc
        return JSONResponse(payload, headers={"Cache-Control": "no-cache"})

    @app.post("/api/filaments", status_code=201)
    def filaments_create(body: FilamentCreate) -> dict:
        try:
            created = filament_store.create(body.model_dump())
        except filaments.FilamentError as exc:
            raise HTTPException(400, str(exc)) from exc
        printer_monitor.notify()
        return created

    @app.patch("/api/filaments/{item_id}")
    def filaments_update(item_id: str, body: FilamentPatch) -> dict:
        try:
            updated = filament_store.update(item_id, body.model_dump(exclude_unset=True))
        except filaments.FilamentError as exc:
            raise HTTPException(400, str(exc)) from exc
        if updated is None:
            raise HTTPException(404, "No such filament.")
        printer_monitor.notify()
        return updated

    @app.delete("/api/filaments/{item_id}")
    def filaments_delete(item_id: str) -> dict:
        if not filament_store.delete(item_id):
            raise HTTPException(404, "No such filament.")
        printer_monitor.notify()
        return {"deleted": item_id}

    @app.post("/api/filaments/import")
    async def filaments_import(request: Request, dry_run: bool = Query(False)) -> dict:
        ctype = (request.headers.get("content-type") or "").lower()
        csv_text = ""
        if "multipart/form-data" in ctype:
            form = await request.form()
            upload = form.get("file")
            if upload is None or not hasattr(upload, "read"):
                raise HTTPException(400, "Missing 'file' field in multipart upload.")
            raw = await upload.read()
            if len(raw) > 5 * 1024 * 1024:
                raise HTTPException(413, "CSV file is too large (max 5 MB).")
            csv_text = raw.decode("utf-8", errors="replace")
            if str(form.get("dry_run") or "").strip().lower() in {"1", "true", "yes"}:
                dry_run = True
        elif "application/json" in ctype:
            try:
                body = await request.json()
            except ValueError as exc:
                raise HTTPException(400, "Invalid JSON body.") from exc
            if not isinstance(body, dict):
                raise HTTPException(400, "Expected JSON object with 'csv' field.")
            csv_text = str(body.get("csv") or "")
            if "dry_run" in body:
                dry_run = bool(body["dry_run"])
        else:
            raw = await request.body()
            if len(raw) > 5 * 1024 * 1024:
                raise HTTPException(413, "CSV body is too large (max 5 MB).")
            csv_text = raw.decode("utf-8", errors="replace")

        try:
            result = filament_store.import_csv(csv_text, dry_run=dry_run)
        except filaments.FilamentError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not dry_run:
            printer_monitor.notify()
        return result

    @app.get("/api/filaments/export.csv")
    def filaments_export_csv() -> Response:
        csv_text = filament_store.export_csv_text()
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="filaments.csv"'},
        )

    # ---- live printer telemetry -----------------------------------------------

    @app.get("/api/printer")
    def printer_status() -> JSONResponse:
        return JSONResponse(printer_monitor.snapshot(), headers={"Cache-Control": "no-cache"})

    @app.post("/api/printer/refresh")
    def printer_refresh() -> JSONResponse:
        requested = printer_monitor.request_pushall(force=True)
        return JSONResponse(
            {"requested": requested, "snapshot": printer_monitor.snapshot()},
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/api/printer/events")
    async def printer_events(request: Request) -> StreamingResponse:
        async def stream():
            with printer_monitor.subscribe() as queue:
                initial = printer_monitor.snapshot()
                yield f"event: status\ndata: {json.dumps(initial)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        snap = await asyncio.wait_for(queue.get(), timeout=25.0)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield f"event: status\ndata: {json.dumps(snap)}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    mount_mcp(app)

    return app
