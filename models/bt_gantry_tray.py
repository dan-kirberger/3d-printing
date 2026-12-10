"""BattleTech: Alpha Strike — Concept A Nested Hex Landing-Pad Dice Tray.

Multi-body 2-color parametric build123d model for the Bambu Lab X2D:
  - Body 1 (`tray_frame_matte_black`): Chamfered armored perimeter walls,
    external vertical bumper ribs, solid structural base floor, rear Exit Hood
    pass-through notch, and twin vertical male dovetail docking rails.
  - Body 2 (`tray_hex_deck_gunmetal`): Beveled BattleTech hexagonal-grid
    landing pad tiles inlaid 0.6 mm into the floor and standing 1.4 mm proud
    (deck top at Z = 5.0 mm) with crisp Matte Black hex grout channels.

Play Mode : Docks flush to the front of `bt_gantry_tower` via vertical rails.
Travel Mode: Detaches so `bt_gantry_tower` (86 x 156 mm) lays flat on its back
             inside the 89.6 x 160.0 mm hex-lined cavity.
"""

from __future__ import annotations

import math

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Compound,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    RegularPolygon,
    extrude,
    loft,
)

from models.lib.bt_gantry import (
    COLOR_GUNMETAL,
    COLOR_MATTE_BLACK,
    SPEC,
    GantrySpec,
    make_dock_rail_profile,
)


def _tray_footprint_pts(
    w: float, l: float, front_ch: float, rear_ch: float = 0.0
) -> list[tuple[float, float]]:
    """CCW 2D footprint for tray spanning X in [-w/2, +w/2], Y in [-l, 0]."""
    hw = w / 2.0
    pts = [
        (-hw + front_ch, -l),
        (hw - front_ch, -l),
        (hw, -l + front_ch),
    ]
    if rear_ch > 0.0:
        pts.extend(
            [
                (hw, -rear_ch),
                (hw - rear_ch, 0.0),
                (-hw + rear_ch, 0.0),
                (-hw, -rear_ch),
            ]
        )
    else:
        pts.extend([(hw, 0.0), (-hw, 0.0)])
    pts.append((-hw, -l + front_ch))
    return pts


def _build_hex_deck(spec: GantrySpec) -> Part:
    """Build beveled hexagonal landing-pad tiles sitting flush on top of the
    3.6 mm Matte Black structural floor (Z = 3.6..5.0 mm, 1.4 mm proud with
    0.5 mm 45° top bevel and crisp 1.8 mm Matte Black hex grout channels).
    """
    z_embed = spec.tray_floor_base_h        # 3.6 mm (flush on Matte Black floor -> 0 overlap!)
    z_bevel_start = spec.tray_deck_z - 0.5  # 4.5 mm
    z_top = spec.tray_deck_z                # 5.0 mm

    hex_flat = 13.0       # flat-to-flat tile width (mm)
    grout = 1.8           # black grout gap between tiles (mm)
    pitch = hex_flat + grout  # 14.8 mm center-to-center

    # Pointy-top hexagons:
    #   horizontal spacing (X) = pitch
    #   vertical row spacing (Y) = pitch * sqrt(3)/2
    #   circumradius R = flat / sqrt(3)
    r_base = hex_flat / math.sqrt(3.0)
    r_top = (hex_flat - 1.0) / math.sqrt(3.0)  # 0.5 mm 45° top edge bevel

    dx = pitch
    dy = pitch * math.sqrt(3.0) / 2.0

    y_min = -(spec.tray_wall + spec.tray_inner_l) + 1.0  # -165.2 mm
    y_max = -spec.tray_wall - 1.0                         # -7.2 mm
    x_half = spec.tray_inner_w / 2.0 - 1.0                # 43.8 mm

    centers: list[tuple[float, float]] = []
    # Cover slightly past bounds, then clip cleanly to inner tray perimeter!
    y_start = -spec.tray_wall - spec.tray_inner_l - dy
    y_end = 1.0
    row = 0
    yc = y_start
    while yc <= y_end:
        x_off = (dx / 2.0) if (row % 2 == 1) else 0.0
        n_cols = int(math.ceil((x_half + dx) / dx)) + 1
        for col in range(-n_cols, n_cols + 1):
            xc = col * dx + x_off
            if abs(xc) <= x_half + r_base + 2.0:
                centers.append((xc, yc))
        yc += dy
        row += 1

    # Build one reusable beveled hex tile and place copies (much faster than lofting 100 times!)
    with BuildPart() as tile_bp:
        with BuildSketch(Plane.XY.offset(z_embed)):
            RegularPolygon(radius=r_base, side_count=6, rotation=30.0)
        extrude(amount=z_bevel_start - z_embed)
        with BuildSketch(Plane.XY.offset(z_bevel_start)):
            RegularPolygon(radius=r_base, side_count=6, rotation=30.0)
        with BuildSketch(Plane.XY.offset(z_top)):
            RegularPolygon(radius=r_top, side_count=6, rotation=30.0)
        loft()
    single_tile = tile_bp.part

    # Build a Compound of translated copies (note: `.moved()` returns a copy without mutating!)
    tiles_compound = Compound(children=[single_tile.moved(Location((cx, cy, 0.0))) for cx, cy in centers])

    # Clip region: inner tray cavity (inset 0.9 mm from walls for crisp black frame border),
    # stopping cleanly at the Exit Hood docking bay (Y = -(hood_bay_d + 0.4)) so the tower's
    # protruding exit hood drops straight down to Z = 0 flush with the tabletop!
    hood_bay_d = spec.hood_protrude - spec.col_protrude + 0.6  # 18.6 mm past rear docking datum
    inner_pts = _tray_footprint_pts(
        spec.tray_inner_w - 1.8,
        spec.tray_inner_l - 1.8,
        front_ch=2.2,
        rear_ch=0.0,
    )
    shifted_inner = [(x, y - spec.tray_wall - 0.9) for x, y in inner_pts]
    with BuildPart() as clip_clean:
        with BuildSketch(Plane.XY.offset(z_embed - 1.0)):
            Polygon(*shifted_inner)
        extrude(amount=z_top - z_embed + 2.0)
        # Keep hex tiles clear of the rear Exit Hood floor bay (width = tray_notch_w + 0.8)
        with Locations((0.0, -(hood_bay_d + 0.4) / 2.0 + 0.5, z_embed - 1.0)):
            Box(
                spec.tray_notch_w + 0.8,
                hood_bay_d + 1.4,
                z_top - z_embed + 2.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )

    hex_deck = tiles_compound & clip_clean.part
    return hex_deck


