"""Headless unit tests for `tools/sim/video.py` animated assembly & cutaway renderer."""

from __future__ import annotations

from pathlib import Path

import imageio
import imageio.v3 as iio
import numpy as np
import pytest
import trimesh

from models.lib.assembly_spec import (
    ActuationCheck,
    AssemblySpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
)
from tools.sim.report import (
    CableRouteResult,
    CheckResult,
    CheckStatus,
    PartTrajectory,
    SimulationReport,
    TrajectorySample,
)
from tools.sim.video import clip_triangles_by_plane, render_assembly_video
from tools.simulate_assembly import simulate_assembly


# ---------------------------------------------------------------------------
# Synthetic multi-part build123d fixtures (fast, manifold, headless)
# ---------------------------------------------------------------------------


def _build_outer_shell():
    """Hollow U-shaped enclosure shell resting on Z = 0."""
    from build123d import Align, Box, BuildPart, Locations, Mode

    with BuildPart() as p:
        Box(64.0, 44.0, 26.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, 3.0)):
            Box(56.0, 36.0, 24.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    return p.part


def _build_snap_insert():
    """Inner snap-fit carrier block that drops inside the outer shell."""
    from build123d import Align, Box, BuildPart

    with BuildPart() as p:
        Box(24.0, 18.0, 8.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return p.part


def _build_button_cap():
    """Linear-actuated push-button cap protruding slightly above the enclosure."""
    from build123d import Align, BuildPart, Cylinder

    with BuildPart() as p:
        Cylinder(radius=6.0, height=10.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return p.part


def _build_rotary_knob():
    """Rotary encoder knob with D-flat index notch so 0..360 deg spin is visible."""
    from build123d import Align, Box, BuildPart, Cylinder, Locations, Mode

    with BuildPart() as p:
        Cylinder(radius=7.5, height=11.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((6.0, 0.0, 7.0)):
            Box(4.0, 3.0, 5.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    return p.part


def _build_plug_boot():
    """External USB-C plug boot proxy for plug_sweep actuation."""
    from build123d import Align, Box, BuildPart

    with BuildPart() as p:
        Box(12.0, 18.0, 7.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return p.part


def _make_synthetic_spec(name: str = "synth_gadget") -> AssemblySpec:
    return AssemblySpec(
        name=name,
        description="Synthetic multi-part enclosure with snap detent, vendor PCB, cable, and actuation.",
        parts=(
            PartSpec(
                id="outer_shell",
                builder=_build_outer_shell,
                final_location=(0.0, 0.0, 0.0),
                color=(0.24, 0.52, 0.78),
                insertion_order=0,
                is_outer_shell=True,
                role="printed",
            ),
            PartSpec(
                id="snap_carrier",
                builder=_build_snap_insert,
                final_location=(-12.0, 0.0, 4.0),
                color=(0.24, 0.72, 0.56),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -32.0), steps=8, label="Snap carrier down"),
                ),
                flex_zones=(
                    FlexZone(
                        name="carrier_detent",
                        bounds_min=(-25.0, -10.0, 8.0),
                        bounds_max=(1.0, 10.0, 15.0),
                        expected_min_mm3=0.1,
                        expected_max_mm3=4.0,
                    ),
                ),
                expect_detent=True,
            ),
            PartSpec(
                id="button_cap",
                builder=_build_button_cap,
                final_location=(-12.0, 0.0, 16.0),
                color=(0.90, 0.36, 0.25),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -24.0), steps=6, label="Seat button"),
                ),
            ),
            PartSpec(
                id="rotary_knob",
                builder=_build_rotary_knob,
                final_location=(14.0, 0.0, 16.0),
                color=(0.95, 0.72, 0.18),
                insertion_order=2,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -24.0), steps=6, label="Press-fit knob"),
                ),
            ),
        ),
        hardware=(
            HardwareRef(
                id="mcu_board",
                vendor_part_id="waveshare_rp2040_zero",
                location=(14.0, 0.0, 4.0),
                active_ports=("usb_c",),
                insertion_order=1,
                insertion_path=(
                    InsertionStep(delta=(0.0, 0.0, -28.0), steps=6, label="Drop MCU PCB"),
                ),
            ),
        ),
        actuation_checks=(
            ActuationCheck(
                id="button_press",
                part_id="button_cap",
                kind="linear",
                axis=(0.0, 0.0, -1.0),
                stroke_mm=3.5,
                steps=6,
                label="Push button press",
            ),
            ActuationCheck(
                id="knob_spin",
                part_id="rotary_knob",
                kind="rotary",
                axis=(0.0, 0.0, 1.0),
                origin=(14.0, 0.0, 16.0),
                angle_deg=360.0,
                steps=8,
                label="Encoder full spin",
            ),
            ActuationCheck(
                id="usbc_plug_insert",
                part_id="usbc_plug",
                kind="plug_sweep",
                axis=(0.0, 1.0, 0.0),
                origin=(14.0, -24.0, 8.0),
                stroke_mm=14.0,
                steps=5,
                tool_builder=_build_plug_boot,
                label="USB-C plug boot sweep",
            ),
        ),
    )


