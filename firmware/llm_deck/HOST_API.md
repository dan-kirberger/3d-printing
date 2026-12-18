# LLM Deck: Host API (protocol v2)

The deck is a USB serial device. Plug it in, open its serial port, and exchange **one JSON object per line** (UTF-8, `\n`-terminated). Baud rate doesn't matter (USB CDC); use `115200`. No drivers are needed on macOS, Windows 10/11 or Linux.

## Finding the port
- USB vendor ID `0x239A` (Adafruit). On Windows it shows up as a `COMx` port; on macOS as `/dev/cu.usbmodem*`.
- In work mode the deck exposes **one** serial port. In development mode it exposes two: a REPL console (lower number) and the data port (higher number).
- To be sure you have the right port, send `{"ping": true}` and wait up to about 1.5 s for a line starting with `{"event"`. The console port never answers with JSON.

## Host → deck
Every line is a **partial update**: send only what changed, in any order.

```json
{"sessions": {"active": 5, "needs_you": 1, "unread": 2}}
{"budgets": [{"label": "COPILOT", "spent": 18.4, "limit": 39}, {"label": "ANTHROPIC", "spent": 212, "limit": 300}]}
{"ping": true}
```

| Field | Meaning | On the deck |
|---|---|---|
| `sessions.active` | Sessions currently running | Home page, left count |
| `sessions.needs_you` | Sessions waiting on you (approval or input) | Home page, middle count (flashes when > 0); left dome pulses red |
| `sessions.unread` | Idle sessions with changes you haven't seen | Home page, right count; right dome breathes green |
| `budgets[]` | Up to 3 entries: `label` (≤ 12 chars, shown uppercase), `spent` and `limit` in dollars | Usage page: `$spent/$limit`, percent, and a 0–100% bar (stays full past 100%) |
| `ping` | Keepalive. The deck replies `{"event": "pong"}` | Send every ~20 s. After 90 s of silence the deck shows `HOST LOST` |

## Deck → host

```json
{"event": "ready", "fw": "0.2.1", "proto": 2, "pages": ["home", "usage"]}
{"event": "open_needs_you", "needs_you": 1}
{"event": "page", "page": "usage"}
{"event": "mute", "enabled": true}
{"event": "pong"}
```

| Event | When | What the host should do |
|---|---|---|
| `ready` | Deck booted or rebooted | **Re-send the current `sessions` and `budgets`** (the deck starts blank) |
| `open_needs_you` | Knob pressed | Open or focus a session that needs you (e.g. the one waiting longest). `needs_you` is the count the deck was showing |
| `page` | Knob twisted | Informational |
| `mute` | Knob held 0.7 s | Informational; the deck turns its domes off or back on |

Ignore any line that doesn't start with `{` or has no `"event"` key.

## Minimal Python client (only dependency: `pip install pyserial`)

```python
import json, threading, time
import serial
from serial.tools import list_ports

def find_deck():
    for p in sorted(list_ports.comports(), key=lambda p: p.device, reverse=True):
        if p.vid != 0x239A:
            continue
        try:
            with serial.Serial(p.device, 115200, timeout=0.1) as s:
                s.reset_input_buffer()
                s.write(b'{"ping": true}\n')
                end, buf = time.monotonic() + 1.5, b""
                while time.monotonic() < end:
                    buf += s.read(256)
                    if b'{"event"' in buf:
                        return p.device
        except serial.SerialException:
            pass
    return None

class Deck:
    def __init__(self, on_event):
        self.on_event, self.ser, self.state = on_event, None, {}
        threading.Thread(target=self._loop, daemon=True).start()

    def update(self, **parts):          # deck.update(sessions={...}) or budgets=[...]
        self.state.update(parts)
        self._send(parts)

    def _send(self, obj):
        try:
            if self.ser:
                self.ser.write((json.dumps(obj) + "\n").encode())
        except serial.SerialException:
            self.ser = None

    def _loop(self):
        buf, last_ping = b"", 0.0
        while True:
            if not self.ser:                         # (Re)connect after unplug
                port = find_deck()
                if not port:
                    time.sleep(2); continue
                self.ser, buf = serial.Serial(port, 115200, timeout=0.2), b""
                self._send(self.state)
            if time.monotonic() - last_ping > 20:
                last_ping = time.monotonic(); self._send({"ping": True})
            try:
                buf += self.ser.read(512)
            except serial.SerialException:
                self.ser = None; continue
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip().startswith(b"{"):
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if ev.get("event") == "ready":
                        self._send(self.state)
                    self.on_event(ev)               # Runs on the reader thread

deck = Deck(lambda ev: print("deck:", ev))
deck.update(sessions={"active": 5, "needs_you": 1, "unread": 2})
deck.update(budgets=[{"label": "COPILOT", "spent": 18.4, "limit": 39},
                     {"label": "ANTHROPIC", "spent": 212, "limit": 300}])
while True:
    time.sleep(1)
```

A fuller version (logging, clean stop, a `set_sessions()` helper) is `firmware/llm_deck/deck_client.py` in the 3d-printing repo.

## Notes
- **Only one program can hold the port.** Close the serial monitor and any other app before starting yours.
- **Work mode (on as of fw 0.2.1):** the deck shows up as one serial port only (no USB drive, keyboard or MIDI device).
- **Getting the drive back for code edits:** send `{"dev_mode": true}`. The deck replies `{"event": "rebooting", "mode": "dev"}` and reboots **once** with its `CIRCUITPY` drive and REPL console; the next reboot or replug returns to work mode. Holding the knob in while plugging in does the same.
- Send counts whenever they change; there's no need to resend on a timer beyond the ping.
