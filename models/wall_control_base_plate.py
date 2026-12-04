"""Reference Wall Control male dovetail Base Plate (exact parametric reproduction).

Matches `Base Plate.step` from `exports/Wall_Control_-_All(2).3mf` (39.5 x 35.0 x 3.0 mm,
3490.625 mm^3) using `WALL_CONTROL_STD` in `models/lib/wall_control.py`.

Pairs with 2x flat-printed `WallControlHooks` (from the reference `.3mf`) and accepts
any attachment built with `WALL_CONTROL_STD.cut_female_mounts(...)` or from the original
MakerWorld Wall Control pack.

Recommended print settings on Bambu Lab X2D:
- Filament: PETG (preferred for garage heat/creep resistance) or ASA for hot garages
- Layer height: 0.20 mm, 0.4 mm nozzle
- Walls: 4 wall loops (essentially solid), 25% gyroid infill, zero supports
"""

from __future__ import annotations

from models.lib.wall_control import WALL_CONTROL_STD


def build():
    return WALL_CONTROL_STD.build_base_plate()


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_base_plate.step")
