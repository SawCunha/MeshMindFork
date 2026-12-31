from __future__ import annotations

import json
import os
import stat
import struct
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from meshmind.blender_bridge import BlenderBridge, find_blender_executable  # noqa: E402
from meshmind.geometry_qa import compute_hausdorff_distance, detect_floaters  # noqa: E402
from meshmind.gltf_check import GltfFormatError, inspect_glb  # noqa: E402
from meshmind.schemas import WorkerResult  # noqa: E402
from meshmind.sculta_bridge import ScultaBridge, ScultaResult  # noqa: E402
from meshmind.mcp_server import MeshMindMCPServer  # noqa: E402
from meshmind.profiles import ProfileError, list_profiles, load_profile  # noqa: E402
from meshmind.provenance import is_commercial_safe, write_provenance_for_asset  # noqa: E402
from meshmind.quality_gate import estimate_texel_density_px_per_cm, validate_scene_report  # noqa: E402
from meshmind.review import ReviewAnnotation, ReviewRound, write_review_round  # noqa: E402
from meshmind.security import (  # noqa: E402
    ExecutionPolicy,
    SecurityError,
    compute_handshake_mac,
    read_token_file,
    verify_handshake_mac,
    write_token_file,
)


def _make_minimal_glb(doc: dict) -> bytes:
    payload = json.dumps(doc).encode("utf-8")
    pad = (4 - (len(payload) % 4)) % 4
    payload += b" " * pad
    total_len = 12 + 8 + len(payload)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    chunk_header = struct.pack("<II", len(payload), 0x4E4F534A)
    return header + chunk_header + payload


class TestProfiles(unittest.TestCase):
    def test_games_pc_profile_loads(self) -> None:
        self.assertIn("games_pc", list_profiles())
        profile = load_profile("games_pc")
        self.assertEqual(profile.name, "games_pc")
        budget = profile.get_budget("prop_medium")
        self.assertEqual((budget.tris_min, budget.tris_max), (1000, 6000))
        self.assertEqual(profile.get_padding(2048), (16, 32))
        self.assertEqual(profile.get_normal_convention("unreal"), "directx")
        self.assertEqual(profile.get_normal_convention("godot"), "opengl")

    def test_unknown_category_raises(self) -> None:
        profile = load_profile("games_pc")
        with self.assertRaises(ProfileError):
            profile.get_budget("nonexistent_category")


