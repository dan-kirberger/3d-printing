# Bart's "Tactical Pants Retaining System" — Belt Turn Signals

Modular, **100% solder-free** wearable turn-signal belt gadget powered by **CircuitPython** on an **Adafruit RP2040 Prop-Maker Feather**, with custom **Bambu Lab X2D** 3D-printed enclosures.

- **Firmware folder:** [`firmware/belt_turn_signals/`](../firmware/belt_turn_signals/)
- **Companion CAD models (planned):** `models/belt_turn_signals_*.py`
- **Status:** `[ ]` Ordering parts → bench bring-up → parametric CAD & fit-test

---

## 1. Locked-In Design Architecture

- **3-Piece Belt Pass-Through Layout (Everyday Belt Compatible):**
  1. **Left Arrow Pod** — Arrow-contoured housing (`~82 × 58 × 18 mm` est.) shaped like a bold, chunky solid block arrow (solid triangle fused directly onto a thick rectangle shaft). Closed rear belt pass-through tunnel slides over a normal everyday belt (`~35–38 mm` wide) so sitting/bending never snaps a clip.
  2. **Right Arrow Pod** — Mirror-image arrow-contoured housing with closed belt pass-through tunnel.
  3. **Right-Hip Control Pod** — Compact vertical rounded capsule housing (`~42 × 75 × 26 mm` est.) holding the microcontroller, LiPo battery, mini *tick-tock* speaker, wireless RF receiver, and on-belt tactile buttons.
- **Everyday Belt Buckle Quick-Disconnect:** Because a normal belt unbuckles right between the Left and Right arrows, the thin 3-wire cable bridging the two arrow pods uses an **inline 3-pin JST-SM snap connector** tucked behind the buckle (unclips in 1 second when taking your belt off).
- **Real Automotive *Tick-Tock* Audio:** The Prop-Maker Feather's built-in 3W I2S audio amp drives a tiny 8Ω oval speaker playing an authentic car relay *click-clack* `.wav` file synced to each blink (with mute toggle + optional bonus Simpsons clip!).
- **Dual Control:** Works via **4-button wireless pocket keyfob** *and* **on-belt buttons** on the Control Pod.
- **100% Zero Soldering & Zero Loose Resistors:** Every connection uses factory-soldered screw terminals, snap-in STEMMA QT / Qwiic cables, spring-loaded push latches, or snap-on LED strip clamps.

---

## 2. Formal Shopping List (100% Solder-Free BOM)

> **Shipping & Local Sourcing Tip:** See [`docs/electronics_shopping_tips.md`](electronics_shopping_tips.md) for Twin Cities, MN local walk-in options (**Micro Center St. Louis Park**, **Ax-Man**) and fast **DigiKey** (Thief River Falls, MN) 1-cart shipping tips.

### Cart 1 — Adafruit (Core Controller, Battery, Audio & On-Belt Buttons)

| Done | Qty | Part Name | Exact PID | Est. Price | Notes / Selection |
| :---: | :---: | --- | --- | ---: | --- |
| [ ] | 1 | **Adafruit RP2040 Prop-Maker Feather with I2S Audio Amplifier** | `PID 5768` | \$19.95 | Main brain. Factory-soldered screw terminals (`5V/Neo/GND`, `Spk+/Spk-`), USB-C LiPo charger, 3W amp, STEMMA QT, & LIS3DH accelerometer |
| [ ] | 1 | **Adafruit 3.7V LiPo Battery (JST-PH 2-Pin)** — pick **ONE**:<br>• **500 mAh** *(slimmest pod: `29 × 36 × 4.8 mm`, ~4–6 hrs)*<br>• **1200 mAh** *(all-day runtime: `34 × 62 × 5.0 mm`, ~10+ hrs)* | `PID 1578`<br>*(or `PID 258`)* | \$7.95<br>*(or \$9.95)* | **Buy Adafruit brand** so JST-PH polarity matches the Feather (`+` red on left). Generic Amazon LiPos often have reversed polarity! |
| [ ] | 1 | **Mini Oval Speaker — 8Ω 1W** (`30 × 20 × 5 mm`) | `PID 3923`<br>*(or `PID 4227`)* | \$2.95 | Snip off tiny white plug, strip ~5 mm insulation, screw straight into `Spk+ / Spk-` (`3923` has longer leads; `4227` has short leads—either works) |
| [ ] | 2 | **STEMMA QT / Qwiic JST SH 4-Pin Cable (`50 mm`)** | `PID 4399` | \$1.90 | Links `Prop-Maker Feather` → `NeoKey 1x4 QT` → `Qwiic GPIO` |
| [ ] | 1 | **Adafruit NeoKey 1x4 QT I2C Breakout** *(On-belt buttons — Option A, recommended)* | `PID 4980` | \$6.95 | 4 hot-swap mechanical keys with RGB underglow (keys blink in sync with arrows!) & built-in Seesaw pull-ups. **Requires switches + keycaps below!** |
| [ ] | 1 | **Kailh Mechanical Key Switches (10-pack)** — pick **ONE**:<br>• **Tactile Brown** *(quiet tactile bump — recommended)*<br>• **Clicky White** *(loud audible click)* | `PID 4954`<br>*(or `PID 4955`)* | \$5.95 | Snaps straight into `NeoKey 1x4 QT` hot-swap sockets (uses 4 of 10) |
| [ ] | 1 | **Translucent Keycaps for MX Switches (10-pack)** — pick **ONE**:<br>• **Translucent Clear** *(brightest LED glow)*<br>• **Translucent Smoke DSA** *(sleeker dark look)* | `PID 4956`<br>*(or `PID 5008`)* | \$3.95 | Snaps onto Kailh switches (uses 4 of 10; lets backlit RGB shine through) |

