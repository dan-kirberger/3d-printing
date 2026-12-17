"""Headless animated assembly, cutaway, cable, and actuation video renderer.

Builds on the repository's pure-NumPy + Matplotlib (`Agg`) + Pillow shaded 3D
projection pipeline and `imageio` / `imageio-ffmpeg` so MP4 and GIF assembly
previews render deterministically with zero GPU, X11, OSMesa, or VTK runtime
dependencies on macOS, Windows, and headless Linux CI.

Primary entry point (dispatched by `tools/simulate_assembly.py`):
    `render_assembly_video(spec, report, out_dir=Path("renders"), *, fmt="mp4", fps=12, resolution=(800, 600))`
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Keep Matplotlib font cache inside workspace so sandboxed/CI runs are warning-free
_MPL_CACHE = Path(__file__).resolve().parent.parent.parent / ".cache" / "matplotlib"
_MPL_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_CACHE))

import imageio  # noqa: E402
import imageio.v3 as iio  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
import trimesh  # noqa: E402

from models.lib.assembly_spec import (  # noqa: E402
    AssemblySpec,
    FlexZone,
    HardwareRef,
    InsertionStep,
    PartSpec,
    Vec3,
)
from models.lib.vendor_parts import build_proxy_solid  # noqa: E402
from tools.inspect_part import shape_to_trimesh  # noqa: E402
from tools.sim.report import (  # noqa: E402
    CableRouteResult,
    CheckStatus,
    PartTrajectory,
    SimulationReport,
    TrajectorySample,
)

SUPPORTED_FORMATS: frozenset[str] = frozenset({"mp4", "gif"})

XRAY_ALPHA: float = 0.22

# Color constants (HEX / RGB 0-255 / RGB 0-1)
STATUS_HEX: dict[CheckStatus, str] = {
    CheckStatus.PASS: "#22c55e",
    CheckStatus.WARN: "#f59e0b",
    CheckStatus.FAIL: "#ef4444",
    CheckStatus.SKIP: "#94a3b8",
}

STATUS_RGB255: dict[CheckStatus, tuple[int, int, int]] = {
    CheckStatus.PASS: (34, 197, 94),
    CheckStatus.WARN: (245, 158, 11),
    CheckStatus.FAIL: (239, 68, 68),
    CheckStatus.SKIP: (148, 163, 184),
}

STATUS_RGB01: dict[CheckStatus, tuple[float, float, float]] = {
    k: (v[0] / 255.0, v[1] / 255.0, v[2] / 255.0) for k, v in STATUS_RGB255.items()
}

_HARDWARE_PALETTE: tuple[tuple[float, float, float], ...] = (
    (0.11, 0.44, 0.27),  # PCB emerald green
    (0.18, 0.31, 0.52),  # PCB cobalt blue
    (0.24, 0.26, 0.31),  # Matte IC charcoal
    (0.56, 0.60, 0.66),  # Brushed metal
)

_TOOL_COLOR: tuple[float, float, float] = (0.85, 0.42, 0.16)
_BG_HEX: str = "#f1f5f9"
_HUD_BG: tuple[int, int, int] = (15, 23, 42)
_HUD_BORDER: tuple[int, int, int] = (51, 65, 85)
_HUD_TEXT: tuple[int, int, int] = (248, 250, 252)
_HUD_MUTED: tuple[int, int, int] = (148, 163, 184)
_CUT_HEX: str = "#0284c7"
_CUT_FILL_HEX: str = "#38bdf8"


@dataclass(frozen=True)
class ClippedMesh:
    """Result of clipping a triangle mesh against an infinite 3D section plane."""

    verts: np.ndarray
    faces: np.ndarray
    face_normals: np.ndarray
    face_colors: np.ndarray | None
    cut_segments: np.ndarray


@dataclass
class _PreparedBody:
    """Pre-tessellated, seated-pose mesh and metadata for a single assembly body."""

    body_id: str
    verts: np.ndarray
    faces: np.ndarray
    face_normals: np.ndarray
    face_rgb: np.ndarray
    is_outer_shell: bool
    is_hardware: bool
    insertion_order: int
    flex_zones: tuple[FlexZone, ...]
    bbox_min: np.ndarray
    bbox_max: np.ndarray


@dataclass
class _FrameState:
    """Complete declarative state of one animation frame."""

    phase_idx: int
    total_phases: int
    phase_title: str
    telemetry: str
    visible_bodies: set[str]
    body_offsets: dict[str, np.ndarray] = field(default_factory=dict)
    body_rotations: dict[str, tuple[np.ndarray, np.ndarray, float]] = field(default_factory=dict)
    body_alphas: dict[str, float] = field(default_factory=dict)
    body_tints: dict[str, tuple[tuple[float, float, float], float]] = field(default_factory=dict)
    callout: tuple[str, tuple[int, int, int], np.ndarray | None] | None = None
    cut_plane: tuple[np.ndarray, np.ndarray] | None = None
    show_cables: bool = False
    cable_draw_fraction: float = 1.0
    show_cable_legend: bool = False
    active_tool: tuple[str, np.ndarray, tuple[np.ndarray, np.ndarray, float] | None] | None = None
    camera_azim_deg: float = -48.0
    camera_elev_deg: float = 29.0
    progress: float = 0.0


# ---------------------------------------------------------------------------
# Pure-NumPy 3D Geometry, Transforms, and Exact Section-Plane Clipping
# ---------------------------------------------------------------------------


def _rotation_matrix_xyz(rotation_deg: Vec3) -> np.ndarray:
    """Return 3x3 intrinsic XYZ Euler rotation matrix (`Rx @ Ry @ Rz`).

    Matches `build123d.Location(pos, rot_deg)` and
    `models.lib.vendor_parts._rotate_xyz_intrinsic`.
    """
    rx, ry, rz = (math.radians(float(a)) for a in rotation_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    r_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float64)
    r_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    r_z = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return r_x @ r_y @ r_z


def _rodrigues_rotate(
    verts: np.ndarray,
    normals: np.ndarray,
    origin: np.ndarray,
    axis: np.ndarray,
    angle_deg: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Rotate `verts` about `(origin, axis)` and `normals` about `axis` by `angle_deg`."""
    axis_norm = float(np.linalg.norm(axis))
    if axis_norm <= 1e-12 or abs(angle_deg) <= 1e-9:
        return verts, normals
    k = axis / axis_norm
    theta = math.radians(angle_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)

    rel = verts - origin[None, :]
    k_dot_rel = np.sum(rel * k[None, :], axis=1, keepdims=True)
    v_rot = rel * cos_t + np.cross(k[None, :], rel) * sin_t + k[None, :] * k_dot_rel * (1.0 - cos_t)

    k_dot_n = np.sum(normals * k[None, :], axis=1, keepdims=True)
    n_rot = (
        normals * cos_t
        + np.cross(k[None, :], normals) * sin_t
        + k[None, :] * k_dot_n * (1.0 - cos_t)
    )
    return v_rot + origin[None, :], n_rot


