from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / ".agents" / "hooks" / "meshmind_hooks.py"
MCP = "mcp__meshmind__"


class TestHooks(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        (self.dir / ".meshmind-skills").mkdir()

    def hook(self, event: str, **data: object) -> dict:
        data = {"session_id": "s1", "cwd": str(self.dir), **data}
        done = subprocess.run(
            [sys.executable, str(SCRIPT), event], input=json.dumps(data), capture_output=True, text=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.dir)}, check=True,
        )
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout or "{}")

    def decision(self, tool: str, **args: object) -> str | None:
        answer = self.hook("guard", tool_name=tool, tool_input=args)
        return answer.get("hookSpecificOutput", {}).get("permissionDecision")

    def track(self, tool: str, args: dict, result: dict) -> dict:
        content = [{"type": "text", "text": json.dumps(result)}]
        return self.hook("track", tool_name=MCP + tool, tool_input=args, tool_response=content)

    def test_guard(self) -> None:
        self.assertEqual(self.decision(MCP + "blender_exec_python", code="1"), "ask")
        self.assertEqual(self.decision(MCP + "neural_generate_asset", backend_id="hunyuan3d", output_path="x.glb"), "ask")
        self.assertEqual(self.decision(MCP + "neural_generate_asset", backend_id="pixal3d", accept_restricted_license=True, output_path="x.glb"), "ask")
        self.assertIsNone(self.decision(MCP + "neural_generate_asset", backend_id="pixal3d", output_path="x.glb"))
        self.assertEqual(self.decision("Write", file_path="a/SM_X.glb"), "deny")
        self.assertEqual(self.decision("Edit", file_path="SM_X.glb.provenance.json"), "ask")
        self.assertEqual(self.decision("Bash", command="cd x && blender -b f.blend --python fix.py"), "ask")
        self.assertEqual(self.decision("Bash", command='"/opt/b 5/blender" --enable-autoexec f.blend'), "ask")
        self.assertEqual(self.decision("Bash", command="A=1 xvfb-run -a blender -b -P x.py"), "ask")
        harmless = (
            "blender --version", "grep blender --python notes.md", "ls", "echo 'unclosed",
            'git commit -m "fix; blender --python x"', "grep -rE 'a|blender --python x' docs",
            "cat > README.md <<'EOF'\nblender --python x.py\nEOF\nls",
        )
        for command in harmless:
            self.assertIsNone(self.decision("Bash", command=command), command)
        self.assertIsNone(self.decision("Write", file_path="table.sculta"))
        self.assertIsNone(self.decision(MCP + "scene_inspect"))

    def test_exported_asset_without_gate_comes_back_once(self) -> None:
        (self.dir / "a.glb").write_bytes(b"x")
        self.track("asset_export", {"output_path": "a.glb", "blend_in": "a.blend"}, {"exported_path": "a.glb"})
        self.assertEqual(self.hook("finish", session_id="other"), {})
        first = self.hook("finish")
        self.assertEqual(first["decision"], "block")
        self.assertIn("never validated", first["reason"])
        self.assertEqual(self.hook("finish"), {})  # never a loop

    def test_gate_result_is_followed(self) -> None:
        (self.dir / "a.glb").write_bytes(b"x")
        export = lambda: self.track("asset_export", {}, {"exported_path": "a.glb"})  # noqa: E731
        gate = lambda ok, codes: self.track(  # noqa: E731
            "asset_validate", {"glb_path": "a.glb"},
            {"passed": ok, "issues": [{"code": c, "severity": "error"} for c in codes], "metrics": {"checks_not_run": ["uv_overlap"]}},
        )
        export()
        note = gate(True, [])["hookSpecificOutput"]["additionalContext"]
        self.assertIn("uv_overlap", note)
        self.assertEqual(self.hook("finish"), {})
        export()
        gate(False, ["GEO_NGONS"])
        self.assertIn("GEO_NGONS", self.hook("finish")["reason"])

    def test_paths_follow_the_server_not_the_shell(self) -> None:
        (self.dir / "sub").mkdir()
        (self.dir / "a.glb").write_bytes(b"x")
        self.track("asset_export", {}, {"exported_path": "a.glb"})
        self.hook(
            "track", cwd=str(self.dir / "sub"), tool_name=MCP + "asset_validate", tool_input={"glb_path": "a.glb"},
            tool_response=json.dumps({"passed": True, "issues": []}),
        )
        self.assertEqual(self.hook("finish"), {})

    def test_fbx_is_covered_by_the_gate_on_its_blend(self) -> None:
        (self.dir / "a.fbx").write_bytes(b"x")
        self.track("asset_export", {"blend_in": "a.blend"}, {"exported_path": "a.fbx"})
        self.track("asset_validate", {"blend_in": "a.blend"}, {"passed": True, "issues": []})
        self.assertEqual(self.hook("finish"), {})

    def test_preview_asks_to_show_the_user(self) -> None:
        note = self.track("sculta_preview", {}, {"preview": "r1.png"})
        self.assertIn("wait for approval", note["hookSpecificOutput"]["additionalContext"])

    def test_error_text_and_garbage_do_not_break(self) -> None:
        self.assertEqual(self.hook("track", tool_name=MCP + "asset_export", tool_response="RuntimeError: x"), {})
        (self.dir / ".meshmind-skills/hooks-state.json").write_text("[broken")
        self.assertEqual(self.hook("finish"), {})


if __name__ == "__main__":
    unittest.main()
