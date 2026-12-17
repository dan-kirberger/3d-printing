"""
LLM Deck — CircuitPython Firmware (Concept B)

Hardware (100% Zero-Solder, USB-C Powered):
  - Adafruit RP2040 Prop-Maker Feather (PID 5768)
  - Adafruit Monochrome 1.3" 128x64 OLED STEMMA QT (PID 938, SSD1306 @ 0x3D or 0x3C)
  - Adafruit I2C QT Rotary Encoder Pre-Soldered (PID 5880, Seesaw @ 0x36)
  - 8-LED WS2812B 60 LED/m strip on Feather Screw Terminal (5V / NEO / GND)
      LEDs 0..1 -> Left Alarm Dome  ("NEEDS YOU" - animated warm amber/red)
      LEDs 2..4 -> Dark spacer under top bezel
      LEDs 5..6 -> Right Alarm Dome ("DONE"      - calm emerald green)

Bench-test friendly before the LED strip arrives:
  - Feather onboard NeoPixel mirrors Left Dome ("NEEDS YOU")
  - Rotary Encoder onboard NeoPixel mirrors Right Dome ("DONE")

Controls (PID 5880 Rotary Knob):
  - Twist CW / CCW : Smoothly dim/brighten both OLED and alarm bulbs (5%..100%)
  - Short Press    : Clear active alarm flags & send {"event":"clear"} to the host app
  - Long Press     : Toggle DND / Standby dim (or trigger test alert in Demo mode)

USB Protocol (NDJSON over usb_cdc.data):
  Host -> Device:  {"inflight": 4, "needs_you": 1, "done": 1}\n
                   (also accepts "approval" and "input" which roll into needs_you)
  Device -> Host:  {"event": "clear", "brightness": 0.45}\n
"""

import json
import math
import time
import board
import digitalio
import displayio
import neopixel
import usb_cdc
from i2cdisplaybus import I2CDisplayBus
import adafruit_displayio_ssd1306
from adafruit_seesaw import (
    digitalio as ss_digitalio,
    neopixel as ss_neopixel,
    rotaryio as ss_rotaryio,
    seesaw,
)

# ==============================================================================
# Configuration
# ==============================================================================
FW_VERSION = "0.1.0"

OLED_WIDTH = 128
OLED_HEIGHT = 64
OLED_CANDIDATE_ADDRS = (0x3D, 0x3C)
ENCODER_ADDR = 0x36

# 8-LED uncut WS2812B 60 LED/m strip. LED 0 is a spare that stays dark: it bends down the
# left wall so the soldered joint has room.
STRIP_NUM_LEDS = 8
LEFT_DOME_LEDS = (1, 2)    # "NEEDS YOU" (Approval / Input)
RIGHT_DOME_LEDS = (6, 7)   # "DONE"      (Done & Unread)

# Ticker & timing
HISTORY_LEN = 38           # 38 samples * 2 px = 76 px wide line chart
LIVE_TICK_SECONDS = 30.0   # 38 * 30s = ~19 min rolling window in live mode
DEMO_TICK_SECONDS = 1.6    # Lively ticker speed during standalone demo mode
HOST_TIMEOUT_SECONDS = 90.0  # Auto-dim to standby if the host app disconnects/sleeps

DEFAULT_BRIGHTNESS = 0.50
MIN_BRIGHTNESS = 0.05
MAX_BRIGHTNESS = 1.00
BRIGHTNESS_STEP = 0.05
DIM_OVERLAY_SECONDS = 1.4

# Alarm base RGB colors (scaled by brightness)
COLOR_NEEDS_YOU = (255, 96, 0)     # Warm industrial amber-orange
COLOR_DONE = (0, 235, 95)          # Crisp emerald green
COLOR_IDLE_HINT = (0, 28, 36)      # Very faint teal heartbeat on Feather PCB LED
COLOR_CLEAR_FLASH = (220, 240, 255)

