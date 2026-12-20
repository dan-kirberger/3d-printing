"""Build every model into a browsable bundle for the studio web app (`studio/`).

For each `models/*.py` it writes, under `<out>/models/<stem>/<key>/`:
  model.glb    one mesh node per body, named `p<part>_m<mesh>` (Z-up, millimetres)
  thumb.png    transparent isometric thumbnail
  <stem>.step / .3mf / .stl   downloads for Bambu Studio
  meta.json    metrics (same as inspect_part), PASS/WARN/FAIL checks, parts and colours

`<key>` hashes the model file, the model files it imports, `models/lib/` and the export
tools, so an unchanged model is reused instead of rebuilt. `<out>/catalog.json` lists every
model plus the projects parsed from MODELS.md, and `<out>/status.json` shows progress while
a run is going.

Usage:
    uv run python tools/studio_export.py                      # everything, reusing the cache
    uv run python tools/studio_export.py desk_cable_clip --force
    uv run python tools/studio_export.py --out .cache/studio/out --fetch-vendor
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Bump to rebuild every model after changing what this script writes.
EXPORT_VERSION = 4

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / ".cache" / "studio" / "out"

# Same tessellation as inspect_part, so metrics match what the agents see.
TESS_LINEAR_MM = 0.05
TESS_ANGULAR_RAD = 0.1

DEFAULT_RGB = (0.24, 0.72, 0.56)
# Colours for the parts of an uncoloured multi-part model (assemblies).
PART_PALETTE = [
    (0.24, 0.72, 0.56),
    (0.33, 0.52, 0.86),
    (0.93, 0.62, 0.24),
    (0.80, 0.36, 0.55),
    (0.55, 0.45, 0.85),
    (0.85, 0.78, 0.30),
    (0.30, 0.70, 0.80),
    (0.62, 0.62, 0.66),
    (0.86, 0.42, 0.35),
    (0.45, 0.75, 0.35),
]

# Boards (as in tools/sim/video.py) and cables, coloured by the simulator's slack check.
HARDWARE_PALETTE = [(0.11, 0.44, 0.27), (0.18, 0.31, 0.52), (0.24, 0.26, 0.31), (0.56, 0.60, 0.66)]
CABLE_RGB = {"PASS": (0.92, 0.89, 0.80), "WARN": (0.96, 0.62, 0.14), "FAIL": (0.90, 0.24, 0.20)}
# Vendor boards are dense; a coarser mesh keeps the GLB small and still reads fine on screen.
HARDWARE_TESS = (0.1, 0.3)

STATUS_BY_MARK = {"x": "done", "/": "in_progress", " ": "planned"}


# ---------------------------------------------------------------------------
# MODELS.md -> projects (pure, tested)
# ---------------------------------------------------------------------------

_PROJECT_RE = re.compile(r"^- \[(.)\] \*\*(.+?)\*\*")
_LINK_RE = re.compile(r"\]\(((?:models|docs)/[^)\s#]+)\)")
_NEXT_RE = re.compile(r"\*Status / Next step\*:\s*(.+)")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "project"


def _clean_md(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("`", "").replace("**", "").strip()


def summarize_doc(doc: str | None) -> str:
    """First paragraph of a module docstring; a reST heading becomes "Heading: first paragraph"."""
    underline = re.compile(r"[=\-~^*#]{3,}")
    lines = [ln.strip() for ln in (doc or "").strip().splitlines()]
    para: list[str] = []
    for i, ln in enumerate(lines):
        if underline.fullmatch(ln):
            continue
        if not ln:
            if para and not para[-1].endswith(":"):
                break
            continue
        heading = i + 1 < len(lines) and bool(underline.fullmatch(lines[i + 1]))
        para.append(ln.rstrip(".:") + ":" if heading else ln)
    return " ".join(para).replace("`", "")


# Print-only advisories that mean nothing for a reference assembly (parts are printed separately).
ASSEMBLY_IGNORED_WARNINGS = ("overhang", "bed contact")


def parse_models_index(md_text: str) -> list[dict[str, Any]]:
    """Group MODELS.md into projects: each top-level `- [x] **Title**` bullet and its sub-bullets.

    Returns dicts with id, title, status (done/in_progress/planned), section, models (stems in
    order of first mention), docs (repo-relative paths) and next_step (the *Status / Next step*
    line, if any).
    """
    projects: list[dict[str, Any]] = []
    section = ""
    current: dict[str, Any] | None = None
    seen_ids: set[str] = set()

    for line in md_text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            current = None
            continue
        match = _PROJECT_RE.match(line)
        if match:
            title = _clean_md(match.group(2))
            pid = slugify(title)
            while pid in seen_ids:
                pid += "-x"
            seen_ids.add(pid)
            current = {
                "id": pid,
                "title": title,
                "status": STATUS_BY_MARK.get(match.group(1).lower(), "planned"),
                "section": section,
                "models": [],
                "docs": [],
                "next_step": None,
            }
            projects.append(current)
        elif current is None or not (line.startswith(" ") or line.strip() == ""):
            current = None
            continue

        for target in _LINK_RE.findall(line):
            if target.startswith("models/") and target.endswith(".py") and "/lib/" not in target:
                stem = Path(target).stem
                if stem not in current["models"]:
                    current["models"].append(stem)
            elif target.startswith("docs/") and target.endswith(".md"):
                if target not in current["docs"]:
                    current["docs"].append(target)
        next_match = _NEXT_RE.search(line)
        if next_match:
            current["next_step"] = _clean_md(next_match.group(1))

    return projects


# ---------------------------------------------------------------------------
# Cache keys (pure, tested)
# ---------------------------------------------------------------------------

def _imported_names(text: str) -> set[str]:
    """Module names a script imports, with any `models.` prefix removed (`from models import a, b` too)."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                names.add(parts[1] if parts[0] == "models" and len(parts) > 1 else parts[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            parts = node.module.split(".")
            if parts == ["models"]:
                names.update(alias.name for alias in node.names)
            else:
                names.add(parts[1] if parts[0] == "models" else parts[0])
    return names


