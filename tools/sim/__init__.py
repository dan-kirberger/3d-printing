"""Pluggable assembly simulation engine and reporting package.

Shared contract layer (`tools/sim/report.py`) consumed by `tools/simulate_assembly.py`
and independent simulation runners (`kinematics`, `cables`, `video`).
"""

from __future__ import annotations

from tools.sim.report import (
    CableRouteResult,
    CheckResult,
    CheckStatus,
    PartTrajectory,
    SimulationReport,
    TrajectorySample,
)

__all__ = [
    "CableRouteResult",
    "CheckResult",
    "CheckStatus",
    "PartTrajectory",
    "SimulationReport",
    "TrajectorySample",
]
