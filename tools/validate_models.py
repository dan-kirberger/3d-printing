"""Batch build & printability validator for parametric build123d CAD models.

Designed for both local pre-commit checks and GitHub Actions CI:
- Imports `build123d` once in-process (validates all 20+ models in ~30-40s).
- Checks watertightness, face winding, Z=0 bed seating, bed contact, and
  Bambu Lab X2D build-volume fit for printable models.
- Validates multi-plate `*_assembly.py` scripts for build integrity,
  watertightness, and optional `verify_fit()` checks.
- Supports `--changed-from <git-ref>` for fast PR runs and `--markdown-summary`
  for GitHub Actions Job Summary tables.

Usage:
    uv run python tools/validate_models.py
    uv run python tools/validate_models.py models/desk_cable_clip.py
    uv run python tools/validate_models.py --changed-from origin/main
    uv run python tools/validate_models.py --markdown-summary "$GITHUB_STEP_SUMMARY"
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import inspect_part  # noqa: E402

# Files whose modification triggers full validation of every CAD model in models/
FULL_REBUILD_TRIGGERS = (
    "models/lib/",
    "tools/inspect_part.py",
    "tools/validate_models.py",
    "tools/simulate_assembly.py",
    "tools/sim/",
    "pyproject.toml",
    "uv.lock",
    ".github/workflows/ci.yml",
)

Z_BED_TOLERANCE_MM = 0.25


@dataclass
class ModelValidationResult:
    """Validation outcome for a single parametric CAD script."""

    path: str
    name: str
    is_assembly: bool
    status: str  # "PASS" | "WARN" | "FAIL"
    elapsed_s: float
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


def discover_all_models(models_dir: Path | None = None) -> list[Path]:
    """Return sorted top-level parametric CAD scripts in `models/*.py`."""
    root = models_dir or (REPO_ROOT / "models")
    return sorted(
        p for p in root.glob("*.py") if p.is_file() and not p.name.startswith("_")
    )


def is_assembly_model(path: Path, module: Any | None = None) -> bool:
    """Determine whether a model script is a multi-plate reference assembly."""
    if path.stem.endswith("_assembly"):
        return True
    return bool(module is not None and getattr(module, "IS_MULTI_PLATE_ASSEMBLY", False))


def evaluate_metrics(
    metrics: dict[str, Any],
    *,
    is_assembly: bool,
    z_tolerance_mm: float = Z_BED_TOLERANCE_MM,
) -> tuple[list[str], list[str]]:
    """Classify `inspect_part.analyze_mesh` metrics into hard errors and soft warnings."""
    errors: list[str] = []
    warnings: list[str] = []

    if metrics.get("triangle_count", 0) <= 0:
        errors.append("Generated mesh has zero triangles.")
    if not metrics.get("is_watertight", False):
        errors.append("Mesh is NOT watertight/manifold.")
    if not metrics.get("is_winding_consistent", False):
        errors.append("Mesh face winding is inconsistent.")

    if not is_assembly:
        if not metrics.get("fits_x2d_single_nozzle", False):
            ext = metrics.get("extents_mm", {})
            errors.append(
                f"Exceeds X2D single-nozzle volume ({ext.get('x')}x{ext.get('y')}x{ext.get('z')} mm > "
                f"{inspect_part.X2D_SINGLE_NOZZLE_MM[0]}x{inspect_part.X2D_SINGLE_NOZZLE_MM[1]}x"
                f"{inspect_part.X2D_SINGLE_NOZZLE_MM[2]} mm)."
            )
        min_z = float(metrics.get("bounds_mm", {}).get("min", [0.0, 0.0, 0.0])[2])
        if abs(min_z) > z_tolerance_mm:
            errors.append(
                f"Part bottom is not seated flat on Z=0 (min_z={min_z:.2f} mm; tolerance ±{z_tolerance_mm} mm)."
            )
        bed_contact = float(metrics.get("bed_contact_mm2", 0.0))
        if bed_contact <= 0.0:
            errors.append("Zero bed contact area at Z=0.")

    # Preserve non-blocking printability advisories as warnings
    for w in metrics.get("warnings", []):
        if w.startswith("Mesh is NOT watertight") or w.startswith("Mesh face winding"):
            continue
        if w.startswith("Exceeds X2D single-nozzle"):
            continue
        if is_assembly and "Exceeds X2D" in w:
            continue
        warnings.append(w)

    return errors, warnings


def _load_module(script_path: Path) -> Any:
    """Import a model script as an isolated Python module."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location(f"_validate_{script_path.stem}", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load Python module from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _extract_shape(module: Any, script_path: Path) -> Any:
    if hasattr(module, "build") and callable(module.build):
        return module.build()
    for attr in ("part", "model", "assembly", "result"):
        if hasattr(module, attr):
            return getattr(module, attr)
    raise RuntimeError(
        f"{script_path} must define a build() function or a part/model/assembly/result variable."
    )