def model_dependencies(path: Path, model_paths: dict[str, Path]) -> list[Path]:
    """Model scripts that `path` imports, directly or through other models (not models/lib)."""
    seen: dict[str, Path] = {}
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            text = current.read_text(encoding="utf-8")
        except OSError:
            continue
        for name in _imported_names(text):
            dep = model_paths.get(name)
            if dep is not None and dep != path and name not in seen:
                seen[name] = dep
                stack.append(dep)
    return [seen[k] for k in sorted(seen)]


def declares_assembly_spec(path: Path) -> bool:
    try:
        return "ASSEMBLY_SPEC" in path.read_text(encoding="utf-8")
    except OSError:
        return False


def simulator_inputs(repo: Path) -> list[Path]:
    """Extra inputs for models with an ASSEMBLY_SPEC: the simulator decides cable routes and checks."""
    files = sorted((repo / "tools" / "sim").glob("*.py")) + [repo / "tools" / "simulate_assembly.py"]
    return [p for p in files if p.exists()]


def shared_inputs(repo: Path) -> list[Path]:
    """Files that can change any model's output."""
    files = sorted(p for p in (repo / "models" / "lib").rglob("*") if p.is_file() and p.suffix in {".py", ".json"})
    files += [repo / "tools" / "inspect_part.py", repo / "tools" / "studio_export.py"]
    return [p for p in files if p.exists() and "__pycache__" not in p.parts]


def cache_key(path: Path, deps: list[Path], shared: list[Path]) -> str:
    digest = hashlib.sha256(f"v{EXPORT_VERSION}".encode())
    for p in [path, *deps, *shared]:
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    return digest.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


def _rgb(color: Any) -> tuple[float, float, float] | None:
    if color is None:
        return None
    try:
        c = tuple(color)
        return (float(c[0]), float(c[1]), float(c[2]))
    except Exception:
        return None


def _children(shape: Any) -> list[Any]:
    from build123d import Compound

    if isinstance(shape, Compound):
        kids = list(shape.children or [])
        loc = getattr(shape, "location", None)
        if loc is not None and (
            any(abs(v) > 1e-12 for v in loc.position)
            or any(abs(v) > 1e-12 for v in loc.orientation)
        ):
            out = []
            for kid in kids:
                moved = kid.moved(loc)
                if getattr(kid, "label", "") and not getattr(moved, "label", ""):
                    moved.label = kid.label
                if getattr(kid, "color", None) is not None and getattr(moved, "color", None) is None:
                    moved.color = kid.color
                out.append(moved)
            return out
        return kids
    return []


