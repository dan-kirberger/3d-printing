"""
T300RS Pedals to USB-C HID Firmware (CircuitPython)
===================================================
Board: Waveshare RP2040-Zero-M (RP2040, USB-C, onboard WS2812 LED on GP16)
Host:  macOS / Windows / Linux (driverless native USB HID Keyboard)

Verified Wiring (MEIRIYFA RJ12 6P6C Breakout -> RP2040-Zero-M):
  - Terminal 1 (Blue)   -> GP27 (Brake, ADC1)
  - Terminal 2 (Yellow) -> GP26 (Gas,   ADC0)
  - Terminal 4 (Red)    -> 3V3  (CRITICAL: 3.3V only, NEVER 5V/VBUS)
  - Terminal 5 (Brown)  -> GND

Initial Test Mapping:
  - Gas   (GP26) -> Return / Enter (single TAP per press)
  - Brake (GP27) -> Escape         (single TAP per press)
"""

import time
import analogio
import board
import digitalio
import usb_hid
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode

try:
    import neopixel_write
except ImportError:
    neopixel_write = None


# ==============================================================================
# 1. CONFIGURATION & KEY MAPPINGS
# ==============================================================================
DEBUG = True                  # Stream live ADC & key events over USB serial
DEBUG_INTERVAL = 0.25         # Seconds between periodic ADC status lines
LOOP_DELAY = 0.008            # 8 ms loop (~125 Hz polling)

# Expected full-stroke ADC delta (0..65535) from resting baseline.
# T300RS pedals typically sweep only part of the pot's mechanical rotation
# (~15,000 - 30,000 counts). Watch the "peak=" printout in serial debug after
# pressing each pedal fully, then dial these numbers in to match!
GAS_MAX_DELTA = 18000
BRAKE_MAX_DELTA = 18000

# Schmitt-trigger hysteresis thresholds (fraction of *_MAX_DELTA)
PRESS_THRESHOLD = 0.35        # Actuate above 35% travel
RELEASE_THRESHOLD = 0.20      # Release below 20% travel
MIN_TRIGGER_DELTA = 1500      # Floor against electrical noise

# EMA low-pass filter (0.0..1.0; higher = snappier, lower = smoother)
EMA_ALPHA = 0.35

# Output Modes: "TAP" (one keypress per stomp — safest for Return/Escape test)
#            or "HOLD" (hold key down while pedal is depressed — great for PTT)
GAS_MODE = "TAP"
BRAKE_MODE = "TAP"
TAP_HOLD_SECONDS = 0.035      # Hold key down 35 ms in TAP mode so macOS HID never drops it

# Keycode Bindings (tuples of Keycode)
KEY_GAS = (Keycode.RETURN,)       # Gas   -> Return / Enter
KEY_BRAKE = (Keycode.ESCAPE,)     # Brake -> Escape
KEY_CHORD = None                  # Optional: e.g. (Keycode.COMMAND, Keycode.SHIFT, Keycode.P)

# Onboard WS2812 RGB LED (Waveshare RP2040-Zero GP16)
LED_ENABLED = True
LED_ORDER = "RGB"                 # Swap to "GRB" if Red and Green appear swapped


# ==============================================================================
# 2. ONBOARD STATUS LED (Zero external library dependencies!)
# ==============================================================================
class StatusLED:
    def __init__(self, enabled=True, order="RGB"):
        self.pin = None
        self.order = order
        self._last = None
        if not enabled or neopixel_write is None:
            return
        neo_pin = getattr(board, "NEOPIXEL", None) or getattr(board, "GP16", None)
        if neo_pin is None:
            return
        try:
            self.pin = digitalio.DigitalInOut(neo_pin)
            self.pin.direction = digitalio.Direction.OUTPUT
        except Exception:
            self.pin = None

    def set(self, r, g, b):
        if self.pin is None:
            return
        color = (r, g, b)
        if color == self._last:
            return
        self._last = color
        buf = bytearray([g, r, b]) if self.order == "GRB" else bytearray([r, g, b])
        neopixel_write.neopixel_write(self.pin, buf)


led = StatusLED(enabled=LED_ENABLED, order=LED_ORDER)
COLOR_CAL = (0, 0, 24)        # Blue: calibrating resting baseline
COLOR_IDLE = (2, 6, 8)        # Dim teal: ready
COLOR_GAS = (0, 32, 0)        # Green: Gas (Return) active
COLOR_BRAKE = (32, 0, 0)      # Red: Brake (Escape) active
COLOR_BOTH = (24, 18, 0)      # Amber: both pedals active


# ==============================================================================
# 3. HARDWARE SETUP & BASELINE CALIBRATION
# ==============================================================================
gas_adc = analogio.AnalogIn(board.GP26)
brake_adc = analogio.AnalogIn(board.GP27)
keyboard = Keyboard(usb_hid.devices)


