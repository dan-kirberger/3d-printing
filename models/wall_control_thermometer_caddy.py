"""Kitchen Wall Control — 3-Slot Thermometer & Gadget Caddy.

Wall-mounted companion to `models/wall_control_parchment_dispenser.py` designed
in the clean multi-bay spirit of the living room remote stand:
- 3 equal 50.0 x 50.0 mm (~2" x 2") square vertical bays, 102.0 mm deep inside
  (ideal for ~150 mm tall instant-read thermometers, kitchen timers, probes,
  basting brushes, or Sharpies — ~48 mm peeks cleanly above the rim).
- Individual 30 x 20 mm U-shaped front finger dips on each bay so shorter tools
  remain easy to pinch, plus centered 16 mm bottom drain/crumb holes.
- Outer width 159.6 mm (6.28") fits cleanly side-by-side with the 7.12" parchment
  dispenser on a single 16" Wall Control panel.
- Dual upper heavy `WALL_CONTROL_STD` dovetails spaced 3 slots (76.2 mm / 3"
  center-to-center — exact same 1-empty-slot spacing as the parchment dispenser)
  with verified 0.25 mm PETG clearance, 45-degree support-free lead-in ramps,
  and 3 flush lower wall-contact pads.

Recommended print settings on Bambu Lab X2D:
- Filament: PETG (Matte Black)
- Layer height: 0.20 mm Standard, 0.4 mm nozzle
- Walls: 4 wall loops, 20% Gyroid infill, Supports OFF
"""

from __future__ import annotations