def clip_triangles_by_plane(
    verts: np.ndarray,
    faces: np.ndarray,
    plane_origin: np.ndarray | Vec3,
    plane_normal: np.ndarray | Vec3,
    face_normals: np.ndarray | None = None,
    face_colors: np.ndarray | None = None,
    *,
    keep_positive: bool = False,
    eps: float = 1e-7,
) -> ClippedMesh:
    """Clip a triangle mesh cleanly against an infinite 3D section plane in NumPy.

    By default (`keep_positive=False`), geometry on the positive side of
    `plane_normal` (`(p - plane_origin) · plane_normal > 0`) is clipped away and
    geometry on the negative/back side (`<= 0`) is kept, splitting straddling
    triangles into 1 or 2 exact clipped triangles while preserving winding order
    and returning the 3D intersection segments along the cut plane.

    Set `keep_positive=True` to invert the kept half-space.
    """
    verts_arr = np.asarray(verts, dtype=np.float64)
    faces_arr = np.asarray(faces, dtype=np.int64)
    origin = np.asarray(plane_origin, dtype=np.float64).reshape(3)
    normal = np.asarray(plane_normal, dtype=np.float64).reshape(3)
    norm_len = float(np.linalg.norm(normal))
    if norm_len <= 1e-12:
        raise ValueError("plane_normal must be a non-zero 3D vector.")
    n_unit = normal / norm_len

    if face_normals is None:
        if len(faces_arr) > 0:
            v0 = verts_arr[faces_arr[:, 0]]
            v1 = verts_arr[faces_arr[:, 1]]
            v2 = verts_arr[faces_arr[:, 2]]
            raw_n = np.cross(v1 - v0, v2 - v0)
            lens = np.linalg.norm(raw_n, axis=1, keepdims=True)
            fn_arr = np.where(lens > 1e-12, raw_n / np.where(lens > 1e-12, lens, 1.0), 0.0)
        else:
            fn_arr = np.empty((0, 3), dtype=np.float64)
    else:
        fn_arr = np.asarray(face_normals, dtype=np.float64)

    fc_arr = None if face_colors is None else np.asarray(face_colors, dtype=np.float64)
    empty_cut = np.empty((0, 2, 3), dtype=np.float64)

    if len(faces_arr) == 0 or len(verts_arr) == 0:
        empty_fc = None if fc_arr is None else np.empty((0, fc_arr.shape[1]), dtype=np.float64)
        return ClippedMesh(
            verts=np.empty((0, 3), dtype=np.float64),
            faces=np.empty((0, 3), dtype=np.int64),
            face_normals=np.empty((0, 3), dtype=np.float64),
            face_colors=empty_fc,
            cut_segments=empty_cut,
        )

    # Signed distance: keep d <= eps
    d_verts = (verts_arr - origin[None, :]) @ n_unit
    if keep_positive:
        d_verts = -d_verts

    tri_d = d_verts[faces_arr]  # (F, 3)
    tri_in = tri_d <= eps
    n_in = tri_in.sum(axis=1)

    vert_chunks: list[np.ndarray] = []
    face_chunks: list[np.ndarray] = []
    normal_chunks: list[np.ndarray] = []
    color_chunks: list[np.ndarray] = []
    cut_chunks: list[np.ndarray] = []
    vert_offset = 0

    # Case A: all 3 vertices inside -> keep untouched
    mask3 = n_in == 3
    if np.any(mask3):
        f3 = faces_arr[mask3]
        v3 = verts_arr[f3].reshape(-1, 3)
        m3 = len(f3)
        idx3 = np.arange(vert_offset, vert_offset + 3 * m3, dtype=np.int64).reshape(m3, 3)
        vert_chunks.append(v3)
        face_chunks.append(idx3)
        normal_chunks.append(fn_arr[mask3])
        if fc_arr is not None:
            color_chunks.append(fc_arr[mask3])
        vert_offset += 3 * m3

    # Case B: 1 vertex inside, 2 outside -> 1 clipped triangle (a, p_ab, p_ac)
    mask1 = n_in == 1
    if np.any(mask1):
        f1 = faces_arr[mask1]
        in1 = tri_in[mask1]
        d1 = tri_d[mask1]
        v_tri = verts_arr[f1]  # (M, 3, 3)

        # Cyclic roll so vertex 0 is the sole inside vertex (preserves winding)
        inside_col = np.argmax(in1, axis=1)
        rows = np.arange(len(f1))
        c0 = inside_col
        c1 = (inside_col + 1) % 3
        c2 = (inside_col + 2) % 3

        a = v_tri[rows, c0]
        b = v_tri[rows, c1]
        c = v_tri[rows, c2]
        da = d1[rows, c0]
        db = d1[rows, c1]
        dc = d1[rows, c2]

        denom_ab = np.where(np.abs(db - da) > 1e-12, db - da, 1.0)
        denom_ac = np.where(np.abs(dc - da) > 1e-12, dc - da, 1.0)
        t_ab = np.clip(-da / denom_ab, 0.0, 1.0)[:, None]
        t_ac = np.clip(-da / denom_ac, 0.0, 1.0)[:, None]

        p_ab = a + t_ab * (b - a)
        p_ac = a + t_ac * (c - a)

        m1 = len(f1)
        new_v = np.stack([a, p_ab, p_ac], axis=1).reshape(-1, 3)
        new_f = np.arange(vert_offset, vert_offset + 3 * m1, dtype=np.int64).reshape(m1, 3)
        vert_chunks.append(new_v)
        face_chunks.append(new_f)
        normal_chunks.append(fn_arr[mask1])
        if fc_arr is not None:
            color_chunks.append(fc_arr[mask1])
        cut_chunks.append(np.stack([p_ab, p_ac], axis=1))
        vert_offset += 3 * m1

    # Case C: 2 vertices inside, 1 outside -> 2 clipped triangles (a, b, p_bc) & (a, p_bc, p_ac)
    mask2 = n_in == 2
    if np.any(mask2):
        f2 = faces_arr[mask2]
        in2 = tri_in[mask2]
        d2 = tri_d[mask2]
        v_tri = verts_arr[f2]

        # Cyclic roll so vertex 2 is the sole outside vertex (preserves winding)
        outside_col = np.argmin(in2, axis=1)
        rows = np.arange(len(f2))
        c0 = (outside_col + 1) % 3
        c1 = (outside_col + 2) % 3
        c2 = outside_col

        a = v_tri[rows, c0]
        b = v_tri[rows, c1]
        c = v_tri[rows, c2]
        da = d2[rows, c0]
        db = d2[rows, c1]
        dc = d2[rows, c2]

        denom_ac = np.where(np.abs(dc - da) > 1e-12, dc - da, 1.0)
        denom_bc = np.where(np.abs(dc - db) > 1e-12, dc - db, 1.0)
        t_ac = np.clip(-da / denom_ac, 0.0, 1.0)[:, None]
        t_bc = np.clip(-db / denom_bc, 0.0, 1.0)[:, None]

        p_ac = a + t_ac * (c - a)
        p_bc = b + t_bc * (c - b)

        m2 = len(f2)
        # Emit 4 vertices per clipped quad: [a, b, p_bc, p_ac]
        new_v = np.stack([a, b, p_bc, p_ac], axis=1).reshape(-1, 3)
        base = vert_offset + 4 * np.arange(m2, dtype=np.int64)
        tri_a = np.stack([base, base + 1, base + 2], axis=1)
        tri_b = np.stack([base, base + 2, base + 3], axis=1)
        new_f = np.concatenate([tri_a, tri_b], axis=0)

        vert_chunks.append(new_v)
        face_chunks.append(new_f)
        fn2 = fn_arr[mask2]
        normal_chunks.append(np.concatenate([fn2, fn2], axis=0))
        if fc_arr is not None:
            fc2 = fc_arr[mask2]
            color_chunks.append(np.concatenate([fc2, fc2], axis=0))
        cut_chunks.append(np.stack([p_ac, p_bc], axis=1))
        vert_offset += 4 * m2

    if not face_chunks:
        empty_fc = None if fc_arr is None else np.empty((0, fc_arr.shape[1]), dtype=np.float64)
        return ClippedMesh(
            verts=np.empty((0, 3), dtype=np.float64),
            faces=np.empty((0, 3), dtype=np.int64),
            face_normals=np.empty((0, 3), dtype=np.float64),
            face_colors=empty_fc,
            cut_segments=empty_cut,
        )

    out_verts = np.vstack(vert_chunks)
    out_faces = np.vstack(face_chunks)
    out_normals = np.vstack(normal_chunks)
    out_colors = np.vstack(color_chunks) if fc_arr is not None else None
    out_cuts = np.vstack(cut_chunks) if cut_chunks else empty_cut
    return ClippedMesh(
        verts=out_verts,
        faces=out_faces,
        face_normals=out_normals,
        face_colors=out_colors,
        cut_segments=out_cuts,
    )


# ---------------------------------------------------------------------------
# Mesh Preparation from AssemblySpec
# ---------------------------------------------------------------------------


def _shape_to_mesh_fast(shape: Any) -> trimesh.Trimesh:
    """Convert a build123d shape or trimesh into a lightweight animation Trimesh."""
    if isinstance(shape, trimesh.Trimesh):
        return shape.copy()
    if isinstance(shape, trimesh.Scene):
        geoms = [g for g in shape.geometry.values() if isinstance(g, trimesh.Trimesh)]
        if not geoms:
            raise RuntimeError("Empty trimesh.Scene returned by part builder.")
        return trimesh.util.concatenate(geoms)
    return shape_to_trimesh(shape, tolerance=0.15, angular_tolerance=0.2)