def build_parts(spec: GantrySpec = SPEC) -> tuple[Part, Part]:
    """Build and return (tray_frame_matte_black, tray_hex_deck_gunmetal) seated on Z = 0."""
    ow = spec.tray_outer_w  # 102.0 mm
    ol = spec.tray_outer_l  # 172.4 mm
    th = spec.tray_h        # 34.0 mm
    front_ch = 8.5          # Armored 45° front corners

    # 1. Outer armored tray body with bottom anti-elephant's-foot chamfer (1.2 mm)
    #    and top perimeter 45° bevel (1.5 mm)
    with BuildPart() as tray_bp:
        # Bottom chamfer Z = 0..1.2
        with BuildSketch(Plane.XY):
            Polygon(*_tray_footprint_pts(ow - 2.4, ol - 2.4, front_ch - 0.8))
        with BuildSketch(Plane.XY.offset(1.2)):
            Polygon(*_tray_footprint_pts(ow, ol, front_ch))
        loft()
        # Main wall height Z = 1.2..32.5
        with BuildSketch(Plane.XY.offset(1.2)):
            Polygon(*_tray_footprint_pts(ow, ol, front_ch))
        extrude(amount=th - 2.7)
        # Top outer chamfer Z = 32.5..34.0
        with BuildSketch(Plane.XY.offset(th - 1.5)):
            Polygon(*_tray_footprint_pts(ow, ol, front_ch))
        with BuildSketch(Plane.XY.offset(th)):
            Polygon(*_tray_footprint_pts(ow - 3.0, ol - 3.0, front_ch - 1.0))
        loft()

        # 2. Subtract inner rolling/nesting cavity (89.6 x 160.0 mm, floor at Z = 3.6 mm)
        inner_pts = _tray_footprint_pts(spec.tray_inner_w, spec.tray_inner_l, front_ch=2.5)
        shifted_inner = [(x, y - spec.tray_wall) for x, y in inner_pts]
        with BuildSketch(Plane.XY.offset(spec.tray_floor_base_h)):
            Polygon(*shifted_inner)
        extrude(amount=th + 2.0, mode=Mode.SUBTRACT)

        # Crisp 1.2 mm 45° inner lip bevel at top edge of cavity
        inner_lip_pts = _tray_footprint_pts(
            spec.tray_inner_w + 2.4, spec.tray_inner_l + 2.4, front_ch=3.2
        )
        shifted_lip = [(x, y - spec.tray_wall + 1.2) for x, y in inner_lip_pts]
        with BuildSketch(Plane.XY.offset(th - 1.2)):
            Polygon(*shifted_inner)
        with BuildSketch(Plane.XY.offset(th + 0.1)):
            Polygon(*shifted_lip)
        loft(mode=Mode.SUBTRACT)

        # 3. Subtract full-depth rear Exit Hood docking bay (width = 58.9 mm, depth = 18.6 mm
        #    from Y = 0 to Y = -18.6, all the way through Z = 0!) so the tower's protruding
        #    MechBay exit hood drops flush onto the tabletop with zero interference!
        hood_bay_d = spec.hood_protrude - spec.col_protrude + 0.6  # 18.6 mm
        with Locations((0.0, -hood_bay_d / 2.0 + 0.5, -0.5)):
            Box(
                spec.tray_notch_w,
                hood_bay_d + 1.0,
                th + 3.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )

        # 4. External vertical armored bumper ribs along sides & front (Concept A industrial styling!)
        rib_w = 8.4
        rib_p = spec.tray_rib_protrude  # 1.6 mm proud
        # Side ribs at Y = -36, -86, -136 mm on both -X and +X outer walls
        for sx in (-1.0, 1.0):
            x_wall = sx * (ow / 2.0)
            for ry in (-36.0, -86.0, -136.0):
                # Tapered vertical armor rib (45° top & bottom bevels -> 0% overhangs!)
                # Base footprint embedded 1 mm into side wall, projecting rib_p outward
                x_in = x_wall - sx * 1.0
                x_out = x_wall + sx * rib_p
                xa, xb = min(x_in, x_out), max(x_in, x_out)
                # Build rib with 1.6 mm 45° top bevel
                with Locations(((xa + xb) / 2.0, ry, 0.0)):
                    Box(
                        xb - xa,
                        rib_w,
                        th - 3.2,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                with BuildSketch(Plane.XY.offset(th - 3.2)):
                    with Locations(((xa + xb) / 2.0, ry)):
                        Polygon(
                            (xa - (xa + xb) / 2.0, -rib_w / 2.0),
                            (xb - (xa + xb) / 2.0, -rib_w / 2.0),
                            (xb - (xa + xb) / 2.0, rib_w / 2.0),
                            (xa - (xa + xb) / 2.0, rib_w / 2.0),
                        )
                with BuildSketch(Plane.XY.offset(th - 1.6)):
                    # Top bevel shrinks flush back into side wall!
                    with Locations((x_wall - sx * 0.5, ry)):
                        Polygon(
                            (-0.5, -rib_w / 2.0 + 0.8),
                            (0.5, -rib_w / 2.0 + 0.8),
                            (0.5, rib_w / 2.0 - 0.8),
                            (-0.5, rib_w / 2.0 - 0.8),
                        )
                loft()

        # Front wall ribs at X = -20, +20 mm
        y_front_wall = -ol
        for fx in (-20.0, 20.0):
            y_in = y_front_wall + 1.0
            y_out = y_front_wall - rib_p
            with Locations((fx, (y_in + y_out) / 2.0, 0.0)):
                Box(
                    rib_w,
                    y_in - y_out,
                    th - 3.2,
                    align=(Align.CENTER, Align.CENTER, Align.MIN),
                )
            with BuildSketch(Plane.XY.offset(th - 3.2)):
                with Locations((fx, (y_in + y_out) / 2.0)):
                    Polygon(
                        (-rib_w / 2.0, -(y_in - y_out) / 2.0),
                        (rib_w / 2.0, -(y_in - y_out) / 2.0),
                        (rib_w / 2.0, (y_in - y_out) / 2.0),
                        (-rib_w / 2.0, (y_in - y_out) / 2.0),
                    )
            with BuildSketch(Plane.XY.offset(th - 1.6)):
                with Locations((fx, y_front_wall + 0.5)):
                    Polygon(
                        (-rib_w / 2.0 + 0.8, -0.5),
                        (rib_w / 2.0 - 0.8, -0.5),
                        (rib_w / 2.0 - 0.8, 0.5),
                        (-rib_w / 2.0 + 0.8, 0.5),
                    )
            loft()

    tray_black = tray_bp.part

    # 5. Add twin vertical male dovetail docking rails at rear face (Y = 0, extending +Y)
    #    Use `.moved()` so each side gets an independent copy at -dock_x_center and +dock_x_center!
    male_rail = make_dock_rail_profile(
        spec, is_male=True, height=spec.dock_h, root_embed=2.5
    )
    for sx in (-spec.dock_x_center, spec.dock_x_center):
        tray_black = tray_black + male_rail.moved(Location((sx, 0.0, 0.0)))

    # 6. Build Gunmetal Gray Hex-Grid Landing Pad Deck (sits flush on Z = 3.6..5.0 mm -> 0 overlap!)
    hex_deck = _build_hex_deck(spec)

    # Clean seat on Z = 0
    min_z = min(tray_black.bounding_box().min.Z, hex_deck.bounding_box().min.Z)
    if abs(min_z) > 1e-6:
        tray_black = tray_black.move(Location((0.0, 0.0, -min_z)))
        hex_deck = hex_deck.move(Location((0.0, 0.0, -min_z)))

    tray_black.label = "tray_frame_matte_black"
    tray_black.color = COLOR_MATTE_BLACK
    hex_deck.label = "tray_hex_deck_gunmetal"
    hex_deck.color = COLOR_GUNMETAL

    return tray_black, hex_deck


def build(spec: GantrySpec = SPEC) -> Compound:
    """Build the 2-color Concept A Nested Hex Landing-Pad Tray."""
    tray_black, hex_deck = build_parts(spec)
    return Compound(label="bt_gantry_tray", children=[tray_black, hex_deck])


if __name__ == "__main__":
    model = build()
    bb = model.bounding_box()
    print(f"Tray bbox: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
