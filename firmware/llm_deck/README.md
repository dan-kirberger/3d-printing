# LLM Deck — CircuitPython Firmware

USB-C status companion for an Electron LLM harness app — retro `1.3"` `128×64` monochrome OLED session counter & scrolling stock ticker, push-to-clear / twist-to-dim rotary knob, and 2 frosted industrial alarm domes (`Needs You` + `Done`).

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

1. **Immediate Demo Mode (no host script needed):**
   - Right after boot, the OLED displays a live demo session ticker (`DEMO`), both alarm LEDs glow, **twisting the knob** smoothly dims both the OLED and LEDs (showing a `DIM` bar), and **pushing the knob** clears both alarms with a white confirmation flash.
2. **Test Bidirectional USB JSON (`mock_host.py`):**
   ```bash
   uv run python firmware/llm_deck/mock_host.py
   ```
   - Press `+` / `-` or `0`–`9` to change in-flight sessions, `a` to trigger **Needs You**, `d` to trigger **Done**, `s` to step the ticker, and press the **physical rotary knob** to watch `RX <- {"event": "clear", ...}` arrive in your terminal!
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
4. **To edit code later at home:** Hold the **rotary knob pushed in** while plugging USB-C in (or double-tap `RESET` for Safe Mode, or `BOOT + RESET` for `RPI-RP2`).
