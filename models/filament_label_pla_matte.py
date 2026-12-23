"""Filament Container Label Card — `PLA Matte` (2-color / embossed slide-in card)."""

from __future__ import annotations

from build123d import Compound, Part

from models.lib.filament_labels import FONT_SIZE_LONG_MM, build_label_card


def build() -> Part | Compound:
    return build_label_card("PLA Matte", FONT_SIZE_LONG_MM)