def _prepare_single_body(
    body_id: str,
    shape: Any,
    location: Vec3,
    rotation_deg: Vec3,
    default_rgb: tuple[float, float, float],
    *,
    is_outer_shell: bool,
    is_hardware: bool,
    insertion_order: int,
    flex_zones: tuple[FlexZone, ...],
) -> _PreparedBody:
    """Tessellate, gently subdivide, orient, and seat a single CAD body."""
    mesh = _shape_to_mesh_fast(shape)
    verts = np.asarray(mesh.vertices, dtype=np.float64).copy()
    faces = np.asarray(mesh.faces, dtype=np.int64).copy()
    raw_face_rgb = mesh.metadata.get("face_base_rgb")

    # Gentle subdivision of oversized box/wall triangles so painter's sorting stays crisp
    extents = np.ptp(verts, axis=0) if len(verts) else np.array([10.0, 10.0, 10.0])
    max_extent = float(max(extents.max(), 1.0))
    max_edge = max(max_extent / 7.0, 3.0)
    if 0 < len(faces) < 2500:
        try:
            if raw_face_rgb is not None and len(raw_face_rgb) == len(faces):
                verts, faces, orig_idx = trimesh.remesh.subdivide_to_size(
                    verts, faces, max_edge=max_edge, max_iter=6, return_index=True
                )
                raw_face_rgb = np.asarray(raw_face_rgb, dtype=np.float64)[orig_idx]
            else:
                verts, faces = trimesh.remesh.subdivide_to_size(
                    verts, faces, max_edge=max_edge, max_iter=6
                )
        except ValueError:
            pass

    sub_mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    normals = np.asarray(sub_mesh.face_normals, dtype=np.float64).copy()

    # Apply world seated rotation & translation
    rot_mat = _rotation_matrix_xyz(rotation_deg)
    loc_vec = np.asarray(location, dtype=np.float64)
    verts = (verts @ rot_mat.T) + loc_vec[None, :]
    normals = normals @ rot_mat.T

    if raw_face_rgb is not None and len(raw_face_rgb) == len(faces):
        face_rgb = np.clip(np.asarray(raw_face_rgb, dtype=np.float64), 0.0, 1.0)
    else:
        base = np.asarray(default_rgb, dtype=np.float64)
        face_rgb = np.tile(base, (len(faces), 1))

    bbox_min = verts.min(axis=0) if len(verts) else loc_vec.copy()
    bbox_max = verts.max(axis=0) if len(verts) else loc_vec.copy()

    return _PreparedBody(
        body_id=body_id,
        verts=verts,
        faces=faces,
        face_normals=normals,
        face_rgb=face_rgb,
        is_outer_shell=is_outer_shell,
        is_hardware=is_hardware,
        insertion_order=insertion_order,
        flex_zones=flex_zones,
        bbox_min=bbox_min,
        bbox_max=bbox_max,
    )


def _build_hardware_shape(hw: HardwareRef) -> Any:
    """Resolve geometry for a HardwareRef via custom builder or vendor proxy."""
    if hw.builder is not None:
        return hw.builder()
    try:
        return build_proxy_solid(hw.vendor_part_id)
    except KeyError:
        # Resilient fallback proxy for synthetic specs with unregistered vendor IDs
        box = trimesh.creation.box(extents=(20.0, 14.0, 3.2))
        box.apply_translation((0.0, 0.0, 1.6))
        return box


def _prepare_assembly_bodies(
    spec: AssemblySpec,
) -> tuple[dict[str, _PreparedBody], dict[str, _PreparedBody]]:
    """Build seated meshes for all Parts, HardwareRefs, and Actuation tool builders."""
    bodies: dict[str, _PreparedBody] = {}
    for part in spec.parts:
        shape = part.builder()
        bodies[part.id] = _prepare_single_body(
            body_id=part.id,
            shape=shape,
            location=part.final_location,
            rotation_deg=part.final_rotation_deg,
            default_rgb=part.color,
            is_outer_shell=part.is_outer_shell,
            is_hardware=False,
            insertion_order=part.insertion_order,
            flex_zones=part.flex_zones,
        )

    for hw_idx, hw in enumerate(spec.hardware):
        shape = _build_hardware_shape(hw)
        hw_color = _HARDWARE_PALETTE[hw_idx % len(_HARDWARE_PALETTE)]
        bodies[hw.id] = _prepare_single_body(
            body_id=hw.id,
            shape=shape,
            location=hw.location,
            rotation_deg=hw.rotation_deg,
            default_rgb=hw_color,
            is_outer_shell=False,
            is_hardware=True,
            insertion_order=hw.insertion_order,
            flex_zones=hw.flex_zones,
        )

    # Fallback outer shell selection if no part explicitly flagged is_outer_shell=True
    if bodies and not any(b.is_outer_shell for b in bodies.values()):
        candidates = [b for b in bodies.values() if not b.is_hardware] or list(bodies.values())
        largest = max(
            candidates,
            key=lambda b: float(np.prod(np.maximum(b.bbox_max - b.bbox_min, 0.1))),
        )
        largest.is_outer_shell = True

    # Optional external tool meshes for actuation checks (e.g., plug boot sweep)
    tool_bodies: dict[str, _PreparedBody] = {}
    for act in spec.actuation_checks:
        if act.tool_builder is not None:
            tool_shape = act.tool_builder()
            tool_bodies[act.id] = _prepare_single_body(
                body_id=f"tool:{act.id}",
                shape=tool_shape,
                location=act.origin,
                rotation_deg=(0.0, 0.0, 0.0),
                default_rgb=_TOOL_COLOR,
                is_outer_shell=False,
                is_hardware=True,
                insertion_order=999,
                flex_zones=(),
            )

    return bodies, tool_bodies


# ---------------------------------------------------------------------------
# Trajectory Synthesis & Storyboard Generation
# ---------------------------------------------------------------------------


def _synthesize_samples_from_path(
    path: tuple[InsertionStep, ...],
    default_drop_mm: float = 25.0,
) -> list[TrajectorySample]:
    """Build synthetic `TrajectorySample`s from declarative `InsertionStep` segments."""
    if not path:
        steps = 8
        out: list[TrajectorySample] = []
        for idx in range(steps + 1):
            frac = idx / steps
            t = 1.0 - frac
            out.append(
                TrajectorySample(
                    t=t,
                    travel_mm=frac * default_drop_mm,
                    offset_mm=(0.0, 0.0, t * default_drop_mm),
                    clash_mm3=0.0,
                )
            )
        return out

    deltas = [np.asarray(step.delta, dtype=np.float64) for step in path]
    total_travel = sum(float(np.linalg.norm(d)) for d in deltas)
    if total_travel <= 1e-9:
        return [TrajectorySample(t=0.0, travel_mm=0.0, offset_mm=(0.0, 0.0, 0.0), clash_mm3=0.0)]

    # Remaining offset after each segment finishes (last segment ends at (0, 0, 0))
    suffix_offsets: list[np.ndarray] = [np.zeros(3, dtype=np.float64)] * (len(deltas) + 1)
    running = np.zeros(3, dtype=np.float64)
    for i in range(len(deltas) - 1, -1, -1):
        running = running - deltas[i]
        suffix_offsets[i] = running.copy()

    samples: list[TrajectorySample] = []
    travel_so_far = 0.0
    for seg_idx, step in enumerate(path):
        seg_len = float(np.linalg.norm(deltas[seg_idx]))
        n_steps = max(2, int(step.steps))
        start_off = suffix_offsets[seg_idx]
        end_off = suffix_offsets[seg_idx + 1]
        start_i = 0 if seg_idx == 0 else 1
        for i in range(start_i, n_steps + 1):
            frac = i / n_steps
            off = start_off + frac * (end_off - start_off)
            tr = travel_so_far + frac * seg_len
            t = max(0.0, 1.0 - tr / total_travel)
            samples.append(
                TrajectorySample(
                    t=t,
                    travel_mm=tr,
                    offset_mm=(float(off[0]), float(off[1]), float(off[2])),
                    clash_mm3=0.0,
                )
            )
        travel_so_far += seg_len
    return samples


