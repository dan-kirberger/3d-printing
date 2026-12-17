# Microcontroller & Hardware Gadgets (`firmware/`)

Self-contained firmware projects for small USB HID devices, sensors, and custom electronics — often paired with 3D-printed enclosures in [`models/`](../models/).

## Projects

| Project | Board | Description | Status |
|---|---|---|---|
| [t300rs_pedals](t300rs_pedals/) | Waveshare RP2040-Zero-M | Driverless USB-C HID foot-pedal keyboard adapter for Thrustmaster T300RS 2-pedal unit (CircuitPython) | Verified working (`Return` / `Escape` test); 3D-printed case next |
| [belt_turn_signals](belt_turn_signals/) | Adafruit RP2040 Prop-Maker Feather | Bart's "Tactical Pants Retaining System" — 100% solder-free 3-piece belt turn signals w/ 433 MHz keyfob, on-belt controls & *tick-tock* audio ([Tech Spec](../docs/belt_turn_signals.md) · [Shopping List](https://docs.google.com/document/d/105Yl49WWmSftKZVq24RxR7ylrOwSwmo91eyu2KpexBo/edit)) | Shopping list in Google Docs; waiting on parts |
| [dayton_beacon](dayton_beacon/) | Adafruit RP2040 Prop-Maker Feather | USB-C desk alarm beacon & `1.3"` OLED 8-bit session stock-ticker for Dayton Electron app — 2 frosted alarm domes, push-to-clear / twist-to-dim knob, work-safe stealth USB ([Design & BOM](../docs/dayton_beacon.md)) | Bench bring-up ready (OLED + knob + Feather); waiting on LED strip & clear PETG |

## Standard Project Layout

Each gadget lives in `firmware/<project_name>/` with:
- `manifest.json` — Target `board` ID, required CircuitPython `libs`, and `files` to deploy.
- `code.py` — Main CircuitPython script (plus optional `boot.py`).
- `README.md` — Verified wiring table, keybinds/modes, and tuning notes.

## Quick Commands

```bash
# Check connected RPI-RP2 / CIRCUITPY drives and serial ports
uv run python tools/flash_circuitpython.py status

# First-time flash (CircuitPython UF2 + libraries + code.py)
uv run python tools/flash_circuitpython.py deploy firmware/<project_name> --auto-flash

# Fast code-only redeploy
uv run python tools/flash_circuitpython.py deploy firmware/<project_name>
```

See [`.agents/skills/microcontroller-gadgets/SKILL.md`](../.agents/skills/microcontroller-gadgets/SKILL.md) for verified RP2040, CircuitPython, macOS USB HID, and enclosure co-design practices, and [Electronics & Maker Parts — Shopping Tips (Google Doc)](https://docs.google.com/document/d/1XVQOacwx3FaJjv3ykrm936NIoXHmQX8KGiHLlLKUMxo/edit) for Twin Cities local sourcing and zero-solder buying tips.
