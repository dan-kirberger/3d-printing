"""Sample parametric part: Snap-on Desk Cable Clip for Bambu Lab X2D pipeline verification.

Edit the parameters below and run:
    uv run python tools/inspect_part.py models/desk_cable_clip.py
"""

from build123d import (
    Align,
    Axis,
    BuildPart,
    BuildSketch,
    Circle,
    Locations,
    Location,
    Mode,
    Part,
    Plane,
    Rectangle,
    SlotOverall,
    chamfer,
    extrude,
    fillet,
)

# --- Key Parameters (mm) ---
DESK_THICKNESS = 25.0       # Thickness of desk edge
CLEARANCE = 0.25            # Snug slide-on clearance
WALL = 3.2                  # Structural wall thickness (8x 0.4mm perimeters)
CLIP_DEPTH = 26.0           # How far the clip reaches onto the desk
CLIP_WIDTH = 22.0           # Width along the desk edge (Z height when printed on its side)
CABLE_DIAMETER = 6.5        # Fits standard USB-C / power cable
CABLE_GAP = 4.6             # Snap-in entry slot slightly narrower than cable
OUTER_FILLET = 2.0
BED_CHAMFER = 0.6


def build() -> Part:
    """Build the desk cable clip oriented on its side for maximum layer-line strength."""
    inner_h = DESK_THICKNESS + CLEARANCE
    outer_h = inner_h + 2 * WALL
    outer_l = CLIP_DEPTH + WALL

    # Cable holder ring positioned on the front face (right side of C-clip)
    ring_outer_r = CABLE_DIAMETER / 2 + WALL
    ring_cx = outer_l / 2 + ring_outer_r - WALL * 0.6
    ring_cy = 0.0

    with BuildPart() as clip:
        # 1. Main C-clip body extruded along Z (printed on its side = zero supports & strong flex!)
        with BuildSketch(Plane.XY):
            Rectangle(outer_l, outer_h)
            # Cut out the desk slot opening to the left (-X)
            with Locations((-(WALL / 2), 0)):
                Rectangle(CLIP_DEPTH + 1.0, inner_h, mode=Mode.SUBTRACT)
            # Add integrated cable holder boss on the front (+X)
            with Locations((ring_cx, ring_cy)):
                Circle(ring_outer_r)
            # Subtract cable bore + snap-in entry gap
            with Locations((ring_cx, ring_cy)):
                Circle(CABLE_DIAMETER / 2, mode=Mode.SUBTRACT)
            with Locations((ring_cx + ring_outer_r * 0.6, ring_cy)):
                SlotOverall(ring_outer_r * 1.4, CABLE_GAP, mode=Mode.SUBTRACT)
        extrude(amount=CLIP_WIDTH)

        # 2. Gentle entry chamfers on the desk jaws for easy slide-on
        # Round outer vertical edges for comfort
        z_edges = clip.edges().filter_by(Axis.Z)
        outer_z_edges = [
            e for e in z_edges
            if e.center().X > -outer_l / 2 + 0.5 or abs(e.center().Y) > inner_h / 2 + 0.1
        ]
        try:
            fillet(outer_z_edges, radius=0.8)
        except Exception:
            pass

        # 3. 45-degree chamfer on top & bottom perimeters (clean bed edge, no elephant's foot)
        top_bottom_edges = clip.edges().filter_by(Plane.XY)
        try:
            chamfer(top_bottom_edges, length=BED_CHAMFER)
        except Exception:
            pass

    part = clip.part
    # Seat cleanly at Z = 0 and center in X/Y
    bb = part.bounding_box()
    part = part.move(
        Location(
            (
                -(bb.min.X + bb.max.X) / 2,
                -(bb.min.Y + bb.max.Y) / 2,
                -bb.min.Z,
            )
        )
    )
    return part


if __name__ == "__main__":
    p = build()
    print("Bounding box:", p.bounding_box())
