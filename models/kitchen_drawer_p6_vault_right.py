"""Kitchen Drawer Organizer — Plate P6 (v2): Rear-Right Half of Open-Center Deep Vault.

Outer footprint : 176.5 x 135.0 x 62.0 mm (v2: depth shortened 14 mm from 149 mm; fits both X2D
                  single & dual nozzle volumes)
Exact mirror of Plate P5: open left face at X = 0.0 mm joins P5 via two vertical drop-in
bowtie splice keys in the front & rear walls to form a rigid 353.0 x 135.0 mm rear whisk vault.
"""

from __future__ import annotations

from build123d import Part

from models.kitchen_drawer_p5_vault_left import _build_vault_half


def build() -> Part:
    """Build Plate P6 (Rear-Right Half of 6" Deep Vault) resting flat on Z = 0."""
    return _build_vault_half(is_left=False)
