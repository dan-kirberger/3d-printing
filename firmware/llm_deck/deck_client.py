"""
LLM Deck host client (protocol v2): a small, cross-platform module for the app that
talks to the deck. Copy it into your host app; its only dependency is `pyserial`.

The deck is a plain USB serial (CDC) device, so it works on macOS, Windows and Linux
with built-in drivers. With `WORK_STEALTH_MODE = True` in boot.py it shows up as a
serial port only: no USB drive, keyboard or MIDI device.

    from deck_client import DeckClient

    def on_event(ev):                     # Runs on the client's reader thread
        if ev["event"] == "open_needs_you":
            ...                           # Open a session that needs you

    deck = DeckClient(on_event=on_event)
    deck.start()                          # Finds the deck, reconnects after unplug
    deck.set_sessions(active=5, needs_you=1, unread=2)
    deck.set_budgets([{"label": "COPILOT", "spent": 18.4, "limit": 39},
                      {"label": "ANTHROPIC", "spent": 212, "limit": 300}])

The client remembers the latest sessions and budgets and re-sends them whenever the
deck connects or reboots, so the host app can push updates without tracking that.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

import serial
from serial.tools import list_ports

ADAFRUIT_VID = 0x239A
KEEPALIVE_SECONDS = 20.0
RESCAN_SECONDS = 2.0

Event = dict[str, Any]


def _probe(device: str, timeout: float = 1.5) -> bool:
    """True if `device` answers a ping with JSON (the data port, not the REPL console)."""
    try:
        with serial.Serial(device, 115200, timeout=0.1, write_timeout=0.5) as s:
            s.reset_input_buffer()
            s.write(b'{"ping": true}\n')
            deadline = time.monotonic() + timeout
            buf = b""
            while time.monotonic() < deadline:
                buf += s.read(256)
                for line in buf.split(b"\n"):
                    if line.strip().startswith(b"{") and b'"event"' in line:
                        return True
    except (serial.SerialException, OSError):
        pass
    return False


def find_deck_port() -> str | None:
    """Find the deck's JSON data port among Adafruit serial ports.

    In development mode the board exposes two ports (REPL console + data); in stealth
    mode only the data port. Ports are tried highest-numbered first and confirmed with
    a ping, which works on every OS without relying on interface names.
    """
    ports = [p for p in list_ports.comports() if p.vid == ADAFRUIT_VID]
    for p in sorted(ports, key=lambda p: p.device, reverse=True):
        if _probe(p.device):
            return p.device
    return None


class DeckClient:
    def __init__(
        self,
        on_event: Callable[[Event], None] | None = None,
        port: str | None = None,
        log: Callable[[str], None] = print,
    ) -> None:
        self.on_event = on_event
        self.fixed_port = port
        self.log = log
        self._ser: serial.Serial | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last: dict[str, Any] = {}  # Latest "sessions" / "budgets" payloads
        self.connected = threading.Event()

    # ---- Public API ---------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="deck-client", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._close()
        if self._thread:
            self._thread.join(timeout=2)

    def set_sessions(self, active: int, needs_you: int, unread: int) -> None:
        self._update("sessions", {"active": active, "needs_you": needs_you, "unread": unread})

    def set_budgets(self, budgets: list[dict[str, Any]]) -> None:
        """Up to 3 budgets, each {"label", "spent", "limit"} in dollars."""
        self._update("budgets", budgets[:3])

    def send(self, payload: dict[str, Any]) -> bool:
        line = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
        with self._lock:
            if self._ser is None:
                return False
            try:
                self._ser.write(line)
                return True
            except (serial.SerialException, OSError):
                self._drop("write failed")
                return False

    # ---- Internals ----------------------------------------------------------
    def _update(self, key: str, value: Any) -> None:
        self._last[key] = value
        self.send({key: value})

    def _resend_all(self) -> None:
        for key, value in self._last.items():
            self.send({key: value})

    def _close(self) -> None:
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
        self.connected.clear()

    def _drop(self, why: str) -> None:
        # Called with self._lock held
        try:
            if self._ser is not None:
                self._ser.close()
        except Exception:
            pass
        self._ser = None
        self.connected.clear()
        self.log(f"[deck] disconnected ({why})")

    def _connect(self) -> bool:
        device = self.fixed_port or find_deck_port()
        if not device:
            return False
        try:
            ser = serial.Serial(device, 115200, timeout=0.2, write_timeout=1)
        except (serial.SerialException, OSError):
            return False
        with self._lock:
            self._ser = ser
        self.connected.set()
        self.log(f"[deck] connected on {device}")
        self._resend_all()
        return True

    def _run(self) -> None:
        buf = b""
        last_ping = 0.0
        while not self._stop.is_set():
            if self._ser is None:
                if not self._connect():
                    self._stop.wait(RESCAN_SECONDS)
                    continue
                buf = b""
            now = time.monotonic()
            if now - last_ping >= KEEPALIVE_SECONDS:
                last_ping = now
                self.send({"ping": True})
            ser = self._ser
            if ser is None:
                continue
            try:
                chunk = ser.read(512)
            except (serial.SerialException, OSError, TypeError):
                with self._lock:
                    self._drop("read failed")
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                self._handle_line(raw.strip())
            if len(buf) > 4096:
                buf = b""

    def _handle_line(self, raw: bytes) -> None:
        if not raw.startswith(b"{"):
            return
        try:
            ev = json.loads(raw)
        except ValueError:
            return
        if not isinstance(ev, dict) or "event" not in ev:
            return
        if ev["event"] == "ready":
            # The deck booted or rebooted: give it the current picture straight away
            self._resend_all()
        if self.on_event:
            try:
                self.on_event(ev)
            except Exception as exc:  # Never let app code kill the reader thread
                self.log(f"[deck] on_event error: {exc!r}")
