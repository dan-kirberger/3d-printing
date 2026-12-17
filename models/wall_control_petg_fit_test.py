"""Fast PETG Wall Control dovetail fit-test gauge (~14 g, ~18 min).

Tests two female Wall Control dovetail clearances side-by-side on a single
compact upright bar before committing a multi-hour PETG print:
- Left pocket (1 through-hole pip):  0.25 mm per-side clearance (standard default)
- Right pocket (2 through-hole pips): 0.35 mm per-side clearance (looser PETG fallback)

Both pockets also include the exact 0.20 mm depth clearance and 45-degree
support-free entry ramp used on `models/wall_control_parchment_dispenser.py`.

Usage:
1. Print 1x `wall_control_base_plate.step` + 1x `wall_control_hooks.step` + 1x this gauge in PETG.
2. Snap the hooks + base plate into your Wall Control board (or hold together in hand).
3. Slide each end of this gauge down onto the base plate to verify which clearance
   gives a smooth, snug, rattle-free slide in your PETG roll.
"""

from __future__ import annotations

from build123d import (
    Align,
    BuildLine,
    BuildPart,
    BuildSketch,
    Circle,
    Location,
    Locations,
    Mode,
    Plane,
    Polyline,
    Rectangle,
    chamfer,
    extrude,
    make_face,
)

from models.lib.wall_control import WALL_CONTROL_STD

# --- Clearance Variants (mm per side) ---
CLEARANCE_STD = 0.25    # 1 pip (left, -X) — matches default dispenser & PLA standard
CLEARANCE_LOOSE = 0.35  # 2 pips (right, +X) — fallback if PETG swells/strings tightly
DEPTH_CLEARANCE = 0.20  # Matches dispenser recessed-back coplanar depth (3.20 mm)

# --- Compact Bar Geometry (mm) ---
POCKET_SLOT_W = 50.0    # Heavy-cheek width per pocket (5.0 mm cheeks)
GAP_W = 4.0             # Bridge span between the two test pockets
TOTAL_W = 2 * POCKET_SLOT_W + GAP_W  # 104.0 mm
TOTAL_D = 9.0           # 3.2 mm pocket + 5.8 mm sturdy front spine
POCKET_H = 18.0         # Compact vertical dovetail engagement (quick print + roof bridge test)
CAP_H = 4.0             # Solid bridged roof cap above the pocket stop
TOTAL_H = POCKET_H + CAP_H  # 22.0 mm

PIP_DIA = 4.2           # Simple through-hole identifier pips (fast, zero slow text)
BED_CHAMFER = 0.5       # Compensate for PETG elephant's foot on Z = 0

LEFT_CX = -(POCKET_SLOT_W + GAP_W) / 2.0   # -27.0 mm (1 pip -> 0.25 mm)
RIGHT_CX = +(POCKET_SLOT_W + GAP_W) / 2.0  # +27.0 mm (2 pips -> 0.35 mm)


def build():
    with BuildPart() as bp:
        # Solid upright bar: back wall at Y = 0, front at Y = -TOTAL_D
        with BuildSketch(Plane.XY):
            Rectangle(TOTAL_W, TOTAL_D, align=(Align.CENTER, Align.MAX))
        extrude(amount=TOTAL_H)

        # Cut left pocket (0.25 mm clearance) and right pocket (0.35 mm clearance)
        for cx, clr in ((LEFT_CX, CLEARANCE_STD), (RIGHT_CX, CLEARANCE_LOOSE)):
            pts = WALL_CONTROL_STD.female_pocket_profile_2d(
                back_y=0.0,
                center_x=cx,
                clearance=clr,
                depth_clearance=DEPTH_CLEARANCE,
            )
            with BuildSketch(Plane.XY.offset(-0.5)):
                with BuildLine():
                    Polyline(*pts, close=True)
                make_face()
            extrude(amount=POCKET_H + 0.5, mode=Mode.SUBTRACT)

        # Through-hole pip markers on the front spine (visible from front/back, zero overhangs)
        # Left (-X): 1 hole = 0.25 mm; Right (+X): 2 holes = 0.35 mm
        pip_z = POCKET_H / 2.0
        with BuildSketch(Plane.XZ):
            with Locations(
                (LEFT_CX, pip_z),
                (RIGHT_CX - 5.0, pip_z),
                (RIGHT_CX + 5.0, pip_z),
            ):
                Circle(PIP_DIA / 2.0)
        extrude(amount=TOTAL_D + 2.0, both=True, mode=Mode.SUBTRACT)

        # Subtle bottom bed chamfer on outer perimeter edges (avoiding pocket inner edges)
        bottom_outer = [
            e
            for e in bp.edges()
            if abs(e.bounding_box().min.Z) < 0.05
            and abs(e.bounding_box().max.Z) < 0.05
            and (
                abs(e.center().Y + TOTAL_D) < 0.1
                or abs(abs(e.center().X) - TOTAL_W / 2.0) < 0.1
            )
        ]
        if bottom_outer:
            chamfer(bottom_outer, length=BED_CHAMFER)

    part = bp.part
    return part.move(Location((0, 0, -part.bounding_box().min.Z)))


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_petg_fit_test.step")
