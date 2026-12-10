"""Kitchen Drawer Organizer — Full Assembled Reference Layout (NOT for single-plate printing).

Places all 6 X2D plates + 2x swappable P4 drop-in half-bins into their exact assembled
353.0 x 530.0 mm drawer coordinates so you can visually verify seam alignment, clip notch
registration, and overall proportions in one CAD view.
"""

from __future__ import annotations

from build123d import Compound, Location

from models import (
    kitchen_drawer_p1_flatware,
    kitchen_drawer_p2_steak_slim,
    kitchen_drawer_p3_opener_pizza,
    kitchen_drawer_p4_flex_bin,
    kitchen_drawer_p4_flex_frame,
    kitchen_drawer_p5_vault_left,
    kitchen_drawer_p6_vault_right,
)
from models.lib.kitchen_drawer import SPEC


def build() -> Compound:
    """Assemble all organizer modules into drawer coordinates (X=0..353, Y=0..530, Z>=0)."""
    p1 = kitchen_drawer_p1_flatware.build()
    p2 = kitchen_drawer_p2_steak_slim.build().move(Location((0.0, SPEC.front_d, 0.0)))
    p3 = kitchen_drawer_p3_opener_pizza.build().move(Location((SPEC.left_w, 0.0, 0.0)))
    p4 = kitchen_drawer_p4_flex_frame.build().move(Location((SPEC.left_w, SPEC.front_d, 0.0)))

    # 2x drop-in half-bins seated inside P4's floor (Z = 2.4 mm)
    bin_x = SPEC.left_w + SPEC.outer_wall + 0.6
    bin1_y = SPEC.front_d + SPEC.outer_wall + 0.6
    bin2_y = bin1_y + 68.2 + 0.6
    bin1 = kitchen_drawer_p4_flex_bin.build().move(Location((bin_x, bin1_y, SPEC.floor_thick)))
    bin2 = kitchen_drawer_p4_flex_bin.build().move(Location((bin_x, bin2_y, SPEC.floor_thick)))

    rear_y = SPEC.front_d + SPEC.mid_d  # 381.0 mm
    p5 = kitchen_drawer_p5_vault_left.build().move(Location((0.0, rear_y, 0.0)))
    p6 = kitchen_drawer_p6_vault_right.build().move(Location((SPEC.vault_half_w, rear_y, 0.0)))

    return Compound(children=[p1, p2, p3, p4, bin1, bin2, p5, p6])