def calibrate_baseline(samples=50, delay=0.01):
    led.set(*COLOR_CAL)
    time.sleep(0.25)  # Let 3V3 rail and pots settle after plug-in
    gas_sum = 0
    brake_sum = 0
    for _ in range(samples):
        gas_sum += gas_adc.value
        brake_sum += brake_adc.value
        time.sleep(delay)
    return (gas_sum // samples), (brake_sum // samples)


if DEBUG:
    print("\n=== T300RS Pedals USB-C HID (RP2040-Zero-M) ===")
    print("[INIT] Calibrating resting baselines... keep feet off pedals.")

gas_baseline, brake_baseline = calibrate_baseline()
gas_smooth = float(gas_baseline)
brake_smooth = float(brake_baseline)
gas_peak_delta = 0
brake_peak_delta = 0

if DEBUG:
    print(f"[INIT] Baselines -> Gas(GP26): {gas_baseline} | Brake(GP27): {brake_baseline}")
    print(f"[INIT] Mapping   -> Gas: {GAS_MODE} RETURN | Brake: {BRAKE_MODE} ESCAPE")
    print("[INIT] Press each pedal fully once and note 'peak=' to tune MAX_DELTA.\n")

led.set(*COLOR_IDLE)


def tap_keys(keycodes):
    """Press, hold briefly (so macOS USB HID polling always catches it), then release."""
    keyboard.press(*keycodes)
    time.sleep(TAP_HOLD_SECONDS)
    keyboard.release(*keycodes)


# ==============================================================================
# 4. MAIN POLLING & HYSTERESIS LOOP
# ==============================================================================
def compute_travel(smooth_val, baseline_val, max_delta):
    delta = abs(smooth_val - baseline_val)
    if delta < MIN_TRIGGER_DELTA:
        norm = delta / float(max(max_delta, 1))
        return delta, norm, False
    norm = min(delta / float(max(max_delta, 1)), 1.0)
    return delta, norm, True


gas_active = False
brake_active = False
chord_active = False
last_debug_t = time.monotonic()

while True:
    # 1. Sample & smooth ADC inputs
    raw_gas = gas_adc.value
    raw_brake = brake_adc.value
    gas_smooth += EMA_ALPHA * (raw_gas - gas_smooth)
    brake_smooth += EMA_ALPHA * (raw_brake - brake_smooth)

    # 2. Compute travel relative to boot resting baseline (works for rising or falling pots)
    gas_delta, gas_disp, gas_above_floor = compute_travel(
        gas_smooth, gas_baseline, GAS_MAX_DELTA
    )
    brake_delta, brake_disp, brake_above_floor = compute_travel(
        brake_smooth, brake_baseline, BRAKE_MAX_DELTA
    )

    if gas_delta > gas_peak_delta:
        gas_peak_delta = int(gas_delta)
    if brake_delta > brake_peak_delta:
        brake_peak_delta = int(brake_delta)

    # 3. Schmitt-trigger hysteresis
    if not gas_active:
        gas_triggered = gas_above_floor and (gas_disp >= PRESS_THRESHOLD)
    else:
        gas_triggered = gas_disp >= RELEASE_THRESHOLD

    if not brake_active:
        brake_triggered = brake_above_floor and (brake_disp >= PRESS_THRESHOLD)
    else:
        brake_triggered = brake_disp >= RELEASE_THRESHOLD

    # 4. Dispatch HID keystrokes
    if KEY_CHORD and gas_triggered and brake_triggered:
        if not chord_active:
            if gas_active and GAS_MODE == "HOLD":
                keyboard.release(*KEY_GAS)
            if brake_active and BRAKE_MODE == "HOLD":
                keyboard.release(*KEY_BRAKE)
            gas_active = False
            brake_active = False
            keyboard.press(*KEY_CHORD)
            chord_active = True
            if DEBUG:
                print("[KEY] CHORD -> PRESSED")
    else:
        if chord_active and KEY_CHORD:
            keyboard.release(*KEY_CHORD)
            chord_active = False
            if DEBUG:
                print("[KEY] CHORD -> RELEASED")

        # Gas channel (GP26 -> Return)
        if gas_triggered and not gas_active:
            if GAS_MODE == "HOLD":
                keyboard.press(*KEY_GAS)
            else:
                tap_keys(KEY_GAS)
            gas_active = True
            if DEBUG:
                print(
                    f"[KEY] GAS   -> RETURN ({GAS_MODE}) "
                    f"| raw={raw_gas} delta={int(gas_delta)} ({int(gas_disp * 100)}%)"
                )
        elif not gas_triggered and gas_active:
            if GAS_MODE == "HOLD":
                keyboard.release(*KEY_GAS)
            gas_active = False
            if DEBUG:
                print(f"[KEY] GAS   -> released (delta={int(gas_delta)})")

        # Brake channel (GP27 -> Escape)
        if brake_triggered and not brake_active:
            if BRAKE_MODE == "HOLD":
                keyboard.press(*KEY_BRAKE)
            else:
                tap_keys(KEY_BRAKE)
            brake_active = True
            if DEBUG:
                print(
                    f"[KEY] BRAKE -> ESCAPE ({BRAKE_MODE}) "
                    f"| raw={raw_brake} delta={int(brake_delta)} ({int(brake_disp * 100)}%)"
                )
        elif not brake_triggered and brake_active:
            if BRAKE_MODE == "HOLD":
                keyboard.release(*KEY_BRAKE)
            brake_active = False
            if DEBUG:
                print(f"[KEY] BRAKE -> released (delta={int(brake_delta)})")

    # 5. Update onboard status LED
    if (gas_active and brake_active) or chord_active:
        led.set(*COLOR_BOTH)
    elif gas_active:
        led.set(*COLOR_GAS)
    elif brake_active:
        led.set(*COLOR_BRAKE)
    else:
        led.set(*COLOR_IDLE)

    # 6. Throttled serial telemetry
    now = time.monotonic()
    if DEBUG and (now - last_debug_t >= DEBUG_INTERVAL):
        last_debug_t = now
        g_state = "DOWN" if gas_active else "idle"
        b_state = "DOWN" if brake_active else "idle"
        print(
            f"[ADC] Gas: raw={raw_gas:5d} d={int(gas_delta):5d} peak={gas_peak_delta:5d} "
            f"({int(gas_disp * 100):3d}% {g_state}) | "
            f"Brake: raw={raw_brake:5d} d={int(brake_delta):5d} peak={brake_peak_delta:5d} "
            f"({int(brake_disp * 100):3d}% {b_state})"
        )

    time.sleep(LOOP_DELAY)
