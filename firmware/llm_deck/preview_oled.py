#!/usr/bin/env python3
"""
Render the LLM Deck OLED pages to PNG on the desktop, without hardware.

Loads code.py with stubbed CircuitPython modules, feeds it sample state, and saves
an upscaled screenshot of each page (plus the boot splash) to renders/.

  uv run python firmware/llm_deck/preview_oled.py
  uv run python firmware/llm_deck/preview_oled.py --brand-dir /path/to/private/brand
"""

from __future__ import annotations

import argparse
import sys
import types
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
HW_MODULES = (
    "board", "digitalio", "displayio", "neopixel", "usb_cdc", "i2cdisplaybus",
    "adafruit_displayio_ssd1306", "adafruit_seesaw",
)


def load_firmware(brand_dir: Path | None) -> dict:
    for name in HW_MODULES:
        mod = types.ModuleType(name)
        mod.__getattr__ = lambda _n: None  # type: ignore[method-assign]
        sys.modules[name] = mod
    if brand_dir:
        sys.path.insert(0, str(brand_dir))
    ns = {"__name__": "llm_deck_preview"}
    exec(compile((HERE / "code.py").read_text(), "code.py", "exec"), ns)
    return ns


class FakeBitmap:
    def __init__(self) -> None:
        self.px = np.zeros((64, 128), np.uint8)

    def __setitem__(self, key, val) -> None:
        self.px[key[1], key[0]] = val

    def fill(self, val) -> None:
        self.px[:] = val


class FakeDisplay:
    def refresh(self) -> None:
        pass


def sample_state(fw: dict, page: str) -> dict:
    st = fw["new_state"]()
    st["page"] = fw["PAGES"].index(page)
    st["host_seen"] = 0.0
    st["sessions"] = {"active": 7, "needs_you": 2, "unread": 3}
    st["budgets"] = [
        {"label": "COPILOT", "spent": 18.4, "limit": 39.0},
        {"label": "ANTHROPIC", "spent": 212.0, "limit": 300.0},
    ]
    return st


def save(bmp: FakeBitmap, path: Path, scale: int = 5) -> None:
    img = Image.fromarray(np.where(bmp.px, 255, 0).astype("uint8"))
    img = img.resize((128 * scale, 64 * scale), Image.NEAREST)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    print(f"  wrote {path.relative_to(REPO) if path.is_relative_to(REPO) else path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--brand-dir", type=Path, default=None, help="Folder holding a private brand.py")
    ap.add_argument("--out-dir", type=Path, default=REPO / "renders")
    args = ap.parse_args()

    fw = load_firmware(args.brand_dir)
    disp = FakeDisplay()

    bmp = FakeBitmap()
    fw["render_splash"](disp, bmp)
    save(bmp, args.out_dir / "llm_deck_oled_splash.png")

    for page in fw["PAGES"]:
        for label, now in (("", 0.1), ("_blink", 0.6)) if page == "home" else (("", 0.1),):
            bmp = FakeBitmap()
            fw["render_oled"](disp, bmp, sample_state(fw, page), now)
            save(bmp, args.out_dir / f"llm_deck_oled_{page}{label}.png")

    bmp = FakeBitmap()
    fw["render_oled"](disp, bmp, fw["new_state"](), 0.1)
    save(bmp, args.out_dir / "llm_deck_oled_home_nohost.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
