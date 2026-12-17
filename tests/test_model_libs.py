"""Unit tests for shared parametric CAD libraries in `models/lib/`."""

from __future__ import annotations

import math

import pytest

from models.lib.bt_gantry import SPEC as GANTRY_SPEC
from models.lib.dovetail import DOVETAIL_STD
from models.lib.kitchen_drawer import SPEC as DRAWER_SPEC
from models.lib.wall_control import WALL_CONTROL_STD


def test_dovetail_std_profile_clearances() -> None:
    assert DOVETAIL_STD.outer_w == 14.0
    assert DOVETAIL_STD.inner_w == 22.0
    assert DOVETAIL_STD.depth == 6.0
    assert DOVETAIL_STD.stop_z == 8.0

    expected_angle = math.atan2(4.0, 6.0)
    assert DOVETAIL_STD.flank_angle_rad == pytest.approx(expected_angle, rel=1e-9)

    female = DOVETAIL_STD.female_profile_2d(face_coord=100.0, center_coord=0.0, inward_sign=-1.0)
    male = DOVETAIL_STD.male_profile_2d(face_coord=100.0, center_coord=0.0, protrude_sign=-1.0)

    assert len(female) == 4
    assert len(male) == 6

    # Male tongue depth must stop short of female channel bottom by tip_clearance (0.40 mm)
    female_inner_x = female[1][0]
    male_tip_x = male[2][0]
    assert abs(male_tip_x - female_inner_x) == pytest.approx(DOVETAIL_STD.tip_clearance, abs=1e-6)

    # Male neck half-width must be strictly narrower than female throat half-width
    male_neck_half = abs(male[1][1])
    assert male_neck_half < DOVETAIL_STD.outer_w / 2.0


def test_kitchen_drawer_spec_dimensional_invariants() -> None:
    assert DRAWER_SPEC.left_w + DRAWER_SPEC.right_w == pytest.approx(DRAWER_SPEC.total_w)
    assert DRAWER_SPEC.front_d + DRAWER_SPEC.mid_d + DRAWER_SPEC.rear_d == pytest.approx(
        DRAWER_SPEC.total_d
    )
    assert 2.0 * DRAWER_SPEC.vault_half_w == pytest.approx(DRAWER_SPEC.total_w)
    assert DRAWER_SPEC.clip_clearance > 0.0


def test_bt_gantry_spec_dimensional_invariants() -> None:
    assert GANTRY_SPEC.chute_w < GANTRY_SPEC.core_w
    assert GANTRY_SPEC.chute_d < GANTRY_SPEC.core_d
    assert GANTRY_SPEC.dock_head_w > GANTRY_SPEC.dock_neck_w
    assert GANTRY_SPEC.dock_clearance > 0.0
    assert GANTRY_SPEC.col_outer_w == pytest.approx(
        GANTRY_SPEC.core_w + 2.0 * GANTRY_SPEC.col_protrude
    )


def test_wall_control_std_dimensions_and_base_plate_volume() -> None:
    assert WALL_CONTROL_STD.slot_pitch == pytest.approx(25.4)
    assert WALL_CONTROL_STD.plate_front_w > WALL_CONTROL_STD.plate_back_w
    assert WALL_CONTROL_STD.default_clearance == pytest.approx(0.25)
    assert WALL_CONTROL_STD.slot_center_spacing == pytest.approx(25.25)
    assert WALL_CONTROL_STD.mount_x_centers(2, pitch_slots=2) == pytest.approx([-25.4, 25.4])

    # Build the lightweight base plate and verify exact reverse-engineered volume (~3490.625 mm^3)
    plate = WALL_CONTROL_STD.build_base_plate()
    bb = plate.bounding_box()
    assert bb.size.X == pytest.approx(WALL_CONTROL_STD.plate_front_w, abs=0.05)
    assert bb.size.Y == pytest.approx(WALL_CONTROL_STD.plate_h, abs=0.05)
    assert bb.size.Z == pytest.approx(WALL_CONTROL_STD.plate_depth, abs=0.05)
    assert plate.volume == pytest.approx(3490.625, abs=1.0)
