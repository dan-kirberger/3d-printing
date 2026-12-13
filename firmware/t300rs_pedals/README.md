# T300RS Pedals → USB-C HID (Waveshare RP2040-Zero-M)

Driverless CircuitPython USB-C HID firmware for converting a Thrustmaster T300RS 2-pedal assembly into a native macOS/Windows/Linux foot keyboard.

## Verified Wiring

| MEIRIYFA Terminal | Pedal Wire Color | RP2040-Zero-M Pin | Function |
|---|---|---|---|
| **Terminal 1** | Blue | **GP27** | Brake analog input (`ADC1`) |
| **Terminal 2** | Yellow | **GP26** | Gas analog input (`ADC0`) |
| **Terminal 3** | Green | *NC* | Clutch (unused on 2-pedal unit) |
| **Terminal 4** | Red | **3V3** | Potentiometer 3.3V rail (**never 5V/VBUS**) |
| **Terminal 5** | Brown | **GND** | Ground |
| **Terminal 6** | White | *NC* | Shield / unused |

## Initial Test Mapping (`code.py`)

- **Gas (`GP26`)** → `Return` (`TAP` mode — 1 clean keypress per stomp)
- **Brake (`GP27`)** → `Escape` (`TAP` mode — 1 clean keypress per stomp)
- **Onboard RGB LED (`GP16`)**:
  - **Blue**: calibrating resting baseline on boot (`~0.75 s` — keep feet off pedals)
  - **Dim Teal**: idle & ready
  - **Green**: Gas (`Return`) triggered
  - **Red**: Brake (`Escape`) triggered
  - **Amber**: both pedals pressed

## Flash & Deploy

1. Plug the Waveshare RP2040-Zero-M into USB-C while holding the tiny **BOOT** button so `/Volumes/RPI-RP2` mounts (or just plug it in normally if CircuitPython is already installed).
2. Run:
   ```bash
   uv run python tools/flash_circuitpython.py deploy firmware/t300rs_pedals --auto-flash
   ```
   This automatically flashes CircuitPython (`11.0.0`), installs `adafruit_hid` into `/Volumes/CIRCUITPY/lib/`, and copies `code.py` to `/Volumes/CIRCUITPY/code.py`.
3. Optional — watch live ADC counts and peak pedal sweep over USB serial:
   ```bash
   screen /dev/tty.usbmodem* 115200
   ```
   *(Exit `screen` with `Ctrl-A`, then `K`, then `Y`.)*
   Press each pedal all the way down once and check `peak=` in the output to dial in `GAS_MAX_DELTA` and `BRAKE_MAX_DELTA` in `code.py`.
