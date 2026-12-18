# LLM Deck (Concept B)

USB-C desktop status companion for an LLM session harness app — featuring **two frosted 3D-printed alarm domes** (`Needs You` + `Unread`), a **`1.3"` `128×64` monochrome OLED with session counts and budget bars**, and a **push/twist knob** (press opens a session that needs you, twist changes page), powered 100% over a single USB-C cable with zero soldering.

- **Project handoff (status, next steps, history):** [`docs/projects/llm_deck.md`](projects/llm_deck.md)
- **Firmware folder:** [`firmware/llm_deck/`](../firmware/llm_deck/)
- **Target Board:** `Adafruit RP2040 Prop-Maker Feather` (`PID 5768`, CircuitPython board ID `adafruit_feather_rp2040_prop_maker`)
- **Firmware protocol:** v2 (sessions + budgets, knob opens a Needs You session). Host client: [`firmware/llm_deck/deck_client.py`](../firmware/llm_deck/deck_client.py)
- **Companion CAD models (v3.2):** [`models/llm_deck_*.py`](../models/) (Matte Black PLA/PETG wedge + `PETG Translucent Clear` twist-lock Fresnel domes + 3D-printed knurled encoder knob), verified by [`models/llm_deck_assembly.py`](../models/llm_deck_assembly.py)
- **Status:** `[/]` Electronics bench bring-up (OLED + rotary encoder + Prop-Maker Feather) verified; v3.2 enclosure designed and simulated, not yet printed. See [Enclosure v3.2](#5-enclosure-v32).

---

## 1. Hardware Stack & Zero-Solder BOM

> **Power Note:** Powered **100% from a single USB-C cable** (`~90–140 mA` typical draw vs. `500 mA` USB 2.0 / `900+ mA` USB-C). **Do NOT plug a LiPo battery into this project** — `PID 1578` (`3.7V 500 mAh` LiPo) belongs to [`belt_turn_signals`](belt_turn_signals.md).

| Qty | Vendor / Part ID | Part | Role |
| :---: | --- | --- | --- |
| 1 | Adafruit **`PID 5768`** *(DigiKey)* | RP2040 Prop-Maker Feather | MCU brain, USB-C WebSerial data + power, onboard `5V/NEO/GND` screw terminal w/ level shifter |
| 1 | Adafruit **`PID 938`** *(DigiKey)* | Monochrome `1.3"` `128×64` OLED (STEMMA QT, SSD1306) | Home page (active / needs you / unread counts) and usage page (budget bars) |
| 1 | Adafruit **`PID 5880`** *(DigiKey)* | I2C QT Rotary Encoder — **Pre-Soldered** | Push = open a Needs You session, hold = mute, twist = change page, built-in RGB NeoPixel |
| 2 | Adafruit **`PID 4399`** *(DigiKey)* | `50 mm` STEMMA QT / Qwiic JST-SH 4-pin Cable | Daisy-chains `Feather → OLED → Rotary Encoder` |
| 1 | Amazon **`B088BRY2SH`** | BTF-LIGHTING WS2812B ECO `5V` `60 LEDs/m` `1m` `IP30` (Black PCB) | Continuous strip, cable end on the left. As assembled (mapped with a color test 2026-12-17): LEDs `3–5` (0-based) = Left Dome (`Needs You`), `9–11` = Right Dome (`Unread`), all others dark |

---

## 2. Wiring & System Architecture (100% Solder-Free)

```mermaid
flowchart LR
    HOST["Host computer / LLM app<br/>(WebSerial JSON over USB-C)"] <-->|"Single USB-C Cable<br/>(Power ~120 mA + usb_cdc.data)"| MCU["Adafruit RP2040<br/>Prop-Maker Feather<br/>(PID 5768)"]

    MCU <-->|"STEMMA QT #1 (50 mm)"| OLED["1.3&quot; 128x64 OLED<br/>(PID 938 · SSD1306)<br/>I2C 0x3D / 0x3C"]
    OLED <-->|"STEMMA QT #2 (50 mm)"| ENC["I2C QT Rotary Encoder<br/>(PID 5880 · Seesaw)<br/>I2C 0x36"]

    MCU -->|"Screw Terminal<br/>5V / NEO / GND<br/>(Pre-wired strip leads)"| STRIP["WS2812B Strip<br/>3-5: Left Dome (Needs You)<br/>9-11: Right Dome (Unread)<br/>others: dark"]
```

### I2C Bus Address Map (Zero Conflicts)

| Device | Default I2C Address | Notes |
| --- | :---: | --- |
| Onboard `LIS3DH` Accelerometer (Prop-Maker Feather) | `0x18` | Built into `PID 5768` (optional future tap-to-clear) |
| `Adafruit I2C QT Rotary Encoder` (`PID 5880`) | `0x36` | Seesaw encoder + button (`pin 24`) + RGB LED (`pin 6`) |
| `Adafruit 1.3" 128×64 OLED` (`PID 938`) | `0x3D` *(or `0x3C`)* | Firmware auto-detects `0x3D` or `0x3C` via `i2c.scan()` |

---

## 3. Work-Laptop Security (No USB Flash Drives)

Corporate DLP policies block **USB Mass Storage Class (`0x08`)**. Once bench testing at home is complete, set `WORK_STEALTH_MODE = True` in [`firmware/llm_deck/boot.py`](../firmware/llm_deck/boot.py) and power-cycle the board:

- Disables `CIRCUITPY` USB mass storage (`storage.disable_usb_drive()`), USB MIDI, and USB HID keyboard.
- Exposes **only** the dedicated `usb_cdc.data` serial port (`console=False, data=True`).
- **Three-Layer Recovery Guarantee (Unbrickable):**
  1. **Hold the rotary knob pressed while plugging USB-C in** at home → `boot.py` skips stealth mode and mounts `CIRCUITPY` + debug REPL console.
  2. **CircuitPython Safe Mode** → double-tap `RESET` during the yellow boot flash to skip `boot.py` and mount `CIRCUITPY`.
  3. **RP2040 Silicon ROM Bootloader** → hold `BOOT` + tap `RESET` to mount `RPI-RP2` (always reachable regardless of `boot.py`).

*The enclosure has no `BOOT`/`RESET` pinholes: both buttons press straight down on the board, out of reach from the rear wall. Use recovery option 1, or slide the sled out for options 2 and 3.*

---

## 4. Bidirectional USB JSON Protocol (NDJSON)

Newline-delimited JSON over `usb_cdc.data` (115200 nominal baud; USB CDC runs at native USB speed):

Protocol v2. Every line is a partial update; send only what changed. Reference host client: [`firmware/llm_deck/deck_client.py`](../firmware/llm_deck/deck_client.py) (pyserial, cross-platform). Dummy host app: [`mock_host.py`](../firmware/llm_deck/mock_host.py).

### Host → Deck
```json
{"sessions": {"active": 5, "needs_you": 1, "unread": 2}}
{"budgets": [{"label": "COPILOT", "spent": 18.4, "limit": 39}, {"label": "ANTHROPIC", "spent": 212, "limit": 300}]}
{"ping": true}
```
- `sessions.active` — sessions currently running. Home page, left.
- `sessions.needs_you` — sessions waiting on the user (approval or input). Home page, middle, flashing when `> 0`. Lights the left dome (pulsing red).
- `sessions.unread` — idle sessions with changes the user has not seen. Home page, right. Lights the right dome (breathing green).
- `budgets` — up to 3 (2 for now: Copilot and Anthropic), shown on the usage page as a bar filling `0–100%` with `$spent/$limit` and the percent. `label` (up to 12 characters, shown uppercase), `spent` and `limit` in dollars. Past `100%` the bar stays full and the percent keeps counting.
- `ping` — keepalive; the deck answers `{"event": "pong"}`. If nothing arrives for `90 s`, the footer shows `HOST LOST` (lights stay as last set).

### Deck → Host
```json
{"event": "ready", "fw": "0.2.0", "proto": 2, "pages": ["home", "usage"]}
{"event": "open_needs_you", "needs_you": 1}
{"event": "page", "page": "usage"}
{"event": "mute", "enabled": true}
```
- `ready` — on boot. Re-send the current state when you see it (`deck_client.py` does this).
- `open_needs_you` — knob pressed. The host picks which session to open (for example the one that has waited longest). `needs_you` is the count the deck was showing.
- `page` — knob twisted (pages: `home`, `usage`). Informational.
- `mute` — knob held `0.7 s`; the deck turns the domes off until held again.
- Host may also send `{"dev_mode": true}`: the deck answers `{"event": "rebooting", "mode": "dev"}` and reboots once with its `CIRCUITPY` drive (needed in work mode to deploy code).

---

## 5. Enclosure v3.2

| Part | File | Change from v3.1 |
| --- | --- | --- |
| Shell | `llm_deck_body.py` | Twist-lock dome apertures, lips that hold the LED strip up, open strip end stops for the leads |
| Sled | `llm_deck_base.py` | Feather latch freed from the board ledge, OLED backstop ribs, free-ended rear detent springs, front ears that stop the sled drooping when lifted, `RESET` pinhole removed |
| Domes (pair) | `llm_deck_domes.py` | Three twist-lock tabs |
| Faceplate, knob | `llm_deck_faceplate.py`, `llm_deck_knob.py` | Unchanged |

**Assembly**
1. Bow the LED strip slightly and press it up past the lips inside the shell: LEDs toward the deck, lead end on the left seen from the front, far end against the right stop. Gently curve the first LED down the left wall, bending at the copper pads, never at the solder joint. Let the leads hang out the open back.
2. Slip the Feather's right edge under the fixed lip, then press the left edge down past the latch.
3. Set the OLED on its four faceplate pins. Put the encoder in its cradle and tighten its panel nut from the front. Connect both STEMMA QT cables.
4. With the sled behind the shell, screw the strip leads into `5V` / `NEO` / `GND` (labels are on the back of the board; match to the `5V` / `DIN` / `GND` pads printed on the strip, not to wire color) before the faceplate covers the terminals. Leave about `120 mm` of lead (`65 mm` is the bare minimum).
5. Rest the faceplate on the front of the sled, leaning back against the two outer posts. **Nothing snaps here;** it stays loose until the shell holds it. Tuck the cables inside the tray walls.
6. Hold the faceplate against the sled and slide both forward into the shell until the two rear detents click. Press on the knob.
7. Drop each dome in with its tabs in the notches and twist clockwise about `35°` until it clicks and stops. Twist back to remove.

**Strip size:** measured `9.25 mm` wide and `1.27 mm` thick at an LED. The channel is `9.85 mm` wide and the lips leave `2.2 mm` of height, and the left end is open so the spare LED section can bend down the wall. The joint (`2 mm`) and its clear sleeve (`4 mm`) hang there in a `1.4 mm` wall recess. Cut the `5 mm` black jacket back to the clear sleeve; it is too thick to pass the faceplate.

---

## 6. Build Roadmap

1. **Bench Bring-Up (Now):** Plug `PID 5768 → PID 938 → PID 5880` with `2× PID 4399` cables, flash `firmware/llm_deck/`, verify OLED ticker + knob push/twist + `mock_host.py` USB JSON.
2. **LED Strip & Dome Test:** Screw in 8-LED segment of `B088BRY2SH` WS2812B strip; test-print translucent PETG fluted Fresnel dome prototypes on the X2D.
3. **Parametric Enclosure (`build123d`):** Print and fit-check v3.2 (section 5).
4. **App hookup:** Drop `firmware/llm_deck/electron_bridge.ts` into the host app, enable `WORK_STEALTH_MODE = True` at home, and take it to the office!