# ==============================================================================
# Compact 8-Bit Pixel Fonts (Zero External Font Files Required)
# ==============================================================================
FONT_4x7 = {
    "0": ("0110", "1001", "1001", "1001", "1001", "1001", "0110"),
    "1": ("0010", "0110", "0010", "0010", "0010", "0010", "0111"),
    "2": ("0110", "1001", "0001", "0010", "0100", "1000", "1111"),
    "3": ("1110", "0001", "0001", "0110", "0001", "0001", "1110"),
    "4": ("1001", "1001", "1001", "1111", "0001", "0001", "0001"),
    "5": ("1111", "1000", "1000", "1110", "0001", "0001", "1110"),
    "6": ("0111", "1000", "1000", "1110", "1001", "1001", "0110"),
    "7": ("1111", "0001", "0010", "0010", "0100", "0100", "0100"),
    "8": ("0110", "1001", "1001", "0110", "1001", "1001", "0110"),
    "9": ("0110", "1001", "1001", "0111", "0001", "0001", "1110"),
    "+": ("0000", "0010", "0010", "1111", "0010", "0010", "0000"),
}

FONT_3x5 = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "C": ("011", "100", "100", "100", "011"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "I": ("111", "010", "010", "010", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("111", "101", "101", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    "!": ("010", "010", "010", "000", "010"),
    "%": ("101", "001", "010", "100", "101"),
    ":": ("000", "010", "000", "010", "000"),
    "-": ("000", "000", "111", "000", "000"),
    " ": ("000", "000", "000", "000", "000"),
}


# ==============================================================================
# Hardware Setup Helpers
# ==============================================================================
def scan_i2c(i2c):
    while not i2c.try_lock():
        time.sleep(0.01)
    try:
        return list(i2c.scan())
    finally:
        i2c.unlock()


def init_oled(i2c, found_addrs):
    oled_addr = None
    for candidate in OLED_CANDIDATE_ADDRS:
        if candidate in found_addrs:
            oled_addr = candidate
            break
    if oled_addr is None:
        print("[oled] No SSD1306 found at 0x3D or 0x3C (running headless)")
        return None, None

    displayio.release_displays()
    display_bus = I2CDisplayBus(i2c, device_address=oled_addr)
    display = adafruit_displayio_ssd1306.SSD1306(
        display_bus, width=OLED_WIDTH, height=OLED_HEIGHT
    )
    display.auto_refresh = False

    bitmap = displayio.Bitmap(OLED_WIDTH, OLED_HEIGHT, 2)
    palette = displayio.Palette(2)
    palette[0] = 0x000000
    palette[1] = 0xFFFFFF
    tile = displayio.TileGrid(bitmap, pixel_shader=palette, x=0, y=0)
    group = displayio.Group()
    group.append(tile)
    display.root_group = group
    print(f"[oled] Ready SSD1306 128x64 @ 0x{oled_addr:02X}")
    return display, bitmap


def init_encoder(i2c, found_addrs):
    if ENCODER_ADDR not in found_addrs:
        print("[enc]  No Seesaw rotary encoder found at 0x36")
        return None, None, None, None
    ss = seesaw.Seesaw(i2c, addr=ENCODER_ADDR)
    ss.pin_mode(24, ss.INPUT_PULLUP)
    btn = ss_digitalio.DigitalIO(ss, 24)
    enc = ss_rotaryio.IncrementalEncoder(ss)
    led = ss_neopixel.NeoPixel(ss, 6, 1)
    led.brightness = 1.0
    print("[enc]  Ready I2C QT Rotary Encoder @ 0x36")
    return ss, enc, btn, led


def init_leds():
    # Enable 5V external power rail for screw-terminal NeoPixel strip
    ext_pwr = digitalio.DigitalInOut(board.EXTERNAL_POWER)
    ext_pwr.direction = digitalio.Direction.OUTPUT
    ext_pwr.value = True

    strip = neopixel.NeoPixel(
        board.EXTERNAL_NEOPIXELS, STRIP_NUM_LEDS, brightness=1.0, auto_write=False
    )
    strip.fill((0, 0, 0))
    strip.show()

    board_led = neopixel.NeoPixel(board.NEOPIXEL, 1, brightness=1.0, auto_write=True)
    board_led[0] = (0, 0, 0)
    return ext_pwr, strip, board_led


# ==============================================================================
# Bitmap Drawing Primitives (128x64 Monochrome OLED)
# ==============================================================================
def set_px(bmp, x, y, val=1):
    if 0 <= x < OLED_WIDTH and 0 <= y < OLED_HEIGHT:
        bmp[x, y] = val


def fill_rect(bmp, x, y, w, h, val=1):
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(OLED_WIDTH, x + w)
    y1 = min(OLED_HEIGHT, y + h)
    for py in range(y0, y1):
        for px in range(x0, x1):
            bmp[px, py] = val


def draw_line(bmp, x0, y0, x1, y1, val=1):
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        set_px(bmp, x0, y0, val)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_big_digit(bmp, ch, x, y, scale=3, val=1):
    glyph = FONT_4x7.get(ch, FONT_4x7["0"])
    for r, row in enumerate(glyph):
        for c, bit in enumerate(row):
            if bit == "1":
                fill_rect(bmp, x + c * scale, y + r * scale, scale, scale, val)


def draw_text_3x5(bmp, text, x, y, val=1, spacing=1):
    cx = x
    for ch in text.upper():
        glyph = FONT_3x5.get(ch, FONT_3x5[" "])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    set_px(bmp, cx + c, y + r, val)
        cx += 3 + spacing


def draw_pill(bmp, x, y, text, active=True):
    w = len(text) * 4 + 3
    h = 9
    if active:
        fill_rect(bmp, x, y, w, h, 1)
        draw_text_3x5(bmp, text, x + 2, y + 2, val=0)
    else:
        # Subtle corner dots when inactive
        set_px(bmp, x, y + h - 1, 1)
        set_px(bmp, x + w - 1, y + h - 1, 1)


def render_splash(display, bmp):
    if display is None:
        return
    bmp.fill(0)
    draw_text_3x5(bmp, "LLM DECK", 41, 18, val=1, spacing=3)
    draw_text_3x5(bmp, "V" + FW_VERSION, 50, 34, val=1, spacing=2)
    draw_line(bmp, 16, 46, 112, 46, 1)
    display.refresh()


def render_oled(display, bmp, state, now):
    if display is None:
        return

    bmp.fill(0)

    # 1. Big chunky 8-bit 2-digit in-flight session counter on left (x = 3..34)
    count = max(0, min(99, state["inflight"]))
    s_count = f"{count:02d}"
    draw_big_digit(bmp, s_count[0], 3, 5, scale=3)
    draw_big_digit(bmp, s_count[1], 19, 5, scale=3)

    # 2. Mode / Run label beneath digits
    if state["dnd"]:
        label = "MUTED"
    elif state["standby"]:
        label = "SLEEP"
    elif state["mode"] == "demo":
        label = "DEMO"
    else:
        label = "RUN" if count > 0 else "IDLE"
    draw_text_3x5(bmp, label, 4, 30, val=1, spacing=1)

    # 3. Bottom-left compact status pills matching the 2 alarm bulbs
    blink_on = int(now * 3.0) % 2 == 0
    needs_active = state["needs_you"] > 0 and not state["dnd"]
    done_active = state["done"] > 0 and not state["dnd"]
    draw_pill(bmp, 3, 41, "!", active=(needs_active and blink_on))
    draw_pill(bmp, 15, 41, "OK", active=done_active)

    # 4. Dotted vertical divider between counter & stock ticker
    for py in range(2, 52, 2):
        set_px(bmp, 39, py, 1)

    # 5. Right pane: Primitive Wall-Street Stock-Ticker Line Graph (x = 44..122, y = 7..50)
    chart_x0 = 44
    chart_w = 78
    chart_y_top = 8
    chart_y_bot = 50
    chart_h = chart_y_bot - chart_y_top

    # Subtle dotted horizontal baseline & mid-grid
    for px in range(chart_x0, chart_x0 + chart_w, 4):
        set_px(bmp, px, chart_y_bot, 1)
        set_px(bmp, px, chart_y_top + chart_h // 2, 1)
    # Left Y-axis spine
    for py in range(chart_y_top, chart_y_bot + 1, 2):
        set_px(bmp, chart_x0 - 1, py, 1)

    hist = state["history"]
    y_max = max(6, max(hist) if hist else 6)

    def to_y(v):
        clamped = max(0, min(y_max, v))
        return chart_y_bot - int((clamped / y_max) * chart_h)

    step_x = 2
    n_pts = len(hist)
    for i in range(n_pts):
        x = chart_x0 + i * step_x
        y = to_y(hist[i])
        if i > 0:
            px = chart_x0 + (i - 1) * step_x
            py = to_y(hist[i - 1])
            draw_line(bmp, px, py, x, y, 1)
        # Subtle vertical stipple underneath the curve
        for fy in range(y + 3, chart_y_bot, 4):
            set_px(bmp, x, fy, 1)

    # Live blinking cursor cross at rightmost data point
    if n_pts > 0 and (int(now * 2.5) % 2 == 0):
        lx = chart_x0 + (n_pts - 1) * step_x
        ly = to_y(hist[-1])
        set_px(bmp, lx + 1, ly, 1)
        set_px(bmp, lx, ly - 1, 1)
        set_px(bmp, lx, ly + 1, 1)

    # Event pips (tiny triangles along top edge of ticker when Needs You / Done fired)
    for ev_age, ev_kind in state["events"]:
        ex = chart_x0 + (n_pts - 1 - ev_age) * step_x
        if chart_x0 <= ex < chart_x0 + chart_w:
            if ev_kind == "attn":
                # Upward spike pip
                set_px(bmp, ex, 2, 1)
                set_px(bmp, ex - 1, 3, 1)
                set_px(bmp, ex, 3, 1)
                set_px(bmp, ex + 1, 3, 1)
            else:
                # Crisp square pip for done
                set_px(bmp, ex, 2, 1)
                set_px(bmp, ex, 3, 1)

    # 6. Bottom strip: Either temporary brightness bar OR subtle footer
    if now < state["dim_overlay_until"]:
        fill_rect(bmp, 0, 53, OLED_WIDTH, 11, 0)
        pct = int(round(state["brightness"] * 100))
        draw_text_3x5(bmp, "DIM", 3, 56, val=1)
        bar_x = 19
        bar_w = 82
        fill_rect(bmp, bar_x, 56, bar_w, 5, 0)
        # Bar outline
        draw_line(bmp, bar_x, 55, bar_x + bar_w, 55, 1)
        draw_line(bmp, bar_x, 61, bar_x + bar_w, 61, 1)
        draw_line(bmp, bar_x, 55, bar_x, 61, 1)
        draw_line(bmp, bar_x + bar_w, 55, bar_x + bar_w, 61, 1)
        filled = int((bar_w - 2) * state["brightness"])
        if filled > 0:
            fill_rect(bmp, bar_x + 1, 56, filled, 5, 1)
        draw_text_3x5(bmp, f"{pct:3d}%", 105, 56, val=1)
    else:
        # Quiet bottom status line (shows peak & dim %)
        peak = max(hist) if hist else 0
        draw_text_3x5(bmp, f"MAX:{peak:02d}", 44, 56, val=1)
        pct = int(round(state["brightness"] * 100))
        draw_text_3x5(bmp, f"{pct:3d}%", 104, 56, val=1)

    display.refresh()


# ==============================================================================
# LED Animation Engine (2 Alarm Domes + Bench-Test Onboard Mirrors)
# ==============================================================================
def scale_rgb(rgb, factor):
    f = max(0.0, min(1.0, factor))
    return (int(rgb[0] * f), int(rgb[1] * f), int(rgb[2] * f))


def update_leds(strip, board_led, enc_led, state, now):
    bri = state["brightness"]
    if state["dnd"] or state["standby"]:
        bri *= 0.12

    # Brief bright confirmation flash when user hits Clear
    if now < state["clear_flash_until"]:
        c = scale_rgb(COLOR_CLEAR_FLASH, max(0.25, bri))
        strip.fill((0, 0, 0))
        for i in LEFT_DOME_LEDS + RIGHT_DOME_LEDS:
            strip[i] = c
        strip.show()
        board_led[0] = c
        if enc_led is not None:
            enc_led[0] = c
        return

    strip.fill((0, 0, 0))

    # Left Dome ("NEEDS YOU"): alternating 2-LED rotary sweep inside fluted dome
    if state["needs_you"] > 0 and not state["dnd"]:
        wave_a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 6.0))
        wave_b = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 6.0 + math.pi))
        left_a = scale_rgb(COLOR_NEEDS_YOU, bri * wave_a)
        left_b = scale_rgb(COLOR_NEEDS_YOU, bri * wave_b)
        strip[LEFT_DOME_LEDS[0]] = left_a
        strip[LEFT_DOME_LEDS[1]] = left_b
        board_led[0] = left_a
    else:
        # Subtle breathing teal idle hint ONLY on Feather PCB LED while running
        if state["inflight"] > 0 and not state["standby"] and not state["dnd"]:
            idle_wave = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(now * 1.6))
            board_led[0] = scale_rgb(COLOR_IDLE_HINT, bri * idle_wave)
        else:
            board_led[0] = (0, 0, 0)

    # Right Dome ("DONE"): calm emerald breathing glow
    if state["done"] > 0 and not state["dnd"]:
        done_wave = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(now * 2.2))
        right_c = scale_rgb(COLOR_DONE, bri * done_wave)
        for i in RIGHT_DOME_LEDS:
            strip[i] = right_c
        if enc_led is not None:
            enc_led[0] = right_c
    else:
        if enc_led is not None:
            enc_led[0] = (0, 0, 0)

    strip.show()


