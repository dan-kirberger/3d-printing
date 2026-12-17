"""Verified hardware mechanical & connector port registry for off-the-shelf electronics.

Loads the version-controlled `models/lib/vendor_parts.json` catalog into strongly typed,
immutable dataclasses and provides:
- `load_vendor_registry()` / `get_vendor_part()` for looking up verified PCB bounds,
  mounting holes, display viewports, actuation datums, and connector ports.
- `build_proxy_solid()` to synthesize lightweight, watertight `build123d` proxy geometry
  matching the PCB and component envelope (for fast offline tests & simulations when
  vendor `.step` files have not been downloaded yet).
- `compute_port_world_pose()` to transform a local connector port origin and exit vector
  into world coordinates under the same intrinsic XYZ Euler convention as
  `build123d.Location(part_location, part_rotation_deg)`.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().with_name("vendor_parts.json")

Vec2 = tuple[float, float]
Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class MountingHole:
    """PCB mounting hole center in part-local XY coordinates and nominal diameter (mm)."""

    x: float
    y: float
    diameter_mm: float


@dataclass(frozen=True)
class ViewportMeta:
    """Active optical display viewport rectangle in part-local coordinates (mm)."""

    center_xy: Vec2
    size_xy: Vec2
    z_top_mm: float


@dataclass(frozen=True)
class PortMeta:
    """Connector port mechanical datum and plug keep-out envelope (mm).

    Attributes:
        name: Logical port key on the board (e.g. ``"usb_c"``, ``"stemma_left"``).
        connector_type: Standardized connector type (e.g. ``"USB-C"``, ``"STEMMA_QT"``).
        origin: Port mating reference point ``(x, y, z)`` in part-local coordinates.
        exit_dir: Unit 3D vector ``(dx, dy, dz)`` pointing outward along cable/plug insertion.
        plug_keepout_box: Positive ``(width_mm, height_mm, depth_mm)`` clearance box where
            ``depth_mm`` extends along ``exit_dir``.
    """

    name: str
    connector_type: str
    origin: Vec3
    exit_dir: Vec3
    plug_keepout_box: Vec3


@dataclass(frozen=True)
class VendorPartMeta:
    """Verified mechanical, mounting, and connector metadata for a vendor electronics board."""

    id: str
    name: str
    vendor: str
    product_url: str
    step_url: str
    step_sha256: str | None
    pcb_size_mm: Vec3
    total_height_mm: float
    origin_convention: str
    mounting_holes: tuple[MountingHole, ...]
    viewport: ViewportMeta | None
    actuation_datums: dict[str, Any] | None
    ports: dict[str, PortMeta]


def _as_vec2(raw: Any, field_name: str) -> Vec2:
    if not isinstance(raw, list) or len(raw) != 2:
        raise ValueError(f"Expected 2-element list for '{field_name}', got: {raw!r}")
    return (float(raw[0]), float(raw[1]))


def _as_vec3(raw: Any, field_name: str) -> Vec3:
    if not isinstance(raw, list) or len(raw) != 3:
        raise ValueError(f"Expected 3-element list for '{field_name}', got: {raw!r}")
    return (float(raw[0]), float(raw[1]), float(raw[2]))


def _parse_part(raw: dict[str, Any]) -> VendorPartMeta:
    part_id = str(raw["id"])
    mounting_holes = tuple(
        MountingHole(
            x=float(h["x"]),
            y=float(h["y"]),
            diameter_mm=float(h["diameter_mm"]),
        )
        for h in raw.get("mounting_holes", [])
    )

    raw_viewport = raw.get("viewport")
    viewport: ViewportMeta | None = None
    if raw_viewport is not None:
        viewport = ViewportMeta(
            center_xy=_as_vec2(raw_viewport["center_xy"], f"{part_id}.viewport.center_xy"),
            size_xy=_as_vec2(raw_viewport["size_xy"], f"{part_id}.viewport.size_xy"),
            z_top_mm=float(raw_viewport["z_top_mm"]),
        )

    ports: dict[str, PortMeta] = {}
    for port_name, raw_port in raw.get("ports", {}).items():
        ports[str(port_name)] = PortMeta(
            name=str(port_name),
            connector_type=str(raw_port["connector_type"]),
            origin=_as_vec3(raw_port["origin"], f"{part_id}.ports.{port_name}.origin"),
            exit_dir=_as_vec3(raw_port["exit_dir"], f"{part_id}.ports.{port_name}.exit_dir"),
            plug_keepout_box=_as_vec3(
                raw_port["plug_keepout_box"], f"{part_id}.ports.{port_name}.plug_keepout_box"
            ),
        )

    raw_sha = raw.get("step_sha256")
    step_sha256 = str(raw_sha).lower() if raw_sha is not None else None

    raw_actuation = raw.get("actuation_datums")
    actuation_datums = dict(raw_actuation) if raw_actuation is not None else None

    return VendorPartMeta(
        id=part_id,
        name=str(raw["name"]),
        vendor=str(raw["vendor"]),
        product_url=str(raw["product_url"]),
        step_url=str(raw.get("step_url") or ""),  # Empty when the vendor publishes no CAD
        step_sha256=step_sha256,
        pcb_size_mm=_as_vec3(raw["pcb_size_mm"], f"{part_id}.pcb_size_mm"),
        total_height_mm=float(raw["total_height_mm"]),
        origin_convention=str(raw["origin_convention"]),
        mounting_holes=mounting_holes,
        viewport=viewport,
        actuation_datums=actuation_datums,
        ports=ports,
    )


def load_vendor_registry(path: Path | None = None) -> dict[str, VendorPartMeta]:
    """Load the verified vendor hardware registry from JSON.

    Args:
        path: Optional override path to a registry JSON file. Defaults to
            ``models/lib/vendor_parts.json``.

    Returns:
        Dictionary mapping ``part_id`` strings to immutable :class:`VendorPartMeta` records.
    """
    registry_path = DEFAULT_REGISTRY_PATH if path is None else Path(path)
    payload = json.loads(registry_path.read_text(encoding="utf-8"))
    parts_raw = payload.get("parts")
    if not isinstance(parts_raw, list):
        raise ValueError(f"Registry at {registry_path} must contain a top-level 'parts' list.")

    registry: dict[str, VendorPartMeta] = {}
    for entry in parts_raw:
        meta = _parse_part(entry)
        if meta.id in registry:
            raise ValueError(f"Duplicate part id '{meta.id}' in {registry_path}")
        registry[meta.id] = meta
    return registry


def get_vendor_part(part_id: str, path: Path | None = None) -> VendorPartMeta:
    """Return metadata for a single registered vendor part ID."""
    registry = load_vendor_registry(path)
    if part_id not in registry:
        known = ", ".join(sorted(registry))
        raise KeyError(f"Unknown vendor part '{part_id}'. Registered parts: {known}")
    return registry[part_id]


def _rotate_xyz_intrinsic(vec: Vec3, rotation_deg: Vec3) -> Vec3:
    """Rotate a 3D vector using intrinsic XYZ Euler angles (Rx @ Ry @ Rz).

    Matches ``build123d.Location(position, (rx, ry, rz))`` exactly so port transforms
    remain consistent with placed CAD solids.
    """
    rx, ry, rz = (math.radians(a) for a in rotation_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    x, y, z = vec
    # Rz
    x, y = cz * x - sz * y, sz * x + cz * y
    # Ry
    x, z = cy * x + sy * z, -sy * x + cy * z
    # Rx
    y, z = cx * y - sx * z, sx * y + cx * z
    return (x, y, z)


def compute_port_world_pose(
    port: PortMeta,
    part_location: Vec3 = (0.0, 0.0, 0.0),
    part_rotation_deg: Vec3 = (0.0, 0.0, 0.0),
) -> tuple[Vec3, Vec3]:
    """Transform a port's local origin and exit vector into world coordinates.

    Args:
        port: Connector port metadata in part-local coordinates.
        part_location: World ``(x, y, z)`` translation of the part origin (mm).
        part_rotation_deg: World ``(rx, ry, rz)`` Euler rotation in degrees matching
            ``build123d.Location(part_location, part_rotation_deg)``.

    Returns:
        Tuple ``(world_origin, world_exit_dir)`` where ``world_exit_dir`` is normalized
        to unit length.
    """
    rot_origin = _rotate_xyz_intrinsic(port.origin, part_rotation_deg)
    world_origin: Vec3 = (
        part_location[0] + rot_origin[0],
        part_location[1] + rot_origin[1],
        part_location[2] + rot_origin[2],
    )

    rot_dir = _rotate_xyz_intrinsic(port.exit_dir, part_rotation_deg)
    mag = math.sqrt(rot_dir[0] ** 2 + rot_dir[1] ** 2 + rot_dir[2] ** 2)
    if mag <= 0.0:
        raise ValueError(f"Port '{port.name}' has zero-length exit_dir: {port.exit_dir!r}")
    world_exit_dir: Vec3 = (rot_dir[0] / mag, rot_dir[1] / mag, rot_dir[2] / mag)

    return world_origin, world_exit_dir


def build_proxy_solid(part_id: str, path: Path | None = None) -> Any:
    """Build a clean, watertight `build123d.Part` proxy matching the part envelope.

    The proxy obeys ``origin_convention == "pcb_center_bottom_z0"``:
    - Centered in XY around ``(0, 0)`` with exact PCB footprint ``pcb_size_mm[0] x pcb_size_mm[1]``.
    - PCB bottom face seated flat on ``Z = 0`` with thickness ``pcb_size_mm[2]``.
    - Component envelope fused cleanly on top up to ``Z = total_height_mm`` (with an
      inset footprint so the PCB outer silhouette remains exact and manifold).
    """
    from build123d import Align, Box, BuildPart, Cylinder, Locations

    meta = get_vendor_part(part_id, path=path)
    pcb_x, pcb_y, pcb_z = meta.pcb_size_mm
    extra_h = max(0.0, meta.total_height_mm - pcb_z)

    with BuildPart() as proxy:
        # Base PCB slab centered in XY, resting flat on Z = 0
        Box(pcb_x, pcb_y, pcb_z, align=(Align.CENTER, Align.CENTER, Align.MIN))

        # Fused component envelope above the PCB (slightly inset inside PCB edges)
        if extra_h > 0.05:
            inset = min(1.5, pcb_x * 0.1, pcb_y * 0.1)
            comp_x = max(2.0, pcb_x - 2.0 * inset)
            comp_y = max(2.0, pcb_y - 2.0 * inset)

            if (
                meta.actuation_datums
                and meta.actuation_datums.get("type") == "pec11_rotary_encoder"
            ):
                body_h = min(float(meta.actuation_datums.get("body_height_mm", 6.5)), extra_h)
                bushing_d = float(meta.actuation_datums.get("bushing_diameter_mm", 7.0))
                bushing_h = float(meta.actuation_datums.get("bushing_height_mm", 7.0))
                shaft_d = float(meta.actuation_datums.get("shaft_diameter_mm", 6.0))
                cx, cy = meta.actuation_datums.get("center_xy", [0.0, 0.0])

                with Locations((float(cx), float(cy), pcb_z)):
                    Box(
                        min(12.5, comp_x),
                        min(13.5, comp_y),
                        body_h,
                        align=(Align.CENTER, Align.CENTER, Align.MIN),
                    )
                rem_after_body = max(0.0, extra_h - body_h)
                actual_bushing_h = min(bushing_h, rem_after_body)
                if actual_bushing_h > 0.05:
                    with Locations((float(cx), float(cy), pcb_z + body_h)):
                        Cylinder(
                            radius=bushing_d / 2.0,
                            height=actual_bushing_h,
                            align=(Align.CENTER, Align.CENTER, Align.MIN),
                        )
                rem_shaft_h = max(0.0, rem_after_body - actual_bushing_h)
                if rem_shaft_h > 0.05:
                    with Locations((float(cx), float(cy), pcb_z + body_h + actual_bushing_h)):
                        Cylinder(
                            radius=shaft_d / 2.0,
                            height=rem_shaft_h,
                            align=(Align.CENTER, Align.CENTER, Align.MIN),
                        )
            else:
                with Locations((0.0, 0.0, pcb_z)):
                    Box(comp_x, comp_y, extra_h, align=(Align.CENTER, Align.CENTER, Align.MIN))

    return proxy.part
