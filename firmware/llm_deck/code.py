"""
LLM Deck — CircuitPython Firmware (protocol v2)

Hardware (100% Zero-Solder, USB-C Powered):
  - Adafruit RP2040 Prop-Maker Feather (PID 5768)
  - Adafruit Monochrome 1.3" 128x64 OLED STEMMA QT (PID 938, SSD1306 @ 0x3D or 0x3C)
  - Adafruit I2C QT Rotary Encoder Pre-Soldered (PID 5880, Seesaw @ 0x36)
  - WS2812B 60 LED/m strip on Feather Screw Terminal (5V / NEO / GND)
      LEDs 3..5  -> Left Alarm Dome  ("NEEDS YOU" - pulsing red)
      LEDs 9..11 -> Right Alarm Dome ("UNREAD"    - breathing green)
      All other LEDs stay dark (mapped on the assembled deck with a color test)

Pages (twist the knob to rotate):
  - HOME  : ACTIVE | NEED YOU (flashes when > 0) | UNREAD session counts
  - USAGE : Up to 3 spend budgets, each a 0-100% bar with spent / limit

Controls (PID 5880 Rotary Knob):
  - Twist          : Next / previous page            -> {"event":"page","page":"usage"}
  - Short Press    : Ask the host to open a session that needs you -> {"event":"open_needs_you"}
  - Long Press     : Toggle mute (domes off)          -> {"event":"mute","enabled":true}

USB Protocol v2 (NDJSON over usb_cdc.data). Every host line is a partial update:
  Host -> Device:
    {"sessions": {"active": 5, "needs_you": 1, "unread": 2}}
    {"budgets": [{"label": "API", "spent": 12.4, "limit": 40}]}
    {"ping": true}
  Device -> Host:
    {"event": "ready", "fw": "0.2.0", "proto": 2, "pages": ["home", "usage"]}
    {"event": "open_needs_you", "needs_you": 1}
    {"event": "page", "page": "usage"}
    {"event": "mute", "enabled": true}
    {"event": "pong"}
"""

import json
import math
import time
import board
import digitalio
import displayio
import neopixel
import usb_cdc

# Optional personalization: drop a brand.py next to code.py on CIRCUITPY (not in this repo).
#   NAME = "MY DECK"            # Splash title, 3x5 font characters only
#   LOGO_W, LOGO_H = 56, 56     # Logo size in pixels (LOGO_H <= 64)
#   LOGO_ROWS = (0x..., ...)    # One int per row, most significant bit = leftmost pixel
#   SPLASH_SECONDS = 2.0        # Optional
try:
    import brand
except ImportError:
    brand = None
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
FW_VERSION = "0.2.1"
PROTO_VERSION = 2
DEVICE_NAME = getattr(brand, "NAME", "LLM DECK")

OLED_WIDTH = 128
OLED_HEIGHT = 64
OLED_CANDIDATE_ADDRS = (0x3D, 0x3C)
ENCODER_ADDR = 0x36

# WS2812B 60 LED/m strip (16.67 mm pitch). Mapped on the assembled deck with a color
# test: each dome shows 3 LEDs. STRIP_NUM_LEDS is generous so any LEDs past the domes
# are held dark.
STRIP_NUM_LEDS = 13
LEFT_DOME_LEDS = (3, 4, 5)     # "NEEDS YOU"
RIGHT_DOME_LEDS = (9, 10, 11)  # "UNREAD"

PAGES = ("home", "usage")
MAX_BUDGETS = 3
HOST_TIMEOUT_SECONDS = 90.0    # Footer shows NO HOST if the host goes quiet
LONG_PRESS_SECONDS = 0.7
BRIGHTNESS = 1.0               # Pinned at full

