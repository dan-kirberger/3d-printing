"""Zero-FEA analytical cantilever snap-fit calculator & FDM layer-orientation validator.

Implements classical Euler-Bernoulli / BASF cantilever snap-fit beam equations for
rectangular and thickness-tapered printed retention clips, paired with an FDM
inter-layer delamination check that flags clips whose bending tension pulls across
Z layer lines rather than along continuous XY perimeters.

Units:
- Geometry (`beam_length_mm`, `root_thickness_mm`, `beam_width_mm`, `deflection_mm`): mm
- Angles (`ramp_angle_deg`, `return_angle_deg`): degrees
- Elastic modulus (`modulus_mpa`): MPa (= N/mm^2)
- Strain (`max_strain_pct`, `allowable_strain_pct`): percent (%)
- Forces (`deflection_force_n`, `insertion_force_n`, `retention_force_n`): Newtons (N)
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# Force-feel classification thresholds (insertion force in Newtons)
FORCE_FLIMSY_MAX_N: float = 2.0
FORCE_CRISP_MAX_N: float = 20.0
FORCE_STIFF_MAX_N: float = 35.0

# Bending-axis alignment with print Z-axis above which inter-layer delamination risk is flagged
Z_LAYER_ALIGNMENT_WARN_THRESHOLD: float = 0.5


@dataclass(frozen=True)
class MaterialPreset:
    """Mechanical properties for an FDM filament used in cantilever snap-fit clips."""

    name: str
    modulus_mpa: float
    allowable_strain_pct: float
    warn_strain_pct: float
    max_strain_pct: float
    friction_mu: float


MATERIALS: dict[str, MaterialPreset] = {
    "PLA": MaterialPreset(
        name="PLA",
        modulus_mpa=3200.0,
        allowable_strain_pct=1.75,
        warn_strain_pct=1.5,
        max_strain_pct=2.0,
        friction_mu=0.25,
    ),
    "PETG": MaterialPreset(
        name="PETG",
        modulus_mpa=2100.0,
        allowable_strain_pct=3.5,
        warn_strain_pct=3.0,
        max_strain_pct=4.0,
        friction_mu=0.30,
    ),
    "ABS": MaterialPreset(
        name="ABS",
        modulus_mpa=2200.0,
        allowable_strain_pct=3.0,
        warn_strain_pct=2.5,
        max_strain_pct=3.5,
        friction_mu=0.28,
    ),
    "ASA": MaterialPreset(
        name="ASA",
        modulus_mpa=2200.0,
        allowable_strain_pct=3.0,
        warn_strain_pct=2.5,
        max_strain_pct=3.5,
        friction_mu=0.28,
    ),
}


@dataclass(frozen=True)
class SnapFitResult:
    """Analytical cantilever snap-fit stress, force, and FDM orientation assessment."""

    material: str
    taper_factor_k: float
    max_strain_pct: float
    allowable_strain_pct: float
    strain_safety_factor: float
    deflection_force_n: float
    insertion_force_n: float
    retention_force_n: float
    force_rating: str
    z_layer_alignment: float
    z_layer_delamination_risk: bool
    status: str
    warnings: tuple[str, ...]
    errors: tuple[str, ...]

    def summary(self) -> str:
        """Return a concise single-line terminal summary of this snap-fit result."""
        ins = "LOCKED" if math.isinf(self.insertion_force_n) else f"{self.insertion_force_n:.1f}N"
        ret = "PERM" if math.isinf(self.retention_force_n) else f"{self.retention_force_n:.1f}N"
        z_flag = " Z-DELAM!" if self.z_layer_delamination_risk else ""
        return (
            f"[{self.status}] {self.material} "
            f"strain={self.max_strain_pct:.2f}% (SF={self.strain_safety_factor:.2f}) "
            f"P={self.deflection_force_n:.1f}N W_in={ins} ({self.force_rating}) "
            f"W_ret={ret} z_align={self.z_layer_alignment:.2f}{z_flag}"
        )


def get_material(material: str | MaterialPreset) -> MaterialPreset:
    """Resolve a material name (case-insensitive) or validate a `MaterialPreset`."""
    if isinstance(material, MaterialPreset):
        if not math.isfinite(material.modulus_mpa) or material.modulus_mpa <= 0.0:
            raise ValueError(f"modulus_mpa must be > 0, got {material.modulus_mpa}")
        if not math.isfinite(material.allowable_strain_pct) or material.allowable_strain_pct <= 0.0:
            raise ValueError(
                f"allowable_strain_pct must be > 0, got {material.allowable_strain_pct}"
            )
        if not math.isfinite(material.warn_strain_pct) or material.warn_strain_pct <= 0.0:
            raise ValueError(f"warn_strain_pct must be > 0, got {material.warn_strain_pct}")
        if (
            not math.isfinite(material.max_strain_pct)
            or material.max_strain_pct < material.warn_strain_pct
        ):
            raise ValueError(
                f"max_strain_pct ({material.max_strain_pct}) must be >= warn_strain_pct "
                f"({material.warn_strain_pct})"
            )
        if not math.isfinite(material.friction_mu) or material.friction_mu < 0.0:
            raise ValueError(f"friction_mu must be >= 0, got {material.friction_mu}")
        return material

    if not isinstance(material, str):
        raise TypeError(f"material must be str or MaterialPreset, got {type(material).__name__}")

    key = material.strip().upper()
    if key not in MATERIALS:
        supported = ", ".join(sorted(MATERIALS))
        raise ValueError(f"Unknown material {material!r}; supported presets: {supported}")
    return MATERIALS[key]


def taper_factor(taper_ratio: float) -> float:
    """Return the exact BASF/Euler-Bernoulli cantilever thickness-taper factor `K`.

    For a cantilever beam linearly tapered in thickness from `t_root` at the root
    to `t_tip = taper_ratio * t_root` at the free end (`0.25 <= taper_ratio <= 1.0`):

    - `taper_ratio = 1.0` (constant rectangular cross-section): `K = 1.0`
    - `taper_ratio = 0.5` (standard 2:1 thickness taper): `K ≈ 1.6355` (~1.64)

    Exact analytical integral of Euler-Bernoulli curvature along the beam:
        K(r) = 3 * (-ln(r) - 0.5 * (1 - r) * (3 - r)) / (1 - r)^3
    with a 4th-order Taylor expansion near `r = 1` to avoid floating-point cancellation.
    """
    if not math.isfinite(taper_ratio) or not (0.25 <= taper_ratio <= 1.0):
        raise ValueError(f"taper_ratio must be in [0.25, 1.0], got {taper_ratio}")

    a = 1.0 - taper_ratio
    if a < 1e-4:
        return 1.0 + 0.75 * a + 0.6 * (a**2) + 0.5 * (a**3) + (3.0 / 7.0) * (a**4)

    numerator = -math.log(taper_ratio) - 0.5 * a * (3.0 - taper_ratio)
    return 3.0 * numerator / (a**3)


def _unit_vec3(vec: Sequence[float], name: str) -> tuple[float, float, float]:
    """Validate and normalize a 3D vector."""
    if len(vec) != 3:
        raise ValueError(f"{name} must be a 3-element vector, got length {len(vec)}")
    x, y, z = float(vec[0]), float(vec[1]), float(vec[2])
    if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
        raise ValueError(f"{name} components must be finite, got {vec!r}")
    norm = math.sqrt(x * x + y * y + z * z)
    if norm <= 0.0:
        raise ValueError(f"{name} must be a non-zero vector, got {vec!r}")
    return (x / norm, y / norm, z / norm)


def _mating_force(deflection_force_n: float, angle_deg: float, friction_mu: float) -> tuple[float, bool]:
    """Compute mating/separation force `W = P * (mu + tan(a)) / (1 - mu * tan(a))`.

    Returns `(force_n, is_self_locking)`. When `angle_deg >= 90` or
    `1 - mu * tan(angle) <= 0`, the ramp self-locks and `(math.inf, True)` is returned.
    """
    if angle_deg >= 90.0:
        return (math.inf, True)
    tan_a = math.tan(math.radians(angle_deg))
    denom = 1.0 - friction_mu * tan_a
    if denom <= 0.0:
        return (math.inf, True)
    force_n = deflection_force_n * (friction_mu + tan_a) / denom
    return (force_n, False)


def _classify_force(insertion_force_n: float) -> str:
    """Classify snap-fit insertion force into a human-friendly tactile band."""
    if math.isinf(insertion_force_n) or insertion_force_n > FORCE_STIFF_MAX_N:
        return "excessive"
    if insertion_force_n > FORCE_CRISP_MAX_N:
        return "stiff"
    if insertion_force_n >= FORCE_FLIMSY_MAX_N:
        return "crisp_tactile"
    return "too_flimsy"


def analyze_cantilever_snap(
    *,
    beam_length_mm: float,
    root_thickness_mm: float,
    beam_width_mm: float,
    deflection_mm: float,
    ramp_angle_deg: float = 30.0,
    return_angle_deg: float = 45.0,
    taper_ratio: float = 1.0,
    material: str | MaterialPreset = "PLA",
    beam_axis: Sequence[float] = (1.0, 0.0, 0.0),
    deflection_axis: Sequence[float] | None = None,
    print_z_axis: Sequence[float] = (0.0, 0.0, 1.0),
) -> SnapFitResult:
    """Analyze a printed cantilever snap-fit beam for strain, mating forces, and FDM orientation.

    Args:
        beam_length_mm: Cantilever length `L` from root fillet to hook contact point (mm).
        root_thickness_mm: Beam thickness `t` at the root in the deflection plane (mm).
        beam_width_mm: Beam width `b` perpendicular to the deflection plane (mm).
        deflection_mm: Required tip deflection `delta` (undercut depth) during engagement (mm).
        ramp_angle_deg: Lead-in mating ramp angle `alpha` in degrees (`0 < alpha < 90`).
        return_angle_deg: Retention / release ramp angle in degrees (`0 < alpha_ret <= 90`;
            `90` or above self-lock angle yields `retention_force_n = math.inf`).
        taper_ratio: Tip-to-root thickness ratio `t_tip / t_root` in `[0.25, 1.0]`.
            `1.0` is a constant-thickness rectangular beam; `0.5` is a standard 2:1 taper.
        material: Filament preset name (`"PLA"`, `"PETG"`, `"ABS"`, `"ASA"`) or `MaterialPreset`.
        beam_axis: 3D direction vector along the cantilever length (direction of bending tension).
        deflection_axis: Optional 3D direction vector of tip deflection (validated if provided).
        print_z_axis: 3D build-plate normal / layer-stacking axis (default `(0, 0, 1)`).

    Returns:
        `SnapFitResult` with analytical metrics, tactile rating, delamination risk, and status.
    """
    if not math.isfinite(beam_length_mm) or beam_length_mm <= 0.0:
        raise ValueError(f"beam_length_mm must be > 0, got {beam_length_mm}")
    if not math.isfinite(root_thickness_mm) or root_thickness_mm <= 0.0:
        raise ValueError(f"root_thickness_mm must be > 0, got {root_thickness_mm}")
    if not math.isfinite(beam_width_mm) or beam_width_mm <= 0.0:
        raise ValueError(f"beam_width_mm must be > 0, got {beam_width_mm}")
    if not math.isfinite(deflection_mm) or deflection_mm < 0.0:
        raise ValueError(f"deflection_mm must be >= 0, got {deflection_mm}")
    if not math.isfinite(ramp_angle_deg) or not (0.0 < ramp_angle_deg < 90.0):
        raise ValueError(f"ramp_angle_deg must be in (0, 90), got {ramp_angle_deg}")
    if not math.isfinite(return_angle_deg) or not (0.0 < return_angle_deg <= 90.0):
        raise ValueError(f"return_angle_deg must be in (0, 90], got {return_angle_deg}")

    mat = get_material(material)
    k = taper_factor(taper_ratio)

    u_beam = _unit_vec3(beam_axis, "beam_axis")
    u_print_z = _unit_vec3(print_z_axis, "print_z_axis")
    if deflection_axis is not None:
        _unit_vec3(deflection_axis, "deflection_axis")

    # Analytical cantilever beam bending strain (dimensionless) and percentage
    max_strain = (1.5 * root_thickness_mm * deflection_mm) / ((beam_length_mm**2) * k)
    max_strain_pct = max_strain * 100.0
    strain_safety_factor = (
        math.inf if max_strain_pct == 0.0 else mat.allowable_strain_pct / max_strain_pct
    )

    # Tip deflection force P = (b * t^2 * E * eps_max) / (6 * L) in Newtons
    deflection_force_n = (
        beam_width_mm * (root_thickness_mm**2) * mat.modulus_mpa * max_strain
    ) / (6.0 * beam_length_mm)

    # Mating insertion & return/retention forces
    insertion_force_n, insertion_self_locked = _mating_force(
        deflection_force_n, ramp_angle_deg, mat.friction_mu
    )
    retention_force_n, _ = _mating_force(deflection_force_n, return_angle_deg, mat.friction_mu)
    force_rating = _classify_force(insertion_force_n)

    # FDM layer-orientation alignment: bending tension runs along `beam_axis`
    z_layer_alignment = abs(
        u_beam[0] * u_print_z[0] + u_beam[1] * u_print_z[1] + u_beam[2] * u_print_z[2]
    )
    z_layer_delamination_risk = z_layer_alignment > Z_LAYER_ALIGNMENT_WARN_THRESHOLD

    errors: list[str] = []
    warnings: list[str] = []

    if max_strain_pct > mat.max_strain_pct:
        errors.append(
            f"Peak bending strain {max_strain_pct:.2f}% exceeds {mat.name} fracture limit "
            f"({mat.max_strain_pct:.2f}%): clip will yield or snap off."
        )
    elif max_strain_pct > mat.warn_strain_pct:
        warnings.append(
            f"Peak bending strain {max_strain_pct:.2f}% exceeds {mat.name} recommended "
            f"working limit ({mat.warn_strain_pct:.2f}%): lengthen beam, taper thickness, "
            f"reduce undercut, or print in PETG."
        )

    if insertion_self_locked:
        lock_angle_deg = math.degrees(math.atan2(1.0, mat.friction_mu)) if mat.friction_mu > 0 else 90.0
        errors.append(
            f"Insertion ramp angle {ramp_angle_deg:.1f} deg self-locks for {mat.name} "
            f"(mu={mat.friction_mu:.2f}, max angle < {lock_angle_deg:.1f} deg): clip will jam."
        )

    if z_layer_delamination_risk:
        warnings.append(
            f"FDM Z-LAYER DELAMINATION RISK: cantilever beam axis aligns "
            f"{z_layer_alignment * 100.0:.0f}% with print Z-axis; bending tension pulls across "
            f"weak Z layer boundaries instead of continuous XY perimeters. Reorient flat in XY."
        )

    if force_rating == "too_flimsy":
        warnings.append(
            f"Insertion force {insertion_force_n:.2f} N is too flimsy (< {FORCE_FLIMSY_MAX_N:.1f} N): "
            f"clip may feel loose or fail to retain securely."
        )
    elif force_rating == "stiff":
        warnings.append(
            f"Insertion force {insertion_force_n:.2f} N is stiff "
            f"({FORCE_CRISP_MAX_N:.0f}-{FORCE_STIFF_MAX_N:.0f} N): firm thumb force required."
        )
    elif force_rating == "excessive" and not insertion_self_locked:
        warnings.append(
            f"Insertion force {insertion_force_n:.2f} N is excessive (> {FORCE_STIFF_MAX_N:.0f} N): "
            f"reduce ramp angle or beam stiffness."
        )

    if errors:
        status = "FAIL"
    elif warnings:
        status = "WARN"
    else:
        status = "PASS"

    return SnapFitResult(
        material=mat.name,
        taper_factor_k=k,
        max_strain_pct=max_strain_pct,
        allowable_strain_pct=mat.allowable_strain_pct,
        strain_safety_factor=strain_safety_factor,
        deflection_force_n=deflection_force_n,
        insertion_force_n=insertion_force_n,
        retention_force_n=retention_force_n,
        force_rating=force_rating,
        z_layer_alignment=z_layer_alignment,
        z_layer_delamination_risk=z_layer_delamination_risk,
        status=status,
        warnings=tuple(warnings),
        errors=tuple(errors),
    )


def _read_field(ref: Any, name: str, default: Any = None, *, required: bool = False) -> Any:
    """Read an attribute or mapping key from a duck-typed `SnapFitRef` object."""
    if isinstance(ref, Mapping):
        if name in ref:
            return ref[name]
    elif hasattr(ref, name):
        return getattr(ref, name)
    if required:
        raise AttributeError(f"Snap-fit reference is missing required attribute {name!r}")
    return default


def evaluate_snap_fit_ref(ref: Any) -> SnapFitResult:
    """Evaluate any duck-typed `SnapFitRef` object or mapping via `analyze_cantilever_snap`.

    Accepts objects/dataclasses exposing `beam_length_mm`, `root_thickness_mm`,
    `beam_width_mm`, `deflection_mm`, plus optional `ramp_angle_deg`, `return_angle_deg`,
    `taper_ratio`, `material`, `beam_axis` (or `bend_axis`), `deflection_axis`, and
    `print_z_axis`.
    """
    beam_length_mm = _read_field(ref, "beam_length_mm", required=True)
    root_thickness_mm = _read_field(ref, "root_thickness_mm", required=True)
    beam_width_mm = _read_field(ref, "beam_width_mm", required=True)
    deflection_mm = _read_field(ref, "deflection_mm", required=True)

    ramp_angle_deg = _read_field(ref, "ramp_angle_deg", 30.0)
    return_angle_deg = _read_field(ref, "return_angle_deg", 45.0)
    taper_ratio = _read_field(ref, "taper_ratio", 1.0)
    material = _read_field(ref, "material", "PLA")
    beam_axis = _read_field(ref, "beam_axis", None)
    if beam_axis is None:
        beam_axis = _read_field(ref, "bend_axis", (1.0, 0.0, 0.0))
    deflection_axis = _read_field(ref, "deflection_axis", None)
    print_z_axis = _read_field(ref, "print_z_axis", (0.0, 0.0, 1.0))

    return analyze_cantilever_snap(
        beam_length_mm=beam_length_mm,
        root_thickness_mm=root_thickness_mm,
        beam_width_mm=beam_width_mm,
        deflection_mm=deflection_mm,
        ramp_angle_deg=30.0 if ramp_angle_deg is None else ramp_angle_deg,
        return_angle_deg=45.0 if return_angle_deg is None else return_angle_deg,
        taper_ratio=1.0 if taper_ratio is None else taper_ratio,
        material="PLA" if material is None else material,
        beam_axis=beam_axis,
        deflection_axis=deflection_axis,
        print_z_axis=(0.0, 0.0, 1.0) if print_z_axis is None else print_z_axis,
    )


def format_snap_fit_report(
    results: Mapping[str, SnapFitResult] | Sequence[tuple[str, SnapFitResult]],
) -> str:
    """Format one or more named `SnapFitResult` entries for simulator CLI output."""
    items = list(results.items()) if isinstance(results, Mapping) else list(results)
    if not items:
        return "Snap-fit checks: none configured."
    lines: list[str] = ["Snap-fit checks:"]
    for clip_id, res in items:
        lines.append(f"  - {clip_id}: {res.summary()}")
        for err in res.errors:
            lines.append(f"      ERROR: {err}")
        for warn in res.warnings:
            lines.append(f"      WARN:  {warn}")
    return "\n".join(lines)
