"""Filament Container Label Cards — Complete 7-Card Set (2-Color X2D Plate).

Contains all seven slide-in filament container label cards arranged in a compact
2x4 plate (`111.1 x 82.0 x 2.7 mm`, ~10 g total, 0% supports):
  - `PLA`
  - `PLA Metal`
  - `PLA Matte`
  - `PLA Wood`
  - `PETG`
  - `PETG Matte`
  - Blank (matches original card pocket for marker or 12 mm label tape)

Grouped into 2 color bodies (`label_cards_base` + `label_cards_text`) for
zero-waste dual-nozzle printing on the Bambu Lab X2D, a single layer-height
swap at `Z = 2.10 mm`, or single-color embossed relief.
"""

from __future__ import annotations

from build123d import Compound

from models.lib.filament_labels import build_label_card_plate


def build() -> Compound:
    return build_label_card_plate()


if __name__ == "__main__":
    model = build()
    bb = model.bounding_box()
    print(f"filament_label_cards: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
