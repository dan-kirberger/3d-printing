"""Bambu Studio CLI & GUI handoff wrapper for Bambu Lab X2D workflows.

Usage:
    # Open exported STEP/3MF/STL directly in Bambu Studio GUI (recommended for review & Cloud print)
    uv run python tools/bambu_studio.py open exports/my_part.step

    # Inspect model metadata via Bambu Studio CLI
    uv run python tools/bambu_studio.py info exports/my_part.3mf

    # Arrange/orient/slice via Bambu Studio CLI (requires a .3mf with profiles or --settings)
    uv run python tools/bambu_studio.py slice exports/my_part.3mf -o exports/my_part_sliced.gcode.3mf
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_BAMBU_PATHS = [
    # Windows
    Path(r"C:\Program Files\Bambu Studio\bambu-studio.exe"),
    Path(r"C:\Program Files (x86)\Bambu Studio\bambu-studio.exe"),
    # macOS
    Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"),
    Path.home() / "Applications/BambuStudio.app/Contents/MacOS/BambuStudio",
    # Linux
    Path("/usr/bin/bambu-studio"),
    Path("/usr/local/bin/bambu-studio"),
]


def find_bambu_studio() -> Path:
    env_path = os.environ.get("BAMBU_STUDIO_EXE")
    if env_path and Path(env_path).exists():
        return Path(env_path)
    which = (
        shutil.which("bambu-studio")
        or shutil.which("bambu-studio.exe")
        or shutil.which("BambuStudio")
    )
    if which:
        return Path(which)
    for candidate in DEFAULT_BAMBU_PATHS:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "Could not find Bambu Studio binary. Install Bambu Studio or set BAMBU_STUDIO_EXE."
    )


def cmd_open(exe: Path, files: list[Path], detach: bool = False) -> int:
    resolved: list[str] = []
    for f in files:
        if not f.exists():
            print(f"Error: File not found: {f}", file=sys.stderr)
            return 1
        target = f
        # Bambu Studio CLI args accept .3mf/.stl/.obj/etc., while .step is GUI-import only
        if f.suffix.lower() in {".step", ".stp"}:
            sibling_3mf = f.with_suffix(".3mf")
            if sibling_3mf.exists():
                print(
                    f"Note: Bambu Studio CLI does not accept {f.suffix} directly; "
                    f"opening high-res sibling {sibling_3mf.name} instead "
                    f"(you can still drag-and-drop {f.name} into Bambu Studio)."
                )
                target = sibling_3mf
            else:
                print(
                    f"Warning: Bambu Studio CLI may reject {f.suffix} files directly. "
                    "Use .3mf or .stl for CLI launch, or drag-and-drop .step into Bambu Studio.",
                    file=sys.stderr,
                )
        resolved.append(str(target.resolve()))

    print(f"Launching Bambu Studio with: {', '.join(resolved)}")
    if sys.platform == "darwin":
        # macOS LaunchServices cleanly hands files to BambuStudio.app (even if already open)
        subprocess.run(["open", "-a", "BambuStudio", *resolved], check=False)
        return 0

    startupinfo = None
    if os.name == "nt":
        # Override any inherited SW_HIDE from headless/agent terminal runners
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 1  # SW_SHOWNORMAL

    if detach:
        popen_kwargs: dict = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
            "startupinfo": startupinfo,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        subprocess.Popen([str(exe), *resolved], **popen_kwargs)
        return 0

    result = subprocess.run([str(exe), *resolved], startupinfo=startupinfo)
    return result.returncode


def cmd_info(exe: Path, file_path: Path) -> int:
    if not file_path.exists():
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        return 1
    cmd = [str(exe), "--info", str(file_path.resolve())]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout.strip())
    if result.stderr:
        print(result.stderr.strip(), file=sys.stderr)
    return result.returncode


def cmd_slice(
    exe: Path,
    input_file: Path,
    output_3mf: Path | None,
    plate: int,
    arrange: bool,
    orient: bool,
    settings: str | None,
    filaments: str | None,
) -> int:
    if not input_file.exists():
        print(f"Error: File not found: {input_file}", file=sys.stderr)
        return 1

    out_path = (
        output_3mf.resolve()
        if output_3mf
        else input_file.resolve().with_name(f"{input_file.stem}.sliced.3mf")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [str(exe)]
    if arrange:
        cmd += ["--arrange", "1"]
    if orient:
        cmd += ["--orient"]
    if settings:
        cmd += ["--load-settings", settings]
    if filaments:
        cmd += ["--load-filaments", filaments]
    cmd += ["--slice", str(plate), "--export-3mf", str(out_path), str(input_file.resolve())]

    print("Running:", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout.strip())
    if result.stderr:
        print(result.stderr.strip(), file=sys.stderr)
    if result.returncode == 0:
        print(f"Sliced 3MF written to: {out_path}")
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Bambu Studio helper for Bambu Lab X2D.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_open = sub.add_parser("open", help="Open 3MF/STL file(s) in Bambu Studio GUI")
    p_open.add_argument("files", nargs="+", type=Path)
    p_open.add_argument("--detach", action="store_true", help="Return immediately instead of waiting")

    p_info = sub.add_parser("info", help="Print model metadata using Bambu Studio CLI")
    p_info.add_argument("file", type=Path)

    p_slice = sub.add_parser("slice", help="Slice a project via Bambu Studio CLI")
    p_slice.add_argument("file", type=Path)
    p_slice.add_argument("-o", "--output", type=Path, default=None)
    p_slice.add_argument("--plate", type=int, default=0, help="0 = all plates, 1..N = specific plate")
    p_slice.add_argument("--arrange", action="store_true", help="Auto-arrange objects on build plate")
    p_slice.add_argument("--orient", action="store_true", help="Auto-orient objects")
    p_slice.add_argument("--settings", type=str, default=None, help="machine.json;process.json")
    p_slice.add_argument("--filaments", type=str, default=None, help="filament1.json;filament2.json")

    args = parser.parse_args()
    exe = find_bambu_studio()

    if args.command == "open":
        return cmd_open(exe, args.files, detach=args.detach)
    if args.command == "info":
        return cmd_info(exe, args.file)
    if args.command == "slice":
        return cmd_slice(
            exe,
            args.file,
            args.output,
            args.plate,
            args.arrange,
            args.orient,
            args.settings,
            args.filaments,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
