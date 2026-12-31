"""Phase 2 outside Blender: what the 0.4.0 let through."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from meshmind.blender_bridge import BlenderBridge, WorkerResult  # noqa: E402
from meshmind.mcp_server import MeshMindMCPServer  # noqa: E402
from meshmind.neural import (  # noqa: E402
    NeuralRequest,
    SubprocessNeuralAdapter,
    check_image_similarity,
    compute_chamfer_distance,
    create_default_registry,
    slice_prop_sheet,
)
from meshmind.neural.subprocess_adapter import parse_command_template, render_command  # noqa: E402

HAS_PILLOW = importlib.util.find_spec("PIL") is not None
WRITE = "import sys, pathlib; pathlib.Path(sys.argv[1]).write_bytes(b'glTF new')"


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class Case(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / "SM_X.glb"
        # No rembg from the machine that runs the tests.
        patch = mock.patch("meshmind.neural.background.shutil.which", return_value=None)
        patch.start()
        self.addCleanup(patch.stop)

    def picture(self, name: str = "in.png", *, cut: bool = True) -> Path:
        from PIL import Image

        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0) if cut else (255, 255, 255, 255))
        image.paste((200, 60, 30, 255), (16, 16, 48, 48))
        image.save(self.dir / name)
        return self.dir / name

    def run_tool(self, code: str, *args: str, backend: str = "triposr", cut: bool = True, timeout: float = 30, **request):
        spec = create_default_registry().get_spec(backend)
        adapter = SubprocessNeuralAdapter(spec, [sys.executable, "-c", code, *(args or ("{output}",))], timeout_seconds=timeout)
        return adapter.generate(NeuralRequest(backend, self.out, image_path=self.picture(cut=cut), **request))


class TestAdapter(Case):
    def test_file_of_an_earlier_run_is_not_a_result(self) -> None:
        self.out.write_bytes(b"glTF old")
        result = self.run_tool("pass")
        self.assertFalse(result.ok)
        self.assertEqual(self.out.read_bytes(), b"glTF old", "a failed run destroyed the mesh that was there")
        self.assertTrue(self.run_tool(WRITE).ok)
        self.assertEqual(self.out.read_bytes(), b"glTF new")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["SM_X.glb", "in.png"])

    def test_error_page_is_not_a_mesh(self) -> None:
        result = self.run_tool("import sys; open(sys.argv[1], 'w').write('<html>')")
        self.assertIn("not a GLB", result.error or "")
        self.assertFalse(self.out.exists())

    def test_tools_that_choose_the_file_name(self) -> None:
        # TripoSR and SF3D write <folder>/0/mesh.glb; PartCrafter writes each part and object.glb.
        code = (
            "import sys, pathlib; d = pathlib.Path(sys.argv[1]) / 'x'; d.mkdir()\n"
            "for n in sys.argv[2:]: (d / n).write_bytes(b'glTF ' + n.encode())"
        )
        self.assertTrue(self.run_tool(code, "{output_dir}", "mesh.glb", "input.png").ok)
        self.assertTrue(self.run_tool(code, "{output_dir}", "part_00.glb", "part_01.glb", "object.glb").ok)
        self.assertEqual(self.out.read_bytes(), b"glTF object.glb")
        self.assertIn("part_00.glb", self.run_tool(code, "{output_dir}", "part_00.glb", "part_01.glb").error or "")
        self.assertIn("mesh.obj", self.run_tool(code, "{output_dir}", "mesh.obj").error or "")

    @unittest.skipIf(os.name == "nt", "process groups are of POSIX")
    def test_timeout_ends_what_the_wrapper_started(self) -> None:
        mark = self.dir / "alive"
        child = f"import time, pathlib; time.sleep(2); pathlib.Path({str(mark)!r}).write_text('x')"
        result = self.run_tool(f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])", timeout=0.7)
        self.assertIn("timed out", result.error or "")
        time.sleep(2)
        self.assertFalse(mark.exists(), "the child of the wrapper went on after the timeout")

    def test_tool_cannot_read_the_messages_of_the_server(self) -> None:
        self.assertTrue(self.run_tool("import sys; assert sys.stdin.read() == ''\n" + WRITE).ok)

    def test_folder_of_the_tool(self) -> None:
        (self.dir / "repo").mkdir()
        code = "import os; assert os.path.basename(os.getcwd()) == 'repo'\n" + WRITE
        with mock.patch.dict(os.environ, {"MESHMIND_TRIPOSR_CWD": str(self.dir / "repo")}):
            self.assertTrue(self.run_tool(code).ok)
        with mock.patch.dict(os.environ, {"MESHMIND_TRIPOSR_CWD": str(self.dir / "gone")}):
            self.assertIn("not found", self.run_tool(code).error or "")

    def test_prompt_is_literal(self) -> None:
        request = NeuralRequest("hunyuan3d", self.out, prompt="a {output} with {seed}", seed=3)
        self.assertEqual(render_command(["t", "--p={prompt}"], request), ["t", "--p=a {output} with {seed}"])
        request = NeuralRequest("hunyuan3d", self.out, prompt="x")
        self.assertEqual(render_command(["t", "--fast", "--seed", "{seed}", "{prompt}"], request), ["t", "--fast", "x"])

    def test_only_glb_is_accepted(self) -> None:
        self.out = self.dir / "SM_X.obj"
        self.assertIn(".glb", self.run_tool(WRITE).error or "")

    def test_program_inside_the_folder_of_the_tool(self) -> None:
        repo = self.dir / "repo"
        repo.mkdir()
        name = "gen.cmd" if os.name == "nt" else "gen.sh"
        (repo / name).write_text(f'@"{sys.executable}" %*\n' if os.name == "nt" else f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        (repo / name).chmod(0o755)
        (repo / "w.py").write_text(WRITE)
        env = {"MESHMIND_TRIPOSR_CWD": str(repo), "MESHMIND_TRIPOSR_CMD": json.dumps([f"./{name}", "w.py", "{output}"])}
        with mock.patch.dict(os.environ, env):
            result = create_default_registry().generate(NeuralRequest("triposr", self.out, image_path=self.picture()))
        self.assertTrue(result.ok, result.error)

    def test_windows_paths(self) -> None:
        raw = r'"C:\my tools\run.exe" --in {image}'
        self.assertEqual(parse_command_template(raw, windows=True), [r"C:\my tools\run.exe", "--in", "{image}"])
        self.assertEqual(parse_command_template(r'C:\t.exe --o="C:\a b\{output}"', windows=True), [r"C:\t.exe", r"--o=C:\a b\{output}"])

    def test_typo_in_one_variable_does_not_stop_the_server(self) -> None:
        for bad in ('["tool"', "tool 'x", '{"a": 1}]'):
            with self.subTest(bad), mock.patch.dict(os.environ, {"MESHMIND_TRIPOSR_CMD": bad, "MESHMIND_NEURAL_TIMEOUT": "0"}):
                listed = MeshMindMCPServer().call_tool("neural_list_backends")["backends"]
                self.assertFalse(next(b for b in listed if b["id"] == "pixal3d")["available"])


class TestBackground(Case):
    def test_backend_with_a_non_commercial_remover_needs_a_cutout(self) -> None:
        for backend in ("triposr",):
            refused = self.run_tool(WRITE, backend=backend, cut=False)
            self.assertIn("RMBG-2.0", refused.error or "")
            # Asking for no remover, or naming one in the command, does not turn off the one inside.
            self.assertFalse(self.run_tool(WRITE, "{output}", "{bg_remover}", backend=backend, cut=False, background_remover="none").ok)
            clean = self.run_tool(WRITE, backend=backend)
            self.assertTrue(clean.commercial_safe)
            self.assertIn("already cut out", clean.metadata["background_remover"])

    def test_official_version_with_a_non_commercial_exporter(self) -> None:
        for backend in ("pixal3d", "trellis2"):
            self.assertIn("nvdiffrast", self.run_tool(WRITE, backend=backend).error or "")
            result = self.run_tool(WRITE, backend=backend, accept_restricted_license=True)
            self.assertTrue(result.ok, result.error)
            self.assertFalse(result.commercial_safe)
            self.assertIn("nvdiffrast", result.license_id)

    def test_versions_made_for_commercial_use(self) -> None:
        for script, proof in (("tools/generate_commercial.py", "tools/commercial_guard.py"), ("generate.py", "shims/nvdiffrast/torch.py")):
            with self.subTest(script):
                repo = self.dir / Path(script).stem
                (repo / script).parent.mkdir(parents=True, exist_ok=True)
                (repo / script).write_text(WRITE)

                def run(*more: str):
                    env = {"MESHMIND_TRELLIS2_CWD": str(repo), "MESHMIND_TRELLIS2_CMD": json.dumps([sys.executable, script, "{output}", *more])}
                    with mock.patch.dict(os.environ, env):
                        registry = create_default_registry()
                        listed = {b["id"]: b for b in registry.list_backends()}["trellis2"]["commercial_safe_as_configured"]
                        result = registry.generate(NeuralRequest("trellis2", self.out, image_path=self.picture(cut=False)))
                    self.assertEqual(listed, result.ok)
                    return result

                self.assertFalse(run().ok, "the name of the script alone was taken as proof")
                (repo / proof).parent.mkdir(parents=True, exist_ok=True)
                (repo / proof).write_text("")
                result = run()
                self.assertTrue(result.ok, result.error)
                self.assertTrue(result.commercial_safe)
                self.assertEqual(result.license_id, "MIT")
                self.assertFalse(run("--rembg", "rmbg2").ok)

    def test_other_version_is_declared_by_who_configures_it(self) -> None:
        with mock.patch.dict(os.environ, {"MESHMIND_PIXAL3D_COMMERCIAL": "1"}):
            self.assertTrue(self.run_tool(WRITE, backend="pixal3d", cut=False).commercial_safe)

    def test_tool_always_receives_a_cutout_in_rgba(self) -> None:
        from PIL import Image

        # The generators only trust the transparency of an RGBA file.
        code = "import sys; from PIL import Image; p = Image.open(sys.argv[2]); assert p.mode == 'RGBA' and p.getpixel((0, 0))[3] == 0\n" + WRITE
        spec = create_default_registry().get_spec("triposr")
        adapter = SubprocessNeuralAdapter(spec, [sys.executable, "-c", code, "{output}", "{image}"])
        source = Image.open(self.picture())
        for name, make in {
            "gray.png": lambda: source.convert("LA"),
            "palette.png": lambda: source.quantize(8),
            "old.gif": lambda: source,
        }.items():
            make().save(self.dir / name)
            with self.subTest(name):
                result = adapter.generate(NeuralRequest("triposr", self.out, image_path=self.dir / name))
                self.assertTrue(result.ok, result.error)

    def test_agreeing_does_not_make_it_commercial(self) -> None:
        result = self.run_tool(WRITE, cut=False, accept_restricted_license=True)
        self.assertTrue(result.ok)
        self.assertFalse(result.commercial_safe)
        self.assertIn("RMBG", result.license_id)

    def test_partcrafter_is_restricted_only_with_its_option(self) -> None:
        self.assertTrue(self.run_tool(WRITE, backend="partcrafter", cut=False).commercial_safe)
        self.assertFalse(self.run_tool(WRITE, "{output}", "--rmbg", backend="partcrafter", cut=False).ok)

    def test_rembg_makes_the_cutout(self) -> None:
        fake = self.dir / ("rembg.cmd" if os.name == "nt" else "rembg")
        script = self.dir / "fake.py"
        script.write_text(
            "import sys\nfrom PIL import Image\nassert sys.argv[1:4] == ['i', '-m', 'birefnet-general-lite']\n"
            "p = Image.open(sys.argv[4]).convert('RGBA'); p.putpixel((0, 0), (0, 0, 0, 0)); p.save(sys.argv[5])\n"
        )
        fake.write_text(f'@"{sys.executable}" "{script}" %*\n' if os.name == "nt" else f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        fake.chmod(0o755)
        code = "import sys; from PIL import Image; assert Image.open(sys.argv[2]).getpixel((0, 0))[3] == 0\n" + WRITE
        with mock.patch.dict(os.environ, {"MESHMIND_REMBG_BIN": str(fake)}):
            result = self.run_tool(code, "{output}", "{image}", cut=False)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.metadata["background_remover"], "birefnet-lite")


class FakeBridge(BlenderBridge):
    """Keeps what the worker would receive, and exports with those sources."""

    def __init__(self, folder: Path) -> None:
        super().__init__(blender_bin=sys.executable)
        self.folder, self.sources, self.received = folder, [], {}

    def run(self, command: str, params: dict | None = None) -> WorkerResult:
        params = params or {}
        if command == "scene_import_mesh":
            self.received = params
            self.sources = params.get("sources") or [{"kind": "external", "file": Path(params["path"]).name}]
            return WorkerResult(ok=True, command=command, data={"imported_objects": ["SM_X"], "warnings": []})
        exported = self.folder / "final.glb"
        exported.write_bytes(b"glTF")
        return WorkerResult(ok=True, command=command, data={
            "exported_path": str(exported), "exported_meshes": ["SM_X"], "sources": [dict(s) for s in self.sources], "blender_version": "5.2.6"})


class TestLicenseFollowsTheMesh(Case):
    def server(self, backend: str = "triposr") -> MeshMindMCPServer:
        registry = create_default_registry()
        registry.register_adapter(SubprocessNeuralAdapter(registry.get_spec(backend), [sys.executable, "-c", WRITE, "{output}"]))
        return MeshMindMCPServer(bridge=FakeBridge(self.dir), neural_registry=registry)

    def generate(self, server: MeshMindMCPServer, **args) -> dict:
        return server.call_tool("neural_generate_asset", {
            "backend_id": "triposr", "image_path": str(self.picture()), "output_path": str(self.out), **args})

    def record(self, server: MeshMindMCPServer, **args) -> dict:
        out = server.call_tool("asset_export", {"output_path": "x.glb", "roundtrip_verify": False, **args})
        return json.loads(Path(out["provenance_path"]).read_text())

    def test_license_of_the_picture_counts(self) -> None:
        server = self.server()
        made = self.generate(server, blend_out="x.blend", seed=7)
        self.assertIn("image_license_id", " ".join(made["warnings"]))
        self.assertFalse(self.record(server, license_id="MIT")["commercial_safe"])
        self.generate(server, blend_out="x.blend", seed=7, image_license_id="own-work")
        record = self.record(server)
        self.assertTrue(record["commercial_safe"])
        self.assertEqual((record["license"], record["seed"], record["upstream_generator"]), ("MIT", 7, "triposr"))

    def test_importing_later_does_not_wash_the_license(self) -> None:
        server = self.server("sf3d")
        self.generate(server, backend_id="sf3d", accept_restricted_license=True, image_license_id="own-work")
        server.call_tool("scene_import_mesh", {"path": str(self.out)})
        record = self.record(server, license_id="MIT")
        self.assertFalse(record["commercial_safe"])
        self.assertIn("Stability", " ".join(record["notes"]))
        self.out.write_bytes(b"glTF of somebody else")
        server.call_tool("scene_import_mesh", {"path": str(self.out)})
        self.assertEqual(self.record(server)["license"], "unknown")

    def test_caller_cannot_invent_the_origin(self) -> None:
        server = self.server()
        self.out.write_bytes(b"glTF")
        for lie in ({"sources": [{"kind": "neural", "license": "MIT"}]}, {"source_kind": "procedural"}):
            server.call_tool("scene_import_mesh", {"path": str(self.out), **lie})
            self.assertNotIn("source_kind", server.bridge.received)
            self.assertFalse(self.record(server)["commercial_safe"])

    def test_copy_under_another_name_keeps_the_license(self) -> None:
        server = self.server("sf3d")
        self.generate(server, backend_id="sf3d", accept_restricted_license=True, image_license_id="own-work")
        copy = self.dir / "mine.glb"
        copy.write_bytes(self.out.read_bytes())
        server.call_tool("scene_import_mesh", {"path": str(copy)})
        self.assertFalse(self.record(server, license_id="MIT")["commercial_safe"])

    def test_forgotten_license_can_be_said_on_export(self) -> None:
        server = self.server()
        self.generate(server, blend_out="x.blend")
        self.assertIn("source_licenses", " ".join(self.record(server)["notes"]))
        self.assertTrue(self.record(server, source_licenses={"in.png": "CC0"})["commercial_safe"])
        credited = self.record(server, source_licenses={"in.png": "CC BY 4.0"})
        self.assertTrue(credited["commercial_safe"])
        self.assertIn("Name the author", " ".join(credited["notes"]))
        restricted = self.server("sf3d")
        self.generate(restricted, backend_id="sf3d", accept_restricted_license=True, blend_out="x.blend")
        self.assertFalse(self.record(restricted, source_licenses={"in.png": "CC0", "SM_X.glb": "MIT"})["commercial_safe"])

    def test_text_false_is_not_an_agreement(self) -> None:
        with self.assertRaises(PermissionError):
            self.generate(self.server("sf3d"), backend_id="sf3d", accept_restricted_license="false")

    def test_next_steps(self) -> None:
        failed = MeshMindMCPServer(bridge=FakeBridge(self.dir)).call_tool("neural_generate_asset", {
            "backend_id": "triposr", "image_path": str(self.picture()), "output_path": str(self.out)})
        self.assertEqual((failed["ok"], failed["next_pipeline_steps"]), (False, []))
        steps = self.generate(self.server(), pixel_match=True)["next_pipeline_steps"]
        order = ["scene_import_mesh", "uv_unwrap_and_pack", "neural_pixel_match", "bake_pbr_maps", "asset_export", "asset_validate"]
        self.assertEqual([s for s in steps if s in order], order)


class TestPropSheet(Case):
    def sheet(self, width: int, height: int, props: list[tuple[int, int, int, int]], mode: str = "RGB") -> Path:
        from PIL import Image

        image = Image.new("RGB", (width, height), "white")
        for box in props:
            image.paste((60, 90, 200), box)
        path = self.dir / f"sheet.{'jpg' if mode == 'CMYK' else 'png'}"
        image.convert(mode).save(path)
        return path

    def test_cells_reach_the_end_and_empty_ones_stay_out(self) -> None:
        path = self.sheet(1000, 100, [(i * 143 + 40, 30, i * 143 + 90, 70) for i in range(6)])
        manifest = slice_prop_sheet(path, self.dir / "c", rows=1, cols=7)
        self.assertEqual(len(manifest["cells"]), 6)
        self.assertEqual(manifest["empty_cells"], [{"row": 0, "col": 6}])
        self.assertEqual([a["bbox"][2] - b["bbox"][0] for a, b in zip(manifest["cells"], manifest["cells"][1:])], [0] * 5)
        self.assertEqual(manifest["warnings"], [])

    def test_wrong_grid_is_reported(self) -> None:
        path = self.sheet(300, 100, [(10, 20, 90, 80), (110, 20, 190, 80), (210, 20, 290, 80)])
        self.assertIn("edge of the cell", " ".join(slice_prop_sheet(path, self.dir / "c", rows=1, cols=2)["warnings"]))

    def test_names(self) -> None:
        path = self.sheet(200, 100, [(20, 20, 80, 80), (120, 20, 180, 80)])
        for prefix in ("../out", "a/b", "", "SM_Baú"):
            with self.subTest(prefix), self.assertRaises(ValueError):
                slice_prop_sheet(path, self.dir / "c", rows=1, cols=2, prefix=prefix)
        cells = slice_prop_sheet(path, self.dir / "c", rows=1, cols=2, names=["SM_Barrel", "SM_Crate"])["cells"]
        self.assertEqual([Path(c["mesh_output_path"]).name for c in cells], ["SM_Barrel.glb", "SM_Crate.glb"])
        with self.assertRaises(ValueError):
            slice_prop_sheet(path, self.dir / "c", rows=1, cols=2, names=["SM_Barrel"])

    def test_sheet_is_not_overwritten_by_a_prop(self) -> None:
        path = self.sheet(200, 100, [(20, 20, 80, 80), (120, 20, 180, 80)])
        with self.assertRaisesRegex(ValueError, "overwrite"):
            slice_prop_sheet(path, self.dir, rows=1, cols=2, names=["sheet", "SM_B"])

    def test_pale_prop_and_deep_gray(self) -> None:
        from PIL import Image

        path = self.dir / "pale.png"
        image = Image.new("RGB", (300, 100), "white")
        for x, level in ((20, 242), (120, 250), (220, 100)):
            image.paste((level,) * 3, (x, 20, x + 60, 80))
        image.save(path)
        manifest = slice_prop_sheet(path, self.dir / "c", rows=1, cols=3)
        self.assertEqual([c["col"] for c in manifest["cells"]], [0, 2])
        self.assertIn("column 1", " ".join(manifest["warnings"]))
        deep = Image.new("I;16", (200, 100), 65535)
        deep.paste(20000, (20, 20, 80, 80))
        deep.save(path)
        self.assertEqual(len(slice_prop_sheet(path, self.dir / "d", rows=1, cols=2)["cells"]), 1)

    def test_cmyk_picture(self) -> None:
        path = self.sheet(200, 100, [(20, 20, 80, 80), (120, 20, 180, 80)], mode="CMYK")
        self.assertEqual(len(slice_prop_sheet(path, self.dir / "c", rows=1, cols=2)["cells"]), 2)


class TestSimilarity(Case):
    def draw(self, name: str, box, color, *, background=(130, 133, 138), size=(300, 200)) -> Path:
        from PIL import Image

        image = Image.new("RGBA", size, (*background, 255) if background else (0, 0, 0, 0))
        image.paste((*color, 255), box)
        image.save(self.dir / name)
        return self.dir / name

    def test_background_and_framing_do_not_count(self) -> None:
        reference = self.draw("ref.png", (40, 40, 100, 140), (220, 40, 30), background=None)
        same = check_image_similarity(reference, self.draw("same.png", (150, 20, 246, 180), (220, 40, 30)))
        other = check_image_similarity(reference, self.draw("other.png", (20, 80, 280, 120), (30, 200, 40)))
        self.assertLess(same["rmse_norm"], 0.05)
        self.assertGreater(same["silhouette_iou"], 0.97)
        self.assertLess(other["silhouette_iou"], 0.4)
        self.assertGreater(other["rmse_norm"], same["rmse_norm"] * 5)
        self.assertGreater(same["structure_ssim"], other["structure_ssim"])

    def test_thin_subject_and_turned_photo(self) -> None:
        from PIL import Image

        wire = self.dir / "wire.png"
        image = Image.new("RGBA", (1200, 1200), (0, 0, 0, 0))
        image.paste((200, 40, 40, 255), (600, 20, 602, 1180))
        image.save(wire)
        same = check_image_similarity(wire, wire)
        self.assertEqual((same["rmse_norm"], same["silhouette_iou"]), (0, 1))
        json.dumps(same, allow_nan=False)
        photo = self.draw("photo.png", (100, 20, 140, 180), (220, 40, 30), size=(240, 200))
        turned, exif = self.dir / "turned.png", Image.Exif()
        exif[0x0112] = 6
        Image.open(photo).rotate(90, expand=True).save(turned, exif=exif)
        self.assertGreater(check_image_similarity(photo, turned)["silhouette_iou"], 0.97)

    @unittest.skipUnless(importlib.util.find_spec("trimesh"), "trimesh not installed")
    def test_mesh_is_at_no_distance_from_itself(self) -> None:
        import trimesh

        box, far = self.dir / "a.glb", self.dir / "b.glb"
        trimesh.creation.box().export(box)
        trimesh.creation.box(extents=(3, 3, 3)).export(far)
        same = compute_chamfer_distance(box, box)
        self.assertLess(same["chamfer_distance"], 1e-6)
        self.assertEqual(same["warnings"], [])
        self.assertIn("sizes", " ".join(compute_chamfer_distance(box, far)["warnings"]))

    def test_empty_or_half_request_is_an_error(self) -> None:
        server = MeshMindMCPServer()
        for args in ({}, {"reference_image": "a.png"}, {"mesh_b_path": "b.glb"}):
            with self.subTest(args), self.assertRaises(ValueError):
                server.call_tool("neural_perceptual_check", args)


class TestServerOverStdio(Case):
    def test_generation_does_not_eat_the_next_message(self) -> None:
        calls = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "neural_generate_asset", "arguments": {
                "backend_id": "triposr", "image_path": str(self.picture()), "output_path": str(self.out)}}},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        ]
        command = json.dumps([sys.executable, "-c", "import sys; sys.stdin.read()\n" + WRITE, "{output}"])
        env = {**os.environ, "PYTHONPATH": str(SRC_DIR), "MESHMIND_TRIPOSR_CMD": command}
        process = subprocess.Popen([sys.executable, "-m", "meshmind", "serve"], env=env, text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        assert process.stdin and process.stdout
        process.stdin.write(json.dumps(calls[0]) + "\n")
        process.stdin.flush()
        first = json.loads(process.stdout.readline())
        process.stdin.write(json.dumps(calls[1]) + "\n")
        process.stdin.close()
        self.assertTrue(json.loads(first["result"]["content"][0]["text"])["ok"])
        self.assertEqual(json.loads(process.stdout.readline())["id"], 2)
        process.stdout.close()
        process.wait(timeout=20)


if __name__ == "__main__":
    unittest.main()
