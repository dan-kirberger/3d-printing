"""STUDIO_* environment settings."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent  # the repo the app itself runs from


@dataclass(frozen=True)
class Settings:
    repo: Path  # checkout that models are built from
    data: Path  # app state: bundles, logs, upload records, the managed clone
    library: Path | None  # the Unraid share (inputs, photos, downloads); None turns the Library tab off
    git_url: str | None  # set: keep `repo` as a clone of this and pull it; unset: build `repo` as it is
    git_branch: str
    poll_minutes: float  # how often to check git_url for new commits (0 = never)
    build_on_start: bool
    python: str  # interpreter that runs tools/studio_export.py
    version: str
    commit: str
    printer_host: str = ""
    printer_serial: str = ""
    printer_access_code: str = ""
    printer_name: str = "Bambu Lab X2D"
    printer_port: int = 8883

    @property
    def printer_configured(self) -> bool:
        return bool(self.printer_host and self.printer_serial and self.printer_access_code)

    @property
    def out(self) -> Path:
        return self.data / "out"

    @property
    def previews(self) -> Path:
        return self.data / "previews"

    @property
    def log(self) -> Path:
        return self.data / "build.log"


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load() -> Settings:
    env = os.environ
    data = Path(env.get("STUDIO_DATA") or APP_ROOT / ".cache" / "studio").resolve()
    git_url = env.get("STUDIO_GIT_URL") or None
    repo_env = env.get("STUDIO_REPO")
    if repo_env:
        repo = Path(repo_env).resolve()
    elif git_url:
        repo = data / "repo"
    else:
        repo = APP_ROOT
    library = env.get("STUDIO_LIBRARY")
    printer_port_raw = (env.get("STUDIO_PRINTER_PORT") or "").strip()
    try:
        printer_port = int(printer_port_raw) if printer_port_raw else 8883
    except ValueError:
        printer_port = 8883
    return Settings(
        repo=repo,
        data=data,
        library=Path(library).resolve() if library else None,
        git_url=git_url,
        git_branch=env.get("STUDIO_GIT_BRANCH") or "main",
        poll_minutes=float(env.get("STUDIO_POLL_MINUTES") or (10 if git_url else 0)),
        build_on_start=_bool(env.get("STUDIO_BUILD_ON_START"), True),
        python=env.get("STUDIO_PYTHON") or sys.executable,
        version=env.get("STUDIO_VERSION") or "dev",
        commit=env.get("STUDIO_COMMIT") or "",
        printer_host=(env.get("STUDIO_PRINTER_HOST") or "").strip(),
        printer_serial=(env.get("STUDIO_PRINTER_SERIAL") or "").strip(),
        printer_access_code=(env.get("STUDIO_PRINTER_ACCESS_CODE") or "").strip(),
        printer_name=(env.get("STUDIO_PRINTER_NAME") or "Bambu Lab X2D").strip(),
        printer_port=printer_port,
    )
