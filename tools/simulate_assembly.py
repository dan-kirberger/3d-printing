"""Programmatic assembly simulation CLI & pluggable runner dispatcher.

Loads a declarative `ASSEMBLY_SPEC` (or `build_assembly_spec()`) from a target
assembly script, validates its schema, and dispatches requested simulation phases
to pluggable runners:
    - `tools.sim.kinematics`: `run_kinematics`, `run_retention`, `run_actuation`
    - `tools.sim.cables`:     `run_cables`
    - `models.lib.snap_fit`:  `evaluate_snap_fit_ref`
    - `tools.sim.snap_geometry`: `run_snap_geometry` (declared beams vs. real CAD)
    - `tools.sim.coverage`:   `run_coverage` (what the spec does not check)
    - `tools.sim.video`:      `render_assembly_video`

Optional runner modules that are not implemented yet are cleanly reported as
`SKIP` so independent simulation subsystems can be developed and merged in parallel.

Usage:
    uv run python tools/simulate_assembly.py models/bt_gantry_assembly.py
    uv run python tools/simulate_assembly.py models/bt_gantry_assembly.py --json
    uv run python tools/simulate_assembly.py models/bt_gantry_assembly.py --checks kinematics,retention
    uv run python tools/simulate_assembly.py models/bt_gantry_assembly.py --video --out-dir renders
    uv run python tools/simulate_assembly.py --all --no-video
    uv run python tools/simulate_assembly.py --all --no-video --markdown-summary "$GITHUB_STEP_SUMMARY"
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import importlib
import importlib.util
import json
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from models.lib.assembly_spec import AssemblySpec, SnapFitRef  # noqa: E402
from tools.sim.report import CheckResult, CheckStatus, SimulationReport  # noqa: E402

ALL_CHECKS: tuple[str, ...] = (
    "kinematics",
    "retention",
    "actuation",
    "cables",
    "snap_fits",
    "coverage",
)


def _script_declares_assembly_spec(script_path: Path) -> bool:
    """Return True if `script_path` defines top-level `ASSEMBLY_SPEC` or `build_assembly_spec()`."""
    try:
        tree = ast.parse(script_path.read_text(encoding="utf-8"), filename=str(script_path))
    except (OSError, SyntaxError):
        return False

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "build_assembly_spec":
            return True
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ASSEMBLY_SPEC":
                    return True
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "ASSEMBLY_SPEC"
        ):
            return True
    return False


def discover_assembly_specs(models_dir: Path | None = None) -> list[Path]:
    """Discover all `models/*_assembly.py` scripts declaring `ASSEMBLY_SPEC` or `build_assembly_spec()`."""
    root = models_dir if models_dir is not None else (REPO_ROOT / "models")
    if not root.is_dir():
        return []
    candidates = sorted(
        p for p in root.glob("*_assembly.py") if p.is_file() and not p.name.startswith("_")
    )
    return [p for p in candidates if _script_declares_assembly_spec(p)]


def load_assembly_spec(script_path: Path) -> AssemblySpec:
    """Import an assembly script and extract its `AssemblySpec`.

    Checks for a module-level `ASSEMBLY_SPEC` attribute first, falling back to
    calling `build_assembly_spec()` when defined.
    """
    resolved = script_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Assembly script not found: {script_path}")

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    module_name = f"_sim_assembly_{resolved.stem}_{abs(hash(str(resolved))) % 100000}"
    spec = importlib.util.spec_from_file_location(module_name, resolved)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load Python module from {script_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise

    raw_spec = getattr(module, "ASSEMBLY_SPEC", None)
    if raw_spec is None:
        factory = getattr(module, "build_assembly_spec", None)
        if callable(factory):
            raw_spec = factory()

    if raw_spec is None:
        raise RuntimeError(
            f"{script_path} must define an ASSEMBLY_SPEC attribute or build_assembly_spec() function."
        )
    if not isinstance(raw_spec, AssemblySpec):
        raise TypeError(
            f"{script_path} exported {type(raw_spec).__name__}, expected AssemblySpec."
        )
    return raw_spec


def _load_optional_callable(module_name: str, attr_name: str) -> Callable[..., Any] | None:
    """Import `module_name.attr_name`, returning `None` if the runner module/callable is absent."""
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        missing = exc.name or ""
        if missing == module_name or module_name.startswith(f"{missing}."):
            return None
        raise
    fn = getattr(module, attr_name, None)
    return fn if callable(fn) else None


def _json_safe_value(value: Any) -> Any:
    if isinstance(value, CheckStatus):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe_value(v) for k, v in value.items()}
    return str(value)


def _snap_fit_eval_to_check_result(ref: SnapFitRef, eval_result: Any) -> CheckResult:
    """Adapt the return value of `models.lib.snap_fit.evaluate_snap_fit_ref(ref)` to `CheckResult`."""
    if isinstance(eval_result, CheckResult):
        return eval_result

    if isinstance(eval_result, dict):
        data = dict(eval_result)
    elif dataclasses.is_dataclass(eval_result) and not isinstance(eval_result, type):
        data = dataclasses.asdict(eval_result)
    elif hasattr(eval_result, "__dict__"):
        data = dict(vars(eval_result))
    else:
        return CheckResult(
            category="snap_fits",
            name=ref.id,
            status=CheckStatus.PASS if bool(eval_result) else CheckStatus.FAIL,
            message=f"Snap-fit '{ref.id}' evaluated: {eval_result}",
            metrics={"part_id": ref.part_id},
        )

    # Determine status
    raw_status = data.get("status")
    status: CheckStatus
    if isinstance(raw_status, CheckStatus):
        status = raw_status
    elif isinstance(raw_status, str) and raw_status.upper() in CheckStatus._value2member_map_:
        status = CheckStatus(raw_status.upper())
    elif any(k in data for k in ("passed", "ok", "is_safe")):
        passed = bool(
            data.get("passed", data.get("ok", data.get("is_safe", False)))
        )
        warnings = data.get("warnings") or []
        if not passed:
            status = CheckStatus.FAIL
        elif warnings:
            status = CheckStatus.WARN
        else:
            status = CheckStatus.PASS
    else:
        status = CheckStatus.PASS

    # Build message
    if isinstance(data.get("message"), str) and data["message"].strip():
        message = data["message"].strip()
    elif isinstance(data.get("summary"), str) and data["summary"].strip():
        message = data["summary"].strip()
    else:
        details: list[str] = []
        if "safety_factor" in data:
            details.append(f"SF={float(data['safety_factor']):.2f}")
        if "max_strain" in data:
            details.append(f"strain={float(data['max_strain']) * 100.0:.2f}%")
        if "mating_force_n" in data:
            details.append(f"mate={float(data['mating_force_n']):.1f}N")
        if data.get("warnings"):
            details.append("warnings=" + "; ".join(str(w) for w in data["warnings"]))
        suffix = f" ({', '.join(details)})" if details else ""
        message = f"Snap-fit '{ref.id}' on part '{ref.part_id}': {status.value}{suffix}"

    # Extract metrics
    raw_metrics = data.get("metrics")
    if isinstance(raw_metrics, dict):
        metrics = {str(k): _json_safe_value(v) for k, v in raw_metrics.items()}
    else:
        excluded = {"status", "message", "summary"}
        metrics = {
            str(k): _json_safe_value(v)
            for k, v in data.items()
            if k not in excluded
        }
    metrics.setdefault("part_id", ref.part_id)

    return CheckResult(
        category="snap_fits",
        name=ref.id,
        status=status,
        message=message,
        metrics=metrics,
    )


def _dispatch_plugin(
    *,
    category: str,
    check_name: str,
    module_name: str,
    func_name: str,
    spec: AssemblySpec,
    report: SimulationReport,
) -> None:
    """Invoke a `(spec, report)` plugin runner, recording SKIP if not implemented yet."""
    try:
        runner = _load_optional_callable(module_name, func_name)
    except Exception as exc:
        report.checks.append(
            CheckResult(
                category=category,
                name=check_name,
                status=CheckStatus.FAIL,
                message=f"Failed to import {module_name}.{func_name}: {type(exc).__name__}: {exc}",
            )
        )
        return

    if runner is None:
        report.checks.append(
            CheckResult(
                category=category,
                name=check_name,
                status=CheckStatus.SKIP,
                message=f"Runner {module_name}.{func_name} is not implemented yet.",
            )
        )
        return

    try:
        runner(spec, report)
    except Exception as exc:
        report.checks.append(
            CheckResult(
                category=category,
                name=check_name,
                status=CheckStatus.FAIL,
                message=f"Runner {module_name}.{func_name} raised {type(exc).__name__}: {exc}",
            )
        )


def _dispatch_snap_fits(spec: AssemblySpec, report: SimulationReport) -> None:
    """Evaluate all `SnapFitRef` entries via `models.lib.snap_fit.evaluate_snap_fit_ref`."""
    if not spec.snap_fits:
        report.checks.append(
            CheckResult(
                category="snap_fits",
                name="snap_fit_analysis",
                status=CheckStatus.SKIP,
                message="No snap-fits declared in AssemblySpec.",
            )
        )
        return

    try:
        evaluator = _load_optional_callable("models.lib.snap_fit", "evaluate_snap_fit_ref")
    except Exception as exc:
        report.checks.append(
            CheckResult(
                category="snap_fits",
                name="snap_fit_analysis",
                status=CheckStatus.FAIL,
                message=(
                    f"Failed to import models.lib.snap_fit.evaluate_snap_fit_ref: "
                    f"{type(exc).__name__}: {exc}"
                ),
            )
        )
        return

    if evaluator is None:
        report.checks.append(
            CheckResult(
                category="snap_fits",
                name="snap_fit_analysis",
                status=CheckStatus.SKIP,
                message="Runner models.lib.snap_fit.evaluate_snap_fit_ref is not implemented yet.",
            )
        )
        return

    for ref in spec.snap_fits:
        try:
            eval_result = evaluator(ref)
            report.checks.append(_snap_fit_eval_to_check_result(ref, eval_result))
        except Exception as exc:
            report.checks.append(
                CheckResult(
                    category="snap_fits",
                    name=ref.id,
                    status=CheckStatus.FAIL,
                    message=f"Snap-fit evaluation failed: {type(exc).__name__}: {exc}",
                    metrics={"part_id": ref.part_id},
                )
            )


def _dispatch_video(
    spec: AssemblySpec,
    report: SimulationReport,
    out_dir: Path,
    video_formats: Sequence[str],
) -> None:
    """Render requested video/GIF previews via `tools.sim.video.render_assembly_video`."""
    if not video_formats:
        return

    try:
        renderer = _load_optional_callable("tools.sim.video", "render_assembly_video")
    except Exception as exc:
        report.checks.append(
            CheckResult(
                category="video",
                name="render_video",
                status=CheckStatus.FAIL,
                message=(
                    f"Failed to import tools.sim.video.render_assembly_video: "
                    f"{type(exc).__name__}: {exc}"
                ),
            )
        )
        return

    if renderer is None:
        for fmt in video_formats:
            report.checks.append(
                CheckResult(
                    category="video",
                    name=f"render_{fmt}",
                    status=CheckStatus.SKIP,
                    message="Runner tools.sim.video.render_assembly_video is not implemented yet.",
                )
            )
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    for fmt in video_formats:
        try:
            rendered_path = renderer(spec, report, out_dir, fmt=fmt)
            if rendered_path is not None:
                report.video_path = str(rendered_path)
            report.checks.append(
                CheckResult(
                    category="video",
                    name=f"render_{fmt}",
                    status=CheckStatus.PASS,
                    message=f"Rendered {fmt.upper()} preview to {rendered_path}",
                    metrics={"format": fmt, "path": str(rendered_path) if rendered_path else None},
                )
            )
        except Exception as exc:
            report.checks.append(
                CheckResult(
                    category="video",
                    name=f"render_{fmt}",
                    status=CheckStatus.FAIL,
                    message=f"Video render ({fmt}) failed: {type(exc).__name__}: {exc}",
                    metrics={"format": fmt},
                )
            )


def simulate_assembly(
    spec: AssemblySpec,
    *,
    checks: Sequence[str] | None = None,
    video_formats: Sequence[str] = (),
    out_dir: Path | str = Path("renders"),
) -> SimulationReport:
    """Validate `spec` and execute all requested simulation runners."""
    t0 = time.perf_counter()
    report = SimulationReport(assembly_name=spec.name or "<unnamed>")

    # 1. Always run declarative schema validation first
    schema_errors = spec.validate()
    if schema_errors:
        report.checks.append(
            CheckResult(
                category="schema",
                name="assembly_spec",
                status=CheckStatus.FAIL,
                message=(
                    f"Schema validation failed ({len(schema_errors)} error(s)): "
                    + "; ".join(schema_errors)
                ),
                metrics={"error_count": len(schema_errors), "errors": schema_errors},
            )
        )
        report.elapsed_s = time.perf_counter() - t0
        return report

    report.checks.append(
        CheckResult(
            category="schema",
            name="assembly_spec",
            status=CheckStatus.PASS,
            message=(
                f"Valid AssemblySpec ({len(spec.parts)} parts, {len(spec.hardware)} hardware, "
                f"{len(spec.retention_checks)} retention, {len(spec.actuation_checks)} actuation, "
                f"{len(spec.cables)} cables, {len(spec.snap_fits)} snap-fits)."
            ),
            metrics={
                "parts": len(spec.parts),
                "hardware": len(spec.hardware),
                "retention_checks": len(spec.retention_checks),
                "actuation_checks": len(spec.actuation_checks),
                "cables": len(spec.cables),
                "snap_fits": len(spec.snap_fits),
            },
        )
    )

    selected = list(ALL_CHECKS) if checks is None else list(checks)

    # 2. Dispatch requested simulation runners in deterministic order
    if "kinematics" in selected:
        _dispatch_plugin(
            category="kinematics",
            check_name="insertion_sweep",
            module_name="tools.sim.kinematics",
            func_name="run_kinematics",
            spec=spec,
            report=report,
        )

    if "retention" in selected:
        _dispatch_plugin(
            category="retention",
            check_name="retention_probes",
            module_name="tools.sim.kinematics",
            func_name="run_retention",
            spec=spec,
            report=report,
        )

    if "actuation" in selected:
        _dispatch_plugin(
            category="actuation",
            check_name="actuation_sweeps",
            module_name="tools.sim.kinematics",
            func_name="run_actuation",
            spec=spec,
            report=report,
        )

    if "cables" in selected:
        _dispatch_plugin(
            category="cables",
            check_name="cable_routing",
            module_name="tools.sim.cables",
            func_name="run_cables",
            spec=spec,
            report=report,
        )

    if "snap_fits" in selected:
        _dispatch_snap_fits(spec, report)
        if any(ref.root_center is not None for ref in spec.snap_fits):
            _dispatch_plugin(
                category="snap_fits",
                check_name="snap_geometry",
                module_name="tools.sim.snap_geometry",
                func_name="run_snap_geometry",
                spec=spec,
                report=report,
            )

    if "coverage" in selected:
        _dispatch_plugin(
            category="coverage",
            check_name="spec_coverage",
            module_name="tools.sim.coverage",
            func_name="run_coverage",
            spec=spec,
            report=report,
        )

    # 3. Optional video/GIF rendering
    _dispatch_video(spec, report, Path(out_dir), video_formats)

    report.elapsed_s = time.perf_counter() - t0
    return report


def parse_checks_arg(raw: str | None) -> list[str]:
    """Parse and validate the `--checks` comma-separated CLI argument."""
    if raw is None:
        return list(ALL_CHECKS)
    parsed = [item.strip() for item in raw.split(",") if item.strip()]
    if not parsed:
        raise ValueError("--checks must specify at least one check name.")
    unknown = [c for c in parsed if c not in ALL_CHECKS]
    if unknown:
        raise ValueError(
            f"Unknown check(s): {', '.join(unknown)}. Valid options: {', '.join(ALL_CHECKS)}."
        )
    # Deduplicate while preserving order
    return list(dict.fromkeys(parsed))


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run programmatic assembly simulation checks from a declarative ASSEMBLY_SPEC."
    )
    parser.add_argument(
        "assembly_script",
        nargs="?",
        default=None,
        type=Path,
        help="Path to a Python assembly script exporting ASSEMBLY_SPEC or build_assembly_spec().",
    )
    parser.add_argument(
        "--all",
        dest="run_all",
        action="store_true",
        help="Discover and simulate all models/*_assembly.py scripts declaring ASSEMBLY_SPEC.",
    )
    parser.add_argument(
        "--json",
        dest="emit_json",
        action="store_true",
        help="Emit the SimulationReport as machine-readable JSON to stdout.",
    )
    parser.add_argument(
        "--video",
        action="store_true",
        help="Render an MP4 assembly animation via tools.sim.video.",
    )
    parser.add_argument(
        "--gif",
        action="store_true",
        help="Render a GIF assembly animation via tools.sim.video.",
    )
    parser.add_argument(
        "--no-video",
        action="store_true",
        help="Disable video/GIF rendering even if --video or --gif is set.",
    )
    parser.add_argument(
        "--checks",
        type=str,
        default=None,
        help=(
            "Comma-separated subset of checks to run "
            f"(default: {','.join(ALL_CHECKS)})."
        ),
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("renders"),
        help="Output directory for generated videos/renders (default: renders).",
    )
    parser.add_argument(
        "--markdown-summary",
        type=Path,
        default=None,
        help="Append a Markdown simulation summary to this file (e.g., $GITHUB_STEP_SUMMARY).",
    )
    return parser


def _append_markdown_summary(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(content)


def _run_batch_simulations(
    scripts: Sequence[Path],
    *,
    selected_checks: Sequence[str],
    video_formats: Sequence[str],
    out_dir: Path,
    emit_json: bool,
    markdown_summary: Path | None,
) -> int:
    if not scripts:
        msg = "No assembly scripts declaring ASSEMBLY_SPEC or build_assembly_spec() found."
        if emit_json:
            print(json.dumps({"assemblies": [], "total": 0, "failed": 0, "exit_code": 0}, indent=2))
        else:
            print(msg)
        if markdown_summary is not None:
            _append_markdown_summary(
                markdown_summary,
                f"## Assembly Simulation Batch\n\n_{msg}_\n",
            )
        return 0

    reports: list[SimulationReport] = []
    for script in scripts:
        try:
            spec = load_assembly_spec(script)
            rep = simulate_assembly(
                spec,
                checks=selected_checks,
                video_formats=video_formats,
                out_dir=out_dir,
            )
        except Exception as exc:
            rep = SimulationReport(
                assembly_name=script.stem,
                checks=[
                    CheckResult(
                        category="schema",
                        name="load_assembly_spec",
                        status=CheckStatus.FAIL,
                        message=f"Failed to load {script}: {type(exc).__name__}: {exc}",
                    )
                ],
            )
        reports.append(rep)

    failed = sum(1 for r in reports if r.exit_code != 0)
    exit_code = 1 if failed > 0 else 0

    if markdown_summary is not None:
        md_blocks = [r.format_markdown() for r in reports]
        _append_markdown_summary(markdown_summary, "\n".join(md_blocks))

    if emit_json:
        payload = {
            "total": len(reports),
            "passed": sum(1 for r in reports if r.overall_status == CheckStatus.PASS),
            "warned": sum(1 for r in reports if r.overall_status == CheckStatus.WARN),
            "failed": failed,
            "exit_code": exit_code,
            "assemblies": [r.to_dict() for r in reports],
        }
        print(json.dumps(payload, indent=2))
    else:
        for idx, rep in enumerate(reports):
            if idx > 0:
                print()
            print(rep.format_terminal())
        print(
            f"\nBatch Summary: {len(reports)} assembly(ies) simulated | "
            f"{len(reports) - failed} OK | {failed} FAIL"
        )

    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.run_all and args.assembly_script is not None:
        parser.error("Cannot specify both assembly_script and --all.")
    if not args.run_all and args.assembly_script is None:
        parser.error("Provide an assembly_script path or pass --all.")

    try:
        selected_checks = parse_checks_arg(args.checks)
    except ValueError as exc:
        parser.error(str(exc))

    video_formats: list[str] = []
    if not args.no_video:
        if args.video:
            video_formats.append("mp4")
        if args.gif:
            video_formats.append("gif")

    if args.run_all:
        scripts = discover_assembly_specs()
        return _run_batch_simulations(
            scripts,
            selected_checks=selected_checks,
            video_formats=video_formats,
            out_dir=args.out_dir,
            emit_json=args.emit_json,
            markdown_summary=args.markdown_summary,
        )

    try:
        spec = load_assembly_spec(args.assembly_script)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    report = simulate_assembly(
        spec,
        checks=selected_checks,
        video_formats=video_formats,
        out_dir=args.out_dir,
    )

    if args.markdown_summary is not None:
        _append_markdown_summary(args.markdown_summary, report.format_markdown())

    if args.emit_json:
        print(report.to_json())
    else:
        print(report.format_terminal())

    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
