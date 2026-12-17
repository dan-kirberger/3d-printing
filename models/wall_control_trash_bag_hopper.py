"""Kitchen Wall Control — Multi-Roll Gravity-Fed Trash Bag Dispenser Hopper.

Designed in the same soft-curve Matte Black family as `wall_control_parchment_dispenser.py`
for varying-brand 13-gallon kitchen trash bag rolls (~8" long x ~3" diameter) — no
spindle or roller required, so coreless and mixed-core rolls all drop straight in!

Key design features:
- Generous 222.0 x 88.0 mm (8.74" x 3.46") internal cavity x 207.0 mm internal height:
  holds 2 full 3" rolls completely enclosed + a 3rd roll cradled ~70% inside the top
  (3 rolls total!), while staying only 97.0 mm (3.82") deep off the wall along a walkway.
- Matches the exact 210.0 mm (8.27") height and 76 x 55 mm (~2.2" deep) front U-scoop
  of the Air Fryer Parchment Dispenser for a cohesive twin look, keeping the lower front
  wall solid so stacked rolls stay cleanly enclosed while remaining easy to grab from top.
- Support-free 45-degree pointed side stock-check windows & floor lightening cutout keep
  filament usage lean (~280-310 g PETG) and let you see roll inventory at a glance.
- Dual upper heavy `WALL_CONTROL_STD` dovetails spaced 5 slots (127.0 mm / 5" center-to-center;
  leave 3 empty vertical slots between the two Base Plates) + 3 flush lower wall-contact pads
  give a huge 160 mm vertical lever arm pushing load straight into the steel board.

Recommended print settings on Bambu Lab X2D:
- Filament: PETG (Matte Black)
- Layer height: 0.20 mm Standard, 0.4 mm nozzle
- Walls: 4 wall loops, 20% Gyroid infill, Supports OFF (optional 5 mm outer brim)
"""

from __future__ import annotations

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

# --- Roll & Cavity Parameters (mm) ---
CAVITY_W = 222.0          # Internal width for ~8" (203 mm) rolls + generous brand margin (~8.74")
CAVITY_D = 88.0           # Internal depth for ~3" (76 mm) rolls + chunky roll margin (~3.46")
CAVITY_R = 9.6            # Soft inner corner radius

# --- Wall & Envelope Parameters (mm) ---
WALL_T = 2.4              # Side & front wall thickness (solid at 4 wall loops in PETG)
BACK_WALL_T = 3.0         # Solid back wall behind dovetail pocket floor
FLOOR_T = 3.0             # Solid floor thickness
TOTAL_H = 210.0           # Exact height match to wall_control_parchment_dispenser (8.27")

OUTER_W = CAVITY_W + 2.0 * WALL_T                 # 226.8 mm (8.93")
OUTER_R = CAVITY_R + WALL_T                       # 12.0 mm (concentric wall)
POCKET_OUTER_D = BACK_WALL_T + CAVITY_D + WALL_T  # 93.4 mm

# --- Front Top U-Scoop Cutout (matches parchment dispenser: ~2.2" deep, 0-deg overhang) ---
SLOT_W = 76.0             # Wide comfortable top grab scoop (~3.0", matches parchment dispenser)
SLOT_Z_BOT = 155.0        # 55.0 mm (~2.17") deep from top rim — solid enclosed front face below
SLOT_BOT_R = 30.0         # Smooth U-curve at bottom of scoop
SLOT_TOP_R = 12.0         # Smooth convex shoulder blend into top rim

# --- Support-Free 45-Deg Pointed Side Windows (saves PETG + side stock check) ---
SIDE_WIN_W = 36.0         # Width along Y (centered in cavity depth)
SIDE_WIN_Z_BOT = 44.0     # Bottom tip Z
SIDE_WIN_Z_TOP = 164.0    # Top tip Z (vertical straight section = 120 - 36 = 84 mm)

# --- Floor Lightening / Crumb Slot ---
FLOOR_CUT_W = 130.0
FLOOR_CUT_D = 38.0
FLOOR_CUT_R = 16.0

# --- Wall Control Dual Upper Mounts (`WALL_CONTROL_STD`, verified PETG fit) ---
NUM_MOUNTS = 2
MOUNT_PITCH_SLOTS = 5     # 5 x 25.4 = 127.0 mm (leave 3 empty vertical slots between plates)
MOUNT_CENTERS_X = WALL_CONTROL_STD.mount_x_centers(NUM_MOUNTS, MOUNT_PITCH_SLOTS)
DOVETAIL_CLEARANCE = 0.25       # Verified smooth slide-in fit on X2D in PETG
DOVETAIL_DEPTH_CLEARANCE = 0.20 # Coplanar with recessed back face (3.20 mm)

BACK_RECESS = WALL_CONTROL_STD.pocket_depth + DOVETAIL_DEPTH_CLEARANCE  # 3.20 mm
TOTAL_D = BACK_RECESS + POCKET_OUTER_D                                  # 96.6 mm (3.80")

MOUNT_BOSS_W = WALL_CONTROL_STD.heavy_backplate_w  # 50.0 mm (5.0 mm heavy cheeks)
MOUNT_Z_BOT = 158.0
MOUNT_Z_RAMP = MOUNT_Z_BOT - BACK_RECESS           # 154.8 mm (45-deg support-free lead-in)
MOUNT_Z_STOP = MOUNT_Z_BOT + WALL_CONTROL_STD.pocket_stop_z  # 193.0 mm (bridged roof stop)
MOUNT_Z_TOP = 201.0       # 8.0 mm solid cap above roof stop

