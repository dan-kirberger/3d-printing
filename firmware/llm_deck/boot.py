"""
LLM Deck — USB Configuration & Work-Safe Stealth Mode (boot.py)

Runs once on hard power-up / USB plug-in (soft reload does NOT re-run boot.py).

- Always enables the dedicated second USB serial port (`usb_cdc.data`) used by
  the host app (Electron WebSerial) and `mock_host.py`.
- During home prototyping, leave WORK_STEALTH_MODE = False so /Volumes/CIRCUITPY
  stays mounted for rapid code edits.
- Before plugging into a corporate laptop that blocks USB flash drives, flip
  WORK_STEALTH_MODE = True and power-cycle at home.

Recovery when WORK_STEALTH_MODE = True:
  0. From the host, send {"dev_mode": true} on the data port -> reboots once with CIRCUITPY.
  1. Hold the rotary encoder knob pressed while plugging USB-C in -> mounts CIRCUITPY.
  2. Double-tap RESET during the yellow LED flash -> CircuitPython Safe Mode mounts CIRCUITPY.
  3. Hold BOOT + tap RESET -> RP2040 silicon ROM bootloader mounts RPI-RP2.
"""

import time
import board
import microcontroller
import busio
import storage
import usb_cdc
import usb_hid
import usb_midi

# Flip to True before taking the gadget to a work laptop that blocks USB drives.
WORK_STEALTH_MODE = True

# One-shot "dev mode on next boot" flag, set by code.py when the host sends
# {"dev_mode": true} on the data port. Lets you get CIRCUITPY back without the knob.
_DEV_FLAG_ADDR = 0
_DEV_FLAG = 0xA5

# Adafruit I2C QT Rotary Encoder (PID 5880) default address & Seesaw GPIO regs
ENCODER_I2C_ADDR = 0x36
_SEESAW_GPIO_BASE = 0x01
_SEESAW_GPIO_DIRCLR_BULK = 0x03
_SEESAW_GPIO_BULK = 0x04
_SEESAW_GPIO_BULK_SET = 0x05
_SEESAW_GPIO_PULLENSET = 0x0B
_ENCODER_BTN_BIT = 1 << 24  # Pin 24 on PID 5880


def _is_encoder_button_held() -> bool:
    """Raw I2C read of PID 5880 button pin 24 (zero external library imports)."""
    i2c = None
    try:
        i2c = busio.I2C(board.SCL, board.SDA)
        deadline = time.monotonic() + 0.15
        while not i2c.try_lock():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.005)
        try:
            mask = bytes([
                (_ENCODER_BTN_BIT >> 24) & 0xFF,
                (_ENCODER_BTN_BIT >> 16) & 0xFF,
                (_ENCODER_BTN_BIT >> 8) & 0xFF,
                _ENCODER_BTN_BIT & 0xFF,
            ])
            # Configure pin 24 as INPUT_PULLUP
            i2c.writeto(ENCODER_I2C_ADDR, bytes([_SEESAW_GPIO_BASE, _SEESAW_GPIO_DIRCLR_BULK]) + mask)
            i2c.writeto(ENCODER_I2C_ADDR, bytes([_SEESAW_GPIO_BASE, _SEESAW_GPIO_PULLENSET]) + mask)
            i2c.writeto(ENCODER_I2C_ADDR, bytes([_SEESAW_GPIO_BASE, _SEESAW_GPIO_BULK_SET]) + mask)
            time.sleep(0.01)

            # Read 32-bit GPIO state (active low when knob is pressed)
            i2c.writeto(ENCODER_I2C_ADDR, bytes([_SEESAW_GPIO_BASE, _SEESAW_GPIO_BULK]))
            time.sleep(0.005)
            buf = bytearray(4)
            i2c.readfrom_into(ENCODER_I2C_ADDR, buf)
            state = (buf[0] << 24) | (buf[1] << 16) | (buf[2] << 8) | buf[3]
            return (state & _ENCODER_BTN_BIT) == 0
        finally:
            i2c.unlock()
    except Exception:
        return False
    finally:
        if i2c is not None:
            i2c.deinit()


def _dev_flag_set() -> bool:
    try:
        if microcontroller.nvm[_DEV_FLAG_ADDR] == _DEV_FLAG:
            microcontroller.nvm[_DEV_FLAG_ADDR] = 0  # One boot only
            return True
    except Exception:
        pass
    return False


recovery_requested = (_dev_flag_set() or _is_encoder_button_held()) if WORK_STEALTH_MODE else True

if WORK_STEALTH_MODE and not recovery_requested:
    # Work-safe mode: NO USB flash drive, NO keyboard HID, NO MIDI — ONLY usb_cdc.data
    storage.disable_usb_drive()
    usb_midi.disable()
    usb_hid.disable()
    usb_cdc.enable(console=False, data=True)
else:
    # Home / Dev mode: keep CIRCUITPY drive + REPL console + dedicated JSON data port
    usb_midi.disable()
    usb_hid.disable()
    usb_cdc.enable(console=True, data=True)