> **Alternative On-Belt Buttons (Option B — Low-Profile Round Buttons instead of Keyboard Keys):**
> Skip `PID 4980` + switches + keycaps above, and order **1× Adafruit LED Arcade Button 1x4 STEMMA QT (`PID 5296`, \$5.95)** + 3–4× pre-wired **JST-XH 2-pin mini momentary pushbuttons** (`7 mm` or `12 mm` panel mount). Same zero-solder STEMMA QT plug-in with built-in pull-ups, slightly smaller profile on the Control Pod.

### Cart 2 — SparkFun (or Combine into DigiKey with Cart 1)

| Done | Qty | Part Name | Exact SKU | Est. Price | Notes |
| :---: | :---: | --- | --- | ---: | --- |
| [ ] | 1 | **SparkFun Qwiic GPIO** *(TCA9534 I2C 8-Channel Expander)* | `DEV-17047`<br>*(DigiKey `1568-17047-ND`)* | \$6.95 | 8 spring-loaded push-in wire latches (`3.3V`, `GND`, `GPIO0–7`). Receives the 433 MHz RF receiver outputs with zero soldering |

### Cart 3 — Amazon (Wireless Keyfob, LEDs & Solderless Quick-Disconnects)

| Done | Qty | Item & Search Term | Key Specs (Do Not Substitute!) | Est. Price | Notes |
| :---: | :---: | --- | --- | ---: | --- |
| [ ] | 1 | **433 MHz 4-Button RF Keyfob + `RX480E-4` Receiver Kit**<br>*(Search: `QIACHIP 433MHz RX480E-4 4 button keyfob`)* | Must be **`RX480E-4`** (`3.3V–5V` operating voltage, EV1527 learning code, pre-soldered 7-pin header) | ~\$10 | Pocket-to-belt distance is `< 2 ft`, so no soldered external antenna is needed. Set receiver to **Momentary mode** (1 press of learn button) |
| [ ] | 1 | **Short Female-to-Male Dupont Jumper Wires** (`10 cm` / `4"` ribbon pack)<br>*(Search: `10cm female to male dupont jumper wires`)* | `10 cm` length keeps Control Pod wiring tidy | ~\$6 | Uses 6 wires to link `RX480E-4` pins (`+V`, `GND`, `D0–D3`) straight into `Qwiic GPIO` spring latches |
| [ ] | 1 | **WS2812B 5V Addressable LED Strip (`1 m` roll)**<br>*(Search: `WS2812B 60 LED/m IP20 10mm white PCB 5V 1m`)* | **MUST be `60 LED/m`**, **IP20 (non-waterproof / bare)**, **`10 mm` PCB width**, **5V** | ~\$9 | **Critical:** Do **NOT** buy `144 LED/m` (`12 mm` wide — won't fit `10 mm` clips) and do **NOT** buy IP65/IP67 silicone-coated strips. White PCB helps reflect light inside the arrows! |
| [ ] | 1 | **`10 mm` 3-Pin Solderless LED Strip Connector Kit with JST-SM Plugs**<br>*(Search: `10mm 3-pin WS2812B solderless connector JST-SM pigtail`)* | **`10 mm` width**, **3-pin**, compatible with `5050 / WS2812B` strips; includes **male + female 3-pin JST-SM snap plugs** + bare-wire pigtail | ~\$8 | Clamps onto the cut LED strip segments (zero solder) AND creates the **1-second quick-disconnect snap plug** across your belt buckle |

### Estimated Project Subtotal
- **Electronics total:** **~\$82–\$88** (before shipping/tax; ~\$75 if opting for the `500 mAh` LiPo and combining Adafruit + SparkFun on DigiKey).

---

## 3. Basic Tools & 3D-Printing Filament Needed

### Tools (No Soldering Iron Required)
- [ ] **Scissors** (to cut the `60 LED/m` WS2812B strip along its marked copper cut lines into two 4–5 LED segments)
- [ ] **Small precision flathead screwdriver** (`~2 mm` blade for the Prop-Maker Feather's screw terminals)
- [ ] **Wire stripper** (or nail clippers / flush cutters to strip ~5 mm of insulation on the speaker + LED input wires)
- [ ] **USB-C data cable** (for flashing CircuitPython + recharging the LiPo battery)
- [ ] **Tape measure or calipers** (to measure your everyday belt's **width** and **thickness** before CAD)

### Filament (Bambu Lab X2D — Dual-Nozzle Friendly)
- [ ] **Matte Charcoal / Black PLA** *(or Matte Purple if matching Bart's belt)* — Arrow pod shells, belt tunnels, and Control Pod enclosure
- [ ] **Matte White PLA** — Inner arrow reflector cup (bounces LED light evenly to eliminate hotspots)
- [ ] **Translucent Red PLA** *(or Translucent Clear/Natural PLA)* — `0.6–0.8 mm` front arrow diffuser lens (Red looks awesome even when OFF; Clear lets you switch between Red cartoon mode and Amber street-legal mode!)

---

## 4. Wiring & System Architecture

```mermaid
flowchart LR
    subgraph POD3["Control Pod (Right Hip)"]
        BATT["3.7V LiPo Battery<br/>(JST-PH Plug)"] -->|"Snap-in JST"| MCU["Adafruit RP2040<br/>Prop-Maker Feather<br/>(PID 5768)"]
        SPK["Mini Oval Speaker<br/>(8Ω 1W, Tick-Tock WAV)"] <-->|"Screw Terminal<br/>Spk+ / Spk-"| MCU
        MCU <-->|"STEMMA QT #1 (50mm)"| NEOKEY["NeoKey 1x4 QT (PID 4980)<br/>I2C 0x30 (On-Belt Keys)"]
        NEOKEY <-->|"STEMMA QT #2 (50mm)"| GPIO["SparkFun Qwiic GPIO<br/>(DEV-17047) I2C 0x27"]
        RF["433 MHz RX480E-4<br/>3.3V RF Receiver"] -->|"6x F-to-M Dupont<br/>+V, GND, D0-D3"| GPIO
    end

    FOB["Wireless 4-Button<br/>433 MHz Keyfob<br/>(Pocket)"] -.->|"433 MHz RF<br/>A=L, B=R, C=Haz, D=Mute"| RF

    subgraph POD2["Right Arrow Pod (Arrow-Contoured)"]
        LED_R["WS2812B 60 LED/m IP20<br/>(4-5 LEDs, 10mm PCB)<br/>White Reflector + Diffuser"]
    end

    subgraph POD1["Left Arrow Pod (Arrow-Contoured)"]
        LED_L["WS2812B 60 LED/m IP20<br/>(4-5 LEDs, 10mm PCB)<br/>White Reflector + Diffuser"]
    end

    MCU -->|"Screw Terminal (5V/Neo/GND)<br/>10mm Snap Clip"| LED_R
    LED_R -->|"3-Pin JST-SM Quick-Disconnect<br/>(Unclips at Belt Buckle!)"| LED_L
```

### I2C Bus Address Map (Zero Conflicts)
| Device | Default I2C Address | Role |
| --- | :---: | --- |
| Onboard `LIS3DH` Accelerometer (Prop-Maker Feather) | `0x18` | Future optional turn/motion auto-cancel |
| `SparkFun Qwiic GPIO` (`DEV-17047` / TCA9534) | `0x27` | Reads `RX480E-4` RF receiver channels `D0–D3` |
| `Adafruit NeoKey 1x4 QT` (`PID 4980` / Seesaw) | `0x30` | 4 backlit mechanical on-belt buttons (`Left`, `Right`, `Hazards`, `Mute/Mode`) |

---

## 5. Build Roadmap

1. **Order Parts** using Section 2 above.
2. **Desk Bench-Test (Before CAD):**
   - Flash CircuitPython onto `PID 5768` via `uv run python tools/flash_circuitpython.py deploy firmware/belt_turn_signals --auto-flash`.
   - Pair the 433 MHz keyfob to `RX480E-4` in **Momentary mode**.
   - Verify Left, Right, Hazards, *tick-tock* `.wav` audio, auto-cancel timeout, and NeoKey underglow sync.
3. **Measure Belt + Hardware Stack:**
   - Measure your everyday belt's **width** and **thickness**, plus exact assembled height of the `Feather + LiPo + Speaker + NeoKey + Qwiic GPIO + RX480E` stack.
4. **Parametric CAD (`build123d`) & Quick Fit-Test (`~15 g`):**
   - Print a quick belt pass-through tunnel & arrow diffuser brightness test slice on the X2D.
   - Fine-tune the chunky arrow-contoured silhouette and Control Pod ergonomics, then print all 3 pods!