# ==============================================================================
# USB CDC Data Protocol (Bidirectional NDJSON)
# ==============================================================================
def send_event(payload):
    line = (json.dumps(payload) + "\n").encode("utf-8")
    if usb_cdc.data is not None and usb_cdc.data.connected:
        try:
            usb_cdc.data.write(line)
        except Exception:
            pass
    print("[tx]", line.decode("utf-8").strip())


def push_history_sample(state, value):
    state["history"].append(value)
    if len(state["history"]) > HISTORY_LEN:
        state["history"].pop(0)
    # Age event pips one column left
    state["events"] = [
        (age + 1, kind) for (age, kind) in state["events"] if age + 1 < HISTORY_LEN
    ]


def handle_host_json(msg, state, now):
    if not isinstance(msg, dict):
        return

    # Any valid packet transitions smoothly from Demo -> Live mode
    if state["mode"] != "live":
        state["mode"] = "live"
        state["events"] = []
        print("[mode] Switched to LIVE host mode")

    state["last_host_rx"] = now
    state["standby"] = False

    if "inflight" in msg:
        try:
            state["inflight"] = max(0, int(msg["inflight"]))
        except (ValueError, TypeError):
            pass

    # Support either unified "needs_you" or split "approval"/"input"
    prev_needs = state["needs_you"]
    if any(k in msg for k in ("needs_you", "approval", "input")):
        ny = int(bool(msg.get("needs_you", 0))) if isinstance(msg.get("needs_you"), bool) else int(msg.get("needs_you", 0) or 0)
        ap = int(msg.get("approval", 0) or 0)
        inp = int(msg.get("input", 0) or 0)
        state["needs_you"] = max(ny, ap + inp)
        if state["needs_you"] > prev_needs:
            state["events"].append((0, "attn"))

    prev_done = state["done"]
    if "done" in msg:
        d = msg.get("done", 0)
        state["done"] = int(bool(d)) if isinstance(d, bool) else max(0, int(d or 0))
        if state["done"] > prev_done:
            state["events"].append((0, "done"))

    if "brightness" in msg:
        try:
            b = float(msg["brightness"])
            state["brightness"] = max(MIN_BRIGHTNESS, min(MAX_BRIGHTNESS, b))
        except (ValueError, TypeError):
            pass

    if msg.get("clear"):
        state["needs_you"] = 0
        state["done"] = 0

    if msg.get("sample"):
        push_history_sample(state, state["inflight"])
        state["last_tick"] = now
    else:
        # Keep the rightmost live ticker tip up to date immediately
        state["history"][-1] = state["inflight"]

    if msg.get("ping"):
        send_event({"event": "pong", "mode": state["mode"], "brightness": round(state["brightness"], 2)})


