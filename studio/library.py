"""The library share (photos, downloaded meshes, reference files): safe paths and listings.

Everything the API writes lands here as plain files, so dropping files in over SMB and
uploading through the app end up in the same place.
"""

from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath
from typing import Any

KINDS = {
    "model": {".stl", ".3mf", ".obj", ".glb", ".gltf", ".step", ".stp", ".f3d", ".ply"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".svg"},
    "doc": {".pdf", ".md", ".txt", ".csv", ".json"},
    "video": {".mp4", ".mov", ".webm"},
}
# Formats the browser viewer can open directly.
VIEWABLE = {".stl", ".3mf", ".obj", ".glb", ".gltf", ".ply"}


class LibraryError(ValueError):
    pass


def kind_of(name: str) -> str:
    ext = PurePosixPath(name).suffix.lower()
    for kind, exts in KINDS.items():
        if ext in exts:
            return kind
    return "other"


def resolve(root: Path, rel: str) -> Path:
    """Resolve a library-relative path, refusing anything that escapes the root."""
    rel = (rel or "").replace("\\", "/").strip("/")
    parts = [p for p in rel.split("/") if p not in {"", "."}]
    if any(p == ".." for p in parts):
        raise LibraryError("Path may not contain '..'.")
    root = root.resolve()
    target = root.joinpath(*parts).resolve() if parts else root
    if target != root and root not in target.parents:
        raise LibraryError("Path is outside the library.")
    return target


def rel_of(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def listing(root: Path, rel: str) -> dict[str, Any]:
    folder = resolve(root, rel)
    if not folder.is_dir():
        raise LibraryError("Not a folder.")
    entries = []
    for child in folder.iterdir():
        if child.name.startswith("."):
            continue
        try:
            st = child.stat()
        except OSError:
            continue
        is_dir = child.is_dir()
        entries.append({
            "name": child.name,
            "path": rel_of(root, child),
            "dir": is_dir,
            "size": None if is_dir else st.st_size,
            "mtime": st.st_mtime,
            "kind": "folder" if is_dir else kind_of(child.name),
            "viewable": (not is_dir) and child.suffix.lower() in VIEWABLE,
        })
    entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
    return {"path": rel_of(root, folder) if folder != root.resolve() else "", "entries": entries}


_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name: str) -> str:
    """A plain file or folder name: no directories, no reserved characters, no leading dots."""
    name = PurePosixPath((name or "").replace("\\", "/")).name
    name = _BAD_CHARS.sub("_", name).strip().lstrip(".").strip()
    if not name:
        raise LibraryError("Empty name.")
    return name[:200]


# Unraid's nobody:users, so files the app writes can be edited over SMB like any others.
OWNER = (int(os.environ.get("STUDIO_UID", "99")), int(os.environ.get("STUDIO_GID", "100")))


def give_to_share_owner(path: Path) -> None:
    """Make a new file or folder editable over SMB, the way Unraid's *New Permissions* tool does.

    SMB users aren't `nobody`, so owner-only bits (Python's default 644/755) would let them read
    but not rename or delete. Folders get 777 and files 666, and when running as root (the Unraid
    default) the owner becomes nobody:users.
    """
    try:
        os.chmod(path, 0o777 if path.is_dir() else 0o666)
    except OSError:
        pass
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        try:
            os.chown(path, *OWNER)
        except OSError:
            pass


def unique_path(folder: Path, name: str) -> Path:
    candidate = folder / name
    stem, suffix = Path(name).stem, Path(name).suffix
    n = 2
    while candidate.exists():
        candidate = folder / f"{stem} ({n}){suffix}"
        n += 1
    return candidate
