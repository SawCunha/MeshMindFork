"""Automated Quality Gate for MeshMind profiles (`games_pc` baseline)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from meshmind.geometry_qa import evaluate_advanced_geometry_issues
from meshmind.gltf_check import GltfFormatError, inspect_glb
from meshmind.profiles import Profile, load_profile
from meshmind.schemas import QualityReport, ValidationIssue

BLENDER_NUMERIC_SUFFIX_RE = re.compile(r"\.\d{3}$")


def validate_name(name: str, profile: Profile, *, kind: str = "static_mesh") -> list[ValidationIssue]:
    rules = profile.naming
    issues: list[ValidationIssue] = []
    max_len = int(rules.get("max_length", 63))
    if len(name) > max_len:
        issues.append(
            ValidationIssue(
                code="NAME_TOO_LONG",
                layer="naming",
                severity="error",
                object_name=name,
                message=f"Name '{name}' exceeds {max_len} chars ({len(name)}).",
            )
        )
    if rules.get("ascii_only", True) and not name.isascii():
        issues.append(
            ValidationIssue(
                code="NAME_NON_ASCII",
                layer="naming",
                severity="error",
                object_name=name,
                message=f"Name '{name}' must contain only ASCII characters.",
            )
        )
    if rules.get("forbid_spaces", True) and " " in name:
        issues.append(
            ValidationIssue(
                code="NAME_HAS_SPACE",
                layer="naming",
                severity="error",
                object_name=name,
                message=f"Name '{name}' must not contain spaces.",
            )
        )
    if rules.get("forbid_blender_suffix", True) and BLENDER_NUMERIC_SUFFIX_RE.search(name):
        issues.append(
            ValidationIssue(
                code="NAME_BLENDER_SUFFIX",
                layer="naming",
                severity="error",
                object_name=name,
                message=f"Name '{name}' has a Blender duplicate suffix (e.g. .001).",
            )
        )
    prefix = rules.get("prefixes", {}).get(kind)
    if prefix and not name.startswith(prefix):
        issues.append(
            ValidationIssue(
                code="NAME_MISSING_PREFIX",
                layer="naming",
                severity="warning",
                object_name=name,
                message=f"Name '{name}' should start with prefix '{prefix}' for {kind}.",
            )
        )
    return issues


def validate_scene_report(
    scene_data: dict[str, Any],
    *,
    profile: Profile | None = None,
    category: str = "prop_medium",
    asset_name: str | None = None,
    glb_path: Path | None = None,
    mesh_path: Path | None = None,
    reference_mesh_path: Path | None = None,
    max_hausdorff_m: float = 0.02,
    pre_material_hash: dict[str, str] | None = None,
    strict_warnings: bool = False,
) -> QualityReport:
    """Validate Blender `scene_inspect` data (plus optional GLB file) against a profile."""
    active_profile = profile or load_profile("games_pc")
    budget = active_profile.get_budget(category)
    geo_rules = active_profile.geometry
    issues: list[ValidationIssue] = []

    meshes = [o for o in scene_data.get("objects", []) if o.get("type") == "MESH"]
    total_tris = 0
    unique_materials: set[str] = set()

    scale_tol = float(geo_rules.get("scale_tolerance", 0.001))
    rot_tol = float(geo_rules.get("rotation_tolerance_rad", 0.001))
    required_uv = str(active_profile.uv.get("required_map_name", "UVMap"))

    for obj in meshes:
        name = str(obj.get("name", "Unnamed"))
        issues.extend(validate_name(name, active_profile, kind="static_mesh"))

        tris = int(obj.get("triangles", 0))
        total_tris += tris
        for mat_name in obj.get("materials", []):
            unique_materials.add(str(mat_name))
            issues.extend(validate_name(str(mat_name), active_profile, kind="material"))

        if not geo_rules.get("allow_ngons", False) and int(obj.get("ngons", 0)) > 0:
            issues.append(
                ValidationIssue(
                    code="GEO_NGONS",
                    layer="geometry",
                    severity="error",
                    object_name=name,
                    message=f"Object '{name}' has {obj['ngons']} n-gon(s).",
                )
            )
        if not geo_rules.get("allow_non_manifold", False) and int(obj.get("non_manifold_edges", 0)) > 0:
            issues.append(
                ValidationIssue(
                    code="GEO_NON_MANIFOLD",
                    layer="geometry",
                    severity="error",
                    object_name=name,
                    message=f"Object '{name}' has {obj['non_manifold_edges']} non-manifold edge(s).",
                )
            )
        if not geo_rules.get("allow_zero_area_faces", False) and int(obj.get("zero_area_faces", 0)) > 0:
            issues.append(
                ValidationIssue(
                    code="GEO_ZERO_AREA",
                    layer="geometry",
                    severity="error",
                    object_name=name,
                    message=f"Object '{name}' has {obj['zero_area_faces']} zero-area face(s).",
                )
            )

        scale = obj.get("scale", [1.0, 1.0, 1.0])
        if geo_rules.get("require_applied_scale", True):
            if any(abs(float(s) - 1.0) > scale_tol for s in scale):
                issues.append(
                    ValidationIssue(
                        code="TRANSFORM_UNAPPLIED_SCALE",
                        layer="geometry",
                        severity="error",
                        object_name=name,
                        message=f"Object '{name}' has unapplied scale {scale}.",
                    )
                )

        rot = obj.get("rotation_euler", [0.0, 0.0, 0.0])
        if geo_rules.get("require_applied_rotation", True):
            if any(abs(float(r)) > rot_tol for r in rot):
                issues.append(
                    ValidationIssue(
                        code="TRANSFORM_UNAPPLIED_ROTATION",
                        layer="geometry",
                        severity="error",
                        object_name=name,
                        message=f"Object '{name}' has unapplied rotation {rot} (rad).",
                    )
                )

        uv_maps = list(obj.get("uv_maps", []))
        if not uv_maps:
            issues.append(
                ValidationIssue(
                    code="UV_MISSING",
                    layer="uv",
                    severity="error",
                    object_name=name,
                    message=f"Object '{name}' has no UV maps.",
                )
            )
        elif required_uv not in uv_maps:
            issues.append(
                ValidationIssue(
                    code="UV_NAME_NONSTANDARD",
                    layer="uv",
                    severity="warning",
                    object_name=name,
                    message=f"Object '{name}' lacks '{required_uv}' (found: {uv_maps}).",
                )
            )

        if pre_material_hash and name in pre_material_hash:
            current_hash = obj.get("geometry_hash")
            if current_hash and current_hash != pre_material_hash[name]:
                issues.append(
                    ValidationIssue(
                        code="GEO_HASH_CHANGED",
                        layer="geometry",
                        severity="error",
                        object_name=name,
                        message=f"Object '{name}' geometry hash changed during material/bake stage.",
                    )
                )

    if total_tris > budget.tris_max:
        issues.append(
            ValidationIssue(
                code="BUDGET_TRIS_EXCEEDED",
                layer="budget",
                severity="error",
                message=(
                    f"Total triangles ({total_tris}) exceed '{category}' budget "
                    f"(max {budget.tris_max})."
                ),
            )
        )
    elif meshes and total_tris < budget.tris_min:
        issues.append(
            ValidationIssue(
                code="BUDGET_TRIS_LOW",
                layer="budget",
                severity="warning",
                message=(
                    f"Total triangles ({total_tris}) are below typical '{category}' range "
                    f"(min {budget.tris_min})."
                ),
            )
        )

    if len(unique_materials) > budget.max_materials:
        issues.append(
            ValidationIssue(
                code="BUDGET_MATERIALS_EXCEEDED",
                layer="pbr",
                severity="error",
                message=(
                    f"Material count ({len(unique_materials)}) exceeds '{category}' budget "
                    f"(max {budget.max_materials})."
                ),
            )
        )

    metrics: dict[str, Any] = {
        "mesh_count": len(meshes),
        "total_triangles": total_tris,
        "material_count": len(unique_materials),
        "budget_tris_min": budget.tris_min,
        "budget_tris_max": budget.tris_max,
        "budget_max_materials": budget.max_materials,
    }

    if glb_path is not None:
        try:
            glb = inspect_glb(Path(glb_path))
            metrics["glb"] = glb.to_dict()
            if glb.validator_available and glb.validator_errors > 0:
                issues.append(
                    ValidationIssue(
                        code="GLTF_VALIDATOR_ERRORS",
                        layer="format",
                        severity="error",
                        message=f"glTF-Validator reported {glb.validator_errors} error(s).",
                    )
                )
            if glb.extensions_required:
                issues.append(
                    ValidationIssue(
                        code="GLTF_EXTENSIONS_REQUIRED",
                        layer="format",
                        severity="warning",
                        message=f"GLB requires extensions: {', '.join(glb.extensions_required)}.",
                    )
                )
        except (OSError, GltfFormatError) as exc:
            issues.append(
                ValidationIssue(
                    code="GLTF_INVALID",
                    layer="format",
                    severity="error",
                    message=f"GLB inspection failed: {exc}",
                )
            )

    if mesh_path is not None or glb_path is not None:
        target_mesh = Path(mesh_path) if mesh_path is not None else Path(glb_path)  # type: ignore[arg-type]
        adv_issues, adv_metrics = evaluate_advanced_geometry_issues(
            mesh_path=target_mesh,
            reference_mesh_path=Path(reference_mesh_path) if reference_mesh_path else None,
            max_hausdorff_m=max_hausdorff_m,
            allow_floaters=bool(geo_rules.get("allow_floaters", False)),
        )
        issues.extend(adv_issues)
        metrics.update(adv_metrics)

    has_error = any(i.severity == "error" for i in issues)
    has_warning = any(i.severity == "warning" for i in issues)
    passed = (not has_error) and (not strict_warnings or not has_warning)

    return QualityReport(
        asset_name=asset_name or (meshes[0]["name"] if meshes else "empty_scene"),
        profile=active_profile.name,
        category=category,
        passed=passed,
        issues=issues,
        metrics=metrics,
    )


def estimate_texel_density_px_per_cm(
    uv_area: float,
    world_area_m2: float,
    texture_resolution: int,
) -> float:
    """Estimate texel density in px/cm given UV area ratio and surface area in m^2."""
    if uv_area <= 0.0 or world_area_m2 <= 0.0 or texture_resolution <= 0:
        return 0.0
    world_area_cm2 = world_area_m2 * 10_000.0
    texels = uv_area * (texture_resolution * texture_resolution)
    return math.sqrt(texels / world_area_cm2)
