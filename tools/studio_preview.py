"""Export a local CAD model and upload it to Studio as a draft preview.

Usage:
    uv run python tools/studio_preview.py models/desk_cable_clip.py --url http://localhost:8790
    STUDIO_URL=http://localhost:8790 uv run python tools/studio_preview.py models/llm_deck_assembly.py --notes "v2 detent test"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from studio.previews import PreviewError, normalize_slug, validate_slug  # noqa: E402
from tools import studio_export  # noqa: E402


def resolve_model_path(target: str, repo: Path = REPO_ROOT) -> Path:
    """Resolve a model script path or bare stem (e.g. `models/foo.py` or `foo`)."""
    raw = Path(target)
    candidates = [
        raw,
        repo / raw,
        repo / "models" / (target if target.endswith(".py") else f"{target}.py"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(f"Model script not found: {target}")


def detect_git_branch(repo: Path = REPO_ROOT) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        branch = res.stdout.strip()
        return "" if branch == "HEAD" else branch
    except (OSError, subprocess.SubprocessError):
        return ""


def detect_project_for_stem(stem: str, repo: Path = REPO_ROOT) -> str:
    index_path = repo / "MODELS.md"
    if not index_path.is_file():
        return ""
    try:
        projects = studio_export.parse_models_index(index_path.read_text("utf-8"))
    except OSError:
        return ""
    for proj in projects:
        if stem in proj.get("models", []):
            return str(proj.get("title") or proj.get("id") or "")
    return ""


def zip_bundle_dir(bundle_dir: Path, zip_path: Path) -> Path:
    """Package all regular files in `bundle_dir` into a flat ZIP archive."""
    files = sorted(p for p in bundle_dir.iterdir() if p.is_file())
    if not files:
        raise RuntimeError(f"Bundle directory is empty: {bundle_dir}")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            zf.write(file_path, arcname=file_path.name)
    return zip_path


def build_and_zip_model(model_path: Path, zip_path: Path, *, repo: Path = REPO_ROOT) -> dict[str, Any]:
    """Export one model via `tools/studio_export.py`, write `meta.json`, and zip the bundle."""
    os.environ.setdefault("MPLCONFIGDIR", str(repo / ".cache" / "matplotlib"))
    try:
        rel_path = model_path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel_path = model_path.name

    with tempfile.TemporaryDirectory(prefix="studio-preview-build-") as td:
        bundle_dir = Path(td) / "bundle"
        meta = studio_export.export_model(model_path, bundle_dir, rel_path)
        (bundle_dir / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        zip_bundle_dir(bundle_dir, zip_path)
    return meta


def upload_preview(
    url: str,
    slug: str,
    zip_path: Path,
    metadata: dict[str, Any] | None = None,
    *,
    timeout: float = 120.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Upload a zipped bundle to `POST <url>/api/previews/<slug>` and return the JSON response."""
    base_url = url.strip().rstrip("/")
    if not base_url:
        raise ValueError("Studio URL is required (pass --url or set STUDIO_URL).")
    slug = validate_slug(slug)

    form_data = {
        k: str(v)
        for k, v in (metadata or {}).items()
        if v is not None and str(v).strip() != ""
    }
    endpoint = f"{base_url}/api/previews/{slug}"

    def _post(http_client: httpx.Client) -> httpx.Response:
        with open(zip_path, "rb") as fh:
            return http_client.post(
                endpoint,
                files={"bundle": (f"{slug}.zip", fh, "application/zip")},
                data=form_data,
                timeout=timeout,
            )

    if client is not None:
        resp = _post(client)
    else:
        with httpx.Client(follow_redirects=True) as owned:
            resp = _post(owned)

    if resp.status_code >= 400:
        detail = resp.text.strip()
        try:
            body = resp.json()
            if isinstance(body, dict) and body.get("detail"):
                detail = str(body["detail"])
        except ValueError:
            pass
        raise RuntimeError(f"Upload failed ({resp.status_code}): {detail}")

    return resp.json()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export a single model and upload it to Studio as an interactive 3D draft preview."
    )
    parser.add_argument("model", help="Path to model script (e.g. models/foo.py) or model stem (foo)")
    parser.add_argument(
        "--url",
        default=os.environ.get("STUDIO_URL", ""),
        help="Studio server base URL (default: STUDIO_URL env var, e.g. http://localhost:8790)",
    )
    parser.add_argument(
        "--slug",
        default="",
        help="Draft preview slug (default: normalized model stem)",
    )
    parser.add_argument("--title", default="", help="Display title shown in Studio")
    parser.add_argument("--project", default="", help="Project name/id to associate with in Studio")
    parser.add_argument("--branch", default="", help="Git branch name (default: current git branch)")
    parser.add_argument("--pr", default="", help="PR number or URL")
    parser.add_argument("--notes", default="", help="Short notes about what changed or what to inspect")
    parser.add_argument("--created-by", default="", help="Uploader name (default: server caller identity)")
    parser.add_argument("--ttl-hours", type=float, default=None, help="Preview TTL in hours (0 = no expiry)")
    parser.add_argument(
        "--fetch-vendor",
        action="store_true",
        help="Download vendor STEP models before exporting (needed for hardware assemblies)",
    )
    parser.add_argument("--timeout", type=float, default=120.0, help="HTTP upload timeout in seconds")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    base_url = (args.url or "").strip().rstrip("/")
    if not base_url:
        print(
            "Error: Studio URL is required. Pass --url <studio-url> or set STUDIO_URL "
            "(for example STUDIO_URL=http://localhost:8790).",
            file=sys.stderr,
        )
        return 2

    try:
        model_path = resolve_model_path(args.model, REPO_ROOT)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        slug = validate_slug(args.slug) if args.slug else normalize_slug(model_path.stem)
    except PreviewError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.fetch_vendor:
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "fetch_cad_part.py"), "--all"],
            cwd=REPO_ROOT,
            check=False,
        )

    branch = args.branch.strip() or detect_git_branch(REPO_ROOT)
    project = args.project.strip() or detect_project_for_stem(model_path.stem, REPO_ROOT)
    title = args.title.strip() or model_path.stem.replace("_", " ")

    metadata: dict[str, Any] = {
        "title": title,
        "project": project,
        "branch": branch,
        "pr": args.pr.strip(),
        "notes": args.notes.strip(),
        "created_by": args.created_by.strip(),
    }
    if args.ttl_hours is not None:
        metadata["ttl_hours"] = args.ttl_hours

    print(f"Exporting {model_path.name}...", flush=True)
    with tempfile.TemporaryDirectory(prefix="studio-preview-zip-") as td:
        zip_path = Path(td) / f"{slug}.zip"
        meta = build_and_zip_model(model_path, zip_path, repo=REPO_ROOT)
        zip_kb = zip_path.stat().st_size / 1024
        print(
            f"Built {meta['status']} in {meta['timing_s']['total']} s ({zip_kb:.1f} KB zip). "
            f"Uploading to {base_url}/api/previews/{slug}...",
            flush=True,
        )
        result = upload_preview(base_url, slug, zip_path, metadata, timeout=args.timeout)

    viewer_url = result.get("viewer_url") or f"#/preview/{slug}"
    full_url = f"{base_url}/{viewer_url.lstrip('/')}"
    print(f"Draft preview ready: {full_url}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
