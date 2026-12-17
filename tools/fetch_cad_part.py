"""Vendor STEP CAD fetcher, local SHA-256 cache, and build123d loader.

Downloads official vendor `.step` models (e.g. `adafruit/Adafruit_CAD_Parts` and
Waveshare STEP archives) into the git-ignored `import/vendor_cad/` cache directory
using metadata from `models/lib/vendor_parts.json`.

Usage:
    uv run python tools/fetch_cad_part.py --list
    uv run python tools/fetch_cad_part.py --info adafruit_938
    uv run python tools/fetch_cad_part.py adafruit_938 [--force] [--cache-dir import/vendor_cad]
    uv run python tools/fetch_cad_part.py --all [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from models.lib.vendor_parts import (  # noqa: E402
    VendorPartMeta,
    build_proxy_solid,
    get_vendor_part,
    load_vendor_registry,
)

DEFAULT_CACHE_DIR = REPO_ROOT / "import" / "vendor_cad"
USER_AGENT = "bambu-x2d-cad-vendor-fetcher/1.0"


def compute_sha256(path: Path) -> str:
    """Compute the lowercase hex SHA-256 digest of a file on disk."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_step_payload(raw_bytes: bytes, source_url: str) -> bytes:
    """Return raw STEP bytes, extracting the `.step`/`.stp` member if packaged as a ZIP."""
    is_zip = source_url.lower().endswith(".zip") or raw_bytes[:4] == b"PK\x03\x04"
    if not is_zip:
        return raw_bytes

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        step_members = [
            name
            for name in zf.namelist()
            if not name.endswith("/")
            and not Path(name).name.startswith(".")
            and Path(name).suffix.lower() in {".step", ".stp"}
        ]
        if not step_members:
            raise ValueError(f"ZIP archive from {source_url} does not contain a .step/.stp file.")
        return zf.read(step_members[0])