def _sample_severity(sample: TrajectorySample) -> int:
    """Classify sample event priority: 2=hard_clash, 1=detent_click, 0=clean."""
    if sample.event == "hard_clash" or (sample.clash_mm3 > 0.1 and not sample.in_flex_zone):
        return 2
    if sample.event == "detent_click" or (sample.in_flex_zone and sample.clash_mm3 > 0.05):
        return 1
    return 0


def _resample_samples(samples: list[TrajectorySample], n_frames: int) -> list[TrajectorySample]:
    """Resample a trajectory to `n_frames` while guaranteeing clash/detent events survive."""
    if not samples:
        return [TrajectorySample(t=0.0, travel_mm=0.0, offset_mm=(0.0, 0.0, 0.0), clash_mm3=0.0)]
    if n_frames <= 1:
        return [samples[-1]]
    if len(samples) == 1:
        return [samples[0]] * n_frames

    # Base uniform index sampling
    idxs = np.linspace(0, len(samples) - 1, n_frames)
    chosen_indices = [int(round(x)) for x in idxs]
    chosen_indices[0] = 0
    chosen_indices[-1] = len(samples) - 1

    # Preserve highest-severity event samples (hard_clash / detent_click) on nearest slot
    for severity in (1, 2):
        event_idxs = [i for i, s in enumerate(samples) if _sample_severity(s) == severity]
        if event_idxs:
            # Pick peak clash among event indices
            peak_i = max(event_idxs, key=lambda i: samples[i].clash_mm3)
            if peak_i not in chosen_indices and n_frames > 2:
                slot = int(round((peak_i / max(1, len(samples) - 1)) * (n_frames - 1)))
                slot = max(1, min(n_frames - 2, slot))
                chosen_indices[slot] = peak_i

    return [samples[i] for i in chosen_indices]


def _smoothstep(u: float) -> float:
    u_clamped = max(0.0, min(1.0, u))
    return u_clamped * u_clamped * (3.0 - 2.0 * u_clamped)


def _body_anchor(body: _PreparedBody, offset: np.ndarray, prefer_flex: bool = False) -> np.ndarray:
    """Return a 3D world coordinate anchor for visual event callout markers."""
    if prefer_flex and body.flex_zones:
        fz = body.flex_zones[0]
        fz_mid = 0.5 * (
            np.asarray(fz.bounds_min, dtype=np.float64)
            + np.asarray(fz.bounds_max, dtype=np.float64)
        )
        return fz_mid
    return 0.5 * (body.bbox_min + body.bbox_max) + offset


