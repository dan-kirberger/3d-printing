---
name: microcontroller-gadgets
description: >-
  Use this skill whenever building, flashing, debugging, or designing enclosures
  for microcontroller hardware gadgets (RP2040, CircuitPython, USB HID devices,
  sensors, switches, LEDs) in this maker projects workspace.
---

# Microcontroller & CircuitPython Gadget Workflow

Standard patterns, tooling, and hardware/macOS gotchas for building small USB/electronics gadgets in `firmware/` (often paired with custom 3D-printed cases in `models/`).

---

## 1. Repository Layout for Gadget Projects

Keep each microcontroller gadget self-contained under `firmware/<project_name>/`:

```text
firmware/
├── README.md                        # Gadget index & quickstart
└── <project_name>/
    ├── manifest.json                # Board ID, required CircuitPython libs, files to deploy
    ├── code.py                      # Main CircuitPython firmware
    ├── boot.py                      # (Optional) Stealth USB / recovery pin config
    └── README.md                    # Verified pinout table, keybinds/modes, flashing steps
```

Standard `manifest.json` schema (consumed by `tools/flash_circuitpython.py`):
```json
{
  "name": "Human-Readable Gadget Name",
  "board": "waveshare_rp2040_zero",
  "libs": ["adafruit_hid"],
  "files": ["code.py"]
}
```

Companion 3D-printed enclosure scripts live in `models/<project_name>_case*.py` following the `build123d-design` and `custom-fit-workflow` skills.

---

## 2. Flashing & Deploying (`tools/flash_circuitpython.py`)

Use the reusable stdlib-only helper [tools/flash_circuitpython.py](../../../tools/flash_circuitpython.py) (caches `.uf2` images and matching `Adafruit_CircuitPython_Bundle` zips in git-ignored `.cache/circuitpython/`):

```bash
# Check connected RPI-RP2 bootloader, CIRCUITPY drive, version, libs & serial ports
uv run python tools/flash_circuitpython.py status

# Prefetch latest CircuitPython UF2 + matching major-version library bundle
uv run python tools/flash_circuitpython.py fetch firmware/<project_name>

# Flash CircuitPython (if in RPI-RP2 bootloader) + install libs + deploy code.py
uv run python tools/flash_circuitpython.py deploy firmware/<project_name> --auto-flash

# Fast subsequent deploys (skips already-installed libs; pass --reinstall-libs to overwrite)
uv run python tools/flash_circuitpython.py deploy firmware/<project_name>
```

### Entering RP2040 Bootloader Without Unplugging
On boards with `BOOT` and `RESET` buttons (like the **Waveshare RP2040-Zero-M**):
1. **Hold `BOOT`**
2. Tap **`RESET`**
3. Release **`BOOT`**

`/Volumes/RPI-RP2` mounts immediately without unplugging USB-C.

---

## 3. Verified macOS & CircuitPython Gotchas

1. **macOS USB Accessory & Keyboard Assistant Popups (Apple Silicon):**
   - Expect *"Allow accessory to connect?"* once for the `RPI-RP2` bootloader VID/PID and once again when `CIRCUITPY` enumerates.
   - The first time a new USB HID keyboard boots, macOS opens **Keyboard Setup Assistant** — this confirms HID enumeration succeeded; simply close/cancel it.
2. **Never Use Raw `keyboard.send()` for Single Taps on macOS:**
   - `adafruit_hid.keyboard.Keyboard.send()` transmits key-down and key-up back-to-back in `< 1 ms`, which macOS USB HID polling frequently swallows!
   - Always use an explicit hold duration (`30–40 ms`) for tap events:
     ```python
     def tap_keys(keycodes, hold_s=0.035):
         keyboard.press(*keycodes)
         time.sleep(hold_s)
         keyboard.release(*keycodes)
     ```
3. **macOS FAT32 `._*` AppleDouble Sidecars:**
   - Always copy files onto `RPI-RP2` and `CIRCUITPY` with `shutil.copyfile()` (never `shutil.copy2()`, which triggers extended-attribute errors on virtual/FAT32 mounts).
   - Skip overwriting existing `CIRCUITPY/lib/<pkg>/` directories on routine `code.py` edits (and pass `ignore_errors=True` if removing dirs) because unlinking `*.mpy` auto-deletes macOS `._*.mpy` sidecars mid-walk.
4. **macOS Terminal Sandbox Boundaries:**
   - Syntax checks (`py_compile`) and offline cache reads run inside the sandbox.
   - Accessing `/Volumes/RPI-RP2`, `/Volumes/CIRCUITPY`, `/dev/tty.usbmodem*`, or downloading fresh `.uf2`/bundle assets requires `BypassSandbox: true`.
5. **Serial Telemetry Debugging:**
   - View live `print()` output via `screen /dev/tty.usbmodem* 115200` (exit with `Ctrl-A`, then `K`, then `Y`).
   - Throttle periodic telemetry (`~4 Hz` / `0.25 s`) so serial output stays human-readable instead of flooding at loop frequency, while logging edge-triggered events immediately.

