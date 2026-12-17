"""Reference Play-Mode Assembly & Travel-Mode Nesting Verification for the
BattleTech: Alpha Strike Concept A MechBay Gantry Dice Tower + Nested Hex Tray.

Run directly (`uv run python models/bt_gantry_assembly.py`) to mathematically
verify zero interference in BOTH Play Mode (docked) and Travel Mode (nested flat).
Run with `tools/inspect_part.py models/bt_gantry_assembly.py` to render the
assembled 6-view Play Mode contact sheet.
"""

from __future__ import annotations

from functools import partial

from build123d import Axis, Compound, Location

from models.bt_gantry_tower import build as build_tower
from models.bt_gantry_tower import build_parts as build_tower_parts
from models.bt_gantry_tray import build as build_tray
from models.bt_gantry_tray import build_parts as build_tray_parts
from models.lib.assembly_spec import (
    AssemblySpec,
    InsertionStep,
    PartSpec,
    RetentionCheck,
)
from models.lib.bt_gantry import SPEC, GantrySpec


def build(spec: GantrySpec = SPEC) -> Compound:
    """Build the assembled Play Mode compound (Tower docked flush to Nested Hex Tray)."""
    t_frame, t_armor = build_tower_parts(spec)
    r_frame, r_hex = build_tray_parts(spec)

    # Play Mode docking: tray rear wall (Y=0) mates flush to tower front column datum (Y=-42)
    y_dock = -spec.col_outer_d / 2.0  # -42.0 mm
    r_frame_docked = r_frame.moved(Location((0.0, y_dock, 0.0)))
    r_hex_docked = r_hex.moved(Location((0.0, y_dock, 0.0)))

    return Compound(
        label="bt_gantry_play_assembly",
        children=[t_frame, t_armor, r_frame_docked, r_hex_docked],
    )


def verify_fit(spec: GantrySpec = SPEC) -> None:
    """Verify exact clearances and zero boolean interference in Play & Travel Modes."""
    t_frame, t_armor = build_tower_parts(spec)
    r_frame, r_hex = build_tray_parts(spec)

    tower_all = t_frame + t_armor
    tray_all = r_frame + r_hex

    # --- 1. Play Mode Docking Check ---
    y_dock = -spec.col_outer_d / 2.0
    tray_docked = tray_all.moved(Location((0.0, y_dock, 0.0)))
    play_overlap = (tower_all & tray_docked).volume

    # --- 2. Travel Mode Flat-Nesting Check ---
    # Rotate tower +90° around X so its Back (+Y) points DOWN (-Z) onto the hex deck,
    # its Top (+Z, Z=156) points toward Tray Front (-Y), and its Exit Hood (-Y) points UP (+Z)!
    tower_nested = tower_all.rotate(Axis.X, 90.0)
    bb_tn = tower_nested.bounding_box()
    # Center along Tray inner X (0) and Tray inner Y ([-tray_wall - tray_inner_l, -tray_wall])
    tray_cy = -spec.tray_wall - spec.tray_inner_l / 2.0
    dx = -0.5 * (bb_tn.min.X + bb_tn.max.X)
    dy = tray_cy - 0.5 * (bb_tn.min.Y + bb_tn.max.Y)
    dz = spec.tray_deck_z - bb_tn.min.Z + 0.05  # seated right on top of Z = 5.0 mm hex deck
    tower_nested = tower_nested.moved(Location((dx, dy, dz)))
    bb_placed = tower_nested.bounding_box()

    travel_overlap = (tower_nested & tray_all).volume

    # Compute real physical margins inside tray cavity
    x_margin = (spec.tray_inner_w - bb_placed.size.X) / 2.0
    y_margin = (spec.tray_inner_l - bb_placed.size.Y) / 2.0

    print("=== BattleTech MechBay Gantry Fit Verification ===")
    print(f"Tower bbox (upright)  : {tower_all.bounding_box().size.X:.2f} x {tower_all.bounding_box().size.Y:.2f} x {tower_all.bounding_box().size.Z:.2f} mm")
    print(f"Tray bbox (upright)   : {tray_all.bounding_box().size.X:.2f} x {tray_all.bounding_box().size.Y:.2f} x {tray_all.bounding_box().size.Z:.2f} mm")
    print(f"Play Mode overlap     : {play_overlap:.6f} mm^3  ({'PASS' if play_overlap < 1e-3 else 'FAIL'})")
    print(f"Travel Mode overlap   : {travel_overlap:.6f} mm^3  ({'PASS' if travel_overlap < 1e-3 else 'FAIL'})")
    print(f"Travel Mode clearances: X = {x_margin:.2f} mm/side | Y = {y_margin:.2f} mm/end")
    print(f"Travel packed envelope: {tray_all.bounding_box().size.X:.1f} x {tray_all.bounding_box().size.Y:.1f} x {bb_placed.max.Z:.1f} mm")


def build_assembly_spec(spec: GantrySpec = SPEC) -> AssemblySpec:
    """Build the declarative Play-Mode `AssemblySpec` for vertical docking simulation.

    The tower's twin female dovetail slots are open at the bottom (`Z = 0`) with a
    blind 45-deg roof at `Z = spec.dock_h + 0.5` (`32.5 mm`), while the tray's twin
    male rails rise from `Z = 0..32.0 mm` at its rear mating plane (`Y = -42.0 mm`).
    Consequently, in Play Mode the tray rests flat on the table (`insertion_order = 0`)
    and the tower lowers vertically along `-Z` onto the docking rails with zero
    interference across the full `40 mm` slide-in stroke.
    """
    y_dock = -spec.col_outer_d / 2.0  # -42.0 mm
    slide_z = spec.dock_h + 8.0       # 40.0 mm clear above 32 mm male rails

    return AssemblySpec(
        name="bt_gantry_play_assembly",
        description=(
            "BattleTech MechBay Gantry Dice Tower Play-Mode vertical dovetail rail "
            "docking onto the Nested Hex Landing-Pad Tray."
        ),
        parts=(
            PartSpec(
                id="gantry_tray",
                builder=partial(build_tray, spec),
                final_location=(0.0, y_dock, 0.0),
                color=(0.14, 0.15, 0.17),
                insertion_order=0,
                role="printed",
            ),
            PartSpec(
                id="gantry_tower",
                builder=partial(build_tower, spec),
                final_location=(0.0, 0.0, 0.0),
                color=(0.45, 0.48, 0.52),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(
                        delta=(0.0, 0.0, -slide_z),
                        steps=12,
                        label="Slide tower downward (-Z) onto tray vertical dovetail rails",
                    ),
                ),
                role="printed",
            ),
        ),
        retention_checks=(
            RetentionCheck(
                part_id="gantry_tower",
                axes=(
                    (1.0, 0.0, 0.0),
                    (-1.0, 0.0, 0.0),
                    (0.0, 1.0, 0.0),
                    (0.0, -1.0, 0.0),
                ),
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="assert_blocked",
                after_parts=("gantry_tray",),
                label="Vertical dovetail rails block lateral X/Y separation in Play Mode",
            ),
            RetentionCheck(
                part_id="gantry_tower",
                axes=((0.0, 0.0, 1.0),),
                probe_distances_mm=(1.0, 5.0, 20.0),
                mode="allow_free",
                after_parts=("gantry_tray",),
                label="Tower lifts straight upward (+Z) to undock for Travel Mode",
            ),
        ),
    )


ASSEMBLY_SPEC = build_assembly_spec()


if __name__ == "__main__":
    verify_fit()
