"""Keeps the model bundles current: pulls the repo (when it's a managed clone) and runs
tools/studio_export.py in a subprocess, one build at a time, on a background thread."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from studio.config import APP_ROOT, Settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Builder:
    def __init__(self, settings: Settings):
        self.s = settings
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.running = False
        self.reason = ""
        self.started: str | None = None
        self.finished: str | None = None
        self.exit_code: int | None = None
        self.error: str | None = None
        self.last_check: str | None = None

    # ---- git -----------------------------------------------------------------

    def _git(self, *args: str, cwd: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=cwd or self.s.repo, capture_output=True, text=True, timeout=timeout, check=False
        )

    def head(self) -> str:
        if not (self.s.repo / ".git").exists():
            return ""
        return self._git("rev-parse", "HEAD").stdout.strip()

    def sync_repo(self) -> bool:
        """Clone or fast-forward the managed checkout. Returns True if HEAD changed."""
        if not self.s.git_url:
            return False
        repo = self.s.repo
        if not (repo / ".git").exists():
            repo.parent.mkdir(parents=True, exist_ok=True)
            res = self._git("clone", "--branch", self.s.git_branch, self.s.git_url, str(repo), cwd=repo.parent)
            if res.returncode != 0:
                raise RuntimeError(f"git clone failed: {res.stderr.strip()}")
            return True
        before = self.head()
        res = self._git("fetch", "--quiet", "origin", self.s.git_branch)
        if res.returncode != 0:
            raise RuntimeError(f"git fetch failed: {res.stderr.strip()}")
        target = self._git("rev-parse", "FETCH_HEAD").stdout.strip()
        if target and target != before:
            # The managed clone is never edited by hand, so a hard reset is safe.
            res = self._git("reset", "--hard", target)
            if res.returncode != 0:
                raise RuntimeError(f"git reset failed: {res.stderr.strip()}")
            return True
        return False

    # ---- builds --------------------------------------------------------------

    def exporter(self) -> Path:
        candidate = self.s.repo / "tools" / "studio_export.py"
        return candidate if candidate.exists() else APP_ROOT / "tools" / "studio_export.py"

    def start(self, reason: str, *, force: bool = False, sync: bool = True) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
        threading.Thread(target=self._run, args=(reason, force, sync), daemon=True, name="studio-build").start()
        return True

    def _run(self, reason: str, force: bool, sync: bool) -> None:
        self.reason, self.started, self.finished, self.error, self.exit_code = reason, _now(), None, None, None
        self.s.data.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.s.log, "w", encoding="utf-8") as log:
                log.write(f"[{self.started}] build: {reason}\n")
                log.flush()
                if sync and self.s.git_url:
                    changed = self.sync_repo()
                    log.write(f"repo {'updated to' if changed else 'already at'} {self.head()[:12]}\n")
                    log.flush()
                cmd = [self.s.python, str(self.exporter()), "--repo", str(self.s.repo),
                       "--out", str(self.s.out), "--fetch-vendor"]
                if force:
                    cmd.append("--force")
                proc = subprocess.run(cmd, cwd=self.s.repo, stdout=log, stderr=subprocess.STDOUT, check=False)
                self.exit_code = proc.returncode
                if proc.returncode != 0:
                    self.error = f"Exporter exited with code {proc.returncode}; see the build log."
        except Exception as exc:  # surface in the UI instead of killing the thread silently
            self.error = f"{type(exc).__name__}: {exc}"
            with open(self.s.log, "a", encoding="utf-8") as log:
                log.write(f"\n{self.error}\n")
        finally:
            self.finished = _now()
            self.running = False

    # ---- polling -------------------------------------------------------------

    def start_background(self) -> None:
        has_catalog = (self.s.out / "catalog.json").exists()
        if self.s.build_on_start and (self.s.git_url or not has_catalog):
            self.start("startup")
        if self.s.git_url and self.s.poll_minutes > 0:
            threading.Thread(target=self._poll, daemon=True, name="studio-poll").start()

    def _poll(self) -> None:
        interval = max(self.s.poll_minutes, 0.5) * 60
        while not self._stop.wait(interval):
            if self.running:
                continue
            try:
                self.last_check = _now()
                res = self._git("ls-remote", self.s.git_url or "", f"refs/heads/{self.s.git_branch}", timeout=60)
                remote = res.stdout.split()[0] if res.stdout.strip() else ""
                if remote and remote != self.head():
                    self.start(f"new commit {remote[:12]}")
            except Exception as exc:
                self.error = f"Update check failed: {exc}"

    def stop(self) -> None:
        self._stop.set()

    # ---- status --------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        progress: dict[str, Any] = {}
        status_path = self.s.out / "status.json"
        if status_path.exists():
            try:
                progress = json.loads(status_path.read_text("utf-8"))
            except ValueError:
                progress = {}
        return {
            "running": self.running,
            "reason": self.reason,
            "started": self.started,
            "finished": self.finished,
            "exit_code": self.exit_code,
            "error": self.error,
            "progress": progress if self.running else {k: v for k, v in progress.items() if k != "current"},
            "head": self.head(),
            "managed_clone": bool(self.s.git_url),
            "branch": self.s.git_branch,
            "last_check": self.last_check,
            "now": time.time(),
        }

    def log_tail(self, max_bytes: int = 60_000) -> str:
        if not self.s.log.exists():
            return ""
        data = self.s.log.read_bytes()
        return data[-max_bytes:].decode("utf-8", errors="replace")
