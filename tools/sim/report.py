"""Uniform report, trajectory, and cable-routing contract for `tools/sim/`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CheckStatus(str, Enum):
    """Outcome classification for an assembly simulation check."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


_STATUS_BADGE = {
    CheckStatus.PASS: "✅ PASS",
    CheckStatus.WARN: "⚠️ WARN",
    CheckStatus.FAIL: "❌ FAIL",
    CheckStatus.SKIP: "⏭️ SKIP",
}

_STATUS_SHORT = {
    CheckStatus.PASS: "[PASS]",
    CheckStatus.WARN: "[WARN]",
    CheckStatus.FAIL: "[FAIL]",
    CheckStatus.SKIP: "[SKIP]",
}


def _to_vec3(raw: Any) -> tuple[float, float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError(f"Expected 3-element vector, got {raw!r}")
    return (float(raw[0]), float(raw[1]), float(raw[2]))


@dataclass
class CheckResult:
    """Single check outcome recorded by a simulation runner."""

    category: str
    name: str
    status: CheckStatus
    message: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "metrics": dict(self.metrics),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CheckResult:
        return cls(
            category=str(data["category"]),
            name=str(data["name"]),
            status=CheckStatus(data["status"]),
            message=str(data["message"]),
            metrics=dict(data.get("metrics", {})),
        )


@dataclass
class TrajectorySample:
    """Single pose sample along a part's insertion or actuation trajectory."""

    t: float
    travel_mm: float
    offset_mm: tuple[float, float, float]
    clash_mm3: float
    in_flex_zone: bool = False
    event: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "t": float(self.t),
            "travel_mm": float(self.travel_mm),
            "offset_mm": [float(c) for c in self.offset_mm],
            "clash_mm3": float(self.clash_mm3),
            "in_flex_zone": bool(self.in_flex_zone),
            "event": self.event,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrajectorySample:
        return cls(
            t=float(data["t"]),
            travel_mm=float(data["travel_mm"]),
            offset_mm=_to_vec3(data["offset_mm"]),
            clash_mm3=float(data["clash_mm3"]),
            in_flex_zone=bool(data.get("in_flex_zone", False)),
            event=str(data.get("event", "")),
        )


@dataclass
class PartTrajectory:
    """Aggregated trajectory trace and clash summary for one assembly part."""

    part_id: str
    samples: list[TrajectorySample]
    peak_clash_mm3: float = 0.0
    detent_click_travel_mm: float | None = None
    status: CheckStatus = CheckStatus.PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "part_id": self.part_id,
            "samples": [s.to_dict() for s in self.samples],
            "peak_clash_mm3": float(self.peak_clash_mm3),
            "detent_click_travel_mm": (
                None
                if self.detent_click_travel_mm is None
                else float(self.detent_click_travel_mm)
            ),
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PartTrajectory:
        detent = data.get("detent_click_travel_mm")
        return cls(
            part_id=str(data["part_id"]),
            samples=[TrajectorySample.from_dict(s) for s in data.get("samples", [])],
            peak_clash_mm3=float(data.get("peak_clash_mm3", 0.0)),
            detent_click_travel_mm=None if detent is None else float(detent),
            status=CheckStatus(data.get("status", CheckStatus.PASS.value)),
        )


@dataclass
class CableRouteResult:
    """Routed 3D path, bend allowance, and slack check outcome for one cable."""

    cable_id: str
    port_a: str
    port_b: str
    waypoints_3d: list[tuple[float, float, float]]
    routed_length_mm: float
    bend_allowance_mm: float
    cable_length_mm: float
    slack_mm: float
    status: CheckStatus
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "cable_id": self.cable_id,
            "port_a": self.port_a,
            "port_b": self.port_b,
            "waypoints_3d": [[float(c) for c in wp] for wp in self.waypoints_3d],
            "routed_length_mm": float(self.routed_length_mm),
            "bend_allowance_mm": float(self.bend_allowance_mm),
            "cable_length_mm": float(self.cable_length_mm),
            "slack_mm": float(self.slack_mm),
            "status": self.status.value,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CableRouteResult:
        return cls(
            cable_id=str(data["cable_id"]),
            port_a=str(data["port_a"]),
            port_b=str(data["port_b"]),
            waypoints_3d=[_to_vec3(wp) for wp in data.get("waypoints_3d", [])],
            routed_length_mm=float(data["routed_length_mm"]),
            bend_allowance_mm=float(data["bend_allowance_mm"]),
            cable_length_mm=float(data["cable_length_mm"]),
            slack_mm=float(data["slack_mm"]),
            status=CheckStatus(data["status"]),
            message=str(data.get("message", "")),
        )


@dataclass
class SimulationReport:
    """Top-level aggregated output produced by `tools/simulate_assembly.py`."""

    assembly_name: str
    checks: list[CheckResult] = field(default_factory=list)
    trajectories: list[PartTrajectory] = field(default_factory=list)
    cable_routes: list[CableRouteResult] = field(default_factory=list)
    video_path: str | None = None
    elapsed_s: float = 0.0

    @property
    def overall_status(self) -> CheckStatus:
        """Aggregate worst-case status across all checks, trajectories, and cable routes."""
        statuses: list[CheckStatus] = [c.status for c in self.checks]
        statuses.extend(t.status for t in self.trajectories)
        statuses.extend(r.status for r in self.cable_routes)

        if not statuses:
            return CheckStatus.SKIP
        if CheckStatus.FAIL in statuses:
            return CheckStatus.FAIL
        if CheckStatus.WARN in statuses:
            return CheckStatus.WARN
        if CheckStatus.PASS in statuses:
            return CheckStatus.PASS
        return CheckStatus.SKIP

    @property
    def exit_code(self) -> int:
        """Return 0 for PASS/WARN/SKIP and 1 for FAIL."""
        return 1 if self.overall_status == CheckStatus.FAIL else 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "assembly_name": self.assembly_name,
            "overall_status": self.overall_status.value,
            "exit_code": self.exit_code,
            "elapsed_s": float(self.elapsed_s),
            "video_path": self.video_path,
            "checks": [c.to_dict() for c in self.checks],
            "trajectories": [t.to_dict() for t in self.trajectories],
            "cable_routes": [r.to_dict() for r in self.cable_routes],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SimulationReport:
        return cls(
            assembly_name=str(data["assembly_name"]),
            checks=[CheckResult.from_dict(c) for c in data.get("checks", [])],
            trajectories=[PartTrajectory.from_dict(t) for t in data.get("trajectories", [])],
            cable_routes=[CableRouteResult.from_dict(r) for r in data.get("cable_routes", [])],
            video_path=data.get("video_path"),
            elapsed_s=float(data.get("elapsed_s", 0.0)),
        )

    @classmethod
    def from_json(cls, raw: str) -> SimulationReport:
        return cls.from_dict(json.loads(raw))

    def format_terminal(self) -> str:
        """Render a concise, aligned terminal summary."""
        counts = {s: sum(1 for c in self.checks if c.status == s) for s in CheckStatus}
        lines = [
            f"=== Assembly Simulation: {self.assembly_name} ===",
            (
                f"Overall: {self.overall_status.value} "
                f"(PASS={counts[CheckStatus.PASS]}, WARN={counts[CheckStatus.WARN]}, "
                f"FAIL={counts[CheckStatus.FAIL]}, SKIP={counts[CheckStatus.SKIP]}) "
                f"| {self.elapsed_s:.2f}s"
            ),
        ]

        if self.checks:
            cat_w = max(len("CATEGORY"), *(len(c.category) for c in self.checks))
            name_w = max(len("CHECK"), *(len(c.name) for c in self.checks))
            lines.append("")
            lines.append(f"{'STATUS':<6}  {'CATEGORY':<{cat_w}}  {'CHECK':<{name_w}}  MESSAGE")
            lines.append(f"{'-' * 6}  {'-' * cat_w}  {'-' * name_w}  {'-' * 40}")
            for chk in self.checks:
                lines.append(
                    f"{_STATUS_SHORT[chk.status]:<6}  {chk.category:<{cat_w}}  "
                    f"{chk.name:<{name_w}}  {chk.message}"
                )

        if self.trajectories:
            lines.append("")
            lines.append("Trajectories:")
            for traj in self.trajectories:
                detent_txt = (
                    f", detent @ {traj.detent_click_travel_mm:.2f} mm"
                    if traj.detent_click_travel_mm is not None
                    else ""
                )
                lines.append(
                    f"  {_STATUS_SHORT[traj.status]} {traj.part_id}: "
                    f"{len(traj.samples)} samples, peak clash {traj.peak_clash_mm3:.4f} mm^3"
                    f"{detent_txt}"
                )

        if self.cable_routes:
            lines.append("")
            lines.append("Cable Routes:")
            for route in self.cable_routes:
                extra = f" — {route.message}" if route.message else ""
                lines.append(
                    f"  {_STATUS_SHORT[route.status]} {route.cable_id} "
                    f"({route.port_a} -> {route.port_b}): "
                    f"routed {route.routed_length_mm:.1f} mm / cable {route.cable_length_mm:.1f} mm "
                    f"(slack {route.slack_mm:+.1f} mm){extra}"
                )

        if self.video_path:
            lines.append("")
            lines.append(f"Video: {self.video_path}")

        return "\n".join(lines)

    def format_markdown(self) -> str:
        """Render a GitHub-flavored Markdown report suitable for PRs and CI summaries."""
        counts = {s: sum(1 for c in self.checks if c.status == s) for s in CheckStatus}
        lines = [
            f"## Assembly Simulation Report — `{self.assembly_name}`",
            "",
            (
                f"**Overall**: {_STATUS_BADGE[self.overall_status]} | "
                f"**PASS**: {counts[CheckStatus.PASS]} | "
                f"**WARN**: {counts[CheckStatus.WARN]} | "
                f"**FAIL**: {counts[CheckStatus.FAIL]} | "
                f"**SKIP**: {counts[CheckStatus.SKIP]} | "
                f"**Elapsed**: `{self.elapsed_s:.2f}s`"
            ),
            "",
        ]

        if self.checks:
            lines.extend(
                [
                    "| Status | Category | Check | Details |",
                    "|---|---|---|---|",
                ]
            )
            for chk in self.checks:
                msg = chk.message.replace("|", "\\|")
                lines.append(
                    f"| {_STATUS_BADGE[chk.status]} | `{chk.category}` | `{chk.name}` | {msg} |"
                )

        if self.trajectories:
            lines.extend(
                [
                    "",
                    "### Trajectories",
                    "",
                    "| Status | Part | Samples | Peak Clash (mm³) | Detent Click (mm) |",
                    "|---|---|---:|---:|---:|",
                ]
            )
            for traj in self.trajectories:
                detent = (
                    f"{traj.detent_click_travel_mm:.2f}"
                    if traj.detent_click_travel_mm is not None
                    else "—"
                )
                lines.append(
                    f"| {_STATUS_BADGE[traj.status]} | `{traj.part_id}` | "
                    f"{len(traj.samples)} | {traj.peak_clash_mm3:.4f} | {detent} |"
                )

        if self.cable_routes:
            lines.extend(
                [
                    "",
                    "### Cable Routes",
                    "",
                    "| Status | Cable | Endpoints | Routed (mm) | Cable (mm) | Slack (mm) | Details |",
                    "|---|---|---|---:|---:|---:|---|",
                ]
            )
            for route in self.cable_routes:
                msg = route.message.replace("|", "\\|") if route.message else "—"
                lines.append(
                    f"| {_STATUS_BADGE[route.status]} | `{route.cable_id}` | "
                    f"`{route.port_a}` → `{route.port_b}` | "
                    f"{route.routed_length_mm:.1f} | {route.cable_length_mm:.1f} | "
                    f"{route.slack_mm:+.1f} | {msg} |"
                )

        if self.video_path:
            lines.extend(["", f"**Video preview**: `{self.video_path}`"])

        return "\n".join(lines) + "\n"
