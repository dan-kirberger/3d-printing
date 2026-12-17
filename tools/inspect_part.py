"""Export, inspect, and render build123d models or 3D meshes for the Bambu Lab X2D.

Usage:
    uv run python tools/inspect_part.py models/my_part.py
    uv run python tools/inspect_part.py exports/my_part.step
    uv run python tools/inspect_part.py exports/my_part.stl --no-render
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

# Keep Matplotlib font cache inside workspace so sandboxed runs are fast & warning-free
_MPL_CACHE = Path(__file__).resolve().parent.parent / ".cache" / "matplotlib"
_MPL_CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_CACHE))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402

# Bambu Lab X2D hardware limits (mm)
X2D_SINGLE_NOZZLE_MM = (256.0, 256.0, 260.0)
X2D_DUAL_NOZZLE_MM = (235.5, 256.0, 256.0)

# Material densities (g/cm^3)
FILAMENT_DENSITIES = {
    "PLA": 1.24,
    "PETG": 1.27,
    "ABS/ASA": 1.05,
}


def _load_python_model(script_path: Path) -> Any:
    """Import a build123d model script and return its top-level Shape/Part/Compound."""
    repo_root = str(Path(__file__).resolve().parent.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load Python module from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[script_path.stem] = module
    spec.loader.exec_module(module)

    if hasattr(module, "build") and callable(module.build):
        return module.build()
    for attr in ("part", "model", "assembly", "result"):
        if hasattr(module, attr):
            return getattr(module, attr)
    raise RuntimeError(
        f"{script_path} must define a build() function or a part/model/assembly/result variable."
    )


def _export_build123d_shape(
    shape: Any, name: str, exports_dir: Path, export_3mf: bool = True
) -> dict[str, Path]:
    """Export a build123d object to STEP, STL, and optionally 3MF."""
    from build123d import Mesher, export_step, export_stl

    exports_dir.mkdir(parents=True, exist_ok=True)
    step_path = exports_dir / f"{name}.step"
    stl_path = exports_dir / f"{name}.stl"

    export_step(shape, str(step_path))
    export_stl(shape, str(stl_path), tolerance=0.05, angular_tolerance=0.1)

    outputs: dict[str, Path] = {"step": step_path, "stl": stl_path}

    if export_3mf:
        threemf_path = exports_dir / f"{name}.3mf"
        mesher = Mesher()
        mesher.add_shape(shape, linear_deflection=0.05, angular_deflection=0.1)
        mesher.write(str(threemf_path))
        outputs["3mf"] = threemf_path

    return outputs


def shape_to_trimesh(
    shape: Any,
    tolerance: float = 0.05,
    angular_tolerance: float = 0.1,
) -> trimesh.Trimesh:
    """Convert a build123d Shape/Part/Compound into a trimesh without writing persistent exports.

    For multi-body Compounds (e.g. X2D dual-nozzle parts with separate color bodies),
    each child is meshed independently so touching seams do not get falsely welded
    into non-manifold edges, and per-face RGB colors are preserved in
    `mesh.metadata['face_base_rgb']`.
    """
    import tempfile
    from build123d import Compound, export_stl

    children = (
        list(shape.children)
        if isinstance(shape, Compound) and len(shape.children) > 1
        else None
    )
    with tempfile.TemporaryDirectory() as td:
        if children:
            sub_meshes: list[trimesh.Trimesh] = []
            face_rgb_chunks: list[np.ndarray] = []
            all_watertight = True
            all_winding = True
            for idx, child in enumerate(children):
                tmp_stl = Path(td) / f"child_{idx}.stl"
                export_stl(child, str(tmp_stl), tolerance=tolerance, angular_tolerance=angular_tolerance)
                cm = trimesh.load(tmp_stl, force="mesh")
                if isinstance(cm, trimesh.Scene):
                    cm = trimesh.util.concatenate(
                        [g for g in cm.geometry.values() if isinstance(g, trimesh.Trimesh)]
                    )
                all_watertight = all_watertight and bool(cm.is_watertight)
                all_winding = all_winding and bool(cm.is_winding_consistent)
                sub_meshes.append(cm)

                c_rgb = np.array([0.24, 0.72, 0.56], dtype=float)
                if getattr(child, "color", None) is not None:
                    col = tuple(child.color)
                    c_rgb = np.array([float(col[0]), float(col[1]), float(col[2])], dtype=float)
                face_rgb_chunks.append(np.tile(c_rgb, (len(cm.faces), 1)))

            mesh = trimesh.util.concatenate(sub_meshes)
            mesh.metadata["multi_body_watertight"] = all_watertight
            mesh.metadata["multi_body_winding"] = all_winding
            mesh.metadata["multi_body_count"] = len(children)
            mesh.metadata["face_base_rgb"] = np.vstack(face_rgb_chunks)
            return mesh

        tmp_stl = Path(td) / "part.stl"
        export_stl(shape, str(tmp_stl), tolerance=tolerance, angular_tolerance=angular_tolerance)
        loaded = trimesh.load(tmp_stl, force="mesh")
        if isinstance(loaded, trimesh.Scene):
            meshes = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
            if not meshes:
                raise RuntimeError("No mesh geometry found after STL tessellation")
            return trimesh.util.concatenate(meshes)
        return loaded


def _load_mesh_from_file(path: Path, exports_dir: Path) -> tuple[trimesh.Trimesh, dict[str, Path]]:
    """Load a trimesh from .py, .step/.stp, .stl, or .3mf.

    For multi-body build123d Compounds (e.g. X2D dual-nozzle parts with separate
    color bodies), each child is meshed independently so touching seams do not
    get falsely welded into non-manifold edges, and per-face RGB colors are
    preserved in `mesh.metadata['face_base_rgb']` for multi-color rendering.
    """
    suffix = path.suffix.lower()
    outputs: dict[str, Path] = {}

    if suffix == ".py":
        from build123d import Compound

        shape = _load_python_model(path)
        outputs = _export_build123d_shape(shape, path.stem, exports_dir)

        if isinstance(shape, Compound) and len(shape.children) > 1:
            return shape_to_trimesh(shape), outputs

        loaded = trimesh.load(outputs["stl"], force="mesh")
    elif suffix in {".step", ".stp"}:
        from build123d import export_stl, import_step

        shape = import_step(str(path))
        exports_dir.mkdir(parents=True, exist_ok=True)
        stl_path = exports_dir / f"{path.stem}.stl"
        export_stl(shape, str(stl_path), tolerance=0.05, angular_tolerance=0.1)
        outputs = {"step": path, "stl": stl_path}
        loaded = trimesh.load(stl_path, force="mesh")
    else:
        outputs = {suffix.lstrip("."): path}
        loaded = trimesh.load(path, force="mesh")

    if isinstance(loaded, trimesh.Scene):
        meshes = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
        if not meshes:
            raise RuntimeError(f"No mesh geometry found in {path}")
        mesh = trimesh.util.concatenate(meshes)
    elif isinstance(loaded, trimesh.Trimesh):
        mesh = loaded
    else:
        raise RuntimeError(f"Unsupported geometry loaded from {path}: {type(loaded)}")

    return mesh, outputs


def analyze_mesh(mesh: trimesh.Trimesh) -> dict[str, Any]:
    """Compute printability metrics tailored to the Bambu Lab X2D."""
    bounds = mesh.bounds
    extents = mesh.extents  # (X, Y, Z)
    min_z = float(bounds[0][2])

    # Check both orientations in XY (0 deg and 90 deg rotation on bed)
    def fits_volume(limit: tuple[float, float, float]) -> bool:
        lx, ly, lz = limit
        if float(extents[2]) > lz:
            return False
        return bool(
            (float(extents[0]) <= lx and float(extents[1]) <= ly)
            or (float(extents[1]) <= lx and float(extents[0]) <= ly)
        )

    fits_single = fits_volume(X2D_SINGLE_NOZZLE_MM)
    fits_dual = fits_volume(X2D_DUAL_NOZZLE_MM)

    # Disconnected shell count (avoid trimesh repair->networkx dependency on multi-body meshes)
    try:
        bodies = mesh.split(only_watertight=False, repair=False)
        body_count = len(bodies)
    except Exception:
        body_count = 1

    is_watertight = bool(mesh.metadata.get("multi_body_watertight", mesh.is_watertight))
    is_winding = bool(mesh.metadata.get("multi_body_winding", mesh.is_winding_consistent))
    if "multi_body_count" in mesh.metadata:
        body_count = int(mesh.metadata["multi_body_count"])

    # Volume & filament weight estimate (cm^3 -> g)
    volume_cm3 = abs(float(mesh.volume)) / 1000.0 if is_watertight else 0.0
    # Typical functional print (3 walls + 15-20% gyroid) uses ~35% of solid volume
    est_pla_g_typical = round(volume_cm3 * FILAMENT_DENSITIES["PLA"] * 0.35, 1)
    est_pla_g_solid = round(volume_cm3 * FILAMENT_DENSITIES["PLA"], 1)

    # Bed contact area (triangles whose vertices lie within 0.15 mm of min_z and point down)
    tri_z_max = mesh.triangles[:, :, 2].max(axis=1)
    face_normals = mesh.face_normals
    face_areas = mesh.area_faces
    total_area = float(face_areas.sum()) if len(face_areas) else 0.0

    bed_mask = (tri_z_max <= min_z + 0.15) & (face_normals[:, 2] < -0.95)
    bed_contact_mm2 = float(face_areas[bed_mask].sum())

    # Overhang analysis: faces above bed (z > min_z + 0.4) steeper than 45 deg overhang
    # Downward normal z < -sin(45 deg) = -0.7071 corresponds to >45 deg overhang from vertical
    tri_z_min = mesh.triangles[:, :, 2].min(axis=1)
    overhang_mask = (tri_z_min > min_z + 0.4) & (face_normals[:, 2] < -math.sin(math.radians(45)))
    severe_overhang_mask = (tri_z_min > min_z + 0.4) & (
        face_normals[:, 2] < -math.sin(math.radians(60))
    )
    overhang_mm2 = float(face_areas[overhang_mask].sum())
    severe_overhang_mm2 = float(face_areas[severe_overhang_mask].sum())
    overhang_pct = round((overhang_mm2 / total_area * 100.0) if total_area > 0 else 0.0, 2)

    warnings: list[str] = []
    if not is_watertight:
        warnings.append("Mesh is NOT watertight/manifold — check boolean operations or open shells.")
    if not is_winding:
        warnings.append("Mesh face winding is inconsistent — check normals before slicing.")
    if not fits_single:
        warnings.append(
            f"Exceeds X2D single-nozzle build volume ({X2D_SINGLE_NOZZLE_MM[0]}x{X2D_SINGLE_NOZZLE_MM[1]}x{X2D_SINGLE_NOZZLE_MM[2]} mm)."
        )
    elif not fits_dual:
        warnings.append(
            f"Fits single-nozzle volume, but exceeds X2D dual-nozzle volume ({X2D_DUAL_NOZZLE_MM[0]}x{X2D_DUAL_NOZZLE_MM[1]}x{X2D_DUAL_NOZZLE_MM[2]} mm)."
        )
    if bed_contact_mm2 < 25.0:
        warnings.append(
            f"Very small bed contact area ({bed_contact_mm2:.1f} mm^2) — consider re-orienting flat or adding a brim."
        )
    if severe_overhang_mm2 > 20.0:
        warnings.append(
            f"Significant steep overhangs (>60 deg: {severe_overhang_mm2:.1f} mm^2) — consider chamfering, re-orienting, or using X2D dual-nozzle support interface."
        )

    return {
        "extents_mm": {
            "x": round(float(extents[0]), 2),
            "y": round(float(extents[1]), 2),
            "z": round(float(extents[2]), 2),
        },
        "bounds_mm": {
            "min": [round(float(v), 2) for v in bounds[0]],
            "max": [round(float(v), 2) for v in bounds[1]],
        },
        "fits_x2d_single_nozzle": fits_single,
        "fits_x2d_dual_nozzle": fits_dual,
        "is_watertight": is_watertight,
        "is_winding_consistent": is_winding,
        "body_count": body_count,
        "triangle_count": int(len(mesh.faces)),
        "volume_cm3": round(volume_cm3, 2),
        "est_pla_grams_typical": est_pla_g_typical,
        "est_pla_grams_solid": est_pla_g_solid,
        "bed_contact_mm2": round(bed_contact_mm2, 1),
        "overhang_45deg_mm2": round(overhang_mm2, 1),
        "overhang_60deg_mm2": round(severe_overhang_mm2, 1),
        "overhang_45deg_pct": overhang_pct,
        "warnings": warnings,
    }


def _camera_basis(eye_dir: np.ndarray, up_hint: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build orthonormal (right, up, forward_towards_eye) basis vectors."""
    fwd = eye_dir / np.linalg.norm(eye_dir)
    if abs(np.dot(fwd, up_hint)) > 0.99:
        up_hint = np.array([0.0, 1.0, 0.0])
    right = np.cross(up_hint, fwd)
    right /= np.linalg.norm(right)
    up = np.cross(fwd, right)
    up /= np.linalg.norm(up)
    return right, up, fwd