def _make_rich_report(spec: AssemblySpec) -> SimulationReport:
    """Create a SimulationReport containing detent trajectory, clash event, and cable splines."""
    detent_traj = PartTrajectory(
        part_id="snap_carrier",
        samples=[
            TrajectorySample(t=1.0, travel_mm=0.0, offset_mm=(0.0, 0.0, 32.0), clash_mm3=0.0),
            TrajectorySample(t=0.65, travel_mm=11.2, offset_mm=(0.0, 0.0, 20.8), clash_mm3=0.0),
            TrajectorySample(
                t=0.30,
                travel_mm=22.4,
                offset_mm=(0.0, 0.0, 9.6),
                clash_mm3=1.25,
                in_flex_zone=True,
                event="detent_click",
            ),
            TrajectorySample(t=0.0, travel_mm=32.0, offset_mm=(0.0, 0.0, 0.0), clash_mm3=0.0),
        ],
        peak_clash_mm3=1.25,
        detent_click_travel_mm=22.4,
        status=CheckStatus.PASS,
    )

    cables = [
        CableRouteResult(
            cable_id="stemma_harness",
            port_a="mcu_board.stemma_qt",
            port_b="snap_carrier.header",
            waypoints_3d=[
                (14.0, 4.0, 8.0),
                (6.0, 10.0, 11.0),
                (-4.0, 9.0, 11.0),
                (-12.0, 4.0, 9.0),
            ],
            routed_length_mm=31.5,
            bend_allowance_mm=6.0,
            cable_length_mm=50.0,
            slack_mm=12.5,
            status=CheckStatus.PASS,
            message="Plenty of slack",
        ),
        CableRouteResult(
            cable_id="tight_sense_lead",
            port_a="mcu_board.usb_c",
            port_b="snap_carrier.aux",
            waypoints_3d=[
                (14.0, -5.0, 7.0),
                (2.0, -10.0, 8.0),
                (-12.0, -5.0, 7.0),
            ],
            routed_length_mm=29.0,
            bend_allowance_mm=4.0,
            cable_length_mm=35.0,
            slack_mm=2.0,
            status=CheckStatus.WARN,
            message="Tight slack",
        ),
    ]

    return SimulationReport(
        assembly_name=spec.name,
        checks=[
            CheckResult("schema", "assembly_spec", CheckStatus.PASS, "Valid spec"),
            CheckResult("kinematics", "snap_carrier", CheckStatus.PASS, "Clean detent snap"),
            CheckResult("cables", "tight_sense_lead", CheckStatus.WARN, "Tight cable slack"),
        ],
        trajectories=[detent_traj],
        cable_routes=cables,
    )


