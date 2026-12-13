# Belt Turn Signals — CircuitPython Firmware

Firmware workspace for Bart Simpson's **"Tactical Pants Retaining System"** (3-piece arrow-contoured belt turn signals with wireless 433 MHz keyfob, on-belt tactile buttons, and authentic *tick-tock* relay audio).

- **Architecture & Wiring Spec:** [`docs/belt_turn_signals.md`](../../docs/belt_turn_signals.md)
- **Zero-Solder Shopping List (Google Doc):** [Belt Turn Signals — Shopping List](https://docs.google.com/document/d/105Yl49WWmSftKZVq24RxR7ylrOwSwmo91eyu2KpexBo/edit)
- **Target Board:** `Adafruit RP2040 Prop-Maker Feather` (`PID 5768`, CircuitPython board ID `adafruit_feather_rp2040_prop_maker`)
- **Status:** Waiting on hardware parts order; `code.py` and synthesized `tick.wav` / `tock.wav` will be added for desk bench-testing as soon as parts arrive.

## Planned Wiring & Pinout (100% Solder-Free)

| Prop-Maker Feather Port | Connected To | Notes |
| --- | --- | --- |
| Screw Terminal `5V / Neo / GND` | WS2812B `60 LED/m` IP20 strip chain (`Right Arrow` → 3-pin JST-SM quick-disconnect → `Left Arrow`) | Powered via `board.EXTERNAL_POWER = True` (`board.EXTERNAL_NEOPIXELS`) |
| Screw Terminal `Spk+ / Spk-` | Mini Oval Speaker `8Ω 1W` (`PID 3923` / `4227`) | Onboard `MAX98357` I2S amp (`I2S_BIT_CLOCK`, `I2S_WORD_SELECT`, `I2S_DATA`) |
| `JST-PH` Battery Jack | Adafruit `3.7V` LiPo (`500 mAh` `PID 1578` or `1200 mAh` `PID 258`) | Recharges over USB-C |
| `STEMMA QT` (`I2C`) | `NeoKey 1x4 QT` (`0x30`) → `SparkFun Qwiic GPIO` (`0x27`) | Zero-solder daisy chain |

### `Qwiic GPIO` (`DEV-17047`, I2C `0x27`) ← `RX480E-4` 433 MHz Receiver

| `RX480E-4` Pin | `Qwiic GPIO` Latch | Function (Momentary Mode) |
| --- | --- | --- |
| `+V` | `3.3V` | `3.3V` power |
| `GND` | `GND` | Ground |
| `D0` | `GPIO 0` | Keyfob Button **A** — Toggle **Left Turn Signal** |
| `D1` | `GPIO 1` | Keyfob Button **B** — Toggle **Right Turn Signal** |
| `D2` | `GPIO 2` | Keyfob Button **C** — Toggle **Hazard Lights** |
| `D3` | `GPIO 3` | Keyfob Button **D** — Toggle **Sound Mute / Blink Style** |

### `NeoKey 1x4 QT` (`PID 4980`, I2C `0x30`) — On-Belt Controls

| Key Index | Function | Backlight Behavior |
| :---: | --- | --- |
| `Key 0` | Toggle **Left Turn Signal** | Blinks red/amber in sync with Left Arrow |
| `Key 1` | Toggle **Right Turn Signal** | Blinks red/amber in sync with Right Arrow |
| `Key 2` | Toggle **Hazard Lights** | Blinks both Left & Right keys together |
| `Key 3` | **Mute Tick-Tock** (tap) / **Cycle Blink Mode** (hold) | Dim status indicator |

## Flashing Commands (Once Hardware Arrives)

```bash
# 1. Prefetch CircuitPython UF2 + matching library bundle
uv run python tools/flash_circuitpython.py fetch firmware/belt_turn_signals

# 2. Hold BOOTSEL + plug in USB-C (or tap RESET while holding BOOTSEL), then deploy
uv run python tools/flash_circuitpython.py deploy firmware/belt_turn_signals --auto-flash
```