def validate_model(script_path: Path) -> ModelValidationResult:
    """Build, mesh, and validate a single parametric CAD script."""
    t0 = time.perf_counter()
    resolved = script_path.resolve()
    try:
        rel_path = str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        rel_path = str(resolved)

    assembly_flag = is_assembly_model(resolved)
    try:
        module = _load_module(resolved)
        assembly_flag = is_assembly_model(resolved, module)
        shape = _extract_shape(module, resolved)
        mesh = inspect_part.shape_to_trimesh(shape)
        metrics = inspect_part.analyze_mesh(mesh)
        errors, warnings = evaluate_metrics(metrics, is_assembly=assembly_flag)

        if assembly_flag and hasattr(module, "verify_fit") and callable(module.verify_fit):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                fit_res = module.verify_fit()
            output_text = buf.getvalue()
            if fit_res is False:
                errors.append("verify_fit() returned False.")
            for line in output_text.splitlines():
                if "(FAIL)" in line or line.strip().startswith("FAIL"):
                    errors.append(f"verify_fit() reported failure: {line.strip()}")

    except Exception as exc:
        elapsed = round(time.perf_counter() - t0, 2)
        return ModelValidationResult(
            path=rel_path,
            name=resolved.stem,
            is_assembly=assembly_flag,
            status="FAIL",
            elapsed_s=elapsed,
            errors=[f"{type(exc).__name__}: {exc}"],
        )

    elapsed = round(time.perf_counter() - t0, 2)
    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return ModelValidationResult(
        path=rel_path,
        name=resolved.stem,
        is_assembly=assembly_flag,
        status=status,
        elapsed_s=elapsed,
        errors=errors,
        warnings=warnings,
        metrics=metrics,
    )


def select_models_from_changed_files(
    changed_files: list[str],
    all_models: list[Path],
) -> tuple[list[Path], str]:
    """Determine which CAD models to validate given a list of repo-relative changed paths."""
    normalized = [f.replace("\\", "/").lstrip("./") for f in changed_files if f.strip()]

    for changed in normalized:
        for trigger in FULL_REBUILD_TRIGGERS:
            if changed == trigger or (trigger.endswith("/") and changed.startswith(trigger)):
                return (
                    list(all_models),
                    f"Shared CAD infrastructure changed (`{changed}`) — validating all {len(all_models)} models.",
                )

    all_by_rel = {f"models/{p.name}": p for p in all_models}
    selected: dict[str, Path] = {}
    for changed in normalized:
        if changed in all_by_rel:
            selected[changed] = all_by_rel[changed]

    # Automatically include matching `*_assembly.py` when a component part changes
    changed_stems = [p.stem for p in selected.values()]
    for model_path in all_models:
        if model_path.stem.endswith("_assembly"):
            prefix = model_path.stem.removesuffix("_assembly")
            if any(stem == prefix or stem.startswith(f"{prefix}_") for stem in changed_stems):
                selected[f"models/{model_path.name}"] = model_path

    ordered = sorted(selected.values(), key=lambda p: p.name)
    if not ordered:
        return [], "No CAD models or shared CAD libraries changed."
    return ordered, f"Validating {len(ordered)} changed CAD model(s) (plus affected assemblies)."


