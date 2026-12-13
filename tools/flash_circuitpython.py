#!/usr/bin/env python3
"""
Cross-platform CircuitPython flash & deploy helper for microcontroller gadgets
in this 3D-printing workspace (macOS & Windows, Python stdlib only).

Examples:
    uv run python tools/flash_circuitpython.py status
    uv run python tools/flash_circuitpython.py fetch firmware/t300rs_pedals
    uv run python tools/flash_circuitpython.py install-cp firmware/t300rs_pedals
    uv run python tools/flash_circuitpython.py deploy firmware/t300rs_pedals
    uv run python tools/flash_circuitpython.py deploy firmware/t300rs_pedals --auto-flash
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / ".cache" / "circuitpython"
USER_AGENT = "bambu-x2d-cad-circuitpython-helper/1.0"

CP_RELEASES_API = "https://api.github.com/repos/adafruit/circuitpython/releases/latest"
BUNDLE_RELEASES_API = (
    "https://api.github.com/repos/adafruit/Adafruit_CircuitPython_Bundle/releases/latest"
)
CP_UF2_URL = (
    "https://downloads.circuitpython.org/bin/{board}/en_US/"
    "adafruit-circuitpython-{board}-en_US-{version}.uf2"
)


# ==============================================================================
# Volume & Device Discovery
# ==============================================================================
def _candidate_volume_roots() -> list[Path]:
    system = platform.system()
    if system == "Darwin":
        volumes = Path("/Volumes")
        if volumes.exists():
            return sorted(volumes.iterdir())
        return []
    if system == "Windows":
        roots = []
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            p = Path(f"{letter}:/")
            if p.exists():
                roots.append(p)
        return roots
    # Linux fallback
    roots = []
    for base in (Path("/media"), Path("/run/media"), Path("/mnt")):
        if base.exists():
            for child in base.iterdir():
                if child.is_dir():
                    roots.append(child)
                    for sub in child.iterdir():
                        if sub.is_dir():
                            roots.append(sub)
    return roots


def find_rp2_bootloader() -> Path | None:
    for root in _candidate_volume_roots():
        if root.name.upper() == "RPI-RP2" or (root / "INFO_UF2.TXT").is_file():
            return root
    return None


def find_circuitpy_drive() -> Path | None:
    for root in _candidate_volume_roots():
        if root.name.upper() == "CIRCUITPY" or (root / "boot_out.txt").is_file():
            return root
    return None


def find_serial_ports() -> list[str]:
    system = platform.system()
    if system == "Darwin":
        return sorted(glob.glob("/dev/tty.usbmodem*") + glob.glob("/dev/cu.usbmodem*"))
    if system == "Linux":
        return sorted(glob.glob("/dev/ttyACM*"))
    return []


def read_circuitpy_version(cp_root: Path) -> tuple[str | None, int | None]:
    boot_out = cp_root / "boot_out.txt"
    if not boot_out.is_file():
        return None, None
    text = boot_out.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"CircuitPython\s+(\d+)\.(\d+)\.(\d+[^\s;]*)", text)
    if not m:
        return None, None
    full_ver = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    return full_ver, int(m.group(1))


# ==============================================================================
# Project Manifest & Download Helpers
# ==============================================================================
def load_target(target: str) -> dict:
    p = Path(target)
    if not p.is_absolute():
        p = (REPO_ROOT / target).resolve()
    if p.is_dir():
        manifest_path = p / "manifest.json"
        if not manifest_path.is_file():
            raise SystemExit(f"ERROR: No manifest.json found in {p}")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data["project_dir"] = p
        return data
    # Treat as a bare board ID (e.g. waveshare_rp2040_zero)
    return {
        "name": target,
        "board": target,
        "libs": [],
        "files": [],
        "project_dir": None,
    }


def _http_get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        print(f"  [cache] {dest.relative_to(REPO_ROOT)}")
        return dest
    print(f"  [fetch] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out)
    tmp.replace(dest)
    print(f"  [saved] {dest.relative_to(REPO_ROOT)} ({dest.stat().st_size:,} bytes)")
    return dest


def fetch_latest_cp_uf2(board: str, version: str | None = None) -> tuple[Path, str, int]:
    if version is None:
        uf2_dir = CACHE_DIR / "uf2"
        cached = sorted(uf2_dir.glob(f"adafruit-circuitpython-{board}-en_US-*.uf2")) if uf2_dir.is_dir() else []
        if cached:
            dest = cached[-1]
            m = re.search(r"-en_US-([^/]+)\.uf2$", dest.name)
            ver = m.group(1) if m else "0.0.0"
            print(f"  [cache] {dest.relative_to(REPO_ROOT)}")
            return dest, ver, int(ver.split(".")[0])
        release = _http_get_json(CP_RELEASES_API)
        version = release["tag_name"].lstrip("v")
    major = int(version.split(".")[0])
    url = CP_UF2_URL.format(board=board, version=version)
    filename = f"adafruit-circuitpython-{board}-en_US-{version}.uf2"
    dest = CACHE_DIR / "uf2" / filename
    try:
        _download_file(url, dest)
    except urllib.error.HTTPError as exc:
        raise SystemExit(
            f"ERROR: Failed to download UF2 ({exc.code}) from {url}\n"
            f"Check https://circuitpython.org/board/{board}/ for valid board ID / version."
        ) from exc
    return dest, version, major


def fetch_bundle_zip(major_version: int) -> Path:
    bundles_dir = CACHE_DIR / "bundles"
    pattern = f"adafruit-circuitpython-bundle-{major_version}.x-mpy-"
    if bundles_dir.is_dir():
        cached = sorted(bundles_dir.glob(f"{pattern}*.zip"))
        if cached:
            dest = cached[-1]
            print(f"  [cache] {dest.relative_to(REPO_ROOT)}")
            return dest
    release = _http_get_json(BUNDLE_RELEASES_API)
    asset = None
    for item in release.get("assets", []):
        name = item.get("name", "")
        if name.startswith(pattern) and name.endswith(".zip"):
            asset = item
            break
    if asset is None:
        available = [a.get("name", "") for a in release.get("assets", [])]
        raise SystemExit(
            f"ERROR: Could not find {major_version}.x-mpy bundle in latest release.\n"
            f"Available assets: {available}"
        )
    dest = CACHE_DIR / "bundles" / asset["name"]
    return _download_file(asset["browser_download_url"], dest)


def extract_libs_from_bundle(
    bundle_zip: Path,
    libs: list[str],
    dest_lib_dir: Path,
    reinstall: bool = False,
) -> None:
    if not libs:
        return
    dest_lib_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle_zip, "r") as zf:
        names = zf.namelist()
        # Bundle structure: <top_dir>/lib/<lib_name>/... or <top_dir>/lib/<lib_name>.mpy
        for lib in libs:
            pkg_prefix = f"/lib/{lib}/"
            single_mpy = f"/lib/{lib}.mpy"
            matched_pkg = [n for n in names if pkg_prefix in n and not n.endswith("/")]
            matched_single = [n for n in names if n.endswith(single_mpy)]

            if matched_pkg:
                target_pkg = dest_lib_dir / lib
                if target_pkg.is_dir() and any(target_pkg.iterdir()) and not reinstall:
                    print(f"  [lib]   {lib}/ already installed (skip; use --reinstall-libs to overwrite)")
                    continue
                if target_pkg.exists():
                    # macOS FAT32 auto-removes ._* AppleDouble files when their partner is unlinked
                    shutil.rmtree(target_pkg, ignore_errors=True)
                for member in matched_pkg:
                    rel = member.split("/lib/", 1)[1]
                    out_path = dest_lib_dir / rel
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as src, out_path.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                print(f"  [lib]   installed package {lib}/ ({len(matched_pkg)} files)")
            elif matched_single:
                out_path = dest_lib_dir / f"{lib}.mpy"
                if out_path.is_file() and not reinstall:
                    print(f"  [lib]   {lib}.mpy already installed (skip; use --reinstall-libs to overwrite)")
                    continue
                member = matched_single[0]
                with zf.open(member) as src, out_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                print(f"  [lib]   installed module {lib}.mpy")
            else:
                raise SystemExit(
                    f"ERROR: Library '{lib}' not found inside {bundle_zip.name}"
                )


def _sync_fs() -> None:
    if hasattr(os, "sync"):
        os.sync()


# ==============================================================================
# Subcommands
# ==============================================================================
def cmd_status(_args: argparse.Namespace) -> int:
    rp2 = find_rp2_bootloader()
    cp = find_circuitpy_drive()
    ports = find_serial_ports()

    print("=== CircuitPython / RP2040 Device Status ===")
    print(f"  RPI-RP2 bootloader : {rp2 if rp2 else 'not mounted'}")
    if cp:
        ver, major = read_circuitpy_version(cp)
        libs_dir = cp / "lib"
        installed_libs = (
            sorted(p.name for p in libs_dir.iterdir() if not p.name.startswith("."))
            if libs_dir.is_dir()
            else []
        )
        print(f"  CIRCUITPY drive    : {cp} (CircuitPython {ver or 'unknown'})")
        print(f"  Installed libs     : {', '.join(installed_libs) if installed_libs else '(none)'}")
    else:
        print("  CIRCUITPY drive    : not mounted")
    print(f"  Serial ports       : {', '.join(ports) if ports else '(none)'}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    cfg = load_target(args.target)
    board = cfg["board"]
    libs = cfg.get("libs", [])
    print(f"Fetching CircuitPython assets for '{cfg['name']}' (board: {board})...")
    uf2_path, ver, major = fetch_latest_cp_uf2(board, version=args.version)
    print(f"  [ok]    CircuitPython {ver} UF2 ready: {uf2_path.relative_to(REPO_ROOT)}")
    if libs:
        bundle_zip = fetch_bundle_zip(major)
        print(f"  [ok]    Bundle {major}.x ready: {bundle_zip.relative_to(REPO_ROOT)}")
    return 0


def flash_uf2_to_rp2(uf2_path: Path, wait_seconds: int = 25) -> Path | None:
    rp2 = find_rp2_bootloader()
    if rp2 is None:
        raise SystemExit(
            "ERROR: RPI-RP2 bootloader drive not found.\n"
            "Hold the BOOT button on the RP2040-Zero while plugging USB-C into your Mac "
            "(or hold BOOT, tap RESET, then release BOOT), then retry."
        )
    dest = rp2 / uf2_path.name
    print(f"Flashing {uf2_path.name} -> {rp2} ...")
    # Use copyfile (not copy2) to avoid macOS extended-attribute errors on RP2 virtual FAT
    shutil.copyfile(uf2_path, dest)
    _sync_fs()
    print(f"Waiting up to {wait_seconds}s for CIRCUITPY drive to mount...")
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        cp = find_circuitpy_drive()
        if cp is not None and (cp / "boot_out.txt").is_file():
            ver, _ = read_circuitpy_version(cp)
            print(f"  [ready] Mounted {cp} (CircuitPython {ver or 'unknown'})")
            return cp
        time.sleep(0.5)
    print("  [warn]  Timed out waiting for CIRCUITPY; check /Volumes or Finder.")
    return None


def cmd_install_cp(args: argparse.Namespace) -> int:
    cfg = load_target(args.target)
    uf2_path, ver, _ = fetch_latest_cp_uf2(cfg["board"], version=args.version)
    print(f"Using CircuitPython {ver} ({uf2_path.name})")
    flash_uf2_to_rp2(uf2_path, wait_seconds=args.wait)
    return 0


def cmd_deploy(args: argparse.Namespace) -> int:
    cfg = load_target(args.target)
    project_dir: Path | None = cfg.get("project_dir")
    if project_dir is None:
        raise SystemExit("ERROR: deploy requires a firmware project folder containing manifest.json")

    cp = find_circuitpy_drive()
    if cp is None:
        rp2 = find_rp2_bootloader()
        if rp2 is not None and args.auto_flash:
            uf2_path, ver, _ = fetch_latest_cp_uf2(cfg["board"], version=args.version)
            print(f"Found RPI-RP2 ({rp2}) — auto-flashing CircuitPython {ver}...")
            cp = flash_uf2_to_rp2(uf2_path, wait_seconds=25)
        elif rp2 is not None:
            raise SystemExit(
                f"Found RPI-RP2 bootloader at {rp2}, but CircuitPython is not installed yet.\n"
                f"Run with --auto-flash (or run `install-cp` first)."
            )
        else:
            raise SystemExit(
                "ERROR: Neither CIRCUITPY nor RPI-RP2 drive is mounted.\n"
                "Plug in the Waveshare RP2040-Zero-M via USB-C (hold BOOT if flashing fresh)."
            )

    if cp is None:
        raise SystemExit("ERROR: CIRCUITPY did not mount after flashing.")

    ver, major = read_circuitpy_version(cp)
    print(f"Deploying '{cfg['name']}' -> {cp} (CircuitPython {ver or 'unknown'})")

    libs = cfg.get("libs", [])
    if libs:
        if major is None:
            _, _, major = fetch_latest_cp_uf2(cfg["board"])
        bundle_zip = fetch_bundle_zip(major)
        extract_libs_from_bundle(bundle_zip, libs, cp / "lib", reinstall=args.reinstall_libs)

    files = cfg.get("files", ["code.py"])
    for rel in files:
        src = project_dir / rel
        if not src.is_file():
            raise SystemExit(f"ERROR: Listed file not found: {src}")
        dst = cp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print(f"  [code]  copied {rel} -> {dst}")

    _sync_fs()
    ports = find_serial_ports()
    print("\nDeploy complete! The RP2040-Zero automatically soft-reloads code.py.")
    if ports:
        tty = next((p for p in ports if "tty." in p), ports[0])
        print(f"Watch live pedal ADC readings with:\n  screen {tty} 115200")
        print("  (Exit screen with Ctrl-A then K, then Y)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="CircuitPython flash & deploy helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="Show mounted RPI-RP2 / CIRCUITPY drives & serial ports")
    s.set_defaults(func=cmd_status)

    f = sub.add_parser("fetch", help="Prefetch latest CircuitPython UF2 & matching library bundle")
    f.add_argument("target", help="Project folder (e.g. firmware/t300rs_pedals) or board ID")
    f.add_argument("--version", default=None, help="Pin specific CircuitPython version (e.g. 9.2.8)")
    f.set_defaults(func=cmd_fetch)

    i = sub.add_parser("install-cp", help="Flash CircuitPython UF2 onto mounted RPI-RP2 drive")
    i.add_argument("target", help="Project folder (e.g. firmware/t300rs_pedals) or board ID")
    i.add_argument("--version", default=None, help="Pin specific CircuitPython version")
    i.add_argument("--wait", type=int, default=25, help="Seconds to wait for CIRCUITPY mount")
    i.set_defaults(func=cmd_install_cp)

    d = sub.add_parser("deploy", help="Install required libs and copy firmware files to CIRCUITPY")
    d.add_argument("target", help="Project folder containing manifest.json (e.g. firmware/t300rs_pedals)")
    d.add_argument(
        "--auto-flash",
        action="store_true",
        help="Automatically flash CircuitPython UF2 first if board is in RPI-RP2 bootloader mode",
    )
    d.add_argument("--version", default=None, help="Pin specific CircuitPython version if auto-flashing")
    d.add_argument(
        "--reinstall-libs",
        action="store_true",
        help="Force-overwrite libraries already present in CIRCUITPY/lib/",
    )
    d.set_defaults(func=cmd_deploy)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
