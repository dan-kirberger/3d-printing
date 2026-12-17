"""Kitchen Wall Control — Half-Width Soft-Curve Air Fryer Parchment Dispenser (Option 2).

Designed for a full 120-sheet pack of 11.8" x 11.8" (300 x 300 mm) loose perforated
air fryer parchment liners (e.g., BYKITCHEN B0DPL66158), loosely U-folded in half
without flattening the crease (~22-25 mm natural folded thickness).

Key design features:
- Generous 176.0 x 32.0 mm rounded-end internal pocket (R = 14.0 mm on both ends)
  cradles the un-flattened U-fold bulge cleanly without pinching a sharp crease,
  symmetric so the fold can sit on either the left or right side.
- 210.0 mm tall (~70% of 300 mm sheet height) with a wide 76 x 55 mm U-shaped front
  thumb scoop: enclosed on all 4 sides + bottom floor so slippery silicone sheets
  cannot fall out, while the soft U-curve gives column stiffness so the top ~3.5"
  stands upright for effortless one-handed grabs.
- Slim 41.0 mm (1.61") total wall projection — safe along a doorway walkway.
- Upper dual-mount `WALL_CONTROL_STD` heavy dovetails (2 mounts spaced 3 slots = 76.2 mm
  apart, Z = 158..193 mm) with 45-degree support-free lead-in ramps, paired with 3 flush
  bottom wall-contact pads (Z = 0..35 mm, clear of the slide-on mount lanes) so gravity
  presses the dispenser flat against the steel board with zero tipping torque.
- Prints upright in one single piece on the Bambu Lab X2D with zero supports.

Recommended print settings on Bambu Lab X2D:
- Filament: PETG (Matte Black matches black Wall Control board; PLA also works away from heat)
- Layer height: 0.20 mm, 0.4 mm nozzle
- Walls: 4 wall loops (solid walls and heavy dovetail cheeks), 20% gyroid infill
- Supports: OFF (0% supports needed; 3 mm dovetail roofs bridge cleanly)
"""

from __future__ import annotations

import math

from build123d import (
    BuildLine,
    BuildPart,
    BuildSketch,
    CenterArc,
    Location,
    Locations,
    Mode,
    Plane,
    Polyline,
    RectangleRounded,
    chamfer,
    extrude,
    make_face,
)

from models.lib.wall_control import WALL_CONTROL_STD

# --- Sheet & Cavity Parameters (mm) ---
CAVITY_W = 176.0          # Internal width for loosely U-folded 300 mm sheets (~156-164 mm)
CAVITY_D = 32.0           # Internal depth (~22-25 mm un-flattened fold + 7-10 mm drop-in margin)
CAVITY_R = 14.0           # Generous corner radius to cradle soft U-fold without creasing

# --- Wall & Envelope Parameters (mm) ---
WALL_T = 2.4              # Side & front wall thickness (lean & rigid 3-4 loops solid PETG)
BACK_WALL_T = 3.0         # Solid back wall behind the Wall Control dovetail pocket floor
FLOOR_T = 3.0             # Solid bottom floor thickness
TOTAL_H = 210.0           # Total height (covers ~70% of 300 mm sheets; ~93 mm peeks out)

OUTER_W = CAVITY_W + 2.0 * WALL_T               # 180.8 mm (7.12")
OUTER_R = CAVITY_R + WALL_T                     # 16.4 mm (concentric uniform wall)
POCKET_OUTER_D = BACK_WALL_T + CAVITY_D + WALL_T  # 37.4 mm

# --- Front U-Shaped Thumb Scoop (mm) ---
SCOOP_W = 76.0            # Clear thumb-scoop width (~3.0")
SCOOP_DEPTH = 55.0        # Depth below top rim (bottom at Z = 155.0 mm)
SCOOP_BOT_R = 30.0        # Smooth circular bottom radius (0-deg overhang, faces up)
SCOOP_TOP_R = 12.0        # Smooth convex shoulder blend into top rim

# --- Wall Control Dual Upper Mounts (`WALL_CONTROL_STD`) ---
NUM_MOUNTS = 2
MOUNT_PITCH_SLOTS = 3     # 3 x 25.4 = 76.2 mm center-to-center (X = +/-38.10 mm)
MOUNT_CENTERS_X = WALL_CONTROL_STD.mount_x_centers(NUM_MOUNTS, MOUNT_PITCH_SLOTS)
DOVETAIL_CLEARANCE = 0.25       # Per-side X clearance (matches standard & 1-pip PETG gauge)
DOVETAIL_DEPTH_CLEARANCE = 0.20 # Extra pocket depth -> 3.20 mm total (coplanar with back recess)

