"""Studio web app: browse every model in 3D, see its print checks, and manage the library share."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from studio import library
from studio.builder import Builder
from studio.config import Settings, load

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


def create_app(settings: Settings | None = None, *, background: bool = True) -> FastAPI:
    s = settings or load()
    builder = Builder(s)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        s.data.mkdir(parents=True, exist_ok=True)
        s.out.mkdir(parents=True, exist_ok=True)
        if background:
            builder.start_background()
        yield
        builder.stop()

    app = FastAPI(title="studio", lifespan=lifespan)
    app.state.settings = s
    app.state.builder = builder

    # ---- app + model bundles --------------------------------------------------

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    s.out.mkdir(parents=True, exist_ok=True)
    app.mount("/bundle", StaticFiles(directory=s.out), name="bundle")

    @app.get("/api/info")
    def info(request: Request) -> dict:
        return {
            "version": s.version,
            "commit": s.commit,
            "library": s.library is not None and s.library.is_dir(),
            "managed_clone": bool(s.git_url),
            "branch": s.git_branch,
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

    return app