def fetch_vendor_step(
    part_id: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    force: bool = False,
    timeout_s: float = 30.0,
    registry_path: Path | None = None,
) -> Path:
    """Fetch a registered vendor STEP file into the local cache with SHA-256 verification.

    Skips network access when a cached file already exists and matches `step_sha256`
    (or when `step_sha256` is unpinned / `None`), unless `force=True`.

    Writes atomically via a temporary file in `cache_dir` + `os.replace()`. If a pinned
    SHA-256 mismatches, deletes the corrupt payload and raises `ValueError`.
    """
    meta = get_vendor_part(part_id, path=registry_path)
    if not meta.step_url:
        raise ValueError(f"'{part_id}' has no published STEP file; its registry envelope is used.")
    cache_root = Path(cache_dir)
    cache_root.mkdir(parents=True, exist_ok=True)
    target_path = cache_root / f"{part_id}.step"

    if not force and target_path.is_file():
        if meta.step_sha256 is None:
            return target_path
        if compute_sha256(target_path) == meta.step_sha256.lower():
            return target_path

    req = urllib.request.Request(meta.step_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw_bytes = resp.read()

    step_bytes = _extract_step_payload(raw_bytes, meta.step_url)
    actual_sha = hashlib.sha256(step_bytes).hexdigest()

    fd, tmp_name = tempfile.mkstemp(prefix=f".{part_id}.", suffix=".tmp", dir=cache_root)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(step_bytes)

        if meta.step_sha256 is not None and actual_sha != meta.step_sha256.lower():
            tmp_path.unlink(missing_ok=True)
            if target_path.is_file() and compute_sha256(target_path) != meta.step_sha256.lower():
                target_path.unlink(missing_ok=True)
            raise ValueError(
                f"SHA-256 mismatch for '{part_id}': expected {meta.step_sha256.lower()}, "
                f"got {actual_sha}"
            )

        os.replace(tmp_path, target_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return target_path


def load_vendor_part(
    part_id: str,
    *,
    allow_proxy: bool = True,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    fetch_if_missing: bool = False,
    registry_path: Path | None = None,
) -> tuple[Any, VendorPartMeta]:
    """Load a vendor part's `build123d` geometry alongside its verified metadata.

    Imports the cached STEP file via `build123d.import_step()` if present in `cache_dir`.
    If missing:
    - When `fetch_if_missing=True`, downloads and verifies the STEP file first.
    - Otherwise, falls back to `build_proxy_solid(part_id)` when `allow_proxy=True`.
    - Raises `FileNotFoundError` when `allow_proxy=False` and not cached.
    """
    meta = get_vendor_part(part_id, path=registry_path)
    cached_path = Path(cache_dir) / f"{part_id}.step"

    if not cached_path.is_file():
        if fetch_if_missing:
            cached_path = fetch_vendor_step(
                part_id, cache_dir=cache_dir, registry_path=registry_path
            )
        elif allow_proxy:
            return build_proxy_solid(part_id, path=registry_path), meta
        else:
            raise FileNotFoundError(
                f"Cached STEP for '{part_id}' not found at {cached_path}. "
                f"Run 'uv run python tools/fetch_cad_part.py {part_id}' or pass allow_proxy=True."
            )

    from build123d import import_step

    return import_step(cached_path), meta


def _format_list(cache_dir: Path) -> str:
    registry = load_vendor_registry()
    lines = [
        f"{'PART ID':<24} {'VENDOR':<10} {'PCB (mm)':<20} {'PORTS':<36} {'CACHED'}",
        "-" * 102,
    ]
    for part_id, meta in registry.items():
        pcb = f"{meta.pcb_size_mm[0]:.2f}x{meta.pcb_size_mm[1]:.2f}x{meta.pcb_size_mm[2]:.1f}"
        ports = ", ".join(meta.ports.keys()) if meta.ports else "-"
        cached_file = cache_dir / f"{part_id}.step"
        status = "yes" if cached_file.is_file() else "no"
        lines.append(f"{part_id:<24} {meta.vendor:<10} {pcb:<20} {ports:<36} {status}")
    return "\n".join(lines)


def _format_info(part_id: str, cache_dir: Path) -> str:
    meta = get_vendor_part(part_id)
    cached_file = cache_dir / f"{part_id}.step"
    lines = [
        f"ID:                {meta.id}",
        f"Name:              {meta.name}",
        f"Vendor:            {meta.vendor}",
        f"Product URL:       {meta.product_url}",
        f"STEP URL:          {meta.step_url}",
        f"STEP SHA-256:      {meta.step_sha256 or '(unpinned)'}",
        f"Cache Path:        {cached_file} ({'cached' if cached_file.is_file() else 'not cached'})",
        f"Origin Convention: {meta.origin_convention}",
        (
            f"PCB Size (mm):     {meta.pcb_size_mm[0]:.2f} x {meta.pcb_size_mm[1]:.2f} "
            f"x {meta.pcb_size_mm[2]:.2f} (total height: {meta.total_height_mm:.2f} mm)"
        ),
        f"Mounting Holes ({len(meta.mounting_holes)}):",
    ]
    for hole in meta.mounting_holes:
        lines.append(f"  - x={hole.x:+.2f}, y={hole.y:+.2f}, dia={hole.diameter_mm:.2f} mm")
    if meta.viewport is not None:
        vp = meta.viewport
        lines.append(
            f"Viewport:          center=({vp.center_xy[0]:.2f}, {vp.center_xy[1]:.2f}), "
            f"size=({vp.size_xy[0]:.2f} x {vp.size_xy[1]:.2f} mm), z_top={vp.z_top_mm:.2f} mm"
        )
    if meta.actuation_datums is not None:
        lines.append(f"Actuation Datums:  {meta.actuation_datums}")
    lines.append(f"Ports ({len(meta.ports)}):")
    for port in meta.ports.values():
        lines.append(
            f"  - {port.name} [{port.connector_type}]: "
            f"origin={port.origin}, exit_dir={port.exit_dir}, "
            f"keepout={port.plug_keepout_box} mm"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch and inspect official vendor STEP CAD models and port metadata."
    )
    parser.add_argument(
        "part_ids",
        nargs="*",
        help="One or more registered part IDs to fetch into the local cache.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all registered vendor hardware parts and cache status.",
    )
    parser.add_argument(
        "--info",
        metavar="PART_ID",
        help="Show verified mechanical, mounting, and connector port metadata for a part.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Fetch all registered vendor STEP models into the cache directory.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download even when a valid cached STEP file already exists.",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help=f"Cache directory for downloaded STEP files (default: {DEFAULT_CACHE_DIR}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Network download timeout in seconds (default: 30).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        print(_format_list(args.cache_dir))
        return 0

    if args.info:
        try:
            print(_format_info(args.info, args.cache_dir))
        except KeyError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        return 0

    targets: list[str]
    if args.all:
        targets = [pid for pid, meta in load_vendor_registry().items() if meta.step_url]
    elif args.part_ids:
        targets = list(args.part_ids)
    else:
        parser.print_help()
        return 1

    for part_id in targets:
        try:
            path = fetch_vendor_step(
                part_id,
                cache_dir=args.cache_dir,
                force=args.force,
                timeout_s=args.timeout,
            )
        except Exception as exc:
            print(f"Error fetching '{part_id}': {exc}", file=sys.stderr)
            return 1
        sha = compute_sha256(path)
        size_kb = path.stat().st_size / 1024.0
        print(f"OK {part_id}: {path} ({size_kb:.1f} KiB, sha256={sha[:12]}...)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