BACK_RECESS = WALL_CONTROL_STD.pocket_depth + DOVETAIL_DEPTH_CLEARANCE  # 3.20 mm
TOTAL_D = BACK_RECESS + POCKET_OUTER_D                                  # 41.00 mm (1.61")

MOUNT_BOSS_W = WALL_CONTROL_STD.heavy_backplate_w  # 50.0 mm (5.0 mm reinforced cheeks)
MOUNT_Z_BOT = 158.0       # Start of full-depth dovetail engagement
MOUNT_Z_RAMP = MOUNT_Z_BOT - BACK_RECESS           # 154.8 mm (45-deg support-free lead-in)
MOUNT_Z_STOP = MOUNT_Z_BOT + WALL_CONTROL_STD.pocket_stop_z  # 193.0 mm (bridged roof stop)
MOUNT_Z_TOP = 201.0       # 8.0 mm solid top cap above roof stop (9 mm below top rim)

# --- Lower Wall-Contact Standoff Pads (flush on Y = 0, clear of slide-on Base Plates) ---
# Base plates span X = +/-38.10 +/- 19.75 -> [18.35, 57.85] and [-57.85, -18.35].
# Pads at X = -68.5, 0.0, +68.5 stay >= 6.1 mm horizontally clear of the Base Plates!
PAD_OUTER_X = 68.5
PAD_OUTER_W = 9.0         # Spans [64.0, 73.0] — cleanly inside flat back wall [-74.0, +74.0]
PAD_CENTER_W = 14.0       # Spans [-7.0, +7.0] — cleanly centered between the two mounts
PAD_H = 35.0              # Grounded on Z = 0 for extra PETG bed adhesion + solid wall rest

# --- Finishing ---
BED_CHAMFER = 0.6         # 45-deg bottom chamfer against PETG elephant's foot
RIM_CHAMFER = 0.6         # Subtle top-rim chamfer for smooth sheet loading


def _build_scoop_cutter():
    """Build a solid extrusion in Y that carves a smooth U-shaped front thumb scoop."""
    half_w = SCOOP_W / 2.0
    z_top = TOTAL_H
    z_bot = TOTAL_H - SCOOP_DEPTH

    # Bottom U-curve centers & top shoulder blend centers in XZ (Plane.XZ uses (X, Z))
    r_bot = SCOOP_BOT_R
    r_top = SCOOP_TOP_R
    x_bot_c = half_w - r_bot        # 8.0 mm
    z_bot_c = z_bot + r_bot         # 185.0 mm
    x_top_c = half_w + r_top        # 50.0 mm
    z_top_c = z_top - r_top         # 198.0 mm

    # Verify straight vertical tangent exists between bottom arc and top shoulder arc
    assert z_top_c >= z_bot_c, "Scoop radii overlap vertically"

    with BuildPart() as cutter:
        # Plane.XZ has normal (0, -1, 0), so offset(+y_front) shifts along -Y
        with BuildSketch(Plane.XZ.offset(TOTAL_D + 2.0)):
            with BuildLine():
                # Top-left overshoot above rim -> shoulder arc -> vertical wall -> bottom arc
                Polyline((-x_top_c, z_top + 4.0), (-x_top_c, z_top))
                CenterArc((-x_top_c, z_top_c), r_top, 90.0, -90.0)
                Polyline((-half_w, z_top_c), (-half_w, z_bot_c))
                CenterArc((-x_bot_c, z_bot_c), r_bot, 180.0, 90.0)
                Polyline((-x_bot_c, z_bot), (x_bot_c, z_bot))
                CenterArc((x_bot_c, z_bot_c), r_bot, -90.0, 90.0)
                Polyline((half_w, z_bot_c), (half_w, z_top_c))
                CenterArc((x_top_c, z_top_c), r_top, 180.0, -90.0)
                Polyline((x_top_c, z_top), (x_top_c, z_top + 4.0), (-x_top_c, z_top + 4.0))
            make_face()
        # Extrude toward +Y (negative normal of Plane.XZ) to cut cleanly through front wall only
        extrude(amount=-(WALL_T + 10.0))

    return cutter.part