def split_parts(shape: Any) -> list[tuple[str, Any, tuple[float, float, float] | None]]:
    """Top-level parts of a model: the children of a multi-child Compound, else the shape itself."""
    kids = _children(shape)
    if len(kids) > 1:
        out = []
        for i, kid in enumerate(kids):
            out.append(((getattr(kid, "label", "") or f"part {i + 1}"), kid, _rgb(getattr(kid, "color", None))))
        return out
    return [((getattr(shape, "label", "") or "body"), shape, _rgb(getattr(shape, "color", None)))]


def leaf_shapes(shape: Any, inherited: tuple[float, float, float] | None, depth: int = 0) -> list[tuple[Any, Any]]:
    """Bodies to mesh separately inside one part (nested compounds keep their own colours)."""
    kids = _children(shape)
    if kids and depth < 6:
        out = []
        for kid in kids:
            out.extend(leaf_shapes(kid, _rgb(getattr(kid, "color", None)) or inherited, depth + 1))
        return out
    return [(shape, inherited)]


def mesh_shape(shape: Any, tmpdir: Path, idx: int, tess: tuple[float, float] = (TESS_LINEAR_MM, TESS_ANGULAR_RAD)):
    """Tessellate one body exactly as inspect_part does (STL round-trip, welded vertices)."""
    import trimesh
    from build123d import export_stl

    stl = tmpdir / f"leaf_{idx}.stl"
    export_stl(shape, str(stl), tolerance=tess[0], angular_tolerance=tess[1])
    loaded = trimesh.load(stl, force="mesh")
    if isinstance(loaded, trimesh.Scene):
        geoms = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
        loaded = trimesh.util.concatenate(geoms) if geoms else None
    return loaded


def tube_mesh(points: list[tuple[float, float, float]], radius: float):
    """A display-only tube along a polyline: a cylinder per segment plus a ball at each joint."""
    import numpy as np
    import trimesh

    pts = np.asarray(points, dtype=float)
    pieces = []
    for a, b in zip(pts[:-1], pts[1:], strict=True):
        if np.linalg.norm(b - a) > 1e-6:
            pieces.append(trimesh.creation.cylinder(radius=radius, segment=[a, b], sections=16))
    for p in pts:
        ball = trimesh.creation.icosphere(subdivisions=2, radius=radius)
        ball.apply_translation(p)
        pieces.append(ball)
    return trimesh.util.concatenate(pieces)