# ---------------------------------------------------------------------------
# 1 & 2. Multi-part GIF + MP4 rendering & read-back verification
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["gif", "mp4"])
def test_render_assembly_video_gif_and_mp4(tmp_path: Path, fmt: str) -> None:
    spec = _make_synthetic_spec(name="synth_gadget")
    assert spec.validate() == []
    report = _make_rich_report(spec)

    resolution = (400, 300)
    out_path = render_assembly_video(
        spec,
        report,
        out_dir=tmp_path,
        fmt=fmt,
        fps=6,
        resolution=resolution,
    )

    assert out_path == tmp_path / f"synth_gadget_assembly_sim.{fmt}"
    assert out_path.is_file()
    assert out_path.stat().st_size > 1024

    # Read back frames with imageio.v3.imiter and verify count & exact pixel dimensions
    frames = list(iio.imiter(out_path))
    assert len(frames) >= 10
    first = np.asarray(frames[0])
    assert first.shape[:2] == (resolution[1], resolution[0])
    assert first.shape[2] in (3, 4)

    # Also confirm imageio.get_reader decodes cleanly
    with imageio.get_reader(out_path) as reader:
        first_v2 = np.asarray(reader.get_data(0))
        assert first_v2.shape[:2] == (resolution[1], resolution[0])

    # Verify animation is not static (frames actually change over time)
    last = np.asarray(frames[-1])
    mid = np.asarray(frames[len(frames) // 2])
    assert not np.array_equal(first[:, :, :3], mid[:, :, :3])
    assert not np.array_equal(mid[:, :, :3], last[:, :, :3])


def test_render_assembly_video_handles_hard_clash_and_validation_errors(tmp_path: Path) -> None:
    spec = _make_synthetic_spec(name="clash_case")
    report = SimulationReport(
        assembly_name=spec.name,
        checks=[CheckResult("kinematics", "snap_carrier", CheckStatus.FAIL, "Hard clash")],
        trajectories=[
            PartTrajectory(
                part_id="snap_carrier",
                samples=[
                    TrajectorySample(t=1.0, travel_mm=0.0, offset_mm=(0.0, 0.0, 20.0), clash_mm3=0.0),
                    TrajectorySample(
                        t=0.5,
                        travel_mm=10.0,
                        offset_mm=(0.0, 0.0, 10.0),
                        clash_mm3=4.5,
                        in_flex_zone=False,
                        event="hard_clash",
                    ),
                    TrajectorySample(t=0.0, travel_mm=20.0, offset_mm=(0.0, 0.0, 0.0), clash_mm3=0.0),
                ],
                peak_clash_mm3=4.5,
                status=CheckStatus.FAIL,
            )
        ],
    )

    out_gif = render_assembly_video(
        spec,
        report,
        out_dir=tmp_path,
        fmt="gif",
        fps=4,
        resolution=(320, 240),
    )
    assert out_gif.is_file()
    assert out_gif.stat().st_size > 1024

    with pytest.raises(ValueError, match="Unsupported video format"):
        render_assembly_video(spec, report, out_dir=tmp_path, fmt="avi")

    with pytest.raises(ValueError, match="even width and height"):
        render_assembly_video(spec, report, out_dir=tmp_path, fmt="mp4", resolution=(321, 240))


# ---------------------------------------------------------------------------
# 3. Section-plane triangle clipping helper verification
# ---------------------------------------------------------------------------


def test_clip_triangles_by_plane_removes_clipped_side_cleanly() -> None:
    # Unit cube centered at origin: x, y, z in [-10, +10]
    box = trimesh.creation.box(extents=(20.0, 20.0, 20.0))
    verts = np.asarray(box.vertices, dtype=np.float64)
    faces = np.asarray(box.faces, dtype=np.int64)
    normals = np.asarray(box.face_normals, dtype=np.float64)
    colors = np.tile(np.array([0.2, 0.6, 0.8]), (len(faces), 1))

    # Plane at Y = 0 with normal (0, -1, 0) clips away Y < 0 (keeps Y >= 0)
    plane_origin = np.array([0.0, 0.0, 0.0])
    plane_normal = np.array([0.0, -1.0, 0.0])

    clipped = clip_triangles_by_plane(
        verts,
        faces,
        plane_origin=plane_origin,
        plane_normal=plane_normal,
        face_normals=normals,
        face_colors=colors,
    )

    assert len(clipped.faces) > 0
    assert clipped.face_colors is not None
    assert len(clipped.face_colors) == len(clipped.faces)
    assert len(clipped.face_normals) == len(clipped.faces)

    # Every remaining vertex must lie on the kept half-space (Y >= -1e-6)
    kept_verts = clipped.verts[clipped.faces].reshape(-1, 3)
    signed_dist = (kept_verts - plane_origin) @ plane_normal
    assert float(signed_dist.max()) <= 1e-6
    assert float(kept_verts[:, 1].min()) >= -1e-6
    assert float(kept_verts[:, 1].max()) == pytest.approx(10.0)

    # Cut contour segments must exist and lie right on the section plane (Y == 0)
    assert len(clipped.cut_segments) > 0
    cut_pts = clipped.cut_segments.reshape(-1, 3)
    assert np.allclose(cut_pts[:, 1], 0.0, atol=1e-6)

    # Inverted half-space (keep_positive=True) keeps Y <= 0 instead
    inv = clip_triangles_by_plane(
        verts,
        faces,
        plane_origin=plane_origin,
        plane_normal=plane_normal,
        keep_positive=True,
    )
    inv_verts = inv.verts[inv.faces].reshape(-1, 3)
    assert float(inv_verts[:, 1].max()) <= 1e-6
    assert float(inv_verts[:, 1].min()) == pytest.approx(-10.0)

    # Plane far behind mesh removes every triangle cleanly
    fully_clipped = clip_triangles_by_plane(
        verts,
        faces,
        plane_origin=np.array([0.0, 50.0, 0.0]),
        plane_normal=np.array([0.0, -1.0, 0.0]),
    )
    assert len(fully_clipped.faces) == 0
    assert len(fully_clipped.cut_segments) == 0


# ---------------------------------------------------------------------------
# 4. End-to-end simulate_assembly() integration
# ---------------------------------------------------------------------------


def test_simulate_assembly_end_to_end_renders_gif_and_mp4(tmp_path: Path) -> None:
    spec = _make_synthetic_spec(name="e2e_video_test")

    report = simulate_assembly(
        spec,
        checks=[],
        video_formats=["gif", "mp4"],
        out_dir=tmp_path,
    )

    assert report.overall_status == CheckStatus.PASS
    assert report.exit_code == 0

    video_checks = {c.name: c for c in report.checks if c.category == "video"}
    assert set(video_checks.keys()) == {"render_gif", "render_mp4"}
    assert video_checks["render_gif"].status == CheckStatus.PASS
    assert video_checks["render_mp4"].status == CheckStatus.PASS

    gif_path = tmp_path / "e2e_video_test_assembly_sim.gif"
    mp4_path = tmp_path / "e2e_video_test_assembly_sim.mp4"
    assert gif_path.is_file() and gif_path.stat().st_size > 1024
    assert mp4_path.is_file() and mp4_path.stat().st_size > 1024
    assert report.video_path == str(mp4_path)

    # Verify default resolution (800x600) read back cleanly
    mp4_frames = list(iio.imiter(mp4_path))
    assert len(mp4_frames) >= 10
    assert np.asarray(mp4_frames[0]).shape == (600, 800, 3)