def _build_storyboard(
    spec: AssemblySpec,
    report: SimulationReport,
    bodies: dict[str, _PreparedBody],
    tool_bodies: dict[str, _PreparedBody],
    fps: int,
) -> list[_FrameState]:
    """Generate the ordered multi-phase animation storyboard."""
    ordered = spec.ordered_bodies()
    traj_by_id: dict[str, PartTrajectory] = {t.part_id: t for t in report.trajectories}
    all_ids = set(bodies.keys())
    outer_ids = {bid for bid, b in bodies.items() if b.is_outer_shell}

    has_cables = len(report.cable_routes) > 0
    has_actuation = len(spec.actuation_checks) > 0
    total_phases = 2 + int(has_cables) + int(has_actuation)

    # Identify seated base bodies vs animated moving bodies
    min_order = min((b.insertion_order for b in ordered), default=0)
    stationary_ids: list[str] = []
    moving_items: list[PartSpec | HardwareRef] = []
    for item in ordered:
        has_traj = item.id in traj_by_id and len(traj_by_id[item.id].samples) > 1
        has_path = len(spec.effective_insertion_path(item)) > 0
        if item.insertion_order == min_order and not has_traj and not has_path:
            stationary_ids.append(item.id)
        else:
            moving_items.append(item)

    if not stationary_ids and moving_items:
        # Show empty bed briefly on frame 0 if every body inserts dynamically
        pass

    # Compute assembled bounding box for section-plane sweep
    if bodies:
        asm_min = np.min([b.bbox_min for b in bodies.values()], axis=0)
        asm_max = np.max([b.bbox_max for b in bodies.values()], axis=0)
    else:
        asm_min = np.array([-20.0, -20.0, 0.0])
        asm_max = np.array([20.0, 20.0, 20.0])
    asm_span = np.maximum(asm_max - asm_min, 1.0)
    asm_mid = 0.5 * (asm_min + asm_max)

    frames: list[_FrameState] = []
    seated_ids: set[str] = set(stationary_ids)
    base_azim = -48.0
    base_elev = 29.0

    # --- Phase 1: Ordered Assembly Sequence (+ Phase 2 Clash / Detent / Seated Callouts) ---
    intro_frames = max(2, int(round(0.30 * fps)))
    for _ in range(intro_frames):
        frames.append(
            _FrameState(
                phase_idx=1,
                total_phases=total_phases,
                phase_title="BASE FIXTURE READY" if seated_ids else "ASSEMBLY START",
                telemetry=f"Bodies seated: {len(seated_ids)}/{len(all_ids)}",
                visible_bodies=set(seated_ids) if seated_ids else set(all_ids),
                camera_azim_deg=base_azim,
                camera_elev_deg=base_elev,
            )
        )

    n_moving = max(1, len(moving_items))
    per_body_motion = max(4, int(round(min(0.95, 2.4 / n_moving) * fps)))
    per_body_lock = max(2, int(round(0.22 * fps)))

    for item in moving_items:
        body = bodies[item.id]
        traj = traj_by_id.get(item.id)
        if traj is not None and traj.samples:
            raw_samples = list(traj.samples)
            traj_status = traj.status
        else:
            raw_samples = _synthesize_samples_from_path(
                spec.effective_insertion_path(item),
                default_drop_mm=max(18.0, float(asm_span[2]) * 0.75),
            )
            traj_status = CheckStatus.PASS

        sampled = _resample_samples(raw_samples, per_body_motion)
        had_hard_clash = False

        for s in sampled:
            off = np.asarray(s.offset_mm, dtype=np.float64)
            sev = _sample_severity(s)
            tints: dict[str, tuple[tuple[float, float, float], float]] = {}
            callout: tuple[str, tuple[int, int, int], np.ndarray | None] | None = None

            if sev == 2:
                had_hard_clash = True
                tints[item.id] = (STATUS_RGB01[CheckStatus.FAIL], 0.68)
                callout = (
                    f"HARD CLASH  ({s.clash_mm3:.2f} mm³)",
                    STATUS_RGB255[CheckStatus.FAIL],
                    _body_anchor(body, off, prefer_flex=False),
                )
            elif sev == 1:
                tints[item.id] = (STATUS_RGB01[CheckStatus.WARN], 0.58)
                callout = (
                    f"DETENT CLICK  @ {s.travel_mm:.1f} mm",
                    STATUS_RGB255[CheckStatus.WARN],
                    _body_anchor(body, off, prefer_flex=True),
                )

            step_vis = set(seated_ids) | {item.id}
            frames.append(
                _FrameState(
                    phase_idx=1,
                    total_phases=total_phases,
                    phase_title=f"INSERTING: {item.id}",
                    telemetry=(
                        f"Order #{item.insertion_order}  |  Travel: {s.travel_mm:.1f} mm  |  "
                        f"Clash: {s.clash_mm3:.2f} mm³"
                    ),
                    visible_bodies=step_vis,
                    body_offsets={item.id: off},
                    body_tints=tints,
                    callout=callout,
                    camera_azim_deg=base_azim,
                    camera_elev_deg=base_elev,
                )
            )

        seated_ids.add(item.id)
        is_clean_seat = (traj_status != CheckStatus.FAIL) and not had_hard_clash
        lock_status = CheckStatus.PASS if is_clean_seat else CheckStatus.FAIL
        lock_label = f"SEATED: {item.id}" if is_clean_seat else f"CLASH DETECTED: {item.id}"

        for j in range(per_body_lock):
            fade = 1.0 - (j / max(1, per_body_lock))
            frames.append(
                _FrameState(
                    phase_idx=1,
                    total_phases=total_phases,
                    phase_title=lock_label,
                    telemetry=(
                        f"Bodies seated: {len(seated_ids)}/{len(all_ids)}  |  "
                        f"Status: {lock_status.value}"
                    ),
                    visible_bodies=set(seated_ids),
                    body_tints={item.id: (STATUS_RGB01[lock_status], 0.45 * fade)},
                    callout=(
                        lock_label,
                        STATUS_RGB255[lock_status],
                        _body_anchor(body, np.zeros(3), prefer_flex=False),
                    ),
                    camera_azim_deg=base_azim,
                    camera_elev_deg=base_elev,
                )
            )

    # --- Phase 2 (Story Phase 3): X-Ray Outer Shell & Animated Section-Plane Cutaway ---
    xray_phase_idx = 2
    xray_fade_frames = max(3, int(round(0.42 * fps)))
    for i in range(xray_fade_frames):
        u = _smoothstep((i + 1) / xray_fade_frames)
        alpha = 1.0 - u * (1.0 - XRAY_ALPHA)
        alphas = {oid: alpha for oid in outer_ids}
        frames.append(
            _FrameState(
                phase_idx=xray_phase_idx,
                total_phases=total_phases,
                phase_title="X-RAY OUTER SHELL",
                telemetry=f"Shell opacity: {int(round(alpha * 100))}%  |  Inspecting internals",
                visible_bodies=set(all_ids),
                body_alphas=alphas,
                show_cables=has_cables,
                cable_draw_fraction=1.0,
                camera_azim_deg=base_azim + 6.0 * u,
                camera_elev_deg=base_elev,
            )
        )

    cut_sweep_frames = max(6, int(round(1.35 * fps)))
    y_start = float(asm_min[1]) - 0.04 * float(asm_span[1])
    y_deep = float(asm_min[1]) + 0.62 * float(asm_span[1])
    cut_normal = np.array([0.0, -1.0, 0.0], dtype=np.float64)  # clips front (-Y) side toward camera

    for i in range(cut_sweep_frames):
        frac = i / max(1, cut_sweep_frames - 1)
        # Sweep in (0..0.55), hold briefly (0.55..0.75), retract (0.75..1.0)
        if frac <= 0.55:
            depth_u = _smoothstep(frac / 0.55)
        elif frac <= 0.75:
            depth_u = 1.0
        else:
            depth_u = 1.0 - _smoothstep((frac - 0.75) / 0.25)

        y_cut = y_start + depth_u * (y_deep - y_start)
        cut_origin = np.array([float(asm_mid[0]), y_cut, float(asm_mid[2])], dtype=np.float64)
        alphas = {oid: XRAY_ALPHA for oid in outer_ids}
        frames.append(
            _FrameState(
                phase_idx=xray_phase_idx,
                total_phases=total_phases,
                phase_title="SECTION-PLANE CUTAWAY",
                telemetry=f"Cut plane Y = {y_cut:+.1f} mm  |  Depth: {int(round(depth_u * 100))}%",
                visible_bodies=set(all_ids),
                body_alphas=alphas,
                cut_plane=(cut_origin, cut_normal),
                show_cables=has_cables,
                cable_draw_fraction=1.0,
                camera_azim_deg=base_azim + 6.0 + 8.0 * math.sin(math.pi * frac),
                camera_elev_deg=base_elev - 3.0 * math.sin(math.pi * frac),
            )
        )

    next_phase_idx = xray_phase_idx + 1

    # --- Phase 3 (Story Phase 4): 3D Cable Spline Overlay ---
    if has_cables:
        cable_frames = max(5, int(round(1.0 * fps)))
        n_pass = sum(1 for r in report.cable_routes if r.status == CheckStatus.PASS)
        n_warn = sum(1 for r in report.cable_routes if r.status == CheckStatus.WARN)
        n_fail = sum(1 for r in report.cable_routes if r.status == CheckStatus.FAIL)
        cable_summary = (
            f"Cables: {len(report.cable_routes)}  |  "
            f"PASS {n_pass} / WARN {n_warn} / FAIL {n_fail}"
        )
        alphas = {oid: XRAY_ALPHA for oid in outer_ids}
        for i in range(cable_frames):
            frac = i / max(1, cable_frames - 1)
            draw_u = _smoothstep(min(1.0, frac / 0.65))
            frames.append(
                _FrameState(
                    phase_idx=next_phase_idx,
                    total_phases=total_phases,
                    phase_title="3D CABLE HARNESS ROUTING",
                    telemetry=cable_summary,
                    visible_bodies=set(all_ids),
                    body_alphas=alphas,
                    show_cables=True,
                    cable_draw_fraction=draw_u,
                    show_cable_legend=True,
                    camera_azim_deg=base_azim + 6.0 - 12.0 * _smoothstep(frac),
                    camera_elev_deg=base_elev + 4.0 * math.sin(math.pi * frac),
                )
            )
        next_phase_idx += 1

    # --- Phase 4 (Story Phase 5): Final Actuation Demo ---
    if has_actuation:
        n_act = len(spec.actuation_checks)
        act_frames_each = max(5, int(round(min(0.95, 2.0 / n_act) * fps)))
        for act in spec.actuation_checks:
            act_label = act.label or act.id
            axis = np.asarray(act.axis, dtype=np.float64)
            axis_len = float(np.linalg.norm(axis))
            axis_unit = axis / axis_len if axis_len > 1e-12 else np.array([0.0, 0.0, 1.0])
            origin = np.asarray(act.origin, dtype=np.float64)

            # Keep outer shell lightly translucent if actuated body is internal
            is_internal = (act.part_id in bodies) and (act.part_id not in outer_ids)
            alphas = {oid: 0.30 for oid in outer_ids} if is_internal else {}

            for i in range(act_frames_each):
                frac = i / max(1, act_frames_each - 1)
                offsets: dict[str, np.ndarray] = {}
                rotations: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
                active_tool: tuple[str, np.ndarray, tuple[np.ndarray, np.ndarray, float] | None] | None = None

                if act.kind == "linear":
                    # Smooth press-and-release stroke 0 -> 1 -> 0
                    u = math.sin(math.pi * frac)
                    disp = u * act.stroke_mm
                    if act.part_id in bodies:
                        offsets[act.part_id] = axis_unit * disp
                    telemetry = f"{act_label}  |  Linear stroke: {disp:+.2f} / {act.stroke_mm:.1f} mm"
                elif act.kind == "rotary":
                    # Full 360° continuous spin or back-and-forth swing
                    if abs(act.angle_deg) >= 359.0:
                        ang = frac * act.angle_deg
                    else:
                        ang = math.sin(math.pi * frac) * act.angle_deg
                    if act.part_id in bodies:
                        rotations[act.part_id] = (origin, axis_unit, ang)
                    telemetry = f"{act_label}  |  Rotary angle: {ang:+.1f}° / {act.angle_deg:.0f}°"
                else:  # "plug_sweep"
                    u = _smoothstep(min(1.0, frac / 0.8))
                    if act.id in tool_bodies:
                        tool_off = axis_unit * ((u - 1.0) * act.stroke_mm)
                        active_tool = (act.id, tool_off, None)
                    elif act.part_id in bodies:
                        offsets[act.part_id] = axis_unit * (u * act.stroke_mm)
                    telemetry = (
                        f"{act_label}  |  Plug sweep: {u * act.stroke_mm:.1f} / {act.stroke_mm:.1f} mm"
                    )

                frames.append(
                    _FrameState(
                        phase_idx=next_phase_idx,
                        total_phases=total_phases,
                        phase_title=f"ACTUATION: {act.id}",
                        telemetry=telemetry,
                        visible_bodies=set(all_ids),
                        body_offsets=offsets,
                        body_rotations=rotations,
                        body_alphas=alphas,
                        show_cables=has_cables and is_internal,
                        cable_draw_fraction=1.0,
                        active_tool=active_tool,
                        camera_azim_deg=base_azim,
                        camera_elev_deg=base_elev,
                    )
                )

    # --- Outro Hold ---
    outro_frames = max(2, int(round(0.30 * fps)))
    for _ in range(outro_frames):
        frames.append(
            _FrameState(
                phase_idx=total_phases,
                total_phases=total_phases,
                phase_title=f"SIMULATION {report.overall_status.value}",
                telemetry=f"Assembly complete  |  {len(all_ids)} bodies verified",
                visible_bodies=set(all_ids),
                show_cables=False,
                camera_azim_deg=base_azim,
                camera_elev_deg=base_elev,
            )
        )

    # Stamp normalized timeline progress [0.0 .. 1.0]
    total_f = max(1, len(frames) - 1)
    for idx, fstate in enumerate(frames):
        fstate.progress = idx / total_f

    return frames


