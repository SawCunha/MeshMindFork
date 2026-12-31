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
from meshmind.profiles import list_profiles, load_profile
from meshmind.provenance import write_provenance_for_asset
from meshmind.quality_gate import validate_scene_report
from meshmind.sculta_bridge import MINIMUM_RECOMMENDED_VERSION, ScultaBridge
from meshmind.security import ExecutionPolicy, SecurityError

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
    ) -> None:
        self.policy = policy or ExecutionPolicy.from_env()
        self.bridge = bridge or BlenderBridge(policy=self.policy)
        self.sculta = sculta_bridge or ScultaBridge()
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
                "sculta_prototype_to_blender",
                "Generate a strict watertight base mesh (.glb) with Sculta (MIT) and import/normalize it into Blender for finishing.",
                {
                    "script_path": {"type": "string"},
                    "glb_out": {"type": "string"},
                    "blend_out": {"type": "string"},
                    "strict": {"type": "boolean", "default": True},
                    "normalize_on_import": {"type": "boolean", "default": True},
                    "pivot": {"type": "string", "default": "bottom_center"},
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
                {"blend_in": {"type": "string"}},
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
                "Add and optionally apply a Blender modifier (BEVEL, BOOLEAN, SOLIDIFY, etc.).",
                {
                    "object_name": {"type": "string"},
                    "modifier_type": {"type": "string"},
                    "settings": {"type": "object"},
                    "apply": {"type": "boolean", "default": True},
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
                "Create/assign a Principled BSDF material following games_pc Metallic-Roughness.",
                {
                    "object_name": {"type": "string"},
                    "material_name": {"type": "string"},
                    "base_color": {"type": "array", "items": {"type": "number"}},
                    "metallic": {"type": "number"},
                    "roughness": {"type": "number"},
                    "blend_in": {"type": "string"},
                    "blend_out": {"type": "string"},
                },
                required=["object_name"],
            ),
            lambda args: self._run_worker("material_assign_pbr", args),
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
                "Generate LOD chain (e.g. [1.0, 0.5, 0.25]) for a mesh object.",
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
                "Apply rotation/scale and move pivot (default: bottom_center at Z=0).",
                {
                    "object_names": {"type": "array", "items": {"type": "string"}},
                    "pivot": {"type": "string", "default": "bottom_center"},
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
                "Bake PBR maps (BC, N, AO, R) in Cycles and pack ORM (R=AO, G=Rough, B=Metal).",
                {
                    "low_object": {"type": "string"},
                    "high_object": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "resolution": {"type": "integer", "default": 1024},
                    "cage_extrusion": {"type": "number", "default": 0.05},
                    "samples": {"type": "integer", "default": 16},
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
                "Run automated Quality Gate against a profile (games_pc) and optional GLB file.",
                {
                    "blend_in": {"type": "string"},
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
                "Render 4 canonical preview angles (45, 135, 225, 315 deg) in lit, clay, normals, or culling_magenta mode.",
                {
                    "output_dir": {"type": "string"},
                    "mode": {
                        "type": "string",
                        "enum": ["lit", "clay", "normals", "culling_magenta"],
                        "default": "lit",
                    },
                    "angles_deg": {"type": "array", "items": {"type": "integer"}},
                    "resolution": {"type": "array", "items": {"type": "integer"}},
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
        return result.data

    def _handle_asset_validate(self, args: dict[str, Any]) -> dict[str, Any]:
        profile = load_profile(str(args.get("profile", "games_pc")))
        scene_data = args.get("scene_data")
        if scene_data is None:
            scene_data = self._run_worker("scene_inspect", {"blend_in": args.get("blend_in")})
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

    def _handle_sculta_prototype_to_blender(self, args: dict[str, Any]) -> dict[str, Any]:
        script_path = Path(args["script_path"])
        glb_out = Path(args["glb_out"])
        blend_out = Path(args["blend_out"])
        res = self.sculta.eval_script(
            script_path,
            glb_out,
            strict=bool(args.get("strict", True)),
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
            },
        )
        return {
            "sculta_glb": res.output_path,
            "script_sha256": res.script_sha256,
            "blend_out": str(blend_out),
            "imported_objects": imp_data.get("imported_objects", []),
        }

    def _handle_asset_export(self, args: dict[str, Any]) -> dict[str, Any]:
        export_data = self._run_worker("asset_export", args)
        exported_path = Path(export_data["exported_path"])
        if args.get("roundtrip_verify", True):
            rt = self._verify_roundtrip(exported_path)
            export_data["roundtrip"] = rt
            if not rt.get("ok", False):
                raise RuntimeError(
                    f"Round-trip verification failed for {exported_path}: {rt.get('error', rt)}"
                )
        if args.get("write_provenance", True):
            sidecar = write_provenance_for_asset(
                exported_path,
                profile=str(args.get("profile", "games_pc")),
                category=str(args.get("category", "prop_medium")),
                backend=str(args.get("backend", "procedural_blender")),
                backend_version=str(args.get("backend_version", "blender-5.2-lts")),
                license_id=str(args.get("license_id", "procedural-blender")),
                seed=args.get("seed"),
                upstream_generator=args.get("upstream_generator"),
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
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params") or {}

        if method == "notifications/initialized":
            return None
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
            tool_args = params.get("arguments") or {}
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
            except (KeyError, SecurityError, Exception) as exc:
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
            resp = self.handle_jsonrpc(msg)
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()