def _render_view(
    ax: plt.Axes,
    verts: np.ndarray,
    faces: np.ndarray,
    face_normals: np.ndarray,
    sharp_edge_pts: np.ndarray,
    eye_dir: np.ndarray,
    up_hint: np.ndarray,
    title: str,
    axis_labels: tuple[str, str] | None = None,
    face_base_rgb: np.ndarray | None = None,
) -> None:
    """Render an orthographic shaded view with feature-edge overlay."""
    right, up, fwd = _camera_basis(eye_dir, up_hint)

    # Project vertices to camera space (u, v, depth_towards_eye)
    u = verts @ right
    v = verts @ up
    depth = verts @ fwd

    # Backface cull in camera space
    cam_nz = face_normals @ fwd
    visible = cam_nz > 1e-4

    vis_faces = faces[visible]
    vis_normals = face_normals[visible]

    # Studio two-light directional shading in camera coordinates
    light_key = right * 0.45 + up * 0.55 + fwd * 0.70
    light_key /= np.linalg.norm(light_key)
    light_fill = -right * 0.60 - up * 0.25 + fwd * 0.45
    light_fill /= np.linalg.norm(light_fill)

    diff_key = np.clip(vis_normals @ light_key, 0.0, 1.0)
    diff_fill = np.clip(vis_normals @ light_fill, 0.0, 1.0)
    intensity = np.clip(0.24 + 0.64 * diff_key + 0.18 * diff_fill, 0.0, 1.0)

    # Use per-body CAD colors when available, else default Bambu-inspired teal/slate shading
    if face_base_rgb is not None and len(face_base_rgb) == len(faces):
        base_rgb = face_base_rgb[visible]
        face_colors = np.clip(base_rgb * (0.40 + 0.85 * intensity[:, None]), 0.0, 1.0)
    else:
        base_rgb = np.array([0.24, 0.72, 0.56])
        face_colors = np.clip(base_rgb[None, :] * (0.35 + 0.85 * intensity[:, None]), 0.0, 1.0)
    # Add slight cool highlight on bright faces
    spec = np.power(diff_key, 10) * 0.22
    face_colors = np.clip(face_colors + spec[:, None], 0.0, 1.0)

    # Painter's depth sort (back-to-front)
    tri_depth = depth[vis_faces].mean(axis=1)
    order = np.argsort(tri_depth)

    vis_faces = vis_faces[order]
    face_colors = face_colors[order]

    polys = np.stack([u[vis_faces], v[vis_faces]], axis=-1)
    collection = PolyCollection(
        polys,
        facecolors=face_colors,
        edgecolors=face_colors,
        linewidths=0.65,
        antialiased=True,
    )
    ax.add_collection(collection)

    # Frame tightly with 12% margin
    u_min, u_max = float(u.min()), float(u.max())
    v_min, v_max = float(v.min()), float(v.max())
    span = max(u_max - u_min, v_max - v_min, 1.0)
    pad = span * 0.12
    u_mid = 0.5 * (u_min + u_max)
    v_mid = 0.5 * (v_min + v_max)

    ax.set_xlim(u_mid - span / 2 - pad, u_mid + span / 2 + pad)
    ax.set_ylim(v_mid - span / 2 - pad, v_mid + span / 2 + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.set_facecolor("#f7f9fb")
    ax.set_title(title, fontsize=10, fontweight="bold", color="#1b2430", pad=6)

    if axis_labels:
        ax.set_xlabel(f"{axis_labels[0]} (mm)", fontsize=8, color="#475569")
        ax.set_ylabel(f"{axis_labels[1]} (mm)", fontsize=8, color="#475569")
        ax.tick_params(labelsize=7, colors="#64748b")
        ax.grid(True, linestyle=":", linewidth=0.5, color="#cbd5e1", alpha=0.8)
    else:
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#cbd5e1")


def render_contact_sheet(mesh: trimesh.Trimesh, metrics: dict[str, Any], out_path: Path, name: str) -> Path:
    """Render a 6-view shaded orthographic & isometric engineering sheet."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Extract sharp feature edges before subdivision (>28 deg dihedral angle)
    sharp_edge_pts = np.empty((0, 2, 3), dtype=float)
    if len(mesh.face_adjacency_angles) > 0:
        sharp_mask = mesh.face_adjacency_angles > math.radians(28.0)
        sharp_edges = mesh.face_adjacency_edges[sharp_mask]
        if len(sharp_edges) > 0:
            sharp_edge_pts = mesh.vertices[sharp_edges]

    # Subdivide oversized triangles so painter's depth sorting stays clean
    max_extent = float(max(mesh.extents))
    max_edge = max(max_extent / 10.0, 2.0)
    verts, faces = mesh.vertices.copy(), mesh.faces.copy()
    face_base_rgb = mesh.metadata.get("face_base_rgb")
    if len(faces) < 12000 and face_base_rgb is None:
        try:
            verts, faces = trimesh.remesh.subdivide_to_size(
                verts, faces, max_edge=max_edge, max_iter=10
            )
        except ValueError:
            pass
    elif face_base_rgb is not None and len(faces) < 12000:
        try:
            verts, faces, orig_idx = trimesh.remesh.subdivide_to_size(
                verts, faces, max_edge=max_edge, max_iter=10, return_index=True
            )
            face_base_rgb = face_base_rgb[orig_idx]
        except ValueError:
            pass
    sub_mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    face_normals = sub_mesh.face_normals

    views = [
        ("Isometric (Front-Right)", np.array([1.0, -1.0, 0.8]), np.array([0.0, 0.0, 1.0]), None),
        ("Isometric (Back-Left)", np.array([-1.0, 1.0, 0.75]), np.array([0.0, 0.0, 1.0]), None),
        ("Top (+Z)", np.array([0.0, 0.0, 1.0]), np.array([0.0, 1.0, 0.0]), ("X", "Y")),
        ("Front (-Y)", np.array([0.0, -1.0, 0.0]), np.array([0.0, 0.0, 1.0]), ("X", "Z")),
        ("Right (+X)", np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), ("Y", "Z")),
        ("Bottom (-Z)", np.array([0.0, 0.0, -1.0]), np.array([0.0, 1.0, 0.0]), ("-X", "Y")),
    ]

    fig, axes = plt.subplots(2, 3, figsize=(13.5, 9.2), dpi=150)
    fig.patch.set_facecolor("#ffffff")

    for ax, (title, eye, up_hint, labels) in zip(axes.flat, views, strict=True):
        _render_view(
            ax, verts, faces, face_normals, sharp_edge_pts, eye, up_hint, title, labels, face_base_rgb
        )

    ext = metrics["extents_mm"]
    status = "WATERTIGHT" if metrics["is_watertight"] else "NON-MANIFOLD"
    x2d_fit = (
        "X2D Dual OK"
        if metrics["fits_x2d_dual_nozzle"]
        else ("X2D Single Only" if metrics["fits_x2d_single_nozzle"] else "EXCEEDS X2D BED")
    )
    suptitle = (
        f"{name}  |  {ext['x']} × {ext['y']} × {ext['z']} mm  |  "
        f"{status}  |  {x2d_fit}  |  "
        f"~{metrics['est_pla_grams_typical']}g PLA  |  "
        f"Overhangs >45°: {metrics['overhang_45deg_pct']}%"
    )
    fig.suptitle(suptitle, fontsize=11, fontweight="bold", color="#0f172a", y=0.98)
    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.95])
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export, analyze for Bambu X2D printability, and render a 6-view inspection PNG."
    )
    parser.add_argument("input", type=Path, help="Path to a build123d .py script, .step, .stl, or .3mf")
    parser.add_argument("--exports-dir", type=Path, default=Path("exports"))
    parser.add_argument("--renders-dir", type=Path, default=Path("renders"))
    parser.add_argument("--no-render", action="store_true", help="Skip generating the 6-view PNG")
    parser.add_argument("--json", action="store_true", help="Print metrics as JSON")
    args = parser.parse_args()

    input_path = args.input.resolve()
    if not input_path.exists():
        print(f"Error: File not found: {input_path}", file=sys.stderr)
        return 1

    mesh, outputs = _load_mesh_from_file(input_path, args.exports_dir)
    metrics = analyze_mesh(mesh)

    render_path: Path | None = None
    if not args.no_render:
        render_path = render_contact_sheet(
            mesh, metrics, args.renders_dir / f"{input_path.stem}_views.png", input_path.stem
        )

    payload = {
        "input": str(input_path),
        "exports": {k: str(v.resolve()) for k, v in outputs.items()},
        "render": str(render_path.resolve()) if render_path else None,
        "metrics": metrics,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        ext = metrics["extents_mm"]
        print(f"=== Inspection Report: {input_path.stem} ===")
        print(f"Dimensions : {ext['x']} x {ext['y']} x {ext['z']} mm")
        print(
            f"X2D Fit    : Single-Nozzle={'YES' if metrics['fits_x2d_single_nozzle'] else 'NO'} | "
            f"Dual-Nozzle={'YES' if metrics['fits_x2d_dual_nozzle'] else 'NO'}"
        )
        print(
            f"Mesh Check : Watertight={'YES' if metrics['is_watertight'] else 'NO'} | "
            f"Winding={'OK' if metrics['is_winding_consistent'] else 'BAD'} | "
            f"Bodies={metrics['body_count']} | Triangles={metrics['triangle_count']}"
        )
        print(
            f"Volume/Wt  : {metrics['volume_cm3']} cm^3 "
            f"(~{metrics['est_pla_grams_typical']}g typical PLA / {metrics['est_pla_grams_solid']}g solid)"
        )
        print(
            f"Bed / OvHg : Bed contact={metrics['bed_contact_mm2']} mm^2 | "
            f"Overhang >45 deg={metrics['overhang_45deg_mm2']} mm^2 ({metrics['overhang_45deg_pct']}%)"
        )
        for kind, out in outputs.items():
            print(f"Export {kind.upper():<4}: {out.resolve()}")
        if render_path:
            print(f"Render PNG : {render_path.resolve()}")
        if metrics["warnings"]:
            print("Warnings:")
            for w in metrics["warnings"]:
                print(f"  - {w}")
        else:
            print("Warnings   : None — ready for Bambu Studio!")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