# Alarm base RGB colors (tuned for the printed domes)
COLOR_NEEDS_YOU = (255, 18, 0)     # Alarm red
COLOR_UNREAD = (0, 120, 40)        # Deep emerald
COLOR_PRESS_FLASH = (220, 240, 255)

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
    "-": ("0000", "0000", "0000", "1111", "0000", "0000", "0000"),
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
    "B": ("110", "101", "110", "101", "110"),
    "C": ("011", "100", "100", "100", "011"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("011", "100", "101", "101", "011"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "010"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("111", "101", "101", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("110", "101", "110", "100", "100"),
    "Q": ("010", "101", "101", "110", "011"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    "!": ("010", "010", "010", "000", "010"),
    "%": ("101", "001", "010", "100", "101"),
    ":": ("000", "010", "000", "010", "000"),
    "-": ("000", "000", "111", "000", "000"),
    ".": ("000", "000", "000", "000", "010"),
    "$": ("011", "110", "010", "011", "110"),
    "/": ("001", "001", "010", "100", "100"),
    "+": ("000", "010", "111", "010", "000"),
    "?": ("110", "001", "010", "000", "010"),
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


def draw_text_3x5(bmp, text, x, y, val=1, spacing=1, scale=1):
    cx = x
    for ch in text.upper():
        glyph = FONT_3x5.get(ch, FONT_3x5[" "])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    if scale == 1:
                        set_px(bmp, cx + c, y + r, val)
                    else:
                        fill_rect(bmp, cx + c * scale, y + r * scale, scale, scale, val)
        cx += (3 + spacing) * scale


def text_width_3x5(text, spacing=1, scale=1):
    return max(0, len(text) * (3 + spacing) - spacing) * scale


def draw_logo(bmp, rows, w, x, y, val=1):
    for r, bits in enumerate(rows):
        for c in range(w):
            if (bits >> (w - 1 - c)) & 1:
                set_px(bmp, x + c, y + r, val)




def render_splash(display, bmp):
    if display is None:
        return
    bmp.fill(0)
    rows = getattr(brand, "LOGO_ROWS", None)
    if rows:
        # Logo on the left, name stacked word-by-word on the right
        w = brand.LOGO_W
        h = len(rows)
        draw_logo(bmp, rows, w, 2, (OLED_HEIGHT - h) // 2)
        x0 = w + 6
        col_w = OLED_WIDTH - x0 - 2
        words = DEVICE_NAME.split()
        y = 8 if len(words) > 1 else 20
        for word in words[:2]:
            tw = text_width_3x5(word, spacing=1, scale=2)
            draw_text_3x5(bmp, word, x0 + max(0, (col_w - tw) // 2), y, spacing=1, scale=2)
            y += 16
        ver = "V" + FW_VERSION
        draw_text_3x5(bmp, ver, x0 + max(0, (col_w - text_width_3x5(ver)) // 2), 52)
    else:
        tw = text_width_3x5(DEVICE_NAME, spacing=3)
        draw_text_3x5(bmp, DEVICE_NAME, (OLED_WIDTH - tw) // 2, 18, val=1, spacing=3)
        draw_text_3x5(bmp, "V" + FW_VERSION, 50, 34, val=1, spacing=2)
        draw_line(bmp, 16, 46, 112, 46, 1)
    display.refresh()



def draw_big_number(bmp, n, cx, y, scale=4, val=1):
    """Two big digits centered on cx. None draws dashes."""
    s = "--" if n is None else ("%d" % min(99, max(0, n)))
    dw = 4 * scale
    gap = scale
    total = len(s) * dw + (len(s) - 1) * gap
    x = cx - total // 2
    for ch in s:
        draw_big_digit(bmp, ch, x, y, scale=scale, val=val)
        x += dw + gap


def draw_text_centered(bmp, text, cx, y, val=1, spacing=1, scale=1):
    draw_text_3x5(bmp, text, cx - text_width_3x5(text, spacing, scale) // 2, y, val, spacing, scale)


def draw_text_right(bmp, text, x_right, y, val=1, spacing=1):
    draw_text_3x5(bmp, text, x_right - text_width_3x5(text, spacing) + 1, y, val, spacing)


def fmt_money(v):
    if v is None:
        return "--"
    if v < 10:
        return "$%.2f" % v
    if v < 1000:
        return "$%d" % int(v + 0.5)
    return "$%.1fK" % (v / 1000.0)


# ==============================================================================
# Pages
# ==============================================================================
def draw_footer(bmp, state, now):
    # Status on the left, page dots on the right
    if state["host_seen"] is None:
        status = "NO HOST"
    elif now - state["host_seen"] > HOST_TIMEOUT_SECONDS:
        status = "HOST LOST"
    elif state["muted"]:
        status = "MUTED"
    else:
        status = ""
    if status:
        draw_text_3x5(bmp, status, 1, 58)
    n = len(PAGES)
    x = OLED_WIDTH - 1 - (n * 6 - 2)
    for i in range(n):
        if i == state["page"]:
            fill_rect(bmp, x, 58, 4, 4, 1)
        else:
            set_px(bmp, x, 58)
            set_px(bmp, x + 3, 58)
            set_px(bmp, x, 61)
            set_px(bmp, x + 3, 61)
        x += 6


def render_home(bmp, state, now):
    s = state["sessions"]
    has = s is not None
    cols = (
        ("ACTIVE", s["active"] if has else None, False),
        ("NEED YOU", s["needs_you"] if has else None, True),
        ("UNREAD", s["unread"] if has else None, False),
    )
    col_w = OLED_WIDTH // 3
    blink_on = int(now * 2.0) % 2 == 0
    for i, (label, n, flashes) in enumerate(cols):
        x0 = i * col_w + (1 if i else 0)
        cx = x0 + col_w // 2
        inverted = flashes and n and n > 0 and blink_on
        fg = 1
        if inverted:
            fill_rect(bmp, x0, 0, col_w - 1, 46, 1)
            fg = 0
        draw_big_number(bmp, n, cx, 4, scale=4, val=fg)
        draw_text_centered(bmp, label, cx, 37, val=fg)
    # Thin dotted dividers
    for i in (1, 2):
        x = i * col_w
        for y in range(2, 46, 3):
            set_px(bmp, x, y)
    draw_footer(bmp, state, now)


def draw_budget(bmp, b, y, bar_h):
    """One budget row: label and spend on top, a 0-100% fill bar below."""
    label = str(b.get("label", "?")).upper()[:12]
    spent = b.get("spent")
    limit = b.get("limit")
    draw_text_3x5(bmp, label, 1, y)
    pct = None
    if spent is not None and limit:
        pct = 100.0 * spent / limit
    txt = fmt_money(spent) + "/" + fmt_money(limit)
    if pct is not None:
        txt += "  %d%%" % int(pct + 0.5)
    draw_text_right(bmp, txt, OLED_WIDTH - 2, y)

    # Outlined bar; past 100% it stays full
    x0, x1 = 1, OLED_WIDTH - 2
    by = y + 8
    draw_line(bmp, x0, by, x1, by)
    draw_line(bmp, x0, by + bar_h - 1, x1, by + bar_h - 1)
    draw_line(bmp, x0, by, x0, by + bar_h - 1)
    draw_line(bmp, x1, by, x1, by + bar_h - 1)
    if pct is not None:
        inner = x1 - x0 - 3
        fill = int(inner * max(0.0, min(pct, 100.0)) / 100.0 + 0.5)
        if fill > 0:
            fill_rect(bmp, x0 + 2, by + 2, fill, bar_h - 4, 1)


def render_usage(bmp, state, now):
    budgets = state["budgets"][:MAX_BUDGETS]
    if not budgets:
        draw_text_centered(bmp, "NO USAGE DATA", OLED_WIDTH // 2, 24)
        draw_footer(bmp, state, now)
        return
    # Rows share the space above the footer: 2 budgets get tall bars, 3 get slimmer ones
    row_h = min(27, 56 // len(budgets))
    bar_h = row_h - 10
    y0 = 2 if len(budgets) < 3 else 0
    for i, b in enumerate(budgets):
        draw_budget(bmp, b, y0 + i * row_h, bar_h)
    if len(budgets) < 3:
        draw_footer(bmp, state, now)


def render_oled(display, bmp, state, now):
    if display is None:
        return
    bmp.fill(0)
    if PAGES[state["page"]] == "usage":
        render_usage(bmp, state, now)
    else:
        render_home(bmp, state, now)
    display.refresh()


# ==============================================================================
# LED Animation Engine (2 Alarm Domes + Bench-Test Onboard Mirrors)
# ==============================================================================
def scale_rgb(rgb, factor):
    f = max(0.0, min(1.0, factor))
    return (int(rgb[0] * f), int(rgb[1] * f), int(rgb[2] * f))


def update_leds(strip, board_led, enc_led, state, now):
    strip.fill((0, 0, 0))

    # Brief flash to confirm a knob press
    if now < state["press_flash_until"]:
        c = scale_rgb(COLOR_PRESS_FLASH, BRIGHTNESS)
        for i in LEFT_DOME_LEDS + RIGHT_DOME_LEDS:
            strip[i] = c
        strip.show()
        board_led[0] = c
        if enc_led is not None:
            enc_led[0] = c
        return

    s = state["sessions"] or {}
    live = not state["muted"]

    # Left Dome ("NEEDS YOU"): outer and center LEDs pulse in alternation
    if live and s.get("needs_you", 0) > 0:
        wave_a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 6.0))
        wave_b = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 6.0 + math.pi))
        left_a = scale_rgb(COLOR_NEEDS_YOU, BRIGHTNESS * wave_a)
        left_b = scale_rgb(COLOR_NEEDS_YOU, BRIGHTNESS * wave_b)
        for n, i in enumerate(LEFT_DOME_LEDS):
            strip[i] = left_a if n % 2 == 0 else left_b
        board_led[0] = left_a
    else:
        board_led[0] = (0, 0, 0)

    # Right Dome ("UNREAD"): calm breathing glow
    if live and s.get("unread", 0) > 0:
        wave = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(now * 2.2))
        right_c = scale_rgb(COLOR_UNREAD, BRIGHTNESS * wave)
        for i in RIGHT_DOME_LEDS:
            strip[i] = right_c
        if enc_led is not None:
            enc_led[0] = right_c
    elif enc_led is not None:
        enc_led[0] = (0, 0, 0)

    strip.show()


# ==============================================================================
# USB CDC Data Protocol v2 (Bidirectional NDJSON)
# ==============================================================================
def send_event(payload):
    line = (json.dumps(payload) + "\n").encode("utf-8")
    if usb_cdc.data is not None and usb_cdc.data.connected:
        try:
            usb_cdc.data.write(line)
        except Exception:
            pass
    print("[tx]", line.decode("utf-8").strip())


def _count(v):
    try:
        return max(0, int(v))
    except (ValueError, TypeError):
        return 0


def _num(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def handle_host_json(msg, state, now):
    if not isinstance(msg, dict):
        return
    if state["host_seen"] is None:
        print("[host] Connected")
    state["host_seen"] = now

    s = msg.get("sessions")
    if isinstance(s, dict):
        cur = state["sessions"] or {"active": 0, "needs_you": 0, "unread": 0}
        for k in ("active", "needs_you", "unread"):
            if k in s:
                cur[k] = _count(s[k])
        state["sessions"] = cur

    budgets = msg.get("budgets")
    if isinstance(budgets, list):
        out = []
        for b in budgets[:MAX_BUDGETS]:
            if not isinstance(b, dict):
                continue
            out.append({
                "label": str(b.get("label", "?")),
                "spent": _num(b.get("spent")),
                "limit": _num(b.get("limit")),
            })
        state["budgets"] = out

    if msg.get("dev_mode") is True:
        # Reboot once with the CIRCUITPY drive and REPL console (see boot.py)
        send_event({"event": "rebooting", "mode": "dev"})
        import microcontroller
        microcontroller.nvm[0] = 0xA5
        time.sleep(0.2)
        microcontroller.reset()

    if msg.get("ping"):
        send_event({"event": "pong"})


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
            print("[rx-err]", exc, line[:80])
    # Drop runaway garbage
    if len(rx_buf) > 2048:
        rx_buf = b""
    return rx_buf, dirty


# ==============================================================================
# Main Loop
# ==============================================================================
def new_state():
    return {
        "page": 0,
        "sessions": None,      # None until the host sends counts
        "budgets": [],
        "host_seen": None,     # monotonic time of the last host line
        "muted": False,
        "press_flash_until": 0.0,
    }


def main():
    print("\n=== %s v%s (proto %d) ===" % (DEVICE_NAME, FW_VERSION, PROTO_VERSION))
    i2c = board.STEMMA_I2C()
    found = scan_i2c(i2c)
    print("[i2c]  Found devices:", ["0x%02X" % a for a in found])

    display, bmp = init_oled(i2c, found)
    _ss, enc, enc_btn, enc_led = init_encoder(i2c, found)
    _ext_pwr, strip, board_led = init_leds()

    state = new_state()

    if display is not None:
        display.brightness = BRIGHTNESS
        render_splash(display, bmp)
        time.sleep(getattr(brand, "SPLASH_SECONDS", 0.9))

    send_event({"event": "ready", "fw": FW_VERSION, "proto": PROTO_VERSION, "pages": list(PAGES)})

    last_enc_pos = enc.position if enc is not None else 0
    btn_pressed = False
    btn_down_at = 0.0
    long_press_fired = False
    rx_buf = b""
    last_oled_render = 0.0
    oled_dirty = True

    while True:
        now = time.monotonic()

        # 1. Host updates
        rx_buf, rx_dirty = poll_usb_data(rx_buf, state, now)
        if rx_dirty:
            oled_dirty = True

        # 2. Knob twist: rotate pages
        if enc is not None:
            pos = enc.position
            if pos != last_enc_pos:
                step = 1 if pos > last_enc_pos else -1
                last_enc_pos = pos
                state["page"] = (state["page"] + step) % len(PAGES)
                oled_dirty = True
                send_event({"event": "page", "page": PAGES[state["page"]]})

        # 3. Knob button: short = open a NEEDS YOU session, long = mute toggle
        if enc_btn is not None:
            is_down = not enc_btn.value  # Active low
            if is_down and not btn_pressed:
                btn_pressed = True
                btn_down_at = now
                long_press_fired = False
            elif is_down and btn_pressed and not long_press_fired:
                if (now - btn_down_at) >= LONG_PRESS_SECONDS:
                    long_press_fired = True
                    state["muted"] = not state["muted"]
                    oled_dirty = True
                    send_event({"event": "mute", "enabled": state["muted"]})
            elif not is_down and btn_pressed:
                btn_pressed = False
                if not long_press_fired:
                    state["press_flash_until"] = now + 0.15
                    s = state["sessions"] or {}
                    send_event({"event": "open_needs_you", "needs_you": s.get("needs_you", 0)})

        # 4. LEDs at ~30 Hz
        update_leds(strip, board_led, enc_led, state, now)

        # 5. OLED at ~6 Hz (flashing NEED YOU) or immediately when dirty
        if oled_dirty or (now - last_oled_render) >= 0.18:
            render_oled(display, bmp, state, now)
            last_oled_render = now
            oled_dirty = False

        time.sleep(0.03)


if __name__ == "__main__":
    main()