def poll_usb_data(rx_buf, state, now):
    port = usb_cdc.data
    if port is None or port.in_waiting <= 0:
        return rx_buf, False

    dirty = False
    chunk = port.read(port.in_waiting)
    if not chunk:
        return rx_buf, False

    rx_buf += chunk
    while b"\n" in rx_buf:
        raw_line, rx_buf = rx_buf.split(b"\n", 1)
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
            handle_host_json(msg, state, now)
            dirty = True
        except Exception as exc:
            print("[rx-err]", exc, line)
    # Prevent unbounded buffer growth on garbage input
    if len(rx_buf) > 512:
        rx_buf = b""
    return rx_buf, dirty


# ==============================================================================
# Standalone Demo Pattern (Runs Until First Live Packet Arrives)
# ==============================================================================
DEMO_WAVE = (1, 1, 2, 3, 4, 4, 5, 6, 5, 4, 3, 4, 5, 4, 2, 1, 2, 3, 4)


def step_demo(state, now):
    idx = state["demo_step"] % len(DEMO_WAVE)
    state["demo_step"] += 1
    val = DEMO_WAVE[idx]
    state["inflight"] = val
    push_history_sample(state, val)

    # Periodically demonstrate Needs You and Done bulbs
    if idx == 5 and state["needs_you"] == 0:
        state["needs_you"] = 1
        state["events"].append((0, "attn"))
    elif idx == 11 and state["done"] == 0:
        state["done"] = 1
        state["events"].append((0, "done"))