def assembly_layers(
    spec: Any, scene: Any, parts_meta: list[dict[str, Any]], tmpdir: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Add the spec's boards and simulated cable routes to the scene; return `(simulation, keyframes)`.

    Hardware is placed exactly as the simulator places it (same frame as `build()` for our
    assemblies). Cables come from the simulator's routed polylines, so what you see is what was
    checked. Neither counts towards the printed-part metrics.
    """
    from models.lib.vendor_parts import build_proxy_solid
    from tools.sim.kinematics import export_assembly_keyframes, place_shape
    from tools.simulate_assembly import simulate_assembly

    for i, hw in enumerate(spec.hardware):
        try:
            raw = hw.builder() if hw.builder is not None else build_proxy_solid(hw.vendor_part_id)
            mesh = mesh_shape(place_shape(raw, hw.location, hw.rotation_deg), tmpdir, 10_000 + i, HARDWARE_TESS)
        except Exception as exc:  # a missing vendor STEP must not sink the whole model
            print(f"    hardware {hw.id}: {type(exc).__name__}: {exc}", flush=True)
            continue
        if mesh is None or len(mesh.faces) == 0:
            continue
        name = f"p{len(parts_meta)}_m0"
        rgb = HARDWARE_PALETTE[i % len(HARDWARE_PALETTE)]
        scene.add_geometry(mesh, node_name=name, geom_name=name)
        parts_meta.append({"name": hw.id, "nodes": [name], "colors": [list(rgb)], "kind": "electronics",
                           "info": hw.vendor_part_id})

    t0 = time.perf_counter()
    report = simulate_assembly(spec)
    elapsed = time.perf_counter() - t0
    diameters = {c.id: c.wire_diameter_mm for c in spec.cables}
    cables = []
    for route in report.cable_routes:
        status = route.status.value
        cables.append({
            "id": route.cable_id, "port_a": route.port_a, "port_b": route.port_b, "status": status,
            "length_mm": route.cable_length_mm, "routed_mm": route.routed_length_mm,
            "bend_mm": route.bend_allowance_mm, "slack_mm": route.slack_mm, "message": route.message,
        })
        if len(route.waypoints_3d) < 2:
            continue
        name = f"p{len(parts_meta)}_m0"
        rgb = CABLE_RGB.get(status, CABLE_RGB["PASS"])
        scene.add_geometry(tube_mesh(route.waypoints_3d, diameters.get(route.cable_id, 2.0) / 2), node_name=name,
                           geom_name=name)
        parts_meta.append({"name": route.cable_id, "nodes": [name], "colors": [list(rgb)], "kind": "cable",
                           "info": f"{route.port_a} → {route.port_b} · slack {route.slack_mm:+.1f} mm",
                           "status": status})

    checks = [{"category": c.category, "name": c.name, "status": c.status.value, "message": c.message}
              for c in report.checks]
    counts = {s: sum(1 for c in checks if c["status"] == s) for s in ("PASS", "WARN", "FAIL", "SKIP")}
    sim_summary = {"elapsed_s": round(elapsed, 1), "counts": counts, "checks": checks, "cables": cables}
    keyframes = export_assembly_keyframes(spec, report)
    return sim_summary, keyframes


def render_thumbnail(mesh: Any, out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import trimesh

    from tools import inspect_part

    verts, faces = mesh.vertices.copy(), mesh.faces.copy()
    rgb = mesh.metadata.get("face_base_rgb")
    if len(faces) < 12000:
        max_edge = max(float(max(mesh.extents)) / 10.0, 2.0)
        try:
            verts, faces, idx = trimesh.remesh.subdivide_to_size(
                verts, faces, max_edge=max_edge, max_iter=10, return_index=True
            )
            if rgb is not None:
                rgb = rgb[idx]
        except ValueError:
            pass
    normals = trimesh.Trimesh(vertices=verts, faces=faces, process=False).face_normals

    fig, ax = plt.subplots(figsize=(3.2, 3.2), dpi=110)
    inspect_part._render_view(
        ax, verts, faces, normals, np.empty((0, 2, 3)),
        np.array([1.0, -1.0, 0.8]), np.array([0.0, 0.0, 1.0]), "", None, rgb,
    )
    ax.set_title("")
    ax.axis("off")
    ax.set_facecolor((0, 0, 0, 0))
    fig.patch.set_alpha(0.0)
    fig.savefig(out_path, transparent=True, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def export_model(path: Path, out_dir: Path, rel_path: str) -> dict[str, Any]:
    """Build one model script and write its bundle into `out_dir`. Returns its meta dict."""
    import numpy as np
    import trimesh

    from tools import inspect_part, validate_models

    t0 = time.perf_counter()
    module = validate_models._load_module(path)
    is_assembly = validate_models.is_assembly_model(path, module)
    shape = validate_models._extract_shape(module, path)
    t_build = time.perf_counter() - t0

    parts_meta: list[dict[str, Any]] = []
    scene = trimesh.Scene()
    all_meshes = []
    face_rgb = []
    watertight = True
    winding = True
    spec = getattr(module, "ASSEMBLY_SPEC", None)
    if spec is not None and getattr(spec, "parts", None):
        from tools.sim.kinematics import place_shape

        parts = []
        for ps in spec.parts:
            placed = place_shape(ps.builder(), ps.final_location, ps.final_rotation_deg)
            rgb = _rgb(getattr(placed, "color", None)) or _rgb(ps.color)
            parts.append((ps.id, placed, rgb))
    else:
        parts = split_parts(shape)
    multi = len(parts) > 1

    with tempfile.TemporaryDirectory() as td:
        leaf_idx = 0
        for p_i, (label, part, part_rgb) in enumerate(parts):
            default = PART_PALETTE[p_i % len(PART_PALETTE)] if multi else DEFAULT_RGB
            nodes = []
            colors = []
            for m_i, (leaf, leaf_rgb) in enumerate(leaf_shapes(part, part_rgb)):
                mesh = mesh_shape(leaf, Path(td), leaf_idx)
                leaf_idx += 1
                if mesh is None or len(mesh.faces) == 0:
                    continue
                rgb = leaf_rgb or default
                name = f"p{p_i}_m{m_i}"
                scene.add_geometry(mesh, node_name=name, geom_name=name)
                nodes.append(name)
                colors.append([round(c, 3) for c in rgb])
                all_meshes.append(mesh)
                face_rgb.append(np.tile(np.array(rgb, dtype=float), (len(mesh.faces), 1)))
                watertight = watertight and bool(mesh.is_watertight)
                winding = winding and bool(mesh.is_winding_consistent)
            if nodes:
                parts_meta.append({"name": label, "nodes": nodes, "colors": colors, "kind": "printed"})

        simulation = None
        keyframes = None
        if spec is not None:
            try:
                simulation, keyframes = assembly_layers(spec, scene, parts_meta, Path(td))
            except Exception as exc:
                simulation = {"error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(limit=8)}

    if not all_meshes:
        raise RuntimeError("Model produced no geometry.")

    combined = trimesh.util.concatenate(all_meshes) if len(all_meshes) > 1 else all_meshes[0].copy()
    if len(all_meshes) > 1:
        combined.metadata["multi_body_watertight"] = watertight
        combined.metadata["multi_body_winding"] = winding
        combined.metadata["multi_body_count"] = len(all_meshes)
    combined.metadata["face_base_rgb"] = np.vstack(face_rgb)

    metrics = inspect_part.analyze_mesh(combined)
    errors, warnings = validate_models.evaluate_metrics(metrics, is_assembly=is_assembly)
    if is_assembly:
        warnings = [w for w in warnings if not any(k in w.lower() for k in ASSEMBLY_IGNORED_WARNINGS)]

    out_dir.mkdir(parents=True, exist_ok=True)
    scene.export(out_dir / "model.glb")
    render_thumbnail(combined, out_dir / "thumb.png")
    downloads = inspect_part._export_build123d_shape(shape, path.stem, out_dir)
    files_map: dict[str, str] = {
        "glb": "model.glb",
        "thumb": "thumb.png",
        **{kind: p.name for kind, p in downloads.items()},
    }
    if keyframes is not None and keyframes.get("phases"):
        _write_json(out_dir / "assembly.json", keyframes)
        files_map["assembly"] = "assembly.json"

    return {
        "name": path.stem,
        "path": rel_path,
        "summary": summarize_doc(module.__doc__),
        "is_assembly": is_assembly,
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
        "parts": parts_meta,
        "simulation": simulation,
        "files": files_map,
        "timing_s": {"build": round(t_build, 2), "total": round(time.perf_counter() - t0, 2)},
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, timeout=30, check=False
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def last_change(repo: Path, rel_path: str) -> dict[str, str] | None:
    line = _git(repo, "log", "-1", "--format=%H%x1f%cI%x1f%s", "--", rel_path)
    if not line:
        return None
    sha, when, subject = (line.split("\x1f") + ["", "", ""])[:3]
    return {"commit": sha, "date": when, "subject": subject}


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def run(repo: Path, out: Path, only: list[str], force: bool) -> int:
    model_paths = {
        p.stem: p for p in sorted((repo / "models").glob("*.py")) if not p.name.startswith("_")
    }
    targets = [s for s in model_paths if not only or s in only]
    unknown = [s for s in only if s not in model_paths]
    if unknown:
        print(f"Unknown model(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    out.mkdir(parents=True, exist_ok=True)
    models_root = out / "models"
    shared = shared_inputs(repo)
    sim_inputs = simulator_inputs(repo)
    head = _git(repo, "rev-parse", "HEAD")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")

    previous: dict[str, Any] = {}
    catalog_path = out / "catalog.json"
    if catalog_path.exists():
        try:
            previous = {m["name"]: m for m in json.loads(catalog_path.read_text("utf-8")).get("models", [])}
        except (ValueError, KeyError):
            previous = {}

    entries: dict[str, dict[str, Any]] = {}
    built = reused = failed = 0
    for i, stem in enumerate(model_paths):
        path = model_paths[stem]
        rel = path.relative_to(repo).as_posix()
        inputs = shared + (sim_inputs if declares_assembly_spec(path) else [])
        key = cache_key(path, model_dependencies(path, model_paths), inputs)
        bundle = models_root / stem / key
        meta_path = bundle / "meta.json"

        if stem not in targets:
            if stem in previous:
                entries[stem] = previous[stem]
            continue

        _write_json(out / "status.json", {
            "state": "running", "started": started, "commit": head,
            "index": i + 1, "total": len(model_paths), "current": stem,
        })

        if meta_path.exists() and not force:
            meta = json.loads(meta_path.read_text("utf-8"))
            reused += 1
            print(f"[{i + 1}/{len(model_paths)}] {stem}: cached", flush=True)
        else:
            print(f"[{i + 1}/{len(model_paths)}] {stem}: building...", flush=True)
            if bundle.exists():
                shutil.rmtree(bundle)
            try:
                meta = export_model(path, bundle, rel)
                built += 1
                print(f"    {meta['status']} in {meta['timing_s']['total']} s", flush=True)
            except Exception as exc:  # one broken model must not stop the rest
                failed += 1
                meta = {
                    "name": stem, "path": rel, "summary": "", "is_assembly": stem.endswith("_assembly"),
                    "status": "ERROR", "errors": [f"{type(exc).__name__}: {exc}"], "warnings": [],
                    "metrics": None, "parts": [], "files": {},
                    "traceback": traceback.format_exc(limit=8),
                }
                print(f"    ERROR {type(exc).__name__}: {exc}", flush=True)
                bundle.mkdir(parents=True, exist_ok=True)
            meta["key"] = key
            _write_json(meta_path, meta)

        meta["key"] = key
        meta["base"] = f"models/{stem}/{key}/"
        meta["last_change"] = last_change(repo, rel)
        entries[stem] = meta

        # Keep only the current bundle for this model.
        for old in (models_root / stem).iterdir():
            if old.is_dir() and old.name != key:
                shutil.rmtree(old, ignore_errors=True)

    # Drop bundles for models that no longer exist.
    if models_root.exists():
        for old in models_root.iterdir():
            if old.is_dir() and old.name not in model_paths:
                shutil.rmtree(old, ignore_errors=True)

    index_path = repo / "MODELS.md"
    projects = parse_models_index(index_path.read_text("utf-8")) if index_path.exists() else []
    project_docs = {p.stem: p.relative_to(repo).as_posix() for p in (repo / "docs" / "projects").glob("*.md")
                    if p.name != "README.md"}

    catalog = {
        "version": EXPORT_VERSION,
        "commit": head,
        "commit_subject": _git(repo, "log", "-1", "--format=%s"),
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "github": "https://github.com/dan-kirberger/3d-printing",
        "projects": projects,
        "project_docs": project_docs,
        "models": [entries[s] for s in model_paths if s in entries],
    }
    _write_json(catalog_path, catalog)
    _write_json(out / "status.json", {
        "state": "done", "started": started, "finished": catalog["built_at"], "commit": head,
        "built": built, "reused": reused, "failed": failed, "total": len(model_paths),
    })
    print(f"Done: {built} built, {reused} cached, {failed} failed -> {catalog_path}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export every model as a web bundle for the studio app.")
    parser.add_argument("models", nargs="*", help="Model stems to (re)build; default all")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--repo", type=Path, default=REPO_ROOT,
                        help="Checkout to build (default: the one this script is in)")
    parser.add_argument("--force", action="store_true", help="Rebuild even when the cache key matches")
    parser.add_argument("--fetch-vendor", action="store_true",
                        help="Download vendor STEP models first (assemblies that load real boards need them)")
    args = parser.parse_args(argv)

    repo = args.repo.resolve()
    # Import tools/ and models/lib/ from the checkout being built, not from this script's copy.
    sys.path.insert(0, str(repo))
    os.environ.setdefault("MPLCONFIGDIR", str(repo / ".cache" / "matplotlib"))

    if args.fetch_vendor:
        subprocess.run([sys.executable, str(repo / "tools" / "fetch_cad_part.py"), "--all"], cwd=repo, check=False)

    return run(repo, args.out.resolve(), args.models, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
