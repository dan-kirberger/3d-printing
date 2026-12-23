"""Filament Container Label Card — Blank (1:1 slide-in card with 12.4 mm tape recess)."""

from __future__ import annotations

from build123d import Compound, Part

from models.lib.filament_labels import build_label_card


def build() -> Part | Compound:
    return build_label_card(None)