# --- Lower Wall-Contact Standoff Pads (clear of Base Plates X = +/- [43.75, 83.25]) ---
PAD_OUTER_X = 95.0
PAD_OUTER_W = 9.0         # Spans [90.5, 99.5] — inside flat back wall [-101.4, +101.4]
PAD_CENTER_W = 24.0       # Spans [-12.0, +12.0] — wide center support against steel panel
PAD_H = 35.0

BED_CHAMFER = 0.6


def _build_front_channel_cutter():
    """Carve a wide open-top center U-channel in the front wall (zero overhangs)."""
    half_w = SLOT_W / 2.0
    z_top = TOTAL_H
    z_bot = SLOT_Z_BOT
    r_bot = SLOT_BOT_R
    r_top = SLOT_TOP_R
    x_bot_c = half_w - r_bot
    z_bot_c = z_bot + r_bot
    x_top_c = half_w + r_top
    z_top_c = z_top - r_top
    assert z_top_c >= z_bot_c, "Channel radii overlap vertically"

    with BuildPart() as cutter:
        # Plane.XZ normal = (0, -1, 0), so offset(+TOTAL_D + 2) sits in front of Y = -TOTAL_D
        with BuildSketch(Plane.XZ.offset(TOTAL_D + 2.0)):
            with BuildLine():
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
        extrude(amount=-(WALL_T + 10.0))

    return cutter.part


def _build_side_windows_cutter(cavity_cy: float):
    """Carve support-free 45-degree diamond-capped windows through both left & right side walls."""
    half_w = SIDE_WIN_W / 2.0  # 18.0 mm -> 45-deg cap rises/drops exact 18.0 mm!
    z_bot_straight = SIDE_WIN_Z_BOT + half_w
    z_top_straight = SIDE_WIN_Z_TOP - half_w
    assert z_top_straight > z_bot_straight

    with BuildPart() as cutter:
        # Plane.YZ has X-axis = +Y, Y-axis = +Z, normal = +X
        with BuildSketch(Plane.YZ.offset(-(OUTER_W / 2.0 + 4.0))):
            with BuildLine():
                Polyline(
                    (cavity_cy, SIDE_WIN_Z_BOT),
                    (cavity_cy + half_w, z_bot_straight),
                    (cavity_cy + half_w, z_top_straight),
                    (cavity_cy, SIDE_WIN_Z_TOP),
                    (cavity_cy - half_w, z_top_straight),
                    (cavity_cy - half_w, z_bot_straight),
                    close=True,
                )
            make_face()
        extrude(amount=OUTER_W + 8.0)

    return cutter.part


def build():
    outer_cy = -(BACK_RECESS + POCKET_OUTER_D / 2.0)
    cavity_cy = -(BACK_RECESS + BACK_WALL_T + CAVITY_D / 2.0)
    y_embed = -(BACK_RECESS + 1.5)

    with BuildPart() as bp:
        # 1. Main hopper shell (back face recessed at Y = -BACK_RECESS)
        with BuildSketch(Plane.XY):
            with Locations((0.0, outer_cy)):
                RectangleRounded(OUTER_W, POCKET_OUTER_D, OUTER_R)
        extrude(amount=TOTAL_H)

        # 2. Dual upper heavy Wall Control mount bosses (45-deg support-free lower ramps)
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

        # 3. Three flush lower wall-contact standoff pads grounded on Z = 0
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

        # 4. Subtract main internal roll cavity (floor at Z = FLOOR_T)
        with BuildSketch(Plane.XY.offset(FLOOR_T)):
            with Locations((0.0, cavity_cy)):
                RectangleRounded(CAVITY_W, CAVITY_D, CAVITY_R)
        extrude(amount=TOTAL_H - FLOOR_T + 2.0, mode=Mode.SUBTRACT)

        # 5. Subtract centered floor lightening / crumb cutout
        with BuildSketch(Plane.XY.offset(-1.0)):
            with Locations((0.0, cavity_cy)):
                RectangleRounded(FLOOR_CUT_W, FLOOR_CUT_D, FLOOR_CUT_R)
        extrude(amount=FLOOR_T + 3.0, mode=Mode.SUBTRACT)

        # 6. Subtract dual upper female Wall Control dovetail pockets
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

    # 7. Subtract front dispensing channel & side support-free stock-check windows
    part = bp.part - _build_front_channel_cutter() - _build_side_windows_cutter(cavity_cy)

    # 8. Crisp 45-deg bottom bed chamfer along outer perimeter
    bottom_edges = [
        e
        for e in part.edges()
        if abs(e.bounding_box().min.Z) < 0.05
        and abs(e.bounding_box().max.Z) < 0.05
        and e.center().Y < -BACK_RECESS - 0.1
        and (
            abs(e.center().Y + TOTAL_D) < 15.0
            or abs(abs(e.center().X) - OUTER_W / 2.0) < 15.0
            or abs(e.center().Y + BACK_RECESS) < 2.0
        )
    ]
    if bottom_edges:
        part = chamfer(bottom_edges, length=BED_CHAMFER)

    return part.move(Location((0, 0, -part.bounding_box().min.Z)))


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_trash_bag_hopper.step")