def build():
    cavity_cy = -(BACK_RECESS + BACK_WALL_T + CAVITY_D / 2.0)  # -22.2 mm
    outer_cy = -(BACK_RECESS + POCKET_OUTER_D / 2.0)           # -22.1 mm

    with BuildPart() as bp:
        # 1. Main soft-curve vertical pocket shell (back face recessed at Y = -BACK_RECESS)
        with BuildSketch(Plane.XY):
            with Locations((0.0, outer_cy)):
                RectangleRounded(OUTER_W, POCKET_OUTER_D, OUTER_R)
        extrude(amount=TOTAL_H)

        # 2. Upper dual Wall Control mount bosses (with 45-deg support-free lower ramps)
        # Profile in YZ plane (Plane.YZ has X-axis = +Y, Y-axis = +Z, normal = +X)
        y_embed = -(BACK_RECESS + 1.5)  # Overlap 1.5 mm into back wall for clean boolean union
        for cx in MOUNT_CENTERS_X:
            with BuildSketch(Plane.YZ.offset(cx - MOUNT_BOSS_W / 2.0)):
                with BuildLine():
                    Polyline(
                        (y_embed, MOUNT_Z_RAMP),
                        (-BACK_RECESS, MOUNT_Z_RAMP),
                        (0.0, MOUNT_Z_BOT),
                        (0.0, MOUNT_Z_TOP),
                        (-BACK_RECESS, MOUNT_Z_TOP + BACK_RECESS),
                        (y_embed, MOUNT_Z_TOP + BACK_RECESS),
                        close=True,
                    )
                make_face()
            extrude(amount=MOUNT_BOSS_W)

        # 3. Three lower wall-contact standoff pads grounded at Z = 0 (45-deg top bevel)
        for pad_x, pad_w in (
            (-PAD_OUTER_X, PAD_OUTER_W),
            (0.0, PAD_CENTER_W),
            (+PAD_OUTER_X, PAD_OUTER_W),
        ):
            with BuildSketch(Plane.YZ.offset(pad_x - pad_w / 2.0)):
                with BuildLine():
                    Polyline(
                        (y_embed, 0.0),
                        (0.0, 0.0),
                        (0.0, PAD_H),
                        (-BACK_RECESS, PAD_H + BACK_RECESS),
                        (y_embed, PAD_H + BACK_RECESS),
                        close=True,
                    )
                make_face()
            extrude(amount=pad_w)

        # 4. Subtract internal rounded pocket cavity (floor at Z = FLOOR_T)
        with BuildSketch(Plane.XY.offset(FLOOR_T)):
            with Locations((0.0, cavity_cy)):
                RectangleRounded(CAVITY_W, CAVITY_D, CAVITY_R)
        extrude(amount=TOTAL_H - FLOOR_T + 2.0, mode=Mode.SUBTRACT)

        # 5. Subtract dual upper female Wall Control dovetail pockets
        # Start below MOUNT_Z_RAMP so the entry opening is completely clear from below,
        # leaving 45-deg support-free ramps strictly beneath the two 5 mm side cheeks.
        cut_z_bot = MOUNT_Z_RAMP - 1.0
        cut_h = MOUNT_Z_STOP - cut_z_bot
        with BuildSketch(Plane.XY.offset(cut_z_bot)):
            for cx in MOUNT_CENTERS_X:
                pts = WALL_CONTROL_STD.female_pocket_profile_2d(
                    back_y=0.0,
                    center_x=cx,
                    clearance=DOVETAIL_CLEARANCE,
                    depth_clearance=DOVETAIL_DEPTH_CLEARANCE,
                )
                with BuildLine():
                    Polyline(*pts, close=True)
                make_face()
        extrude(amount=cut_h, mode=Mode.SUBTRACT)

    # 6. Subtract front U-shaped thumb scoop
    part = bp.part - _build_scoop_cutter()

    # 7. Crisp 45-deg bottom bed chamfer on outer pocket perimeter (compensates for elephant's foot)
    bottom_edges = [
        e
        for e in part.edges()
        if abs(e.bounding_box().min.Z) < 0.05
        and abs(e.bounding_box().max.Z) < 0.05
        and e.center().Y < -BACK_RECESS - 0.1
    ]
    if bottom_edges:
        part = chamfer(bottom_edges, length=BED_CHAMFER)

    return part.move(Location((0, 0, -part.bounding_box().min.Z)))


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_parchment_dispenser.step")