---

## 4. Firmware Design Patterns (Sensors, Analog Inputs & Safety)

1. **Voltage Safety (RP2040 / 3.3V MCUs):**
   - RP2040 GPIO and ADC pins are strictly **3.3V max**. Always wire potentiometers and analog dividers to `3V3`, **never `5V` / `VBUS`**.
2. **Analog Input Conditioning:**
   - **Boot baseline auto-calibration** (`~0.5 s` average after a `0.25 s` rail-settle delay) + `abs(val - baseline)` handles both rising and falling potentiometer polarities automatically.
   - **EMA low-pass filter** (`alpha ≈ 0.35` at ~125 Hz) eliminates breadboard/Dupont noise without noticeable latency.
   - **Schmitt-trigger hysteresis** (`PRESS_THRESHOLD > RELEASE_THRESHOLD`, e.g., `35% / 20%`) plus a noise floor (`MIN_TRIGGER_DELTA`) prevents chatter around the actuation point.
   - **Partial-throw scaling:** Mechanical gears/pedals rarely sweep 100% of a potentiometer's electrical range. Scale against per-axis `MAX_DELTA` and print running `peak=` values in debug mode for one-stomp calibration.
3. **Safe Initial Test Defaults:**
   - Default first-bring-up keyboard tests to **`TAP` mode** (one keypress per actuation) rather than `HOLD` so a floating pin or mis-tuned threshold cannot spam macOS key-repeat.
4. **Zero-Dependency Status LED (`neopixel_write`):**
   - On RP2040 boards with an onboard WS2812 (`board.NEOPIXEL` / `GP16` on Waveshare RP2040-Zero), drive the LED directly with CircuitPython's built-in `neopixel_write` module at low brightness (`<= 32/255`) — instant hardware feedback (calibrating / idle / triggered) with zero extra `.mpy` libraries needed.
5. **Stealth Mode (`boot.py`) Recovery Rule:**
   - Whenever hiding `/Volumes/CIRCUITPY` via `storage.disable_usb_drive()` in `boot.py`, always wire a safe escape hatch (e.g., checking a grounded recovery jumper pin on boot) so the board remains easy to reprogram without reflashing.

---

## 5. Hardware + 3D-Printed Enclosure Co-Design Checklist

Before drafting a case in `models/`:
- **Connector & Header Stack Height:** Account for female Dupont housings (`~14 mm`) + wire bend radius (`8–12 mm`) when using pre-soldered pin headers (like `RP2040-Zero-M`), plus an internal routing bay for jumper wire slack so closing the lid never pries connectors off pins.
- **Cable Strain Relief:** Add built-in pinch channels or zip-tie anchors for external cables — especially when a stock plug latch was trimmed or sits near feet/desk edges.
- **Serviceability & Visual Access:** Decide upfront on toolless snap/slide lid vs. M3 screws, external `BOOT`/`RESET` access (pinholes or integrated flex-buttons), and a light-pipe/peephole for the onboard RGB status LED.
- **Test-Print Small Interfaces First:** Print a quick fit-test slice for USB-C port cutouts, PCB retention rails, or snap clips before printing the full enclosure.

---

## 6. Official Vendor STEP Models & Port/Cable Verification

Avoid hand-guessing PCB outlines, mounting holes, OLED viewports, encoder shaft heights, or connector keep-outs when official vendor CAD exists:
- **Verified Hardware Registry (`models/lib/vendor_parts.json`):** Stores exact PCB dimensions, mounting holes, display viewports, actuation datums, and per-port plug keep-out boxes (e.g., `adafruit_5768`, `adafruit_938`, `adafruit_5880`, `adafruit_4980`, `waveshare_rp2040_zero`).
- **Fetch & Cache Official `.step` Models (`tools/fetch_cad_part.py`):**
  ```bash
  uv run python tools/fetch_cad_part.py --list
  uv run python tools/fetch_cad_part.py --info adafruit_938
  uv run python tools/fetch_cad_part.py adafruit_5768
  ```
  Downloads SHA-256-verified vendor `.step` files into git-ignored `import/vendor_cad/` (offline simulations can fall back to `build_proxy_solid()`: the PCB outline is exact but components are one coarse block, so fetch the real STEP before trusting a clash result).
- **Automated Port Keep-Out & 3D Cable Slack Checks (`tools/simulate_assembly.py`):** Declare placed boards as `HardwareRef` entries with `active_ports` and internal harnesses (such as `50 mm` STEMMA QT cables) as `CableSpec` entries in `ASSEMBLY_SPEC`, then run:
  ```bash
  uv run python tools/simulate_assembly.py models/<project>_assembly.py --checks cables
  ```
  Catches blocked USB-C / STEMMA QT plug boots (`0.000 mm³` keep-out clash) and under-length harnesses before printing a single gram of plastic.