# ==============================================================================
# Main Loop
# ==============================================================================
def main():
    print(f"\n=== LLM Deck v{FW_VERSION} ===")
    i2c = board.STEMMA_I2C()
    found = scan_i2c(i2c)
    print("[i2c]  Found devices:", [f"0x{a:02X}" for a in found])

    display, bmp = init_oled(i2c, found)
    _ss, enc, enc_btn, enc_led = init_encoder(i2c, found)
    _ext_pwr, strip, board_led = init_leds()

    state = {
        "mode": "demo",          # "demo" until first USB JSON packet -> "live"
        "inflight": 3,
        "needs_you": 1,          # Start with both alarms lit so bench test is instant!
        "done": 1,
        "dnd": False,
        "standby": False,
        "brightness": DEFAULT_BRIGHTNESS,
        "history": [1, 1, 2, 2, 3, 4, 3, 2, 3, 4, 5, 4, 3, 4, 5, 4, 3, 3]
        + [2, 3, 4, 4, 3, 2, 3, 4, 5, 4, 3, 4, 5, 4, 3, 3, 4, 3, 3, 3],
        "events": [(12, "attn"), (4, "done")],
        "demo_step": 0,
        "last_tick": time.monotonic(),
        "last_host_rx": time.monotonic(),
        "dim_overlay_until": 0.0,
        "clear_flash_until": 0.0,
    }

    if display is not None:
        display.brightness = state["brightness"]
        render_splash(display, bmp)
        time.sleep(0.9)

    send_event({"event": "ready", "fw": FW_VERSION, "mode": state["mode"]})

    last_enc_pos = enc.position if enc is not None else 0
    btn_pressed = False
    btn_down_at = 0.0
    long_press_fired = False
    rx_buf = b""
    last_oled_render = 0.0
    oled_dirty = True

    while True:
        now = time.monotonic()

        # 1. Poll USB-C WebSerial JSON input
        rx_buf, rx_dirty = poll_usb_data(rx_buf, state, now)
        if rx_dirty:
            oled_dirty = True
            if display is not None:
                display.brightness = state["brightness"]

        # 2. Poll Rotary Encoder twist (Brightness Dimmer)
        if enc is not None:
            pos = enc.position
            if pos != last_enc_pos:
                delta = pos - last_enc_pos
                last_enc_pos = pos
                # Flip sign here if clockwise decreases on your knob orientation
                new_bri = state["brightness"] + (delta * BRIGHTNESS_STEP)
                state["brightness"] = max(MIN_BRIGHTNESS, min(MAX_BRIGHTNESS, new_bri))
                state["dnd"] = False
                state["dim_overlay_until"] = now + DIM_OVERLAY_SECONDS
                if display is not None:
                    display.brightness = state["brightness"]
                oled_dirty = True
                print(f"[dim]  brightness={int(round(state['brightness'] * 100))}%")

        # 3. Poll Rotary Encoder push button (Short = Clear Flags, Long = DND Toggle)
        if enc_btn is not None:
            is_down = not enc_btn.value  # Active low
            if is_down and not btn_pressed:
                btn_pressed = True
                btn_down_at = now
                long_press_fired = False
            elif is_down and btn_pressed and not long_press_fired:
                if (now - btn_down_at) >= 0.7:
                    long_press_fired = True
                    state["dnd"] = not state["dnd"]
                    oled_dirty = True
                    send_event({"event": "dnd", "enabled": state["dnd"]})
                    print(f"[btn]  DND={'ON' if state['dnd'] else 'OFF'}")
            elif not is_down and btn_pressed:
                btn_pressed = False
                if not long_press_fired:
                    # Short press: CLEAR current alarm flags
                    state["dnd"] = False
                    state["needs_you"] = 0
                    state["done"] = 0
                    state["clear_flash_until"] = now + 0.18
                    oled_dirty = True
                    send_event({
                        "event": "clear",
                        "brightness": round(state["brightness"], 2),
                    })

        # 4. Rolling stock-ticker sample clock
        tick_period = DEMO_TICK_SECONDS if state["mode"] == "demo" else LIVE_TICK_SECONDS
        if (now - state["last_tick"]) >= tick_period:
            state["last_tick"] = now
            if state["mode"] == "demo":
                step_demo(state, now)
            else:
                push_history_sample(state, state["inflight"])
            oled_dirty = True

        # 5. Host disconnect / sleep standby guard (Live mode only)
        if state["mode"] == "live" and not state["standby"]:
            if (now - state["last_host_rx"]) > HOST_TIMEOUT_SECONDS:
                state["standby"] = True
                oled_dirty = True
                print("[live] Host quiet >90s -> dimming to standby")

        # 6. Update LEDs at smooth ~30 Hz for rotary beacon & breathing animations
        update_leds(strip, board_led, enc_led, state, now)

        # 7. Refresh OLED at ~6 Hz (for blinking cursor & [!] pill) or immediately when dirty
        if oled_dirty or (now - last_oled_render) >= 0.18:
            render_oled(display, bmp, state, now)
            last_oled_render = now
            oled_dirty = False

        time.sleep(0.03)


main()
