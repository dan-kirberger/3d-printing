#!/usr/bin/env python3
"""
Local Dayton Host Simulator (stdlib-only, zero pyserial required on macOS/Linux).

Talks NDJSON to the Dayton Desk Alarm Beacon over CircuitPython's dedicated
`usb_cdc.data` serial port so you can test live updates and physical knob
`{"event":"clear"}` callbacks before wiring into the Electron app.

Examples:
  # Interactive desk tester (auto-selects usb_cdc.data port)
  uv run python firmware/dayton_beacon/mock_dayton.py

  # One-shot state push
  uv run python firmware/dayton_beacon/mock_dayton.py --inflight 4 --needs-you 1 --done 0

  # Explicit serial port override
  uv run python firmware/dayton_beacon/mock_dayton.py --port /dev/cu.usbmodem14203
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import select
import sys
import termios
import time


def find_data_port() -> str | None:
    """
    On macOS with usb_cdc.enable(console=True, data=True), CircuitPython exposes
    two /dev/cu.usbmodem* ports: the first is REPL console and the second (higher
    numbered) is usb_cdc.data. In stealth mode (console=False), only data exists.
    Picking the last sorted port works in both modes.
    """
    ports = sorted(glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/ttyACM*"))
    return ports[-1] if ports else None


def open_serial_raw(port_path: str) -> int:
    fd = os.open(port_path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    attrs = termios.tcgetattr(fd)
    # 115200 8N1 raw mode (no echo, no canonical line buffering, no CR/LF mangling)
    attrs[0] = 0  # iflag
    attrs[1] = 0  # oflag
    attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # cflag
    attrs[3] = 0  # lflag
    attrs[4] = termios.B115200
    attrs[5] = termios.B115200
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return fd


def send_json(fd: int, payload: dict) -> None:
    line = (json.dumps(payload) + "\n").encode("utf-8")
    os.write(fd, line)
    print(f"  TX -> {line.decode('utf-8').strip()}")


def run_interactive(fd: int) -> int:
    state = {"inflight": 3, "needs_you": 0, "done": 0}
    print("\n=== Dayton Mock Host (Interactive) ===")
    print("  Commands:")
    print("    + / -   : Increment / decrement in-flight sessions")
    print("    0..9    : Set exact in-flight count")
    print("    a       : Toggle NEEDS YOU alarm (left dome)")
    print("    d       : Toggle DONE alarm (right dome)")
    print("    c       : Clear both alarms from host")
    print("    s       : Force an immediate stock-ticker sample step")
    print("    p       : Send keepalive ping")
    print("    q       : Quit\n")

    send_json(fd, state)
    rx_buf = b""
    last_heartbeat = time.monotonic()

    stdin_fd = sys.stdin.fileno()
    old_tty = termios.tcgetattr(stdin_fd)
    try:
        # Put terminal in single-keypress cbreak mode
        new_tty = termios.tcgetattr(stdin_fd)
        new_tty[3] &= ~(termios.ICANON | termios.ECHO)
        termios.tcsetattr(stdin_fd, termios.TCSANOW, new_tty)

        while True:
            rlist, _, _ = select.select([fd, stdin_fd], [], [], 0.25)

            if fd in rlist:
                try:
                    data = os.read(fd, 512)
                except BlockingIOError:
                    data = b""
                if data:
                    rx_buf += data
                    while b"\n" in rx_buf:
                        raw, rx_buf = rx_buf.split(b"\n", 1)
                        text = raw.decode("utf-8", errors="replace").strip()
                        if text:
                            print(f"  RX <- {text}")
                            try:
                                ev = json.loads(text)
                                if ev.get("event") == "clear":
                                    state["needs_you"] = 0
                                    state["done"] = 0
                                    print("        (synced local mock state: flags cleared!)")
                            except json.JSONDecodeError:
                                pass

            if stdin_fd in rlist:
                ch = os.read(stdin_fd, 1).decode("utf-8", errors="ignore")
                if ch in ("q", "\x03"):
                    print("\nBye!")
                    return 0
                elif ch in ("+", "="):
                    state["inflight"] = min(99, state["inflight"] + 1)
                    send_json(fd, state)
                elif ch in ("-", "_"):
                    state["inflight"] = max(0, state["inflight"] - 1)
                    send_json(fd, state)
                elif ch.isdigit():
                    state["inflight"] = int(ch)
                    send_json(fd, state)
                elif ch.lower() == "a":
                    state["needs_you"] = 0 if state["needs_you"] else 1
                    send_json(fd, state)
                elif ch.lower() == "d":
                    state["done"] = 0 if state["done"] else 1
                    send_json(fd, state)
                elif ch.lower() == "c":
                    state["needs_you"] = 0
                    state["done"] = 0
                    send_json(fd, {**state, "clear": True})
                elif ch.lower() == "s":
                    send_json(fd, {**state, "sample": True})
                elif ch.lower() == "p":
                    send_json(fd, {"ping": True})

            # Send gentle heartbeat every 20s so live mode stays awake
            now = time.monotonic()
            if (now - last_heartbeat) >= 20.0:
                last_heartbeat = now
                send_json(fd, {"ping": True})
    finally:
        termios.tcsetattr(stdin_fd, termios.TCSANOW, old_tty)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mock Dayton host for Dayton Desk Alarm Beacon")
    parser.add_argument("--port", default=None, help="Serial port path (auto-detects usb_cdc.data by default)")
    parser.add_argument("--inflight", type=int, default=None, help="One-shot in-flight session count")
    parser.add_argument("--needs-you", type=int, default=None, help="One-shot needs_you flag (0 or 1+)")
    parser.add_argument("--done", type=int, default=None, help="One-shot done flag (0 or 1+)")
    parser.add_argument("--sample", action="store_true", help="Force immediate ticker step (one-shot)")
    args = parser.parse_args()

    port = args.port or find_data_port()
    if not port:
        ports = sorted(glob.glob("/dev/cu.usbmodem*"))
        print("ERROR: No USB serial port found. Plug in the Prop-Maker Feather via USB-C.")
        if ports:
            print("Detected ports:", ports)
        return 1

    print(f"Connecting to Dayton Beacon on {port} ...")
    fd = open_serial_raw(port)
    try:
        one_shot = any(v is not None for v in (args.inflight, args.needs_you, args.done)) or args.sample
        if one_shot:
            payload: dict = {}
            if args.inflight is not None:
                payload["inflight"] = args.inflight
            if args.needs_you is not None:
                payload["needs_you"] = args.needs_you
            if args.done is not None:
                payload["done"] = args.done
            if args.sample:
                payload["sample"] = True
            send_json(fd, payload)
            time.sleep(0.15)
            return 0
        return run_interactive(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