from build123d import (
    BuildLine,
    BuildPart,
    BuildSketch,
    CenterArc,
    Circle,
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

# --- Bay & Envelope Parameters (mm) ---
NUM_SLOTS = 3
SLOT_W = 50.0             # Internal X width per bay (~2.0")
SLOT_D = 50.0             # Internal Y depth per bay (~2.0")
DIVIDER_T = 2.4           # Internal divider thickness (solid at 4 wall loops)
WALL_T = 2.4              # Side & front wall thickness
BACK_WALL_T = 3.0         # Solid back wall behind dovetail pocket floor
FLOOR_T = 3.0             # Solid floor thickness
TOTAL_H = 105.0           # Overall height (~4.13"; internal depth = 102.0 mm)

OUTER_W = NUM_SLOTS * SLOT_W + (NUM_SLOTS - 1) * DIVIDER_T + 2.0 * WALL_T  # 159.6 mm (6.28")
POCKET_OUTER_D = BACK_WALL_T + SLOT_D + WALL_T                             # 55.4 mm
OUTER_R = 6.0             # Crisp modern outer vertical corner radius
SLOT_R = 3.6              # Concentric inner bay corner radius

# --- Front U-Shaped Finger Dips (one per bay, 0-deg overhang) ---
DIP_W = 28.0              # Width of each front finger scoop
DIP_DEPTH = 20.0          # Depth below top rim (bottom at Z = 85.0 mm)
DIP_BOT_R = 11.0          # Smooth curved bottom
DIP_TOP_R = 5.0           # Smooth shoulder blend into top rim

# --- Floor Drain / Crumb Holes ---
DRAIN_DIA = 16.0          # Centered per bay

# --- Wall Control Dual Upper Mounts (`WALL_CONTROL_STD`, verified PETG fit) ---
NUM_MOUNTS = 2
MOUNT_PITCH_SLOTS = 3     # 3 x 25.4 = 76.2 mm (leave 1 empty vertical slot between plates)
MOUNT_CENTERS_X = WALL_CONTROL_STD.mount_x_centers(NUM_MOUNTS, MOUNT_PITCH_SLOTS)
DOVETAIL_CLEARANCE = 0.25       # Verified smooth slide-in fit on X2D in PETG
DOVETAIL_DEPTH_CLEARANCE = 0.20 # Coplanar with recessed back face (3.20 mm)

BACK_RECESS = WALL_CONTROL_STD.pocket_depth + DOVETAIL_DEPTH_CLEARANCE  # 3.20 mm
TOTAL_D = BACK_RECESS + POCKET_OUTER_D                                  # 58.6 mm (2.31")

MOUNT_BOSS_W = WALL_CONTROL_STD.heavy_backplate_w  # 50.0 mm (5.0 mm heavy cheeks)
MOUNT_Z_BOT = 60.0
MOUNT_Z_RAMP = MOUNT_Z_BOT - BACK_RECESS           # 56.8 mm (45-deg support-free lead-in)
MOUNT_Z_STOP = MOUNT_Z_BOT + WALL_CONTROL_STD.pocket_stop_z  # 95.0 mm (bridged roof stop)
MOUNT_Z_TOP = 101.8       # 6.8 mm solid cap above roof stop; 45-deg bevel ends at Z = 105.0

# --- Lower Wall-Contact Standoff Pads (clear of Base Plates X = +/- [18.35, 57.85]) ---
PAD_OUTER_X = 68.0
PAD_OUTER_W = 8.0         # Spans [64.0, 72.0] — inside flat back wall [-73.8, +73.8]
PAD_CENTER_W = 14.0       # Spans [-7.0, +7.0]
PAD_H = 25.0

BED_CHAMFER = 0.6


def slot_centers_x() -> list[float]:
    pitch = SLOT_W + DIVIDER_T
    start = -pitch * (NUM_SLOTS - 1) / 2.0
    return [start + i * pitch for i in range(NUM_SLOTS)]


def _build_front_dips_cutter():
    """Carve 3 smooth U-shaped front finger dips centered on each bay."""
    half_w = DIP_W / 2.0
    z_top = TOTAL_H
    z_bot = TOTAL_H - DIP_DEPTH
    r_bot = DIP_BOT_R
    r_top = DIP_TOP_R
    x_bot_c = half_w - r_bot
    z_bot_c = z_bot + r_bot
    x_top_c = half_w + r_top
    z_top_c = z_top - r_top
    assert z_top_c >= z_bot_c, "Dip radii overlap vertically"

    with BuildPart() as cutter:
        # Plane.XZ normal = (0, -1, 0), so offset(+TOTAL_D + 2) sits in front of Y = -TOTAL_D
        with BuildSketch(Plane.XZ.offset(TOTAL_D + 2.0)):
            for cx in slot_centers_x():
                with BuildLine():
                    Polyline((cx - x_top_c, z_top + 4.0), (cx - x_top_c, z_top))
                    CenterArc((cx - x_top_c, z_top_c), r_top, 90.0, -90.0)
                    Polyline((cx - half_w, z_top_c), (cx - half_w, z_bot_c))
                    CenterArc((cx - x_bot_c, z_bot_c), r_bot, 180.0, 90.0)
                    Polyline((cx - x_bot_c, z_bot), (cx + x_bot_c, z_bot))
                    CenterArc((cx + x_bot_c, z_bot_c), r_bot, -90.0, 90.0)
                    Polyline((cx + half_w, z_bot_c), (cx + half_w, z_top_c))
                    CenterArc((cx + x_top_c, z_top_c), r_top, 180.0, -90.0)
                    Polyline(
                        (cx + x_top_c, z_top),
                        (cx + x_top_c, z_top + 4.0),
                        (cx - x_top_c, z_top + 4.0),
                    )
                make_face()
        extrude(amount=-(WALL_T + 8.0))

    return cutter.part


def build():
    outer_cy = -(BACK_RECESS + POCKET_OUTER_D / 2.0)
    slot_cy = -(BACK_RECESS + BACK_WALL_T + SLOT_D / 2.0)
    y_embed = -(BACK_RECESS + 1.5)

    with BuildPart() as bp:
        # 1. Main caddy shell (back face recessed at Y = -BACK_RECESS)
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

        # 4. Subtract the 3 square 50 x 50 mm thermometer bays (floor at Z = FLOOR_T)
        with BuildSketch(Plane.XY.offset(FLOOR_T)):
            with Locations([(cx, slot_cy) for cx in slot_centers_x()]):
                RectangleRounded(SLOT_W, SLOT_D, SLOT_R)
        extrude(amount=TOTAL_H - FLOOR_T + 2.0, mode=Mode.SUBTRACT)

        # 5. Subtract centered crumb/drain holes through the floor of each bay
        with BuildSketch(Plane.XY.offset(-1.0)):
            with Locations([(cx, slot_cy) for cx in slot_centers_x()]):
                Circle(DRAIN_DIA / 2.0)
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

    # 7. Subtract front finger dips
    part = bp.part - _build_front_dips_cutter()

    # 8. Crisp 45-deg bottom bed chamfer along outer pocket perimeter
    bottom_edges = [
        e
        for e in part.edges()
        if abs(e.bounding_box().min.Z) < 0.05
        and abs(e.bounding_box().max.Z) < 0.05
        and e.center().Y < -BACK_RECESS - 0.1
        and (
            abs(e.center().Y + TOTAL_D) < 2.0
            or abs(abs(e.center().X) - OUTER_W / 2.0) < 2.0
            or abs(e.center().Y + BACK_RECESS) < 2.0
        )
    ]
    if bottom_edges:
        part = chamfer(bottom_edges, length=BED_CHAMFER)

    return part.move(Location((0, 0, -part.bounding_box().min.Z)))


if __name__ == "__main__":
    from build123d import export_step

    part = build()
    export_step(part, "exports/wall_control_thermometer_caddy.step")
