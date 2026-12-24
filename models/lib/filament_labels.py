"""Parametric slide-in filament container label cards.

Exact 1:1 parametric reconstruction of the beveled slide-in label card profile
(`52.57 x 16.0 x 2.70 mm`) that mates with the `58.0 x 4.2 x 18.0 mm` holder
frame, with raised bold lettering inside the `42.62 x 12.40 x 0.60 mm` recessed
face (`Z = 2.10 -> 2.70 mm`, flush with the `1.80 mm` outer border rim).

Every labeled card is exported as a 2-body `Compound` (`card_base` + `label_text`)
so it works seamlessly across all Bambu Lab X2D workflows:
  - Dual-nozzle 2-color X2D (assign `label_text` to Nozzle 2 for zero-waste text)
  - Layer-height color swap at `Z = 2.10 mm` (colors both the border rim and text)
  - Single-color print (crisp `0.60 mm` raised relief inside the framed pocket)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib
from build123d import (
    Align,
    Axis,
    BuildPart,
    BuildSketch,
    Color,
    Compound,
    Cylinder,
    Location,
    Locations,
    Mode,
    Part,
    Plane,
    Polygon,
    Rectangle,
    Text,
    chamfer,
    extrude,
    fillet,
)

# ---------------------------------------------------------------------------
# Holder Geometry Constants (mm) — 1:1 match to reference holder frame STL
# ---------------------------------------------------------------------------
HOLDER_WIDTH_MM = 58.0
HOLDER_DEPTH_MM = 4.2
HOLDER_HEIGHT_MM = 18.0
HOLDER_BACK_WALL_MM = 1.2
HOLDER_BOTTOM_LIP_MM = 1.0
HOLDER_SLOT_DEPTH_MM = HOLDER_DEPTH_MM - HOLDER_BACK_WALL_MM  # 3.0 mm
HOLDER_OUTER_FILLET_R = 3.0
HOLDER_SLOT_FILLET_R = 0.4
HOLDER_SLOT_HALF_BACK_MM = 27.0  # 54.0 mm wide at slot back (Y = 3.0)
HOLDER_SLOT_HALF_FRONT_MM = HOLDER_SLOT_HALF_BACK_MM - HOLDER_SLOT_DEPTH_MM  # 24.0 mm
HOLDER_TOP_LEAD_CHAMFER_MM = 0.8

# Curved cereal-container back saddle (4L filament drybox front wall)
# Derived from physical 5.5 mm end-gap measurement + photo reflection arc fit:
# R = 250 mm gives a 1.69 mm symmetric sagitta across the 58 mm holder width
# (matching R = 220..300 mm containers within <= 0.29 mm across the full width).
CURVED_HOLDER_RADIUS_MM = 250.0

# ---------------------------------------------------------------------------
# Card Geometry Constants (mm) — 1:1 match to reference label card STL
# ---------------------------------------------------------------------------
CARD_FILLETED_WIDTH_MM = 52.56789
CARD_HEIGHT_MM = 16.0
CARD_THICKNESS_MM = 2.70
CARD_BOTTOM_FILLET_R = 0.25
CARD_TOP_FILLET_R = 2.00

# Sharp 45-deg trapezoid half-width at Z = 0 before applying the R=0.25 bottom fillet
_HALF_WIDTH_SHARP_MM = (
    CARD_FILLETED_WIDTH_MM / 2.0 + CARD_BOTTOM_FILLET_R * math.sqrt(2.0)
)

# Front recessed label pocket (leaves a uniform 1.80 mm flat rim all around)
RECESS_WIDTH_MM = 42.61892
RECESS_HEIGHT_MM = 12.40
RECESS_DEPTH_MM = 0.60
RECESS_FLOOR_Z = CARD_THICKNESS_MM - RECESS_DEPTH_MM  # 2.10 mm

# Text styling (bundled DejaVuSans-Bold works identically on Windows/macOS/Linux)
FONT_PATH = str(
    Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans-Bold.ttf"
)
TEXT_HEIGHT_MM = RECESS_DEPTH_MM  # 0.60 mm (3 layers @ 0.20 mm, flush with rim)
FONT_SIZE_SHORT_MM = 8.5  # Single-word labels ("PLA", "PETG")
FONT_SIZE_LONG_MM = 6.0  # Two-word labels ("PLA Metal", "PLA Matte", "PLA Wood", "PETG Matte")

# Preview / Bambu Studio multi-body colors
COLOR_CARD_BASE = Color(0.18, 0.20, 0.23)  # Matte Charcoal
COLOR_LABEL_TEXT = Color(0.95, 0.96, 0.98)  # Crisp White

# Plate layout defaults
PLATE_COLS = 2
PLATE_GAP_X_MM = 6.0
PLATE_GAP_Y_MM = 6.0


@dataclass(frozen=True)
class LabelCardSpec:
    slug: str
    text: str | None
    font_size: float = FONT_SIZE_LONG_MM


LABEL_CARDS: tuple[LabelCardSpec, ...] = (
    LabelCardSpec(slug="pla", text="PLA", font_size=FONT_SIZE_SHORT_MM),
    LabelCardSpec(slug="pla_metal", text="PLA Metal", font_size=FONT_SIZE_LONG_MM),
    LabelCardSpec(slug="pla_matte", text="PLA Matte", font_size=FONT_SIZE_LONG_MM),
    LabelCardSpec(slug="pla_wood", text="PLA Wood", font_size=FONT_SIZE_LONG_MM),
    LabelCardSpec(slug="petg", text="PETG", font_size=FONT_SIZE_SHORT_MM),
    LabelCardSpec(slug="petg_matte", text="PETG Matte", font_size=FONT_SIZE_LONG_MM),
    LabelCardSpec(slug="blank", text=None, font_size=FONT_SIZE_SHORT_MM),
)


def build_label_holder(back_curve_radius_mm: float | None = None) -> Part:
    """Build the beveled slide-in label holder frame seated upright on Z = 0.

    Matches the reference `58.0 x 4.2 x 18.0 mm` holder (`1.2 mm` back wall,
    `1.0 mm` closed bottom stop lip, `45 deg` retaining dovetail rails with
    `R = 0.4 mm` fillets, `R = 3.0 mm` outer front corners, and a `0.8 mm`
    top lead-in chamfer for effortless top-down card insertion).

    When `back_curve_radius_mm` is set (e.g., `250.0` for 4L cereal dryboxes),
    the flat label slot stays unchanged while the back face extends rearward
    into a smooth concave cylindrical saddle of that radius (minimum `1.2 mm`
    back wall at center `X = 0`, sweeping out to hug the curved container wall
    at `X = +-29 mm` with zero overhangs).
    """
    extra_depth = 0.0
    if back_curve_radius_mm is not None:
        half_w = HOLDER_WIDTH_MM / 2.0
        if back_curve_radius_mm <= half_w:
            raise ValueError(
                f"back_curve_radius_mm ({back_curve_radius_mm}) must exceed half holder width ({half_w})"
            )
        extra_depth = back_curve_radius_mm - math.sqrt(
            back_curve_radius_mm**2 - half_w**2
        )

    total_depth = HOLDER_DEPTH_MM + extra_depth

    with BuildPart() as bp:
        with BuildSketch(Plane.XY):
            Rectangle(
                HOLDER_WIDTH_MM,
                total_depth,
                align=(Align.CENTER, Align.MIN),
            )
        extrude(amount=HOLDER_HEIGHT_MM)

        front_edges = (
            bp.edges()
            .filter_by(Axis.Z)
            .filter_by(lambda e: abs(e.center().Y) < 0.01)
        )
        fillet(front_edges, HOLDER_OUTER_FILLET_R)

        with BuildSketch(Plane.XY.offset(HOLDER_BOTTOM_LIP_MM)):
            Polygon(
                (-HOLDER_SLOT_HALF_FRONT_MM, 0.0),
                (HOLDER_SLOT_HALF_FRONT_MM, 0.0),
                (HOLDER_SLOT_HALF_BACK_MM, HOLDER_SLOT_DEPTH_MM),
                (-HOLDER_SLOT_HALF_BACK_MM, HOLDER_SLOT_DEPTH_MM),
                align=None,
            )
        extrude(amount=HOLDER_HEIGHT_MM - HOLDER_BOTTOM_LIP_MM, mode=Mode.SUBTRACT)

        # Apply the 0.8 mm top entry chamfer along the 3 straight inner slot walls
        # before filleting the 4 vertical slot edges so the fillet rolls cleanly into it.
        top_inner_edges = (
            bp.edges()
            .filter_by(lambda e: abs(e.center().Z - HOLDER_HEIGHT_MM) < 0.01)
            .filter_by(lambda e: abs(e.center().Y - total_depth) > 0.05)
            .filter_by(lambda e: abs(e.center().X) < HOLDER_SLOT_HALF_BACK_MM + 0.5)
            .filter_by(lambda e: e.center().Y > 0.5)
        )
        chamfer(top_inner_edges, HOLDER_TOP_LEAD_CHAMFER_MM)

        slot_v_edges = (
            bp.edges()
            .filter_by(Axis.Z)
            .filter_by(lambda e: e.center().Z > HOLDER_BOTTOM_LIP_MM + 1.0)
            .filter_by(
                lambda e: abs(abs(e.center().X) - HOLDER_SLOT_HALF_FRONT_MM) < 0.1
                or abs(abs(e.center().X) - HOLDER_SLOT_HALF_BACK_MM) < 0.1
            )
        )
        fillet(slot_v_edges, HOLDER_SLOT_FILLET_R)

        if back_curve_radius_mm is not None:
            # Subtract the convex container cylinder tangent to Y = HOLDER_DEPTH_MM at X = 0
            # so the back face is a smooth concave saddle of radius `back_curve_radius_mm`.
            cyl_center_y = HOLDER_DEPTH_MM + back_curve_radius_mm
            with Locations((0.0, cyl_center_y, HOLDER_HEIGHT_MM / 2.0)):
                Cylinder(
                    radius=back_curve_radius_mm,
                    height=HOLDER_HEIGHT_MM + 2.0,
                    mode=Mode.SUBTRACT,
                )

    part = bp.part
    # Center in Y and seat flat on Z = 0
    bb = part.bounding_box()
    part = part.move(Location((0.0, -(bb.min.Y + bb.max.Y) / 2.0, -bb.min.Z)))
    part.color = COLOR_CARD_BASE
    part.label = "label_holder_curved" if back_curve_radius_mm is not None else "label_holder"
    return part


def build_label_holder_curved(
    radius_mm: float = CURVED_HOLDER_RADIUS_MM,
) -> Part:
    """Build the curved-back label holder for 4L cereal drybox containers."""
    return build_label_holder(back_curve_radius_mm=radius_mm)


def build_blank_card_solid() -> Part:
    """Build the exact beveled slide-in label card base seated flat on Z = 0."""
    with BuildPart() as bp:
        with BuildSketch(Plane.XZ):
            Polygon(
                (-_HALF_WIDTH_SHARP_MM, 0.0),
                (_HALF_WIDTH_SHARP_MM, 0.0),
                (_HALF_WIDTH_SHARP_MM - CARD_THICKNESS_MM, CARD_THICKNESS_MM),
                (-_HALF_WIDTH_SHARP_MM + CARD_THICKNESS_MM, CARD_THICKNESS_MM),
                align=None,
            )
        extrude(amount=CARD_HEIGHT_MM / 2.0, both=True)

        bot_edges = (
            bp.edges()
            .filter_by(Axis.Y)
            .filter_by(lambda e: abs(e.center().Z) < 0.01)
        )
        top_edges = (
            bp.edges()
            .filter_by(Axis.Y)
            .filter_by(lambda e: abs(e.center().Z - CARD_THICKNESS_MM) < 0.01)
        )
        fillet(bot_edges, CARD_BOTTOM_FILLET_R)
        fillet(top_edges, CARD_TOP_FILLET_R)

        with BuildSketch(Plane.XY.offset(CARD_THICKNESS_MM)):
            Rectangle(RECESS_WIDTH_MM, RECESS_HEIGHT_MM)
        extrude(amount=-RECESS_DEPTH_MM, mode=Mode.SUBTRACT)

    part = bp.part
    part = part.move(Location((0, 0, -part.bounding_box().min.Z)))
    part.color = COLOR_CARD_BASE
    part.label = "card_base"
    return part


def build_label_text_solid(text: str, font_size: float) -> Part:
    """Build raised bold text seated on the card recess floor (Z = 2.10 -> 2.70 mm)."""
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(RECESS_FLOOR_Z)):
            Text(
                text,
                font_size=font_size,
                font_path=FONT_PATH,
                align=(Align.CENTER, Align.CENTER),
            )
        extrude(amount=TEXT_HEIGHT_MM)

    text_part = bp.part
    bb = text_part.bounding_box()
    if bb.size.X > RECESS_WIDTH_MM - 1.0 or bb.size.Y > RECESS_HEIGHT_MM - 1.0:
        raise ValueError(
            f"Text {text!r} ({bb.size.X:.2f} x {bb.size.Y:.2f} mm) exceeds safe "
            f"recess bounds ({RECESS_WIDTH_MM - 1.0:.2f} x {RECESS_HEIGHT_MM - 1.0:.2f} mm)"
        )
    text_part.color = COLOR_LABEL_TEXT
    text_part.label = "label_text"
    return text_part


def build_label_card(
    text: str | None = None,
    font_size: float | None = None,
) -> Part | Compound:
    """Build a single filament label card (blank Part or 2-color Compound)."""
    base = build_blank_card_solid()
    if not text:
        return base

    if font_size is None:
        font_size = FONT_SIZE_SHORT_MM if " " not in text and len(text) <= 5 else FONT_SIZE_LONG_MM

    label_part = build_label_text_solid(text, font_size)
    return Compound(children=[base, label_part], label=f"filament_label_{text.lower().replace(' ', '_')}")


def build_label_card_plate(
    cards: tuple[LabelCardSpec, ...] = LABEL_CARDS,
    cols: int = PLATE_COLS,
    gap_x: float = PLATE_GAP_X_MM,
    gap_y: float = PLATE_GAP_Y_MM,
) -> Compound:
    """Arrange a set of label cards in a grid as 2 color-grouped bodies.

    Grouping all card bases into `label_cards_base` and all lettering into
    `label_cards_text` allows assigning two colors in two clicks in Bambu Studio.
    """
    rows = math.ceil(len(cards) / cols)
    pitch_x = CARD_FILLETED_WIDTH_MM + gap_x
    pitch_y = CARD_HEIGHT_MM + gap_y

    base_solids: list[Part] = []
    text_solids: list[Part] = []

    for idx, spec in enumerate(cards):
        row = idx // cols
        col = idx % cols
        # Top-to-bottom reading order in +Y-up Top view
        x = (col - (cols - 1) / 2.0) * pitch_x
        y = ((rows - 1) / 2.0 - row) * pitch_y
        loc = Location((x, y, 0.0))

        base = build_blank_card_solid().move(loc)
        base_solids.append(base)
        if spec.text:
            txt = build_label_text_solid(spec.text, spec.font_size).move(loc)
            text_solids.append(txt)

    base_group = Compound(children=base_solids, label="label_cards_base")
    base_group.color = COLOR_CARD_BASE

    if not text_solids:
        return base_group

    text_group = Compound(children=text_solids, label="label_cards_text")
    text_group.color = COLOR_LABEL_TEXT

    plate = Compound(children=[base_group, text_group], label="filament_label_cards")
    return plate
