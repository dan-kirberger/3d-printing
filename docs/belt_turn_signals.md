# Bart's "Tactical Pants Retaining System" — Belt Turn Signals

Modular, **100% solder-free** wearable turn-signal belt gadget powered by **CircuitPython** on an **Adafruit RP2040 Prop-Maker Feather**, with custom **Bambu Lab X2D** 3D-printed enclosures.

- **Google Drive Project Folder (Mockups & Shopping List):** [Belt Turn Signals (Google Drive)](https://drive.google.com/drive/folders/1OM_W4wFKxd9l1xcx6sBwYrSwVR7Hok2_)
- **Formal Shopping List (Google Doc):** [Belt Turn Signals — Shopping List](https://docs.google.com/document/d/105Yl49WWmSftKZVq24RxR7ylrOwSwmo91eyu2KpexBo/edit)
- **Local Sourcing & Buying Tips (Google Doc):** [Electronics & Maker Parts — Shopping Tips (Twin Cities, MN)](https://docs.google.com/document/d/1XVQOacwx3FaJjv3ykrm936NIoXHmQX8KGiHLlLKUMxo/edit)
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
- **Real Automotive *Tick-Tock* Audio:** The Prop-Maker Feather's built-in 3W I2S audio amp drives a tiny 8Ω oval speaker playing an authentic car relay *click-clack* `.wav` file synced to each blink (with mute toggle + optional bonus Simpsons clip).
- **Dual Control:** Works via **4-button wireless pocket keyfob** (`433 MHz` `RX480E-4`) *and* **on-belt buttons** (`NeoKey 1x4 QT`) on the Control Pod.
- **Diffuser Material Note:** Uses **Bambu PETG Translucent Clear** (`0.8–1.2 mm` frosted lens) — either fused dual-nozzle to a PETG outer shell or mounted as a separate snap-in faceplate if the outer shell is PLA (PLA and PETG do not bond).

---

## 2. Wiring & System Architecture (100% Solder-Free)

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
        LED_R["WS2812B 60 LED/m IP20<br/>(4-5 LEDs, 10mm PCB)<br/>White Reflector + Clear PETG Lens"]
    end

    subgraph POD1["Left Arrow Pod (Arrow-Contoured)"]
        LED_L["WS2812B 60 LED/m IP20<br/>(4-5 LEDs, 10mm PCB)<br/>White Reflector + Clear PETG Lens"]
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

## 3. Build Roadmap

1. **Order Parts** via the [Belt Turn Signals — Shopping List (Google Doc)](https://docs.google.com/document/d/105Yl49WWmSftKZVq24RxR7ylrOwSwmo91eyu2KpexBo/edit).
2. **Desk Bench-Test (Before CAD):**
   - Flash CircuitPython onto `PID 5768` via `uv run python tools/flash_circuitpython.py deploy firmware/belt_turn_signals --auto-flash`.
   - Pair the 433 MHz keyfob to `RX480E-4` in **Momentary mode**.
   - Verify Left, Right, Hazards, *tick-tock* `.wav` audio, auto-cancel timeout, and NeoKey underglow sync.
3. **Measure Belt + Hardware Stack:**
   - Measure your everyday belt's **width** and **thickness**, plus exact assembled height of the `Feather + LiPo + Speaker + NeoKey + Qwiic GPIO + RX480E` stack.
4. **Parametric CAD (`build123d`) & Quick Fit-Test (`~15 g`):**
   - Print a quick belt pass-through tunnel & clear PETG diffuser brightness test slice on the X2D.
   - Fine-tune the chunky arrow-contoured silhouette and Control Pod ergonomics, then print all 3 pods.
