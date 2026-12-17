"""Kitchen Drawer Organizer — Plate P5 (v2): Rear-Left Half of Open-Center Deep Vault.

Outer footprint : 176.5 x 135.0 x 62.0 mm (v2: depth shortened 14 mm from 149 mm for comfortable
                  tape-measure clearance behind P2/P4; fits both X2D single & dual nozzle volumes)
Combined Vault  : Joins seamlessly with P6 (open right face at X = 176.5 mm) to create a continuous
                  348.2 x 130.2 mm sideways rear trough — fits 11.75" (298.5 mm) whisks effortlessly
                  plus nested measuring cups in the front-left corner, and acts as a rigid rear
                  backstop behind P2 & P4.
Joinery         : Vertical drop-in bowtie splice pockets integrated inside the front & rear walls
                  at X = 176.5 mm (0.0% overhangs; reuses existing bowtie keys from clips plate).
"""

from __future__ import annotations

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Location,
    Locations,
    Part,
    Plane,
    Polygon,
    Rectangle,
    chamfer,
    extrude,
    fillet,
)

from models.lib.kitchen_drawer import SPEC, make_scooped_pocket, vault_half_bowtie_pts

WIDTH = SPEC.vault_half_w   # 176.5 mm
DEPTH = SPEC.rear_d         # 149.0 mm
HEIGHT = SPEC.vault_h       # 62.0 mm


def _build_vault_half(is_left: bool) -> Part:
    """Shared parametric builder for P5 (is_left=True) and P6 (is_left=False)."""
    w_out = SPEC.outer_wall
    z_floor = SPEC.floor_thick

    # 1. Outer solid block: round ONLY the two non-mating outer vertical corners so the seam is flush
    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            with Locations((WIDTH / 2.0, DEPTH / 2.0)):
                Rectangle(WIDTH, DEPTH)
        extrude(amount=HEIGHT)

        # Fillet the 2 outer vertical corners away from the mating seam
        outer_x = 0.0 if is_left else WIDTH
        outer_vert_edges = bp.edges().filter_by(
            lambda e: abs(e.bounding_box().min.X - outer_x) < 0.1
            and abs(e.bounding_box().max.X - outer_x) < 0.1
            and abs(e.bounding_box().max.Z - e.bounding_box().min.Z - HEIGHT) < 0.1
        )
        if outer_vert_edges:
            fillet(outer_vert_edges, radius=SPEC.outer_corner_r)

        # 45° elephant's-foot chamfer on outer bottom edges (skip mating seam edge so floors meet flush!)
        seam_x = WIDTH if is_left else 0.0
        bot_edges = bp.edges().filter_by(
            lambda e: abs(e.center().Z) < 1e-4
            and not (abs(e.bounding_box().min.X - seam_x) < 0.1 and abs(e.bounding_box().max.X - seam_x) < 0.1)
        )
        if bot_edges:
            chamfer(bot_edges, length=SPEC.bottom_chamfer)
    vault = bp.part

    # 2. Hollow interior, extending past the open mating seam (+2 mm) so the center is completely open
    if is_left:
        px0, px1 = w_out, WIDTH + 2.0
    else:
        px0, px1 = -2.0, WIDTH - w_out

    pocket = make_scooped_pocket(
        px0,
        w_out,
        px1,
        DEPTH - w_out,
        z_floor=z_floor,
        z_top=HEIGHT,
        corner_r=SPEC.inner_corner_r,
        scoop_front=False,
        scoop_back=False,
        scoop_r=0.0,
    )
    vault = vault - pocket

    # 3. Add inward splice pads at front & rear mating walls (outer faces remain 100% flush)
    pad_w = SPEC.splice_pad_w
    pad_t = SPEC.splice_pad_t
    pad_x0 = WIDTH - pad_w if is_left else 0.0
    pad_xc = pad_x0 + pad_w / 2.0

    for y_start in (0.0, DEPTH - pad_t):
        with BuildPart() as pad_bp:
            with Locations((pad_xc, y_start + pad_t / 2.0, 0.0)):
                Box(pad_w, pad_t, HEIGHT, align=(Align.CENTER, Align.CENTER, Align.MIN))
        vault = vault + pad_bp.part

    # 4. Cut vertical drop-in half-bowtie pockets from Z = (HEIGHT - splice_key_h) up through Z = HEIGHT
    seam_x = WIDTH if is_left else 0.0
    inward_sign = -1.0 if is_left else 1.0
    z_bot = HEIGHT - SPEC.splice_key_h
    cut_h = SPEC.splice_key_h + 2.0

    for cy in (SPEC.splice_key_center_inset, DEPTH - SPEC.splice_key_center_inset):
        pts = vault_half_bowtie_pts(seam_x, cy, inward_sign, clearance=0.0, overshoot=1.0)
        with BuildPart() as key_cut:
            with BuildSketch(Plane.XY.offset(z_bot)):
                Polygon(*pts, align=None)
            extrude(amount=cut_h)
        vault = vault - key_cut.part

    return vault.move(Location((0, 0, -vault.bounding_box().min.Z)))


def build() -> Part:
    """Build Plate P5 (Rear-Left Half of 6" Deep Vault) resting flat on Z = 0."""
    return _build_vault_half(is_left=True)
