"""Reference Wall Control flat-printed hook pair (exact parametric reproduction).

Matches `WallControlHooks.stl` from `exports/Wall_Control_-_All(2).3mf`
(31.60 x 34.90 x 3.90 mm matched Left + Right pair) using `WALL_CONTROL_STD`
in `models/lib/wall_control.py`.

Each pair secures one Wall Control `Base Plate` (`models/wall_control_base_plate.py`)
into two adjacent 1" vertical slots. Print flat on the bed so continuous filament
strands follow the hook curve with zero layer-line shear at the hook neck.

Recommended print settings on Bambu Lab X2D:
- Filament: PETG (preferred) or PLA
- Layer height: 0.20 mm, 0.4 mm nozzle
- Walls: 4 wall loops (essentially solid), 25% gyroid infill, zero supports
"""

from __future__ import annotations

from models.lib.wall_control import WALL_CONTROL_STD


def build():
    return WALL_CONTROL_STD.build_hooks_pair()


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_hooks.step")