class TestSecurity(unittest.TestCase):
    def test_token_file_0600_and_hmac(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / "mcp_token"
            written_path, token = write_token_file(token_path)
            self.assertEqual(written_path, token_path)
            if os.name == "posix":
                mode = stat.S_IMODE(token_path.stat().st_mode)
                self.assertEqual(mode, 0o600)
            self.assertEqual(read_token_file(token_path), token)

            if os.name == "posix":
                os.chmod(token_path, 0o644)
                with self.assertRaises(SecurityError):
                    read_token_file(token_path)

            ts = 1_700_000_000
            mac = compute_handshake_mac(token, "nonce-123", ts)
            self.assertTrue(verify_handshake_mac(token, "nonce-123", ts, mac, now=ts + 10))
            self.assertFalse(verify_handshake_mac(token, "nonce-123", ts, mac, now=ts + 999))
            self.assertFalse(verify_handshake_mac(token, "other", ts, mac, now=ts + 10))

    def test_exec_python_disabled_by_default(self) -> None:
        policy = ExecutionPolicy()
        with self.assertRaises(SecurityError):
            policy.require_exec_python()


class TestProvenanceAndReview(unittest.TestCase):
    def test_provenance_sidecar_and_license_check(self) -> None:
        self.assertTrue(is_commercial_safe("MIT"))
        self.assertTrue(is_commercial_safe("Apache-2.0"))
        self.assertFalse(is_commercial_safe("CC-BY-NC-4.0"))
        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / "SM_Crate.glb"
            asset.write_bytes(_make_minimal_glb({"asset": {"version": "2.0"}}))
            sidecar = write_provenance_for_asset(asset, category="prop_small", seed=42)
            self.assertTrue(sidecar.is_file())
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            self.assertTrue(data["commercial_safe"])
            self.assertEqual(data["seed"], 42)
            self.assertEqual(data["asset_file"], "SM_Crate.glb")

    def test_review_round_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "review.json"
            review = ReviewRound(
                asset_name="SM_Crate",
                reviewer_role="fresh-eye-reviewer",
                verdict="needs_revision",
                preview_images=["preview_045.png"],
                annotations=[ReviewAnnotation((0.0, 0.2, 0.5), "Minor seam on lid", "warning", 45)],
            )
            write_review_round(review, out)
            loaded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(loaded["verdict"], "needs_revision")
            self.assertEqual(len(loaded["annotations"]), 1)


class TestGltfAndQualityGate(unittest.TestCase):
    def test_glb_inspect_and_invalid_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "SM_Box.glb"
            glb.write_bytes(
                _make_minimal_glb(
                    {
                        "asset": {"version": "2.0"},
                        "meshes": [{}],
                        "materials": [{}],
                        "extensionsRequired": ["KHR_materials_clearcoat"],
                    }
                )
            )
            info = inspect_glb(glb, run_validator=False)
            self.assertEqual(info.version, 2)
            self.assertEqual(info.mesh_count, 1)
            self.assertEqual(info.extensions_required, ["KHR_materials_clearcoat"])

            bad = Path(tmp) / "bad.glb"
            bad.write_bytes(b"NOT_A_GLB_FILE_DATA_1234")
            with self.assertRaises(GltfFormatError):
                inspect_glb(bad, run_validator=False)

    def test_quality_gate_passes_valid_and_catches_issues(self) -> None:
        valid_scene = {
            "objects": [
                {
                    "name": "SM_Crate_Wood",
                    "type": "MESH",
                    "scale": [1.0, 1.0, 1.0],
                    "rotation_euler": [0.0, 0.0, 0.0],
                    "triangles": 1200,
                    "ngons": 0,
                    "non_manifold_edges": 0,
                    "zero_area_faces": 0,
                    "uv_maps": ["UVMap"],
                    "materials": ["M_Crate_Wood"],
                    "geometry_hash": "abc123",
                }
            ]
        }
        report = validate_scene_report(
            valid_scene,
            category="prop_medium",
            pre_material_hash={"SM_Crate_Wood": "abc123"},
        )
        self.assertTrue(report.passed)
        self.assertEqual(report.error_count, 0)

        bad_scene = {
            "objects": [
                {
                    "name": "bad mesh.001",
                    "type": "MESH",
                    "scale": [2.0, 1.0, 1.0],
                    "rotation_euler": [0.5, 0.0, 0.0],
                    "triangles": 9000,
                    "ngons": 3,
                    "non_manifold_edges": 2,
                    "zero_area_faces": 1,
                    "uv_maps": [],
                    "materials": ["M_A", "M_B", "M_C"],
                    "geometry_hash": "changed",
                }
            ]
        }
        bad_report = validate_scene_report(
            bad_scene,
            category="prop_medium",
            pre_material_hash={"bad mesh.001": "original"},
        )
        self.assertFalse(bad_report.passed)
        codes = {i.code for i in bad_report.issues}
        self.assertIn("NAME_HAS_SPACE", codes)
        self.assertIn("NAME_BLENDER_SUFFIX", codes)
        self.assertIn("GEO_NGONS", codes)
        self.assertIn("GEO_NON_MANIFOLD", codes)
        self.assertIn("TRANSFORM_UNAPPLIED_SCALE", codes)
        self.assertIn("UV_MISSING", codes)
        self.assertIn("BUDGET_TRIS_EXCEEDED", codes)
        self.assertIn("BUDGET_MATERIALS_EXCEEDED", codes)
        self.assertIn("GEO_HASH_CHANGED", codes)

    def test_texel_density_math(self) -> None:
        # 1 m^2 = 10,000 cm^2; 1024x1024 full UV -> 10.24 px/cm
        td = estimate_texel_density_px_per_cm(1.0, 1.0, 1024)
        self.assertAlmostEqual(td, 10.24, places=2)

    def test_advanced_geometry_qa_handles_obj(self) -> None:
        try:
            import trimesh  # noqa: F401
        except ImportError:
            self.skipTest("Optional dependency trimesh not installed")
        cube_a = (
            "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
            "v 0 0 1\nv 1 0 1\nv 1 1 1\nv 0 1 1\n"
            "f 1 2 3\nf 1 3 4\nf 5 7 6\nf 5 8 7\n"
            "f 1 5 6\nf 1 6 2\nf 2 6 7\nf 2 7 3\n"
            "f 3 7 8\nf 3 8 4\nf 4 8 5\nf 4 5 1\n"
        )
        # Disconnected tiny floater triangle far away from main cube.
        floater = "v 5 5 5\nv 5.1 5 5\nv 5 5.1 5\nf 9 10 11\n"
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.obj"
            dirty = Path(tmp) / "dirty.obj"
            clean.write_text(cube_a, encoding="utf-8")
            dirty.write_text(cube_a + floater, encoding="utf-8")

            rep_clean = detect_floaters(clean)
            self.assertTrue(rep_clean.available)
            self.assertEqual(rep_clean.floater_count, 0)

            rep_dirty = detect_floaters(dirty)
            self.assertTrue(rep_dirty.available)
            self.assertEqual(rep_dirty.floater_count, 1)

            hd = compute_hausdorff_distance(clean, clean, samples=1024)
            self.assertTrue(hd.available)
            self.assertLess(hd.max_distance_m, 1e-6, "a mesh is at no distance from itself")

            moved = clean.with_name("moved.obj")
            moved.write_text("".join(
                f"v {float(x) + 0.05} {y} {z}\n" if kind == "v" else f"{kind} {x} {y} {z}\n"
                for kind, x, y, z in (line.split()[:4] for line in cube_a.splitlines() if line.strip())
            ), encoding="utf-8")
            self.assertAlmostEqual(compute_hausdorff_distance(clean, moved).max_distance_m, 0.05, places=5)

    def test_asset_export_roundtrip_verify_uses_bridge(self) -> None:
        class FakeBridge:
            available = True
            blender_bin = "fake-blender"

            def __init__(self) -> None:
                self.calls: list[str] = []

            def run(self, command: str, params: dict | None = None) -> WorkerResult:
                self.calls.append(command)
                if command == "asset_export":
                    out = Path(params["output_path"])
                    out.write_bytes(_make_minimal_glb({"asset": {"version": "2.0"}}))
                    return WorkerResult(ok=True, command=command, data={"exported_path": str(out)})
                if command == "scene_import_mesh":
                    return WorkerResult(ok=True, command=command, data={"imported_objects": ["SM_Box"]})
                if command == "scene_inspect":
                    return WorkerResult(
                        ok=True,
                        command=command,
                        data={"objects": [{"name": "SM_Box", "type": "MESH", "triangles": 12}]},
                    )
                return WorkerResult(ok=False, command=command, error="unexpected")

        with tempfile.TemporaryDirectory() as tmp:
            bridge = FakeBridge()
            server = MeshMindMCPServer(bridge=bridge)  # type: ignore[arg-type]
            out = Path(tmp) / "SM_Box.glb"
            result = server.call_tool("asset_export", {"output_path": str(out)})
            self.assertEqual(bridge.calls, ["asset_export", "scene_import_mesh", "scene_inspect"])
            self.assertTrue(result["roundtrip"]["ok"])
            self.assertEqual(result["roundtrip"]["total_triangles"], 12)
            self.assertTrue(Path(result["provenance_path"]).is_file())


class TestMcpServerAndBridge(unittest.TestCase):
    def test_mcp_initialize_list_and_call(self) -> None:
        server = MeshMindMCPServer()
        init = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["serverInfo"]["name"], "meshmind")

        tools_resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        self.assertIn("profile_list", tool_names)
        self.assertIn("asset_validate", tool_names)
        self.assertNotIn("blender_exec_python", tool_names)

        call_resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "profile_list", "arguments": {}},
            }
        )
        self.assertFalse(call_resp["result"]["isError"])
        payload = json.loads(call_resp["result"]["content"][0]["text"])
        self.assertIn("games_pc", payload["profiles"])

    def test_mcp_notifications_never_emit_responses(self) -> None:
        import io

        server = MeshMindMCPServer()
        for notification in (
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "notifications/roots/list_changed"},
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
            {"jsonrpc": "2.0", "id": None, "method": "notifications/roots/list_changed"},
            {"jsonrpc": "2.0", "method": "custom/event"},
        ):
            self.assertIsNone(server.handle_jsonrpc(notification), str(notification))

        # Unknown request *with* a valid id still returns -32601 with that exact id.
        unknown = server.handle_jsonrpc({"jsonrpc": "2.0", "id": "req-42", "method": "roots/list"})
        self.assertIsNotNone(unknown)
        self.assertEqual(unknown["id"], "req-42")
        self.assertEqual(unknown["error"]["code"], -32601)

        # End-to-end stdio stream: notifications produce zero lines on stdout.
        frames = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "notifications/roots/list_changed"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        ]
        stdin = io.StringIO("\n".join(json.dumps(f) for f in frames) + "\n")
        stdout = io.StringIO()
        server.serve_stdio(stdin=stdin, stdout=stdout)
        lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual([msg["id"] for msg in lines], [1, 2])

    def test_bridge_blocks_exec_python_by_default(self) -> None:
        bridge = BlenderBridge()
        with self.assertRaises(SecurityError):
            bridge.run("blender_exec_python", {"code": "result = 1"})

    def test_bridge_disables_autoexec_by_default(self) -> None:
        bridge = BlenderBridge(blender_bin="/usr/bin/env")
        args_default = bridge.build_command_args(Path("req.json"), Path("resp.json"))
        self.assertIn("--disable-autoexec", args_default)
        self.assertNotIn("--enable-autoexec", args_default)

        bridge_trusted = BlenderBridge(blender_bin="/usr/bin/env", allow_autoexec=True)
        args_trusted = bridge_trusted.build_command_args(Path("req.json"), Path("resp.json"))
        self.assertIn("--enable-autoexec", args_trusted)

    def test_sculta_bridge_and_mcp_handoff(self) -> None:
        bridge_missing = ScultaBridge(command=[])
        self.assertFalse(bridge_missing.available)

        bridge_cmd = ScultaBridge(command=["sculta"])
        args = bridge_cmd.build_eval_args(Path("base.sculta"), Path("base.glb"), strict=True)
        self.assertEqual(
            args, ["sculta", "eval", "--strict", "--scene", "--out", "base.glb", "base.sculta"]
        )

        class FakeSculta:
            available = True
            command = ["sculta"]

            def eval_script(self, script_path: Path, output_path: Path, **_options: object) -> ScultaResult:
                output_path.write_bytes(_make_minimal_glb({"asset": {"version": "2.0"}}))
                return ScultaResult(
                    ok=True,
                    output_path=str(output_path),
                    script_sha256="deadbeef",
                )

        class FakeBlender:
            available = True
            blender_bin = "fake-blender"

            def __init__(self) -> None:
                self.calls: list[tuple[str, dict]] = []

            def run(self, command: str, params: dict | None = None) -> WorkerResult:
                self.calls.append((command, dict(params or {})))
                return WorkerResult(ok=True, command=command, data={"imported_objects": ["SM_Part"]})

        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "part.sculta"
            script.write_text("box(1, 1, 1)", encoding="utf-8")
            glb_out = Path(tmp) / "part.glb"
            blend_out = Path(tmp) / "part.blend"

            fake_blender = FakeBlender()
            server = MeshMindMCPServer(
                bridge=fake_blender,  # type: ignore[arg-type]
                sculta_bridge=FakeSculta(),  # type: ignore[arg-type]
            )
            status = server.call_tool("sculta_status", {})
            self.assertTrue(status["available"])
            self.assertEqual(status["minimum_recommended_version"], "0.6.0")

            handoff = server.call_tool(
                "sculta_prototype_to_blender",
                {
                    "script_path": str(script),
                    "glb_out": str(glb_out),
                    "blend_out": str(blend_out),
                },
            )
            self.assertEqual(handoff["script_sha256"], "deadbeef")
            self.assertEqual(handoff["imported_objects"], ["SM_Part"])
            self.assertEqual(fake_blender.calls[0][0], "scene_import_mesh")
            self.assertTrue(fake_blender.calls[0][1]["normalize_on_import"])

    @unittest.skipUnless(find_blender_executable(), "Blender executable not installed")
    def test_blender_worker_smoke(self) -> None:
        bridge = BlenderBridge()
        res = bridge.run("scene_inspect")
        self.assertTrue(res.ok, res.error)

    @unittest.skipUnless(find_blender_executable(), "Blender executable not installed")
    def test_blender_pipeline_roundtrip_export(self) -> None:
        server = MeshMindMCPServer()
        with tempfile.TemporaryDirectory() as tmp:
            blend_path = str(Path(tmp) / "crate.blend")
            glb_path = str(Path(tmp) / "SM_Crate.glb")

            created = server.call_tool(
                "mesh_create_primitive",
                {
                    "primitive": "cube",
                    "name": "SM_Crate",
                    "size": 1.0,
                    "location": [0.0, 0.0, 0.5],
                    "blend_out": blend_path,
                },
            )
            self.assertEqual(created["object_name"], "SM_Crate")

            server.call_tool(
                "asset_normalize_transforms",
                {"blend_in": blend_path, "blend_out": blend_path},
            )
            server.call_tool(
                "mesh_repair",
                {"blend_in": blend_path, "blend_out": blend_path},
            )
            server.call_tool(
                "uv_unwrap_and_pack",
                {
                    "blend_in": blend_path,
                    "blend_out": blend_path,
                    "texture_resolution": 1024,
                    "gutter_px": 8,
                },
            )
            exported = server.call_tool(
                "asset_export",
                {
                    "blend_in": blend_path,
                    "output_path": glb_path,
                    "category": "prop_small",
                    "roundtrip_verify": True,
                    "write_provenance": True,
                },
            )
            self.assertTrue(Path(glb_path).is_file())
            self.assertTrue(exported["roundtrip"]["ok"])
            self.assertGreater(exported["roundtrip"]["total_triangles"], 0)
            self.assertTrue(Path(exported["provenance_path"]).is_file())

            report = server.call_tool(
                "asset_validate",
                {"blend_in": blend_path, "category": "prop_small", "glb_path": glb_path},
            )
            self.assertEqual(report["error_count"], 0, report["issues"])

            # Verify Cycles PBR bake + ORM packing on real Blender 5.x
            bake_dir = Path(tmp) / "maps"
            baked = server.call_tool(
                "bake_pbr_maps",
                {
                    "blend_in": blend_path,
                    "low_object": "SM_Crate",
                    "output_dir": str(bake_dir),
                    "resolution": 64,
                    "samples": 2,
                },
            )
            for key in ("base_color", "normal", "ao", "roughness", "orm"):
                self.assertTrue(Path(baked["baked_maps"][key]).is_file(), key)

            # Verify headless preview rendering (lit + culling_magenta)
            preview_dir = Path(tmp) / "previews"
            prev_lit = server.call_tool(
                "render_preview_views",
                {
                    "blend_in": blend_path,
                    "output_dir": str(preview_dir),
                    "mode": "lit",
                    "angles_deg": [45],
                    "resolution": [128, 128],
                    "samples": 4,
                },
            )
            self.assertTrue(Path(prev_lit["images"][0]).is_file())

            prev_cull = server.call_tool(
                "render_preview_views",
                {
                    "blend_in": blend_path,
                    "output_dir": str(preview_dir),
                    "mode": "culling_magenta",
                    "angles_deg": [45],
                    "resolution": [128, 128],
                    "samples": 2,
                },
            )
            self.assertTrue(Path(prev_cull["images"][0]).is_file())


if __name__ == "__main__":
    unittest.main()
