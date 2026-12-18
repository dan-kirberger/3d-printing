# LLM Deck — CircuitPython Firmware

USB-C status companion for an LLM session harness app: a `1.3"` `128×64` monochrome OLED with session counts and budget bars, a push/twist knob, and 2 frosted alarm domes (`Needs You` + `Unread`).

- **Design Spec & BOM:** [`docs/llm_deck.md`](../../docs/llm_deck.md)
- **Target Board:** `Adafruit RP2040 Prop-Maker Feather` (`PID 5768`, CircuitPython board ID `adafruit_feather_rp2040_prop_maker`)
- **Electron Integration Snippet:** [`electron_bridge.ts`](electron_bridge.ts)

---

## Bench Bring-Up Wiring (No LED Strip Yet — Works Today!)

> **Leave the LiPo battery (`PID 1578`) in the box!** That battery is for your [`belt_turn_signals`](../belt_turn_signals/) project. The LLM Deck runs **100% off USB-C power**.

1. Plug **STEMMA QT Cable #1 (`PID 4399`)** from the **Prop-Maker Feather (`PID 5768`)** STEMMA QT port → either STEMMA QT port on the **`1.3"` OLED (`PID 938`)**.
2. Plug **STEMMA QT Cable #2 (`PID 4399`)** from the **OLED's second STEMMA QT port** → either STEMMA QT port on the **I2C QT Rotary Encoder (`PID 5880`)**.
3. Plug a **USB-C data cable** from the Prop-Maker Feather into your Mac.
4. *(Once the Amazon `B088BRY2SH` WS2812B strip arrives)*: snip the 3-pin JST-SM plug off the input end (verify `→` arrows point **away** from the Feather), trim the strip to **8 LEDs** (the first stays dark), and screw the wires from the strip pads `5V → 5V`, `DIN → NEO`, `GND → G` (wire colors vary between batches) into the Feather's screw terminal.

> **Before the LED strip arrives:** The Feather's onboard RGB NeoPixel automatically mirrors the **Left Dome (`Needs You` — pulsing amber)**, and the Rotary Encoder's onboard RGB NeoPixel mirrors the **Right Dome (`Done` — emerald green)**!

---

## Flash & Deploy

> **Optional personal splash:** copy a `brand.py` next to `code.py` on `CIRCUITPY` with `NAME`, `LOGO_W`, `LOGO_H`, `LOGO_ROWS` (and optionally `SPLASH_SECONDS`) to show your own name and 1-bit logo at boot. Format is documented at the top of `code.py`. Keep personal `brand.py` files out of this repo; `deploy` never copies or overwrites it.

1. Hold the tiny **`BOOT`** button on the Prop-Maker Feather while plugging in USB-C (or hold `BOOT`, tap `RESET`, release `BOOT`) so `/Volumes/RPI-RP2` mounts.
2. Flash CircuitPython + install all libraries + copy `boot.py` & `code.py`:
   ```bash
   uv run python tools/flash_circuitpython.py deploy firmware/llm_deck --auto-flash
   ```
3. **Important first-time step:** Because `boot.py` enables the second USB serial port (`usb_cdc.data`), **tap `RESET` once (or unplug/replug USB-C)** after the first deploy so `boot.py` runs.
4. Fast subsequent `code.py` redeploys:
   ```bash
   uv run python tools/flash_circuitpython.py deploy firmware/llm_deck
   ```

---

## Testing Live USB Messages from Your Mac

1. **Without a host:** after the boot splash the home page shows `--` counts and `NO HOST`, and the domes stay dark.
2. **Dummy host app (`mock_host.py`):** fake sessions and spend, cross-platform (macOS, Windows, Linux):
   ```bash
   uv run firmware/llm_deck/mock_host.py              # uv installs pyserial for it
   uv run firmware/llm_deck/mock_host.py --speed 3 --budgets "COPILOT,ANTHROPIC"
   ```
   - Counts change every few seconds and the domes follow them. **Press the knob** to "open" the session that has waited longest for you; **twist** to switch between the home and usage pages.
3. **Writing the real host app:** copy [`deck_client.py`](deck_client.py) (needs only `pyserial`). It finds the deck, reconnects after unplug or reboot, re-sends the latest state, and calls you back on knob events. The protocol is in [`docs/llm_deck.md`](../../docs/llm_deck.md#4-bidirectional-usb-json-protocol-ndjson).
4. **Preview the screens without hardware:** `uv run python firmware/llm_deck/preview_oled.py` writes PNGs to `renders/`.
3. **Optional Debug REPL Console:**
   ```bash
   # Use the first (lower-numbered) tty.usbmodem* port for print() logs
   screen /dev/tty.usbmodem* 115200
   ```
   *(Exit `screen` with `Ctrl-A`, then `K`, then `Y`.)*

---

## Switching to Work-Safe Stealth Mode (No USB Flash Drive)

When ready to bring the gadget to your work laptop:
1. Open [`boot.py`](boot.py) and change `WORK_STEALTH_MODE = False` → `WORK_STEALTH_MODE = True`.
2. Deploy once at home (`uv run python tools/flash_circuitpython.py deploy firmware/llm_deck`), then **unplug and replug USB-C**.
3. Verify `/Volumes/CIRCUITPY` no longer mounts while `mock_host.py` still connects cleanly.
   - In this mode the deck enumerates as **one USB serial (CDC) port only**: no mass storage, keyboard (HID) or MIDI. macOS, Windows 10/11 and Linux use built-in drivers, nothing to install. Endpoint-control software that blocks *all* unknown USB devices can still block it; that is a company policy question, not a driver one.
4. **To edit code later at home:** send `{"dev_mode": true}` on the data port (reboots once with CIRCUITPY; verified 2026-12-17), or hold the **rotary knob pushed in** while plugging USB-C in (or double-tap `RESET` for Safe Mode, or `BOOT + RESET` for `RPI-RP2`).
