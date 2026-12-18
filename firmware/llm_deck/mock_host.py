#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial>=3.5"]
# ///
"""
Dummy host app for the LLM Deck (protocol v2): a fake LLM session harness that
drives the deck with made-up sessions and spend, and reacts to the knob.

  uv run firmware/llm_deck/mock_host.py
  uv run firmware/llm_deck/mock_host.py --sessions 10 --speed 3
  uv run firmware/llm_deck/mock_host.py --budgets "COPILOT,ANTHROPIC"
  uv run firmware/llm_deck/mock_host.py --port /dev/cu.usbmodem103   # or COM5

What it does:
  - Runs N fake sessions that move between running, needs-you, unread and idle.
  - Pushes the counts to the deck whenever they change.
  - Burns fake spend into up to 3 budgets over a pretend month and pushes the totals.
  - Knob press ({"event":"open_needs_you"}): "opens" the session that has waited
    longest for you and sets it running again.
  - Logs page changes and mute toggles.

Ctrl+C to quit. Works on macOS, Windows and Linux (uses deck_client.py + pyserial).
"""

from __future__ import annotations

import argparse
import random
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deck_client import DeckClient  # noqa: E402

TASKS = (
    "refactor-auth", "fix-flaky-test", "docs-sweep", "api-pagination", "bump-deps",
    "perf-profiler", "migrate-db", "lint-cleanup", "oauth-callback", "cache-layer",
    "ci-matrix", "error-pages", "feature-flags", "search-index", "upload-retry",
)

RUNNING, NEEDS_YOU, UNREAD, IDLE = "running", "needs_you", "unread", "idle"


@dataclass
class Session:
    name: str
    status: str = IDLE
    since: float = field(default_factory=time.monotonic)

    def set(self, status: str) -> None:
        self.status = status
        self.since = time.monotonic()


@dataclass
class Budget:
    label: str
    limit: float
    rate: float                     # Spend per running session per simulated day
    spent: float = 0.0


class FakeHarness:
    def __init__(self, n_sessions: int, labels: list[str], speed: float, rng: random.Random):
        self.rng = rng
        self.speed = speed
        self.lock = threading.Lock()
        self.sessions = [Session(t) for t in rng.sample(TASKS, min(n_sessions, len(TASKS)))]
        for s in self.sessions:
            s.set(rng.choice((RUNNING, RUNNING, NEEDS_YOU, UNREAD, IDLE)))
        limits = (40.0, 300.0, 25.0)
        rates = (0.25, 2.2, 0.15)
        self.budgets = [Budget(lbl, limits[i % 3], rates[i % 3]) for i, lbl in enumerate(labels[:3])]
        self.day = 0.0                 # Simulated day of a 30-day budget period
        # Start partway into the month so the bars are partly full
        for _ in range(12):
            self._advance_spend(1.0)

    # ---- Simulation ---------------------------------------------------------
    def counts(self) -> tuple[int, int, int]:
        st = [s.status for s in self.sessions]
        return st.count(RUNNING), st.count(NEEDS_YOU), st.count(UNREAD)

    def step_sessions(self) -> list[str]:
        """Randomly move one or two sessions along. Returns log lines."""
        log = []
        for s in self.rng.sample(self.sessions, k=min(2, len(self.sessions))):
            r = self.rng.random()
            old = s.status
            if s.status == RUNNING:
                s.set(NEEDS_YOU if r < 0.2 else UNREAD if r < 0.4 else RUNNING)
            elif s.status == UNREAD:
                if r < 0.2:
                    s.set(IDLE)        # You read it in the app
                elif r < 0.3:
                    s.set(RUNNING)     # You replied with a follow-up
            elif s.status == IDLE and r < 0.6:
                s.set(RUNNING)         # You started a new task
            elif s.status == NEEDS_YOU and r < 0.08:
                s.set(RUNNING)         # You answered it in the app, not via the knob
            if s.status != old:
                log.append(f"  {s.name:<16} {old} -> {s.status}")
        return log

    def _advance_spend(self, days: float) -> None:
        running = max(1, self.counts()[0])
        self.day += days
        if self.day >= 30.0:           # New budget period
            self.day = days
            for b in self.budgets:
                b.spent = 0.0
        for b in self.budgets:
            b.spent += b.rate * running * days * self.rng.uniform(0.4, 1.6)

    def step_spend(self) -> None:
        self._advance_spend(0.5)

    def open_needs_you(self) -> str:
        waiting = [s for s in self.sessions if s.status == NEEDS_YOU]
        if not waiting:
            return "  (knob) nothing needs you"
        s = min(waiting, key=lambda s: s.since)
        s.set(RUNNING)
        return f"  (knob) opening '{s.name}' in the app (waited longest) -> running"

    def budget_payload(self) -> list[dict]:
        return [
            {"label": b.label, "spent": round(b.spent, 2), "limit": b.limit}
            for b in self.budgets
        ]


def main() -> int:
    ap = argparse.ArgumentParser(description="Dummy host app for the LLM Deck")
    ap.add_argument("--port", default=None, help="Serial port (auto-detected by default)")
    ap.add_argument("--sessions", type=int, default=8, help="Number of fake sessions")
    ap.add_argument("--budgets", default="COPILOT,ANTHROPIC",
                    help="Comma-separated budget labels, up to 3")
    ap.add_argument("--speed", type=float, default=1.0, help="Simulation speed multiplier")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    labels = [s.strip().upper() for s in args.budgets.split(",") if s.strip()]
    sim = FakeHarness(args.sessions, labels, args.speed, rng)

    def push_counts() -> None:
        a, n, u = sim.counts()
        deck.set_sessions(active=a, needs_you=n, unread=u)
        print(f"  -> active={a} needs_you={n} unread={u}")

    def on_event(ev: dict) -> None:
        kind = ev.get("event")
        with sim.lock:
            if kind == "open_needs_you":
                print(sim.open_needs_you())
                push_counts()
            elif kind == "page":
                print(f"  (knob) page -> {ev.get('page')}")
            elif kind == "mute":
                print(f"  (knob) mute {'ON' if ev.get('enabled') else 'OFF'}")
            elif kind == "ready":
                print(f"  deck ready: fw {ev.get('fw')} proto {ev.get('proto')} pages {ev.get('pages')}")

    deck = DeckClient(on_event=on_event, port=args.port)
    print("Dummy host: looking for the deck (Ctrl+C to quit)...")
    with sim.lock:
        push_counts()                       # Remembered, sent on connect
        deck.set_budgets(sim.budget_payload())
    deck.start()

    session_every = 4.0 / args.speed
    spend_every = 3.0 / args.speed
    next_session = time.monotonic() + session_every
    next_spend = time.monotonic() + spend_every
    try:
        while True:
            time.sleep(0.1)
            now = time.monotonic()
            with sim.lock:
                if now >= next_session:
                    next_session = now + session_every * rng.uniform(0.6, 1.4)
                    lines = sim.step_sessions()
                    if lines:
                        print("\n".join(lines))
                        push_counts()
                if now >= next_spend:
                    next_spend = now + spend_every
                    sim.step_spend()
                    deck.set_budgets(sim.budget_payload())
    except KeyboardInterrupt:
        print("\nBye!")
    finally:
        deck.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
