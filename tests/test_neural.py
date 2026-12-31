"""Unit tests for Phase 2 neural adapter registry, license guardrails and MCP tools."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from meshmind.mcp_server import MeshMindMCPServer  # noqa: E402
from meshmind.neural import (  # noqa: E402
    NeuralAdapter,
    NeuralRequest,
    NeuralResult,
    SubprocessNeuralAdapter,
    available_perceptual_backends,
    check_image_similarity,
    create_default_registry,
    slice_prop_sheet,
    validate_background_remover,
)
from meshmind.neural.subprocess_adapter import parse_command_template, render_command  # noqa: E402


class _DummyAdapter(NeuralAdapter):
    def __init__(self, spec) -> None:
        self.spec = spec
        self.last_request: NeuralRequest | None = None

    def is_available(self) -> bool:
        return True

    def generate(self, request: NeuralRequest) -> NeuralResult:
        self.last_request = request
        request.output_path.write_bytes(b"glTF-dummy")
        return NeuralResult(
            ok=True,
            backend_id=self.spec.id,
            output_path=str(request.output_path),
            license_id=self.spec.license.license_id,
            commercial_safe=self.spec.license.commercial_safe,
            seed=request.seed,
            metadata={"background_remover": request.background_remover},
        )


class TestNeuralRegistry(unittest.TestCase):
    def test_default_catalog_separates_mit_and_opt_in(self) -> None:
        registry = create_default_registry()
        all_ids = {b["id"] for b in registry.list_backends()}
        self.assertEqual(
            all_ids,
            {"pixal3d", "trellis2", "partcrafter", "triposr", "sf3d", "hunyuan3d"},
        )
        safe_ids = {b["id"] for b in registry.list_backends(commercial_only=True)}
        self.assertEqual(safe_ids, {"pixal3d", "trellis2", "partcrafter", "triposr"})
        default_ids = {b["id"] for b in registry.list_backends(include_opt_in=False)}
        self.assertEqual(default_ids, safe_ids)

    def test_blocks_non_commercial_background_remover(self) -> None:
        for bad in ("bria-rmbg-2.0", "BRIA_RMBG_2", "rmbg-2.0"):
            with self.assertRaises(ValueError):
                validate_background_remover(bad)
        for good in ("birefnet-lite", "rembg", "none"):
            self.assertEqual(validate_background_remover(good), good)

    def test_requires_opt_in_for_restricted_backends(self) -> None:
        registry = create_default_registry()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.glb"
            img = Path(tmp) / "ref.png"
            img.write_bytes(b"png")
            for restricted in ("sf3d", "hunyuan3d"):
                with self.assertRaises(PermissionError):
                    registry.generate(
                        NeuralRequest(backend_id=restricted, output_path=out, image_path=img)
                    )
            # With explicit opt-in, returns structured unavailable result (no local plugin)
            res = registry.generate(
                NeuralRequest(
                    backend_id="hunyuan3d",
                    output_path=out,
                    prompt="wooden crate",
                    accept_restricted_license=True,
                )
            )
            self.assertFalse(res.ok)
            self.assertFalse(res.commercial_safe)
            self.assertTrue(any("Tencent-Hunyuan-Community" in w for w in res.warnings))

    def test_image_only_backend_requires_image_path(self) -> None:
        registry = create_default_registry()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                registry.generate(
                    NeuralRequest(
                        backend_id="pixal3d",
                        output_path=Path(tmp) / "out.glb",
                        prompt="chair",
                    )
                )

    def test_mcp_tools_with_registered_adapter(self) -> None:
        registry = create_default_registry()
        adapter = _DummyAdapter(registry.get_spec("pixal3d"))
        registry.register_adapter(adapter)
        server = MeshMindMCPServer(neural_registry=registry)

        tool_names = {t["name"] for t in server.list_tools()}
        self.assertIn("neural_list_backends", tool_names)
        self.assertIn("neural_generate_asset", tool_names)

        listed = server.call_tool("neural_list_backends", {"commercial_only": True})
        pixal = next(b for b in listed["backends"] if b["id"] == "pixal3d")
        self.assertTrue(pixal["available"])
        self.assertTrue(pixal["license"]["commercial_safe"])

        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "chair.png"
            out = Path(tmp) / "chair.glb"
            img.write_bytes(b"png")
            gen = server.call_tool(
                "neural_generate_asset",
                {
                    "backend_id": "pixal3d",
                    "image_path": str(img),
                    "output_path": str(out),
                    "seed": 42,
                    "pixel_match": True,
                },
            )
            self.assertTrue(gen["ok"])
            self.assertTrue(gen["commercial_safe"])
            self.assertEqual(gen["seed"], 42)
            self.assertTrue(out.is_file())
            self.assertIn("mesh_repair", gen["next_pipeline_steps"])
            self.assertIn("asset_validate", gen["next_pipeline_steps"])
            assert adapter.last_request is not None
            self.assertTrue(adapter.last_request.pixel_match)


class TestSubprocessAndHelpers(unittest.TestCase):
    def test_command_template_parsing_and_rendering(self) -> None:
        self.assertEqual(parse_command_template('["tool", "--out", "{output}"]'), ["tool", "--out", "{output}"])
        self.assertEqual(parse_command_template("tool --in {image}"), ["tool", "--in", "{image}"])
        req = NeuralRequest(
            backend_id="pixal3d",
            output_path=Path("/tmp/out.glb"),
            image_path=Path("/tmp/in.png"),
            seed=7,
        )
        rendered = render_command(["tool", "--in", "{image}", "--out", "{output}", "--seed", "{seed}"], req)
        self.assertEqual(rendered, ["tool", "--in", "/tmp/in.png", "--out", "/tmp/out.glb", "--seed", "7"])

        # Literal replacement preserves `{}` in prompts and drops omitted optional flags.
        req_no_seed = NeuralRequest(
            backend_id="hunyuan3d",
            output_path=Path("/tmp/out.glb"),
            prompt="crate {ornate: 2}",
            seed=None,
        )
        rendered_no_seed = render_command(
            ["tool", "--prompt", "{prompt}", "--seed", "{seed}", "--seed={seed}", "--out", "{output}"],
            req_no_seed,
        )
        self.assertEqual(rendered_no_seed, ["tool", "--prompt", "crate {ornate: 2}", "--out", "/tmp/out.glb"])

    def test_missing_input_image_raises_file_not_found(self) -> None:
        registry = create_default_registry()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                registry.generate(
                    NeuralRequest(
                        backend_id="pixal3d",
                        output_path=Path(tmp) / "out.glb",
                        image_path=Path(tmp) / "does_not_exist.png",
                    )
                )

    def test_neural_provenance_enforcement_and_doctor(self) -> None:
        import io
        import contextlib
        from meshmind.__main__ import main as cli_main
        from meshmind.blender_bridge import BlenderBridge, WorkerResult

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli_main(["doctor"]), 0)
        doc = json.loads(buf.getvalue())
        self.assertEqual({b["id"] for b in doc["neural_backends"]}, {"pixal3d", "trellis2", "partcrafter", "triposr", "sf3d", "hunyuan3d"})
        self.assertIn("pillow", doc["perceptual_backends"])

        with tempfile.TemporaryDirectory() as tmp:
            exported = Path(tmp) / "SM_Rock.glb"
            exported.write_bytes(b"glTF-mock")

            class _FakeBridge(BlenderBridge):
                def __init__(self, sources):
                    super().__init__(blender_bin="/bin/true")
                    self._sources = sources

                def run(self, command, params):
                    return WorkerResult(
                        ok=True,
                        command=command,
                        data={
                            "exported_path": str(exported),
                            "exported_meshes": ["SM_Rock"],
                            "sources": self._sources,
                            "blender_version": "5.2.6",
                        },
                    )

            # 1) MIT neural source -> automatically commercial_safe=True with MIT license.
            srv_mit = MeshMindMCPServer(
                bridge=_FakeBridge([{"kind": "neural", "backend": "pixal3d", "license": "MIT", "file": "raw.glb"}])
            )
            out_mit = srv_mit.call_tool(
                "asset_export",
                {"output_path": str(exported), "roundtrip_verify": False},
            )
            prov_mit = json.loads(Path(out_mit["provenance_path"]).read_text())
            self.assertTrue(prov_mit["commercial_safe"])
            self.assertEqual(prov_mit["license"], "MIT")
            self.assertEqual(prov_mit["upstream_generator"], "pixal3d")

            # 2) Restricted neural source (hunyuan3d) -> locked commercial_safe=False even if caller passes license_id="MIT".
            srv_rest = MeshMindMCPServer(
                bridge=_FakeBridge(
                    [{"kind": "neural", "backend": "hunyuan3d", "license": "Tencent-Hunyuan-Community", "file": "raw.glb"}]
                )
            )
            out_rest = srv_rest.call_tool(
                "asset_export",
                {"output_path": str(exported), "roundtrip_verify": False, "license_id": "MIT"},
            )
            prov_rest = json.loads(Path(out_rest["provenance_path"]).read_text())
            self.assertFalse(prov_rest["commercial_safe"])

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
    def test_subprocess_adapter_runs_and_hashes_output(self) -> None:
        from PIL import Image

        script = "import pathlib, sys; pathlib.Path(sys.argv[1]).write_bytes(b'glTF-bytes')"
        template = json.dumps([sys.executable, "-c", script, "{output}"])
        with mock.patch.dict(os.environ, {"MESHMIND_PIXAL3D_CMD": template}):
            registry = create_default_registry()
            with tempfile.TemporaryDirectory() as tmp:
                img = Path(tmp) / "ref.png"
                out = Path(tmp) / "gen.glb"
                # Cut out: Pixal3D would remove a background with a non-commercial model.
                cutout = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
                cutout.paste((200, 60, 30, 255), (8, 8, 24, 24))
                cutout.save(img)
                res = registry.generate(
                    NeuralRequest(backend_id="pixal3d", output_path=out, image_path=img, seed=9)
                )
                self.assertTrue(res.ok, res.error)
                self.assertTrue(res.commercial_safe)
                self.assertEqual(res.metadata["output_bytes"], len(b"glTF-bytes"))
                self.assertEqual(len(res.metadata["output_sha256"]), 64)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
    def test_subprocess_adapter_reports_error_on_failure(self) -> None:
        from PIL import Image

        registry = create_default_registry()
        adapter = SubprocessNeuralAdapter(
            registry.get_spec("triposr"),
            [sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "ref.png"
            out = Path(tmp) / "gen.glb"
            cutout = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
            cutout.paste((255, 0, 0, 255), (2, 2, 6, 6))
            cutout.save(img)
            res = adapter.generate(NeuralRequest(backend_id="triposr", output_path=out, image_path=img))
            self.assertFalse(res.ok)
            self.assertIn("boom", res.error or "")

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
    def test_prop_sheet_slicer_and_image_similarity(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.png"
            out_dir = Path(tmp) / "cells"
            grid = Image.new("RGB", (64, 64), (128, 64, 32))
            for x in (8, 40):
                for y in (8, 40):
                    grid.paste((20, 160, 220), (x, y, x + 16, y + 16))
            grid.save(sheet)
            manifest = slice_prop_sheet(sheet, out_dir, rows=2, cols=2, prefix="SM_Crate")
            self.assertEqual(len(manifest["cells"]), 4)
            self.assertTrue(Path(manifest["manifest_path"]).is_file())
            self.assertTrue(Path(manifest["cells"][0]["image_path"]).is_file())

            if available_perceptual_backends()["numpy"]:
                sim = check_image_similarity(
                    Path(manifest["cells"][0]["image_path"]),
                    Path(manifest["cells"][1]["image_path"]),
                    size=16,
                )
                self.assertTrue(sim["available"])
                self.assertAlmostEqual(sim["rmse_norm"], 0.0, places=5)
                self.assertAlmostEqual(sim["cosine_similarity"], 1.0, places=5)


if __name__ == "__main__":
    unittest.main()