def git_changed_files(base_ref: str, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return files changed between `base_ref` and `HEAD`."""
    for diff_expr in (f"{base_ref}...HEAD", f"{base_ref}..HEAD", base_ref):
        proc = subprocess.run(
            ["git", "diff", "--name-only", diff_expr],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    raise RuntimeError(f"Unable to compute git diff against base ref '{base_ref}'.")


def format_markdown_summary(
    results: list[ModelValidationResult],
    reason: str = "",
) -> str:
    """Format a GitHub-Flavored Markdown table suitable for `$GITHUB_STEP_SUMMARY`."""
    lines = ["## Bambu Lab X2D — CAD Model Validation Report", ""]
    if reason:
        lines.extend([reason, ""])

    if not results:
        lines.append("_No CAD models required validation in this run._")
        return "\n".join(lines) + "\n"

    passed = sum(1 for r in results if r.status == "PASS")
    warned = sum(1 for r in results if r.status == "WARN")
    failed = sum(1 for r in results if r.status == "FAIL")
    total_time = sum(r.elapsed_s for r in results)

    lines.append(
        f"**Summary:** {len(results)} model(s) checked — "
        f"`{passed}` PASS · `{warned}` WARN · `{failed}` FAIL "
        f"(total build time: `{total_time:.1f}s`)"
    )
    lines.append("")
    lines.append("| Model | Type | Status | Dimensions (mm) | Watertight | X2D Fit | Est. PLA | Time |")
    lines.append("|---|---|---|---|---|---|---|---|")

    badge = {"PASS": "✅ PASS", "WARN": "⚠️ WARN", "FAIL": "❌ FAIL"}
    for r in results:
        kind = "Assembly" if r.is_assembly else "Part"
        if r.metrics:
            ext = r.metrics["extents_mm"]
            dims = f"{ext['x']} × {ext['y']} × {ext['z']}"
            wt = "Yes" if r.metrics["is_watertight"] else "**NO**"
            if r.is_assembly:
                fit = "Multi-plate"
            elif r.metrics["fits_x2d_dual_nozzle"]:
                fit = "Dual OK"
            elif r.metrics["fits_x2d_single_nozzle"]:
                fit = "Single OK"
            else:
                fit = "**EXCEEDS**"
            pla = f"~{r.metrics['est_pla_grams_typical']}g"
        else:
            dims, wt, fit, pla = "—", "—", "—", "—"

        lines.append(
            f"| `{r.name}` | {kind} | {badge[r.status]} | {dims} | {wt} | {fit} | {pla} | {r.elapsed_s:.2f}s |"
        )

    issues = [r for r in results if r.errors or r.warnings]
    if issues:
        lines.extend(["", "### Diagnostics & Notes", ""])
        for r in issues:
            for err in r.errors:
                lines.append(f"- ❌ **`{r.name}`**: {err}")
            for warn in r.warnings:
                lines.append(f"- ⚠️ **`{r.name}`**: {warn}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and validate parametric build123d CAD models for the Bambu Lab X2D."
    )
    parser.add_argument(
        "models",
        nargs="*",
        type=Path,
        help="Optional explicit model paths to validate (defaults to all models/*.py).",
    )
    parser.add_argument(
        "--changed-from",
        type=str,
        default=None,
        help="Validate only models affected by git diff against this ref (e.g., origin/main).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any model produces warnings (not just hard errors).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full validation report as JSON.",
    )
    parser.add_argument(
        "--markdown-summary",
        type=Path,
        default=None,
        help="Append a Markdown validation summary to this file (e.g., $GITHUB_STEP_SUMMARY).",
    )
    args = parser.parse_args(argv)

    reason = ""
    if args.models:
        targets = [p if p.is_absolute() else (REPO_ROOT / p) for p in args.models]
        missing = [p for p in targets if not p.exists()]
        if missing:
            for m in missing:
                print(f"Error: Model file not found: {m}", file=sys.stderr)
            return 1
        reason = f"Validating {len(targets)} explicitly specified CAD model(s)."
    elif args.changed_from:
        all_models = discover_all_models()
        try:
            changed = git_changed_files(args.changed_from)
            targets, reason = select_models_from_changed_files(changed, all_models)
        except RuntimeError as exc:
            print(f"Warning: {exc} Falling back to validating all models.", file=sys.stderr)
            targets = all_models
            reason = f"Fallback full validation ({len(all_models)} models)."
    else:
        targets = discover_all_models()
        reason = f"Full repository CAD validation ({len(targets)} models)."

    results = [validate_model(p) for p in targets]

    if args.markdown_summary:
        md = format_markdown_summary(results, reason=reason)
        args.markdown_summary.parent.mkdir(parents=True, exist_ok=True)
        with args.markdown_summary.open("a", encoding="utf-8") as fh:
            fh.write(md)

    failed = [r for r in results if r.status == "FAIL"]
    warned = [r for r in results if r.status == "WARN"]

    if args.json:
        payload = {
            "reason": reason,
            "total": len(results),
            "passed": sum(1 for r in results if r.status == "PASS"),
            "warned": len(warned),
            "failed": len(failed),
            "results": [asdict(r) for r in results],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(reason)
        if not results:
            print("No models to validate.")
        else:
            for r in results:
                ext = r.metrics.get("extents_mm") if r.metrics else None
                dim_str = f"{ext['x']}x{ext['y']}x{ext['z']}mm" if ext else "N/A"
                kind = "ASM " if r.is_assembly else "PART"
                print(f"[{r.status:4s}] {kind} {r.name:38s} {dim_str:20s} ({r.elapsed_s:5.2f}s)")
                for err in r.errors:
                    print(f"         ERROR: {err}")
                for warn in r.warnings:
                    print(f"         WARN : {warn}")
            print(
                f"\nResult: {len(results)} checked | "
                f"{sum(1 for r in results if r.status == 'PASS')} PASS | "
                f"{len(warned)} WARN | {len(failed)} FAIL"
            )

    if failed:
        return 1
    if args.strict and warned:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
