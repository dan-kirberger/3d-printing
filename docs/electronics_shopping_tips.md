# Electronics & Maker Parts — Shopping Tips (Twin Cities, MN)

Reusable local sourcing guide and beginner-friendly buying checklist for microcontroller and 3D-printed electronics projects in this workspace.

---

## 1. Local & Near-Local Sourcing (Twin Cities, Minnesota)

### Walk-In Retail
- **Micro Center — St. Louis Park** (`3710 Highway 100 S, St. Louis Park, MN`)
  - **Best walk-in maker aisle in the metro** (right next to the 3D printing & filament section).
  - Stocks **Adafruit**, **SparkFun**, Raspberry Pi, Arduino, STEMMA QT / Qwiic cables, Dupont jumper wires, LiPo batteries, breadboards, switches, tools, and Bambu-compatible PLA/PETG filament.
  - **Tip:** Check live **St. Louis Park** store inventory on [microcenter.com](https://www.microcenter.com) (free 18-minute pickup) before driving over—pegboard selection for niche breakouts (e.g., `RP2040 Prop-Maker Feather`, `Qwiic GPIO`) varies week to week.
- **Ax-Man Surplus** *(St. Paul / St. Louis Park / Fridley)*
  - Great for cheap switches, toggle/rocker hardware, enclosures, speakers, magnets, wire, and weird project hardware. Not a reliable source for modern Adafruit/SparkFun breakouts.
- **Free Geek Twin Cities** *(2537 25th Ave S, Minneapolis)*
  - Non-profit electronics thrift store—great for inexpensive scavenged cables, USB power supplies, speakers, and salvage parts.

### Fast Minnesota Online Distributors
- **DigiKey** *(Headquartered in Thief River Falls, MN)* — **Best 1-cart online option**
  - Carries **both Adafruit and SparkFun** in a single order (saves paying separate shipping fees).
  - Because orders ship out of northern Minnesota, standard ground shipping to the Twin Cities typically arrives in **1–2 business days**.
- **Adafruit Direct** ([adafruit.com](https://www.adafruit.com)) & **SparkFun Direct** ([sparkfun.com](https://www.sparkfun.com))
  - Great when you want exact product guides, latest releases, or specific Adafruit-brand LiPo batteries.
- **Amazon**
  - Best for generic commodity kits: **433 MHz `RX480E-4` RF keyfob kits**, **WS2812B LED strips**, **solderless 10 mm LED strip clip connectors**, **Dupont jumper wire packs**, and **panel-mount pre-wired buttons**.

---

## 2. Zero-Solder & Beginner Buying Checklist (Avoid Common Traps)

1. **Always Check Whether Headers Are Pre-Soldered**
   - Most **Adafruit** and **SparkFun** breakout boards ship with **un-soldered header pins** in the bag.
   - For zero-solder builds, look for:
     - **STEMMA QT / Qwiic** (4-pin JST-SH I2C) connectors — 100% plug-and-play and cross-compatible between **Adafruit STEMMA QT** and **SparkFun Qwiic**.
     - **Factory-soldered screw terminals** (e.g., `Adafruit RP2040 Prop-Maker Feather`, `PID 5768`) or **spring-loaded push latches** (e.g., `SparkFun Qwiic GPIO`, `DEV-17047`).
     - Boards explicitly labeled **`-M` / `H` / `Pre-Soldered`** (e.g., `Waveshare RP2040-Zero-M`, `Raspberry Pi Pico H`) if you plan to plug in Female Dupont jumper wires directly.

2. **Watch LiPo Battery JST-PH Polarity!**
   - **Buy Adafruit-brand LiPos** (or verify pinout photo carefully) for Adafruit Feather boards (`+` Red on the left when looking into the JST-PH connector with the ridge on top).
   - Generic Amazon 3.7V LiPo batteries frequently have **reversed JST-PH polarity** and can instantly fry a Feather's charging circuit if plugged in backwards.

3. **3.3V Logic Safety (RP2040 / ESP32)**
   - RP2040 and ESP32 GPIO pins are strictly **3.3V max** (never feed `5V` digital outputs straight into a `3.3V` MCU pin).
   - For 433 MHz keyfob receivers, prefer **`RX480E-4`** (operates natively at `3.3V–5V`) over older 5V-only `PT2272` receivers.

4. **LED Strip Width & Coating for Solderless Clips**
   - Standard **`10 mm` 3-pin solderless snap-on clips** fit **`60 LED/m` (and `30 LED/m`) IP20 non-waterproof** WS2812B strips (`10 mm` PCB width).
   - **`144 LED/m`** strips are **`12 mm` wide** and will **not** fit `10 mm` clips.
   - Avoid **IP65 / IP67** silicone-coated strips if using solderless clip connectors—the coating blocks the metal spring teeth from touching the copper pads.

5. **Pull-Up Resistors on I2C GPIO Expanders**
   - Chips like the **TI `TCA9534`** (`SparkFun Qwiic GPIO`) do **not** have internal pull-up resistors—great for active push-pull modules (like `RX480E-4`), but raw passive pushbuttons would need external pull-up resistors.
   - For zero-solder, resistor-free buttons over STEMMA QT, use **Seesaw-based button breakouts** like **Adafruit `NeoKey 1x4 QT`** (`PID 4980`) or **Adafruit `LED Arcade Button 1x4 QT`** (`PID 5296`), which have internal pull-ups built in.
   - *Reminder:* `NeoKey 1x4 QT` (`PID 4980`) is the bare PCB—don't forget **Kailh/Cherry MX switches** and **MX keycaps**!

6. **USB-C Cables**
   - Make sure you have at least one **USB-C data cable** (not a charge-only cable) when flashing CircuitPython for the first time.
