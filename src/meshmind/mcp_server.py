"""MeshMind MCP Server (JSON-RPC 2.0 over stdio, zero required external dependencies)."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO

from meshmind import __version__
from meshmind.blender_bridge import BlenderBridge
from meshmind.geometry_qa import compute_hausdorff_distance, detect_floaters
from meshmind.gltf_check import inspect_glb
from meshmind.neural import (
    ALLOWED_BG_REMOVERS,
    NeuralRegistry,
    NeuralRequest,
    check_image_similarity,
    compute_chamfer_distance,
    create_default_registry,
    slice_prop_sheet,
)
from meshmind.profiles import list_profiles, load_profile
from meshmind.provenance import is_commercial_safe, write_provenance_for_asset
from meshmind.quality_gate import validate_scene_report
from meshmind.sculta_bridge import MINIMUM_RECOMMENDED_VERSION, ScultaBridge
from meshmind.security import ExecutionPolicy

# Commands whose only result is a changed scene.
SCENE_EDITS = {
    "mesh_create_primitive",
    "mesh_apply_modifier",
    "mesh_join",
    "material_assign_pbr",
    "material_from_textures",
    "mesh_repair",
    "mesh_retopo",
    "mesh_generate_lods",
    "asset_normalize_transforms",
    "uv_unwrap_and_pack",
    "scene_import_mesh",
    "bake_pbr_maps",
    "neural_pixel_match",
}

ASSETS_SCHEMA = {
    "type": "array",
    "items": {"type": "string"},
    "description": "Only these assets, each with its LODs and collision. Default: the whole scene.",
}
PIVOT_SCHEMA = {
    "type": "string",
    "enum": ["bottom_center", "center", "none"],
    "default": "bottom_center",
}
SCOPE_SCHEMA = {
    "type": "string",
    "enum": ["asset", "parts", "each"],
    "default": "asset",
    "description": (
        "asset: parts keep their places and share one pivot. "
        "parts: same places, but each part keeps its own pivot (doors, drawers). "
        "each: every part goes to the origin by itself."
    ),
}

MCP_PROTOCOL_VERSION = "2024-11-05"


def _tool_spec(
    name: str,
    description: str,
    properties: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
        },
    }


class MeshMindMCPServer:
    """Orchestrates MeshMind Phase 1 MCP tools backed by an isolated Blender 5.2 LTS worker."""

    def __init__(
        self,
        *,
        bridge: BlenderBridge | None = None,
        policy: ExecutionPolicy | None = None,
        sculta_bridge: ScultaBridge | None = None,
        neural_registry: NeuralRegistry | None = None,
    ) -> None:
        self.policy = policy or ExecutionPolicy.from_env()
        self.bridge = bridge or BlenderBridge(policy=self.policy)
        self.sculta = sculta_bridge or ScultaBridge()
        self.neural = neural_registry or create_default_registry()
        self._tools: dict[str, tuple[dict[str, Any], Callable[[dict[str, Any]], dict[str, Any]]]] = {}
        self._register_builtin_tools()

    def _register(
        self,
        spec: dict[str, Any],
        handler: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._tools[spec["name"]] = (spec, handler)

    def _register_builtin_tools(self) -> None:
        self._register(
            _tool_spec("profile_list", "List available MeshMind target profiles."),
            lambda _args: {"profiles": list_profiles()},
        )
        self._register(
            _tool_spec(
                "profile_get",
                "Inspect a MeshMind target profile configuration (e.g. games_pc).",
                {"name": {"type": "string", "default": "games_pc"}},
            ),
            lambda args: load_profile(str(args.get("name", "games_pc"))).raw,
        )
        self._register(
            _tool_spec(
                "blender_status",
                "Check whether the isolated Blender 5.2 LTS headless worker is available.",
            ),
            lambda _args: {
                "meshmind_version": __version__,
                "available": self.bridge.available,
                "blender_bin": self.bridge.blender_bin,
                "exec_python_enabled": self.policy.allow_exec_python,
            },
        )
        self._register(
            _tool_spec(
                "sculta_status",
                "Check whether the optional Sculta CLI (v0.6.0+, MIT) is available for base-mesh prototyping.",
            ),
            lambda _args: {
                "available": self.sculta.available,
                "command": self.sculta.command,
                "minimum_recommended_version": MINIMUM_RECOMMENDED_VERSION,
            },
        )
        self._register(
            _tool_spec(
                "neural_list_backends",
                "List Phase 2 neural 3D generation backends, hardware requirements, availability, "
                "and commercial licensing status. No model weights are bundled in MeshMind.",
                {
                    "include_opt_in": {"type": "boolean", "default": True},
                    "commercial_only": {"type": "boolean", "default": False},
                },
            ),
            self._handle_neural_list_backends,
        )
        self._register(
            _tool_spec(
                "neural_generate_asset",
                "Generate a raw 3D mesh from an image or text prompt using a registered Phase 2 neural "
                "adapter plugin. Enforces MIT background removal (birefnet-lite/rembg) and explicit "
                "opt-in for restricted backends (sf3d, hunyuan3d). Generated meshes must still pass "
                "through the Blender repair/retopo/UV/bake/Quality Gate pipeline.",
                {
                    "backend_id": {"type": "string", "default": "pixal3d"},
                    "output_path": {"type": "string"},
                    "image_path": {"type": "string"},
                    "prompt": {"type": "string"},
                    "seed": {"type": "integer"},
                    "background_remover": {
                        "type": "string",
                        "enum": sorted(ALLOWED_BG_REMOVERS),
                        "default": "birefnet-lite",
                    },
                    "pixel_match": {"type": "boolean", "default": False},
                    "prop_sheet": {"type": "boolean", "default": False},
                    "accept_restricted_license": {"type": "boolean", "default": False},
                    "blend_in": {
                        "type": "string",
                        "description": "Optional .blend scene to import the generated mesh into.",
                    },
                    "blend_out": {
                        "type": "string",
                        "description": (
                            "Optional .blend output path. When provided, imports and normalizes the "
                            "generated mesh into Blender while recording neural license provenance."
                        ),
                    },
                    "name": {"type": "string", "description": "Optional object name when importing into Blender."},
                    "normalize_on_import": {"type": "boolean", "default": True},
                    "pivot": PIVOT_SCHEMA,
                    "scope": SCOPE_SCHEMA,
                },
                required=["output_path"],
            ),
            self._handle_neural_generate_asset,
        )
        self._register(
            _tool_spec(
                "neural_pixel_match",
                "Project pixels from a reference image onto front-facing visible UV texels of a mesh "
                "inside the isolated Blender worker (Phase 2 Pixel Match) and attach to Base Color.",
                {
                    "object_name": {"type": "string"},
                    "reference_image": {"type": "string"},
                    "output_path": {"type": "string"},
                    "view": {
                        "type": "string",
                        "enum": ["front", "back", "left", "right", "top", "iso"],
                        "default": "front",
                    },
                    "resolution": {"type": "integer", "default": 1024},
                    "blend_strength": {"type": "number", "default": 0.85},
                    "normal_cutoff": {"type": "number", "default": 0.2},
                    "margin_ratio": {"type": "number", "default": 0.05},
                    "license_id": {"type": "string", "default": "own-work"},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name", "reference_image", "output_path"],
            ),
            lambda args: self._run_worker("neural_pixel_match", args),
        )
        self._register(
            _tool_spec(
                "neural_slice_prop_sheet",
                "Slice a grid prop-sheet image into individual PNG crops and a manifest JSON "
                "for batch Phase 2 image-to-3D generation.",
                {
                    "image_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "rows": {"type": "integer", "minimum": 1},
                    "cols": {"type": "integer", "minimum": 1},
                    "prefix": {"type": "string", "default": "SM_Prop"},
                    "padding_px": {"type": "integer", "default": 0},
                },
                required=["image_path", "output_dir", "rows", "cols"],
            ),
            self._handle_neural_slice_prop_sheet,
        )
        self._register(
            _tool_spec(
                "neural_perceptual_check",
                "Run optional Phase 2 similarity checks (Chamfer distance between meshes and/or "
                "image similarity between reference and render) and report installed backends.",
                {
                    "reference_image": {"type": "string"},
                    "rendered_image": {"type": "string"},
                    "mesh_a_path": {"type": "string"},
                    "mesh_b_path": {"type": "string"},
                    "samples": {"type": "integer", "default": 4096},
                },
            ),
            self._handle_neural_perceptual_check,
        )
        self._register(
            _tool_spec(
                "sculta_preview",
                "Render a Sculta script in seconds, without Blender: a four-view PNG with every part, and "
                "optionally a dimensioned three-view SVG. Use it to show the shape to the user and get "
                "approval before UV, bake and export.",
                {
                    "script_path": {"type": "string"},
                    "preview_out": {"type": "string", "description": "PNG to write."},
                    "drawing_out": {"type": "string", "description": "Optional SVG with measures."},
                    "size": {"type": "integer", "default": 1024},
                    "strict": {"type": "boolean", "default": True},
                },
                required=["script_path", "preview_out"],
            ),
            self._handle_sculta_preview,
        )
        self._register(
            _tool_spec(
                "sculta_prototype_to_blender",
                "Generate a strict watertight base mesh (.glb) with Sculta (MIT) and import/normalize it into Blender for finishing.",
                {
                    "script_path": {"type": "string"},
                    "glb_out": {"type": "string"},
                    "blend_out": {"type": "string"},
                    "strict": {"type": "boolean", "default": True},
                    "scene": {
                        "type": "boolean",
                        "default": True,
                        "description": "Export every named part. False exports only the last one changed.",
                    },
                    "normalize_on_import": {"type": "boolean", "default": True},
                    "pivot": PIVOT_SCHEMA,
                    "scope": SCOPE_SCHEMA,
                    "name": {"type": "string", "description": "Join every part into one object with this name."},
                    "blend_in": {
                        "type": "string",
                        "description": "Add to this scene instead of starting an empty one.",
                    },
                },
                required=["script_path", "glb_out", "blend_out"],
            ),
            self._handle_sculta_prototype_to_blender,
        )

        # Scene & structured modeling
        self._register(
            _tool_spec(
                "scene_inspect",
                "List objects, triangles, topology metrics, UVs, and materials in a .blend scene.",
                {"object_names": ASSETS_SCHEMA, "blend_in": {"type": "string"}},
            ),
            lambda args: self._run_worker("scene_inspect", args),
        )
        self._register(
            _tool_spec(
                "scene_reset",
                "Reset scene to empty metric workspace (1 unit = 1 meter).",
                {"blend_out": {"type": "string"}, "scale_length": {"type": "number", "default": 1.0}},
            ),
            lambda args: self._run_worker("scene_reset", args),
        )
        self._register(
            _tool_spec(
                "scene_import_mesh",
                "Import a raw mesh (.glb, .gltf, .obj, .fbx, .stl) into the pipeline scene.",
                {
                    "path": {"type": "string"},
                    "name": {"type": "string", "description": "Join every part into one object with this name."},
                    "normalize_on_import": {"type": "boolean", "default": False},
                    "pivot": PIVOT_SCHEMA,
                    "scope": SCOPE_SCHEMA,
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["path"],
            ),
            lambda args: self._run_worker("scene_import_mesh", args),
        )
        self._register(
            _tool_spec(
                "mesh_create_primitive",
                "Create a named primitive mesh (cube, cylinder, sphere, cone, plane).",
                {
                    "primitive": {"type": "string", "default": "cube"},
                    "name": {"type": "string"},
                    "size": {"type": "number", "default": 1.0},
                    "dimensions": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Final [x, y, z] in meters, e.g. [0.9, 0.04, 2.1]. Overrides size.",
                    },
                    "segments": {"type": "integer", "default": 24},
                    "rings": {"type": "integer", "default": 16},
                    "depth": {"type": "number", "description": "Height of a cylinder or cone."},
                    "location": {"type": "array", "items": {"type": "number"}},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
            ),
            lambda args: self._run_worker("mesh_create_primitive", args),
        )
        self._register(
            _tool_spec(
                "mesh_apply_modifier",
                "Add and optionally apply a Blender modifier (BEVEL, BOOLEAN, SOLIDIFY, etc.). "
                "Objects in settings are given by name, e.g. {\"object\": \"SM_Cutter\", \"operation\": \"DIFFERENCE\"}. "
                "An unknown setting is an error.",
                {
                    "object_name": {"type": "string"},
                    "modifier_type": {"type": "string"},
                    "settings": {"type": "object"},
                    "apply": {"type": "boolean", "default": True},
                    "name": {"type": "string"},
                    "remove_operand": {
                        "type": "boolean",
                        "default": True,
                        "description": "After an applied BOOLEAN, delete the other mesh from the scene.",
                    },
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name", "modifier_type"],
            ),
            lambda args: self._run_worker("mesh_apply_modifier", args),
        )
        self._register(
            _tool_spec(
                "material_assign_pbr",
                "Create, edit or assign a Principled BSDF material. A material the object already uses is "
                "edited in place; a new one goes to `slot`.",
                {
                    "object_name": {"type": "string"},
                    "material_name": {"type": "string"},
                    "base_color": {"type": "array", "items": {"type": "number"}},
                    "metallic": {"type": "number"},
                    "roughness": {"type": "number"},
                    "slot": {"type": "integer", "default": 0},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name"],
            ),
            lambda args: self._run_worker("material_assign_pbr", args),
        )

        self._register(
            _tool_spec(
                "material_from_textures",
                "Build a material from tiling texture files (wood, metal, stone) at a real-world size. Run it "
                "after mesh_join and before bake_pbr_maps, which transfers the result to the UV of the asset. "
                "It replaces the material of the same name on the object.",
                {
                    "object_name": {"type": "string"},
                    "material_name": {"type": "string"},
                    "textures": {
                        "type": "object",
                        "description": "Paths of the image files. base_color is required.",
                        "properties": {
                            "base_color": {"type": "string"},
                            "normal": {"type": "string"},
                            "roughness": {"type": "string"},
                            "metallic": {"type": "string"},
                            "orm": {"type": "string", "description": "G = roughness, B = metallic."},
                        },
                        "required": ["base_color"],
                    },
                    "tile_size_m": {
                        "type": "number",
                        "default": 1.0,
                        "description": "Meters covered by one repetition of the texture.",
                    },
                    "along": {
                        "type": "string",
                        "enum": ["auto", "x", "y", "z"],
                        "default": "auto",
                        "description": "Direction of the grain. auto: the longest side of each piece.",
                    },
                    "texture_direction": {
                        "type": "string",
                        "enum": ["horizontal", "vertical"],
                        "default": "horizontal",
                        "description": "How the grain runs in the image.",
                    },
                    "offset_m": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 2,
                        "maxItems": 2,
                        "description": "Shift of the image in meters, to put its joints on modeled ones.",
                    },
                    "normal_convention": {"type": "string", "enum": ["opengl", "directx"], "default": "opengl"},
                    "normal_strength": {"type": "number", "default": 1.0},
                    "roughness": {"type": "number", "description": "Used when there is no map. Default 0.6."},
                    "metallic": {"type": "number", "description": "Used when there is no map. Default 0."},
                    "slot": {"type": "integer", "default": 0},
                    "license_id": {
                        "type": "string",
                        "description": "License of the textures, e.g. CC0-1.0, or own-work when the user made them.",
                    },
                    "source_url": {"type": "string", "description": "Page the textures came from."},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name", "textures"],
            ),
            lambda args: self._run_worker("material_from_textures", args),
        )

        self._register(
            _tool_spec(
                "mesh_join",
                "Join parts into one named object, keeping their materials, so they share one UV atlas "
                "and one bake. With a single object it just renames it. Parts that move stay separate.",
                {
                    "name": {"type": "string", "description": "Final name, e.g. SM_CoffeeTable."},
                    "object_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Default: every mesh of the scene.",
                    },
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["name"],
            ),
            lambda args: self._run_worker("mesh_join", args),
        )

        # Repair, retopo, LODs, normalization
        self._register(
            _tool_spec(
                "mesh_repair",
                "Merge doubles, remove degenerate geometry, recalc normals, optionally triangulate.",
                {
                    "object_names": {"type": "array", "items": {"type": "string"}},
                    "merge_distance": {"type": "number", "default": 0.0001},
                    "fill_holes_sides": {"type": "integer", "default": 0},
                    "triangulate": {"type": "boolean", "default": False},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
            ),
            lambda args: self._run_worker("mesh_repair", args),
        )
        self._register(
            _tool_spec(
                "mesh_retopo",
                "Reduce or remesh geometry via decimate or voxel remesh.",
                {
                    "object_name": {"type": "string"},
                    "target_tris": {"type": "integer", "default": 2000},
                    "strategy": {"type": "string", "default": "decimate"},
                    "voxel_size": {"type": "number", "default": 0.05},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name"],
            ),
            lambda args: self._run_worker("mesh_retopo", args),
        )
        self._register(
            _tool_spec(
                "mesh_generate_lods",
                "Create <name>_LOD0, _LOD1, ... (e.g. ratios [1.0, 0.5, 0.25]). Run it after UV and bake: "
                "the levels copy the UVs and the material.",
                {
                    "object_name": {"type": "string"},
                    "ratios": {"type": "array", "items": {"type": "number"}},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name"],
            ),
            lambda args: self._run_worker("mesh_generate_lods", args),
        )
        self._register(
            _tool_spec(
                "asset_normalize_transforms",
                "Apply rotation/scale and move the pivot (default: base of the whole asset at Z=0), keeping "
                "the parts of an assembly in place.",
                {
                    "object_names": {"type": "array", "items": {"type": "string"}},
                    "pivot": PIVOT_SCHEMA,
                    "scope": SCOPE_SCHEMA,
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
            ),
            lambda args: self._run_worker("asset_normalize_transforms", args),
        )

        # UV & PBR bake
        self._register(
            _tool_spec(
                "uv_unwrap_and_pack",
                "Unwrap UVs with Smart UV Project and pack islands with profile-based gutter.",
                {
                    "object_names": {"type": "array", "items": {"type": "string"}},
                    "texture_resolution": {"type": "integer", "default": 2048},
                    "gutter_px": {"type": "integer", "default": 16},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
            ),
            lambda args: self._run_worker("uv_unwrap_and_pack", args),
        )
        self._register(
            _tool_spec(
                "bake_pbr_maps",
                "Bake BC, N, AO, R and M in Cycles, pack ORM (R=AO, G=Rough, B=Metal) and replace the "
                "materials of the object with one that uses the maps, ready for GLB. Covers every material "
                "slot. Needs UVs. The slowest step: about minutes at 2048.",
                {
                    "low_object": {"type": "string"},
                    "high_object": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "resolution": {"type": "integer", "default": 1024},
                    "cage_extrusion": {
                        "type": "number",
                        "description": "Meters the rays start above the low mesh. Default: 0.5% of its size.",
                    },
                    "isolate": {
                        "type": "boolean",
                        "default": False,
                        "description": "Hide every other object, so they cast no occlusion. For parts that move.",
                    },
                    "samples": {"type": "integer", "default": 16},
                    "edge_padding_px": {"type": "integer", "description": "Default: resolution / 128."},
                    "margin_type": {
                        "type": "string",
                        "enum": ["ADJACENT_FACES", "EXTEND"],
                        "default": "ADJACENT_FACES",
                    },
                    "link_textures": {"type": "boolean", "default": True},
                    "delight_albedo": {
                        "type": "boolean",
                        "default": False,
                        "description": "Attenuate baked shadows and specular highlights in Base Color (Phase 2).",
                    },
                    "delight_strength": {"type": "number", "default": 0.5},
                    "material_name": {"type": "string"},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["low_object", "output_dir"],
            ),
            lambda args: self._run_worker("bake_pbr_maps", args),
        )

        # Quality Gate, preview & export
        self._register(
            _tool_spec(
                "asset_validate",
                "Run the Quality Gate on a .blend (or scene_data) and, with glb_path, on the exported file. "
                "metrics.checks_not_run names what was not checked: report it with the result.",
                {
                    "blend_in": {"type": "string"},
                    "object_names": ASSETS_SCHEMA,
                    "scene_data": {"type": "object"},
                    "profile": {"type": "string", "default": "games_pc"},
                    "category": {"type": "string", "default": "prop_medium"},
                    "glb_path": {"type": "string"},
                    "mesh_path": {"type": "string"},
                    "reference_mesh_path": {"type": "string"},
                    "max_hausdorff_m": {"type": "number", "default": 0.02},
                    "strict_warnings": {"type": "boolean", "default": False},
                },
            ),
            self._handle_asset_validate,
        )
        self._register(
            _tool_spec(
                "mesh_qa_advanced",
                "Run optional Trimesh/Open3D checks: floaters detection and Hausdorff distance.",
                {
                    "mesh_path": {"type": "string"},
                    "reference_mesh_path": {"type": "string"},
                    "samples": {"type": "integer", "default": 2048},
                    "min_gap_m": {"type": "number", "default": 0.005},
                },
                required=["mesh_path"],
            ),
            self._handle_mesh_qa_advanced,
        )
        self._register(
            _tool_spec(
                "gltf_inspect",
                "Inspect a GLB 2.0 container (extensionsRequired, buffers) and run gltf-validator if installed.",
                {"path": {"type": "string"}},
                required=["path"],
            ),
            lambda args: inspect_glb(Path(args["path"])).to_dict(),
        )
        self._register(
            _tool_spec(
                "render_preview_views",
                "Render 4 canonical preview angles (45, 135, 225, 315 deg) in lit, clay, normals, or "
                "culling_magenta mode, plus one contact sheet with all of them to show the user.",
                {
                    "output_dir": {"type": "string"},
                    "mode": {
                        "type": "string",
                        "enum": ["lit", "clay", "normals", "culling_magenta"],
                        "default": "lit",
                    },
                    "angles_deg": {"type": "array", "items": {"type": "integer"}},
                    "resolution": {"type": "array", "items": {"type": "integer"}},
                    "distance": {"type": "number", "description": "Camera distance in meters."},
                    "object_names": ASSETS_SCHEMA,
                    "lod": {"type": "integer", "default": 0, "description": "Which LOD to show."},
                    "samples": {"type": "integer", "default": 16},
                    "blend_in": {"type": "string"},
                },
                required=["output_dir"],
            ),
            lambda args: self._run_worker("render_preview_views", args),
        )
        self._register(
            _tool_spec(
                "asset_export",
                "Export asset to GLB (or FBX) and generate .provenance.json sidecar.",
                {
                    "output_path": {"type": "string"},
                    "format": {"type": "string", "default": "glb"},
                    "profile": {"type": "string", "default": "games_pc"},
                    "category": {"type": "string", "default": "prop_medium"},
                    "y_up": {"type": "boolean", "default": True},
                    "apply_modifiers": {"type": "boolean", "default": True},
                    "write_provenance": {"type": "boolean", "default": True},
                    "roundtrip_verify": {"type": "boolean", "default": True},
                    "seed": {"type": "integer"},
                    "object_names": ASSETS_SCHEMA,
                    "lods": {
                        "type": "string",
                        "enum": ["auto", "all", "lod0"],
                        "default": "auto",
                        "description": "auto: every level in FBX, LOD0 only in GLB (glTF has no LOD switch).",
                    },
                    "license_id": {
                        "type": "string",
                        "description": (
                            "SPDX id that covers every source, e.g. CC0-1.0. Without it an asset with "
                            "imported meshes is recorded as not cleared for commercial use."
                        ),
                    },
                    "backend": {"type": "string", "default": "procedural_blender"},
                    "backend_version": {"type": "string"},
                    "upstream_generator": {"type": "string"},
                    "upstream_version": {"type": "string"},
                    "upstream_script_sha256": {"type": "string"},
                    "blend_in": {"type": "string"},
                },
                required=["output_path"],
            ),
            self._handle_asset_export,
        )

        if self.policy.allow_exec_python:
            self._register(
                _tool_spec(
                    "blender_exec_python",
                    "OPT-IN ONLY: Execute Python code inside the isolated Blender worker.",
                    {
                        "code": {"type": "string"},
                        "blend_in": {"type": "string"},
                        "blend_out": {"type": "string"},
                    },
                    required=["code"],
                ),
                lambda args: self._run_worker("blender_exec_python", args),
            )

    def _run_worker(self, command: str, args: dict[str, Any]) -> dict[str, Any]:
        result = self.bridge.run(command, args)
        if not result.ok:
            raise RuntimeError(result.error or f"Blender worker command '{command}' failed.")
        if command in SCENE_EDITS and not args.get("blend_out"):
            result.data.setdefault("warnings", []).append(
                "Nothing was saved: pass blend_out to keep this change."
            )
        return result.data

    def _handle_asset_validate(self, args: dict[str, Any]) -> dict[str, Any]:
        profile = load_profile(str(args.get("profile", "games_pc")))
        scene_data = args.get("scene_data")
        if scene_data is None and not args.get("blend_in"):
            raise ValueError("asset_validate needs blend_in (or scene_data).")
        if scene_data is None:
            scene_data = self._run_worker(
                "scene_inspect",
                {"blend_in": args.get("blend_in"), "object_names": args.get("object_names")},
            )
        glb_path = Path(args["glb_path"]) if args.get("glb_path") else None
        mesh_path = Path(args["mesh_path"]) if args.get("mesh_path") else None
        ref_path = Path(args["reference_mesh_path"]) if args.get("reference_mesh_path") else None
        report = validate_scene_report(
            scene_data,
            profile=profile,
            category=str(args.get("category", "prop_medium")),
            glb_path=glb_path,
            mesh_path=mesh_path,
            reference_mesh_path=ref_path,
            max_hausdorff_m=float(args.get("max_hausdorff_m", 0.02)),
            strict_warnings=bool(args.get("strict_warnings", False)),
        )
        return report.to_dict()

    def _handle_mesh_qa_advanced(self, args: dict[str, Any]) -> dict[str, Any]:
        mesh_path = Path(args["mesh_path"])
        result: dict[str, Any] = {
            "floaters": detect_floaters(
                mesh_path,
                min_gap_m=float(args.get("min_gap_m", 0.005)),
            ).to_dict()
        }
        if args.get("reference_mesh_path"):
            result["hausdorff"] = compute_hausdorff_distance(
                Path(args["reference_mesh_path"]),
                mesh_path,
                samples=int(args.get("samples", 2048)),
            ).to_dict()
        return result

    def _verify_roundtrip(self, exported_path: Path) -> dict[str, Any]:
        """Re-import exported asset into a clean Blender worker session to verify integrity."""
        import tempfile

        with tempfile.TemporaryDirectory(prefix="meshmind_rt_") as tmp_dir:
            rt_blend = Path(tmp_dir) / "roundtrip.blend"
            imp = self.bridge.run(
                "scene_import_mesh",
                {"path": str(exported_path), "blend_out": str(rt_blend)},
            )
            if not imp.ok:
                return {"ok": False, "error": imp.error}
            insp = self.bridge.run("scene_inspect", {"blend_in": str(rt_blend)})
            if not insp.ok:
                return {"ok": False, "error": insp.error}
            meshes = [o for o in insp.data.get("objects", []) if o.get("type") == "MESH"]
            total_tris = sum(int(o.get("triangles", 0)) for o in meshes)
            return {
                "ok": len(meshes) > 0 and total_tris > 0,
                "mesh_count": len(meshes),
                "total_triangles": total_tris,
            }

    def _handle_sculta_preview(self, args: dict[str, Any]) -> dict[str, Any]:
        res = self.sculta.eval_script(
            Path(args["script_path"]),
            None,
            strict=bool(args.get("strict", True)),
            preview_path=Path(args["preview_out"]),
            drawing_path=Path(args["drawing_out"]) if args.get("drawing_out") else None,
            size=int(args.get("size", 1024)),
        )
        if not res.ok:
            raise RuntimeError(res.error or "Sculta preview failed.")
        return {
            "preview": res.preview_path,
            "drawing": res.drawing_path,
            "report": res.stdout.strip(),
            "warnings": res.warnings,
        }

    def _handle_neural_list_backends(self, args: dict[str, Any]) -> dict[str, Any]:
        return {
            "backends": self.neural.list_backends(
                include_opt_in=bool(args.get("include_opt_in", True)),
                commercial_only=bool(args.get("commercial_only", False)),
            ),
            "allowed_background_removers": sorted(ALLOWED_BG_REMOVERS),
        }

    def _handle_neural_generate_asset(self, args: dict[str, Any]) -> dict[str, Any]:
        req = NeuralRequest(
            backend_id=str(args.get("backend_id", "pixal3d")),
            output_path=Path(args["output_path"]),
            image_path=Path(args["image_path"]) if args.get("image_path") else None,
            prompt=str(args["prompt"]) if args.get("prompt") else None,
            seed=int(args["seed"]) if args.get("seed") is not None else None,
            background_remover=str(args.get("background_remover", "birefnet-lite")),
            pixel_match=bool(args.get("pixel_match", False)),
            prop_sheet=bool(args.get("prop_sheet", False)),
            accept_restricted_license=bool(args.get("accept_restricted_license", False)),
        )
        result = self.neural.generate(req)
        payload = result.to_dict()
        if result.ok and result.output_path and args.get("blend_out"):
            imp_data = self._run_worker(
                "scene_import_mesh",
                {
                    "path": result.output_path,
                    "blend_in": args.get("blend_in"),
                    "blend_out": str(args["blend_out"]),
                    "normalize_on_import": bool(args.get("normalize_on_import", True)),
                    "pivot": str(args.get("pivot", "bottom_center")),
                    "scope": str(args.get("scope", "asset")),
                    "name": args.get("name"),
                    "source_kind": "neural",
                    "backend": result.backend_id,
                    "license": result.license_id,
                    "sha256": result.metadata.get("output_sha256"),
                },
            )
            payload["blend_out"] = str(args["blend_out"])
            payload["imported_objects"] = imp_data.get("imported_objects", [])
            payload["warnings"] = [*payload["warnings"], *imp_data.get("warnings", [])]
            payload["next_pipeline_steps"] = [
                "mesh_repair",
                "mesh_retopo",
                "uv_unwrap_and_pack",
                "bake_pbr_maps",
                "asset_validate",
                "asset_export",
            ]
        else:
            payload["next_pipeline_steps"] = [
                "scene_import_mesh",
                "mesh_repair",
                "mesh_retopo",
                "uv_unwrap_and_pack",
                "bake_pbr_maps",
                "asset_validate",
                "asset_export",
            ]
        return payload

    def _handle_neural_slice_prop_sheet(self, args: dict[str, Any]) -> dict[str, Any]:
        return slice_prop_sheet(
            Path(args["image_path"]),
            Path(args["output_dir"]),
            rows=int(args["rows"]),
            cols=int(args["cols"]),
            prefix=str(args.get("prefix", "SM_Prop")),
            padding_px=int(args.get("padding_px", 0)),
        )

    def _handle_neural_perceptual_check(self, args: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if args.get("reference_image") and args.get("rendered_image"):
            out["image_similarity"] = check_image_similarity(
                Path(args["reference_image"]),
                Path(args["rendered_image"]),
            )
        if args.get("mesh_a_path") and args.get("mesh_b_path"):
            out["chamfer"] = compute_chamfer_distance(
                Path(args["mesh_a_path"]),
                Path(args["mesh_b_path"]),
                samples=int(args.get("samples", 4096)),
            )
        return out

    def _handle_sculta_prototype_to_blender(self, args: dict[str, Any]) -> dict[str, Any]:
        script_path = Path(args["script_path"])
        glb_out = Path(args["glb_out"])
        blend_out = Path(args["blend_out"])
        res = self.sculta.eval_script(
            script_path,
            glb_out,
            strict=bool(args.get("strict", True)),
            scene=bool(args.get("scene", True)),
        )
        if not res.ok or not res.output_path:
            raise RuntimeError(res.error or "Sculta prototype generation failed.")
        imp_data = self._run_worker(
            "scene_import_mesh",
            {
                "path": res.output_path,
                "blend_out": str(blend_out),
                "normalize_on_import": bool(args.get("normalize_on_import", True)),
                "pivot": str(args.get("pivot", "bottom_center")),
                "scope": str(args.get("scope", "asset")),
                "source_kind": "sculta",
                "script_sha256": res.script_sha256,
                "name": args.get("name"),
                "blend_in": args.get("blend_in"),
            },
        )
        return {
            "sculta_glb": res.output_path,
            "script_sha256": res.script_sha256,
            "blend_out": str(blend_out),
            "imported_objects": imp_data.get("imported_objects", []),
            "warnings": [*res.warnings, *imp_data.get("warnings", [])],
        }

    def _handle_asset_export(self, args: dict[str, Any]) -> dict[str, Any]:
        export_data = self._run_worker("asset_export", args)
        exported_path = Path(export_data["exported_path"])
        if args.get("roundtrip_verify", True):
            rt = self._verify_roundtrip(exported_path)
            expected = export_data.get("exported_meshes")
            if rt.get("ok") and expected is not None and rt["mesh_count"] != len(expected):
                rt = {**rt, "ok": False, "error": f"expected {len(expected)} mesh(es): {rt}"}
            export_data["roundtrip"] = rt
            if not rt.get("ok", False):
                raise RuntimeError(
                    f"Round-trip verification failed for {exported_path}: {rt.get('error', rt)}"
                )
        if args.get("write_provenance", True):
            sources = export_data.get("sources", [])
            external = [s for s in sources if s.get("kind") == "external"]
            neural_sources = [s for s in sources if s.get("kind") == "neural"]
            # Nobody but the user knows the license of a file that came from outside,
            # and a restricted texture or restricted neural backend (sf3d, hunyuan3d)
            # cannot be cleared as commercial_safe by passing license_id on export.
            unclear = [
                s for s in sources
                if s.get("kind") in {"texture", "neural"}
                and not is_commercial_safe(s.get("license", "unknown"))
            ]
            if external or unclear:
                default_license = (
                    neural_sources[0].get("license", "unknown")
                    if neural_sources and not external
                    else "unknown"
                )
            elif neural_sources:
                neural_licenses = {s.get("license", "MIT") for s in neural_sources}
                default_license = next(iter(neural_licenses)) if len(neural_licenses) == 1 else "MIT"
            else:
                default_license = "procedural-blender"
            default_backend = (
                f"neural_{neural_sources[0].get('backend', 'unknown')}"
                if neural_sources and not args.get("backend")
                else str(args.get("backend", "procedural_blender"))
            )
            default_upstream = args.get("upstream_generator") or (
                neural_sources[0].get("backend") if neural_sources else None
            )
            default_version = f"blender-{export_data.get('blender_version', 'unknown')}"
            sidecar = write_provenance_for_asset(
                exported_path,
                profile=str(args.get("profile", "games_pc")),
                category=str(args.get("category", "prop_medium")),
                backend=default_backend,
                backend_version=str(args.get("backend_version", default_version)),
                license_id=str(args.get("license_id", default_license)),
                # license_id speaks for an imported external mesh. It cannot override a texture
                # or neural backend whose recorded license is restricted.
                commercial_safe=False if unclear else None,
                sources=sources,
                seed=args.get("seed"),
                upstream_generator=default_upstream,
                upstream_version=args.get("upstream_version"),
                upstream_script_sha256=args.get("upstream_script_sha256"),
            )
            export_data["provenance_path"] = str(sidecar)
        return export_data

    def list_tools(self) -> list[dict[str, Any]]:
        return [spec for spec, _ in self._tools.values()]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        if name == "blender_exec_python":
            self.policy.require_exec_python()
        if name not in self._tools:
            raise KeyError(f"Unknown tool: {name}")
        _, handler = self._tools[name]
        return handler(dict(arguments or {}))

    def handle_jsonrpc(self, message: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return None

        method = message.get("method")
        msg_id = message.get("id")
        has_valid_id = (
            "id" in message
            and msg_id is not None
            and isinstance(msg_id, (str, int))
            and not isinstance(msg_id, bool)
        )

        # JSON-RPC 2.0 §4.1 & MCP specification: notifications carry no `id` (or use the
        # `notifications/*` namespace) and MUST NOT receive any response. Replying with
        # `{"id": null, ...}` causes strict MCP clients (e.g. Antigravity Go client) to
        # close the connection with `invalid request`.
        if not has_valid_id:
            return None
        if isinstance(method, str) and method.startswith("notifications/"):
            return None
        if not isinstance(method, str) or not method:
            if "result" in message or "error" in message:
                return None
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32600, "message": "Invalid Request: missing method"},
            }

        raw_params = message.get("params")
        params = raw_params if isinstance(raw_params, dict) else {}

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "meshmind", "version": __version__},
                },
            }
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": self.list_tools()},
            }
        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            raw_args = params.get("arguments")
            tool_args = raw_args if isinstance(raw_args, dict) else {}
            try:
                output = self.call_tool(tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                # Intentional MCP protocol boundary: convert tool failures into a structured
                # ToolResult (`isError: True`) so the stdio server stays alive.
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                        "isError": True,
                    },
                }
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        for line in stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
                continue
            if isinstance(msg, list):
                batch_resp = [
                    r for item in msg if isinstance(item, dict)
                    if (r := self.handle_jsonrpc(item)) is not None
                ]
                if batch_resp:
                    stdout.write(json.dumps(batch_resp) + "\n")
                    stdout.flush()
                continue
            resp = self.handle_jsonrpc(msg)
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