# ---------------------------------------------------------------------------
# Camera Framing, 3D Projection, and Pillow Engineering HUD
# ---------------------------------------------------------------------------


def _camera_basis_from_angles(
    azim_deg: float, elev_deg: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return orthonormal `(right, up, fwd_toward_eye)` camera basis."""
    az = math.radians(azim_deg)
    el = math.radians(elev_deg)
    eye_dir = np.array(
        [math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)],
        dtype=np.float64,
    )
    fwd = eye_dir / np.linalg.norm(eye_dir)
    up_hint = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    if abs(float(np.dot(fwd, up_hint))) > 0.99:
        up_hint = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(up_hint, fwd)
    right /= np.linalg.norm(right)
    up = np.cross(fwd, right)
    up /= np.linalg.norm(up)
    return right, up, fwd


def _compute_global_bounds(
    bodies: dict[str, _PreparedBody],
    tool_bodies: dict[str, _PreparedBody],
    frames: list[_FrameState],
    cable_routes: list[CableRouteResult],
) -> tuple[np.ndarray, np.ndarray]:
    """Compute world-space min/max bounds covering all seated + animated poses."""
    pts: list[np.ndarray] = []
    for b in bodies.values():
        pts.append(b.bbox_min)
        pts.append(b.bbox_max)
    for r in cable_routes:
        for wp in r.waypoints_3d:
            pts.append(np.asarray(wp, dtype=np.float64))

    if not pts:
        return np.array([-20.0, -20.0, 0.0]), np.array([20.0, 20.0, 20.0])

    base_min = np.min(pts, axis=0)
    base_max = np.max(pts, axis=0)
    base_span = float(np.linalg.norm(base_max - base_min))
    max_excursion = max(base_span * 0.95, 25.0)

    # Expand gently for trajectory offsets without letting huge far-away starts shrink the scene
    lo = base_min.copy()
    hi = base_max.copy()
    for f in frames:
        for bid, off in f.body_offsets.items():
            if bid in bodies:
                off_len = float(np.linalg.norm(off))
                clamped = off * min(1.0, max_excursion / max(off_len, 1e-6))
                lo = np.minimum(lo, bodies[bid].bbox_min + clamped)
                hi = np.maximum(hi, bodies[bid].bbox_max + clamped)
        if f.active_tool is not None:
            tid, toff, _ = f.active_tool
            if tid in tool_bodies:
                lo = np.minimum(lo, tool_bodies[tid].bbox_min + toff)
                hi = np.maximum(hi, tool_bodies[tid].bbox_max + toff)

    return lo, hi


def _load_font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load Matplotlib's bundled DejaVuSans TTF font (cross-platform & CI-safe)."""
    mpl_fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    filename = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    candidate = mpl_fonts / filename
    if candidate.is_file():
        try:
            return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _trim_polyline(pts: np.ndarray, fraction: float) -> np.ndarray:
    """Return the prefix of a 3D polyline corresponding to `fraction` in `[0, 1]`."""
    if len(pts) < 2 or fraction >= 0.999:
        return pts
    if fraction <= 0.0:
        return pts[:1]
    segs = pts[1:] - pts[:-1]
    seg_lens = np.linalg.norm(segs, axis=1)
    total = float(seg_lens.sum())
    if total <= 1e-9:
        return pts[:1]
    target = fraction * total
    accum = 0.0
    out = [pts[0]]
    for i, slen in enumerate(seg_lens):
        if accum + slen >= target:
            local_t = (target - accum) / max(slen, 1e-9)
            out.append(pts[i] + local_t * segs[i])
            break
        out.append(pts[i + 1])
        accum += slen
    return np.asarray(out, dtype=np.float64)


def _draw_hud_overlay(
    frame_rgb: np.ndarray,
    spec: AssemblySpec,
    report: SimulationReport,
    fstate: _FrameState,
    fonts: dict[str, Any],
) -> np.ndarray:
    """Composite crisp top engineering HUD bar, event badge, and progress bar onto frame."""
    h, w, _ = frame_rgb.shape
    img = Image.fromarray(frame_rgb, mode="RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    hud_h = max(46, int(round(h * 0.115)))
    pad_x = max(10, int(round(w * 0.018)))

    # Top header background & bottom accent divider
    draw.rectangle([(0, 0), (w, hud_h)], fill=(*_HUD_BG, 245))
    draw.line([(0, hud_h), (w, hud_h)], fill=(*_HUD_BORDER, 255), width=2)

    # Left: Assembly title + active phase badge
    title_text = spec.name
    phase_text = f"PHASE {fstate.phase_idx}/{fstate.total_phases}  •  {fstate.phase_title}"
    draw.text((pad_x, max(4, int(hud_h * 0.10))), title_text, fill=_HUD_TEXT, font=fonts["title"])
    draw.text(
        (pad_x, max(22, int(hud_h * 0.54))),
        f"{phase_text}   |   {fstate.telemetry}",
        fill=_HUD_MUTED,
        font=fonts["sub"],
    )

    # Right: PASS / WARN / FAIL summary pill badges
    counts = {s: sum(1 for c in report.checks if c.status == s) for s in CheckStatus}
    # Include trajectory & cable statuses if report.checks is empty
    if not report.checks:
        for t in report.trajectories:
            counts[t.status] += 1
        for r in report.cable_routes:
            counts[r.status] += 1

    pills: list[tuple[str, tuple[int, int, int], bool]] = [
        (f"PASS {counts[CheckStatus.PASS]}", STATUS_RGB255[CheckStatus.PASS], counts[CheckStatus.PASS] > 0),
        (f"WARN {counts[CheckStatus.WARN]}", STATUS_RGB255[CheckStatus.WARN], counts[CheckStatus.WARN] > 0),
        (f"FAIL {counts[CheckStatus.FAIL]}", STATUS_RGB255[CheckStatus.FAIL], counts[CheckStatus.FAIL] > 0),
    ]

    pill_h = max(18, int(hud_h * 0.42))
    pill_y0 = max(6, int((hud_h - pill_h) * 0.28))
    pill_y1 = pill_y0 + pill_h
    cursor_x = w - pad_x

    for label, rgb, active in reversed(pills):
        bbox = draw.textbbox((0, 0), label, font=fonts["pill"])
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pw = tw + 14
        x0 = cursor_x - pw
        x1 = cursor_x
        fill_col = (*rgb, 235) if active else (51, 65, 85, 190)
        text_col = (15, 23, 42, 255) if active else (148, 163, 184, 255)
        draw.rounded_rectangle([(x0, pill_y0), (x1, pill_y1)], radius=pill_h // 2, fill=fill_col)
        draw.text(
            (x0 + (pw - tw) // 2, pill_y0 + max(1, (pill_h - th) // 2 - 1)),
            label,
            fill=text_col,
            font=fonts["pill"],
        )
        cursor_x = x0 - 6

    # Optional event callout toast just below header bar (clash / detent / seated)
    if fstate.callout is not None:
        badge_text, badge_rgb, _ = fstate.callout
        tb = draw.textbbox((0, 0), badge_text, font=fonts["badge"])
        tw = tb[2] - tb[0]
        th = tb[3] - tb[1]
        bw = tw + 22
        bh = th + 12
        bx0 = w - pad_x - bw
        by0 = hud_h + 10
        draw.rounded_rectangle(
            [(bx0, by0), (bx0 + bw, by0 + bh)],
            radius=6,
            fill=(*badge_rgb, 230),
            outline=(255, 255, 255, 220),
            width=1,
        )
        draw.text((bx0 + 11, by0 + 5), badge_text, fill=(15, 23, 42, 255), font=fonts["badge"])

    # Optional cable slack legend in bottom-left during cable overlay phase
    if fstate.show_cable_legend and report.cable_routes:
        rows = report.cable_routes[:5]
        line_h = max(14, int(h * 0.032))
        box_h = 10 + line_h * len(rows)
        box_w = min(int(w * 0.48), 340)
        lx0 = pad_x
        ly0 = h - max(18, int(h * 0.035)) - box_h - 6
        draw.rounded_rectangle(
            [(lx0, ly0), (lx0 + box_w, ly0 + box_h)],
            radius=6,
            fill=(15, 23, 42, 215),
            outline=(71, 85, 105, 220),
            width=1,
        )
        for r_idx, route in enumerate(rows):
            ry = ly0 + 6 + r_idx * line_h
            dot_rgb = STATUS_RGB255[route.status]
            draw.ellipse([(lx0 + 8, ry + 3), (lx0 + 16, ry + 11)], fill=(*dot_rgb, 255))
            txt = f"{route.cable_id}: {route.slack_mm:+.1f} mm ({route.status.value})"
            draw.text((lx0 + 22, ry), txt, fill=(241, 245, 249, 255), font=fonts["sub"])

    # Bottom timeline progress bar
    bar_h = max(6, int(round(h * 0.014)))
    bar_y0 = h - bar_h
    draw.rectangle([(0, bar_y0), (w, h)], fill=(30, 41, 59, 235))
    fill_w = int(round(w * max(0.0, min(1.0, fstate.progress))))
    if fill_w > 0:
        draw.rectangle([(0, bar_y0), (fill_w, h)], fill=(56, 189, 248, 255))

    return np.asarray(img, dtype=np.uint8)


def _render_single_frame(
    fig: Figure,
    ax: Any,
    canvas: FigureCanvasAgg,
    bodies: dict[str, _PreparedBody],
    tool_bodies: dict[str, _PreparedBody],
    fstate: _FrameState,
    report: SimulationReport,
    world_bounds: tuple[np.ndarray, np.ndarray],
    spec: AssemblySpec,
    resolution: tuple[int, int],
    fonts: dict[str, Any],
) -> np.ndarray:
    """Render one 3D shaded + HUD-composited RGB frame."""
    width, height = resolution
    ax.clear()
    ax.set_facecolor(_BG_HEX)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)

    right, up, fwd = _camera_basis_from_angles(fstate.camera_azim_deg, fstate.camera_elev_deg)
    light_key = right * 0.45 + up * 0.55 + fwd * 0.70
    light_key /= np.linalg.norm(light_key)
    light_fill = -right * 0.60 - up * 0.25 + fwd * 0.45
    light_fill /= np.linalg.norm(light_fill)

    bmin, bmax = world_bounds
    bmid = 0.5 * (bmin + bmax)
    half_diag = max(float(np.linalg.norm(bmax - bmin)) * 0.52, 5.0)
    u_mid = float(bmid @ right)
    v_mid = float(bmid @ up)

    # Maintain aspect ratio across width x viewport height
    vp_w = float(width)
    vp_h = float(height) * 0.87
    aspect = vp_w / max(vp_h, 1.0)
    if aspect >= 1.0:
        half_v = half_diag
        half_u = half_diag * aspect
    else:
        half_u = half_diag
        half_v = half_diag / aspect

    ax.set_xlim(u_mid - half_u, u_mid + half_u)
    ax.set_ylim(v_mid - half_v, v_mid + half_v)
    ax.set_aspect("equal", adjustable="box")

    # Subtle build-plate grid on Z = bmin[2]
    z_bed = float(bmin[2])
    gx0, gx1 = float(bmin[0]) - 8.0, float(bmax[0]) + 8.0
    gy0, gy1 = float(bmin[1]) - 8.0, float(bmax[1]) + 8.0
    grid_segs: list[list[tuple[float, float]]] = []
    for x_val in np.linspace(gx0, gx1, 7):
        p0 = np.array([x_val, gy0, z_bed])
        p1 = np.array([x_val, gy1, z_bed])
        grid_segs.append([(float(p0 @ right), float(p0 @ up)), (float(p1 @ right), float(p1 @ up))])
    for y_val in np.linspace(gy0, gy1, 7):
        p0 = np.array([gx0, y_val, z_bed])
        p1 = np.array([gx1, y_val, z_bed])
        grid_segs.append([(float(p0 @ right), float(p0 @ up)), (float(p1 @ right), float(p1 @ up))])
    ax.add_collection(LineCollection(grid_segs, colors="#cbd5e1", linewidths=0.7, alpha=0.55, zorder=1))

    # Gather triangles across all visible bodies + optional active tool
    poly_chunks: list[np.ndarray] = []
    rgba_chunks: list[np.ndarray] = []
    edge_chunks: list[np.ndarray] = []
    depth_chunks: list[np.ndarray] = []
    cut_seg_chunks: list[np.ndarray] = []

    render_queue: list[tuple[_PreparedBody, np.ndarray, tuple[np.ndarray, np.ndarray, float] | None, float, tuple[tuple[float, float, float], float] | None]] = []
    for bid in fstate.visible_bodies:
        body = bodies.get(bid)
        if body is None:
            continue
        off = fstate.body_offsets.get(bid, np.zeros(3, dtype=np.float64))
        rot = fstate.body_rotations.get(bid)
        alpha = fstate.body_alphas.get(bid, 1.0)
        tint = fstate.body_tints.get(bid)
        render_queue.append((body, off, rot, alpha, tint))

    if fstate.active_tool is not None:
        tid, toff, trot = fstate.active_tool
        tbody = tool_bodies.get(tid)
        if tbody is not None:
            render_queue.append((tbody, toff, trot, 1.0, None))

    for body, off, rot, alpha, tint in render_queue:
        if len(body.faces) == 0:
            continue
        verts = body.verts
        normals = body.face_normals
        if rot is not None:
            verts, normals = _rodrigues_rotate(verts, normals, rot[0], rot[1], rot[2])
        if np.any(off != 0.0):
            verts = verts + off[None, :]

        faces = body.faces
        face_rgb = body.face_rgb
        is_clipped = False

        if fstate.cut_plane is not None:
            is_clipped = True
            clipped = clip_triangles_by_plane(
                verts,
                faces,
                plane_origin=fstate.cut_plane[0],
                plane_normal=fstate.cut_plane[1],
                face_normals=normals,
                face_colors=face_rgb,
            )
            verts = clipped.verts
            faces = clipped.faces
            normals = clipped.face_normals
            face_rgb = clipped.face_colors if clipped.face_colors is not None else face_rgb
            if len(clipped.cut_segments) > 0:
                cut_seg_chunks.append(clipped.cut_segments)
            if len(faces) == 0:
                continue

        cam_nz = normals @ fwd
        if is_clipped and alpha >= 0.99:
            # Show interior wall backfaces dimly when a solid is sliced open
            vis_mask = np.abs(cam_nz) > 1e-4
            vis_faces = faces[vis_mask]
            vis_normals = normals[vis_mask]
            vis_rgb = face_rgb[vis_mask]
            back_facing = cam_nz[vis_mask] < 0.0
            shaded_normals = np.where(back_facing[:, None], -vis_normals, vis_normals)
        else:
            vis_mask = cam_nz > 1e-4
            vis_faces = faces[vis_mask]
            shaded_normals = normals[vis_mask]
            vis_rgb = face_rgb[vis_mask]
            back_facing = np.zeros(len(vis_faces), dtype=bool)

        if len(vis_faces) == 0:
            continue

        diff_key = np.clip(shaded_normals @ light_key, 0.0, 1.0)
        diff_fill = np.clip(shaded_normals @ light_fill, 0.0, 1.0)
        intensity = np.clip(0.24 + 0.64 * diff_key + 0.18 * diff_fill, 0.0, 1.0)
        shaded_rgb = np.clip(vis_rgb * (0.40 + 0.85 * intensity[:, None]), 0.0, 1.0)
        specular = np.power(diff_key, 10) * 0.20
        shaded_rgb = np.clip(shaded_rgb + specular[:, None], 0.0, 1.0)

        if np.any(back_facing):
            shaded_rgb = np.where(back_facing[:, None], shaded_rgb * 0.72, shaded_rgb)

        if tint is not None:
            tint_rgb, weight = tint
            t_arr = np.asarray(tint_rgb, dtype=np.float64)[None, :]
            shaded_rgb = np.clip(shaded_rgb * (1.0 - weight) + t_arr * weight, 0.0, 1.0)

        alpha_col = np.full((len(vis_faces), 1), float(alpha), dtype=np.float64)
        rgba = np.hstack([shaded_rgb, alpha_col])
        # Avoid internal triangle seam lines on translucent X-ray shells
        edge_alpha = np.full((len(vis_faces), 1), 0.0 if alpha < 0.99 else 1.0)
        edge_rgba = np.hstack([shaded_rgb, edge_alpha])

        u = verts @ right
        v = verts @ up
        depth = verts @ fwd

        polys = np.stack([u[vis_faces], v[vis_faces]], axis=-1)
        tri_depth = depth[vis_faces].mean(axis=1)

        poly_chunks.append(polys)
        rgba_chunks.append(rgba)
        edge_chunks.append(edge_rgba)
        depth_chunks.append(tri_depth)

    if poly_chunks:
        all_polys = np.concatenate(poly_chunks, axis=0)
        all_rgba = np.concatenate(rgba_chunks, axis=0)
        all_edge = np.concatenate(edge_chunks, axis=0)
        all_depth = np.concatenate(depth_chunks, axis=0)
        order = np.argsort(all_depth)
        ax.add_collection(
            PolyCollection(
                all_polys[order],
                facecolors=all_rgba[order],
                edgecolors=all_edge[order],
                linewidths=0.45,
                antialiased=True,
                zorder=5,
            )
        )

    # Section-plane visual sheet & glowing cut contour edges
    if fstate.cut_plane is not None:
        cut_origin, _ = fstate.cut_plane
        y_c = float(cut_origin[1])
        pad_x = max(4.0, 0.12 * float(bmax[0] - bmin[0]))
        pad_z = max(4.0, 0.12 * float(bmax[2] - bmin[2]))
        plane_corners = np.array(
            [
                [bmin[0] - pad_x, y_c, bmin[2] - pad_z * 0.3],
                [bmax[0] + pad_x, y_c, bmin[2] - pad_z * 0.3],
                [bmax[0] + pad_x, y_c, bmax[2] + pad_z],
                [bmin[0] - pad_x, y_c, bmax[2] + pad_z],
            ],
            dtype=np.float64,
        )
        p_2d = np.stack([plane_corners @ right, plane_corners @ up], axis=-1)
        ax.add_collection(
            PolyCollection(
                [p_2d],
                facecolors=[(0.22, 0.74, 0.97, 0.10)],
                edgecolors=[_CUT_HEX],
                linewidths=1.2,
                linestyles="--",
                zorder=8,
            )
        )
        if cut_seg_chunks:
            segs_3d = np.vstack(cut_seg_chunks)
            seg_2d = np.stack([segs_3d @ right, segs_3d @ up], axis=-1)
            ax.add_collection(
                LineCollection(seg_2d, colors=_CUT_HEX, linewidths=1.8, alpha=0.95, zorder=9)
            )

    # 3D Cable Spline Overlays
    if fstate.show_cables and report.cable_routes:
        for route in report.cable_routes:
            if len(route.waypoints_3d) < 2:
                continue
            pts = np.asarray(route.waypoints_3d, dtype=np.float64)
            pts = _trim_polyline(pts, fstate.cable_draw_fraction)
            if len(pts) < 2:
                continue
            cu = pts @ right
            cv = pts @ up
            col_hex = STATUS_HEX[route.status]
            ax.plot(
                cu,
                cv,
                color="#0f172a",
                linewidth=5.2,
                solid_capstyle="round",
                solid_joinstyle="round",
                alpha=0.7,
                zorder=11,
            )
            ax.plot(
                cu,
                cv,
                color=col_hex,
                linewidth=3.2,
                solid_capstyle="round",
                solid_joinstyle="round",
                zorder=12,
            )
            ax.scatter(
                [cu[0], cu[-1]],
                [cv[0], cv[-1]],
                s=34,
                c=col_hex,
                edgecolors="#0f172a",
                linewidths=1.2,
                zorder=13,
            )

    # 3D Event Marker Ring (Clash / Detent / Seated)
    if fstate.callout is not None and fstate.callout[2] is not None:
        _, badge_rgb, anchor_3d = fstate.callout
        au = float(anchor_3d @ right)
        av = float(anchor_3d @ up)
        col_norm = (badge_rgb[0] / 255.0, badge_rgb[1] / 255.0, badge_rgb[2] / 255.0)
        ax.scatter(
            [au],
            [av],
            s=360,
            facecolors="none",
            edgecolors=[col_norm],
            linewidths=2.4,
            alpha=0.9,
            zorder=14,
        )
        ax.scatter(
            [au],
            [av],
            s=110,
            facecolors=[(*col_norm, 0.35)],
            edgecolors=[col_norm],
            linewidths=1.5,
            zorder=14,
        )

    canvas.draw()
    rgba_buf = np.asarray(canvas.buffer_rgba())
    rgb = rgba_buf[:, :, :3].copy()

    if rgb.shape[1] != width or rgb.shape[0] != height:
        resized = Image.fromarray(rgb, mode="RGB").resize((width, height), Image.Resampling.LANCZOS)
        rgb = np.asarray(resized, dtype=np.uint8)

    return _draw_hud_overlay(rgb, spec, report, fstate, fonts)


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------


def render_assembly_video(
    spec: AssemblySpec,
    report: SimulationReport,
    out_dir: Path | str = Path("renders"),
    *,
    fmt: str = "mp4",
    fps: int = 12,
    resolution: tuple[int, int] = (800, 600),
) -> Path:
    """Render an animated assembly, cutaway, cable, and actuation video to MP4 or GIF.

    Args:
        spec: Declarative `AssemblySpec` defining parts, hardware, insertion paths,
            and actuation checks.
        report: `SimulationReport` containing check statuses, trajectories, and
            routed 3D cable waypoints.
        out_dir: Directory where `{spec.name}_assembly_sim.{fmt}` will be written.
        fmt: Output format, `"mp4"` or `"gif"` (case-insensitive).
        fps: Frames per second for the output animation (`>= 1`).
        resolution: Output `(width, height)` pixel dimensions.

    Returns:
        Path to the rendered MP4 or GIF file.
    """
    fmt_clean = fmt.strip().lower()
    if fmt_clean not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported video format {fmt!r}. Expected one of {sorted(SUPPORTED_FORMATS)}."
        )
    if fps < 1:
        raise ValueError(f"fps must be >= 1 (got {fps}).")
    width, height = int(resolution[0]), int(resolution[1])
    if width < 64 or height < 64:
        raise ValueError(f"resolution must be at least (64, 64), got {(width, height)}.")
    if fmt_clean == "mp4" and (width % 2 != 0 or height % 2 != 0):
        raise ValueError(
            f"MP4 (yuv420p) requires even width and height, got {(width, height)}."
        )

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    target_file = out_path / f"{spec.name}_assembly_sim.{fmt_clean}"

    bodies, tool_bodies = _prepare_assembly_bodies(spec)
    storyboard = _build_storyboard(spec, report, bodies, tool_bodies, fps=fps)
    world_bounds = _compute_global_bounds(bodies, tool_bodies, storyboard, report.cable_routes)

    # Pre-load scalable HUD fonts once
    title_sz = max(12, int(round(height * 0.028)))
    sub_sz = max(10, int(round(height * 0.020)))
    pill_sz = max(10, int(round(height * 0.019)))
    badge_sz = max(11, int(round(height * 0.022)))
    fonts = {
        "title": _load_font(title_sz, bold=True),
        "sub": _load_font(sub_sz, bold=False),
        "pill": _load_font(pill_sz, bold=True),
        "badge": _load_font(badge_sz, bold=True),
    }

    dpi = 100.0
    fig = Figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor=_BG_HEX)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_axes([0.0, 0.015, 1.0, 0.87])

    rendered_frames = [
        _render_single_frame(
            fig=fig,
            ax=ax,
            canvas=canvas,
            bodies=bodies,
            tool_bodies=tool_bodies,
            fstate=fstate,
            report=report,
            world_bounds=world_bounds,
            spec=spec,
            resolution=(width, height),
            fonts=fonts,
        )
        for fstate in storyboard
    ]

    if fmt_clean == "mp4":
        with imageio.get_writer(
            target_file,
            format="FFMPEG",
            mode="I",
            fps=fps,
            codec="libx264",
            pixelformat="yuv420p",
            macro_block_size=1,
            quality=8,
        ) as writer:
            for frame in rendered_frames:
                writer.append_data(frame)
    else:
        duration_ms = max(20, int(round(1000.0 / fps)))
        iio.imwrite(target_file, rendered_frames, duration=duration_ms, loop=0)

    return target_file
