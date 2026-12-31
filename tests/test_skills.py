"""Skills, subagents and rules: what they name has to exist."""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from meshmind import __version__  # noqa: E402
from meshmind.mcp_server import MeshMindMCPServer  # noqa: E402
from meshmind.profiles import load_profile  # noqa: E402
from meshmind.security import ExecutionPolicy  # noqa: E402

SKILLS = sorted((ROOT / ".agents/skills").iterdir())
AGENTS = sorted((ROOT / ".agents/agents").glob("*.md"))
TOOLS = {t["name"]: t for t in MeshMindMCPServer(policy=ExecutionPolicy(True)).list_tools()}
# Tools and fields of 0.2.0. A client written for it must keep working.
CONTRACT = json.loads((ROOT / "tests/mcp_contract_0_2_0.json").read_text())


def header(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").split("---\n")[1].splitlines()
    return dict(line.split(": ", 1) for line in lines if ": " in line)


class TestSkills(unittest.TestCase):
    def test_header(self) -> None:
        for skill in SKILLS:
            with self.subTest(skill.name):
                data = header(skill / "SKILL.md")
                text = data["description"]
                self.assertEqual(data["name"], skill.name)
                self.assertLessEqual(len(text), 1024)
                self.assertIn("Use when", text)
                self.assertIn("Not for", text)
                self.assertNotRegex(text, r": |[<>]", "a colon breaks the YAML")
                self.assertLess(len((skill / "SKILL.md").read_text().splitlines()), 200)

    def test_every_file_named_is_in_the_skill(self) -> None:
        for skill in SKILLS:
            text = "\n".join(p.read_text(encoding="utf-8") for p in skill.rglob("*.md"))
            named = set(re.findall(r"(?:references|scripts)/[\w.-]+\.\w+", text))
            real = {p.relative_to(skill).as_posix() for p in skill.rglob("*") if p.is_file() and p.name != "SKILL.md"}
            real = {p for p in real if "__pycache__" not in p}
            with self.subTest(skill.name):
                self.assertEqual(named - real, set())
                self.assertEqual(real - named, set(), "file that nobody points to")
                self.assertNotRegex(text, r"setup_env|src/meshmind|\.venv")

    def test_every_tool_and_field_named_exists(self) -> None:
        texts = [p for s in SKILLS for p in s.rglob("*.md")] + AGENTS
        for path in texts:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                for name in re.findall(r"meshmind:(\w+)|mcp__meshmind__(\w+)", text):
                    self.assertIn(name[0] or name[1], TOOLS)
                for tool, field in re.findall(r"meshmind:(\w+)`(?: with| \()? `(\w+)(?::|`)", text):
                    self.assertIn(field, TOOLS[tool]["inputSchema"]["properties"], tool)

    def test_every_skill_named_exists(self) -> None:
        real = {s.name for s in SKILLS}
        paths = [p for s in SKILLS for p in s.rglob("*.md")] + AGENTS + [ROOT / ".agents/rules/3d-assets.md", ROOT / "README.md"]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                self.assertEqual(set(re.findall(r"[`(](meshmind-(?!skills)[a-z-]+)[`)]", text)) - real, set())
                self.assertNotRegex(text, r"blender-pipeline-games-pc|unity-asset-export|rigging-qa-blender")

    def test_trigger_cases(self) -> None:
        cases = json.loads((ROOT / "tests/skill-evals/triggers.json").read_text(encoding="utf-8"))
        self.assertEqual({c["skill"] for c in cases}, {s.name for s in SKILLS} | {None})
        self.assertEqual(len({c["query"] for c in cases}), len(cases))

    def test_budget_table_matches_the_profile(self) -> None:
        text = (ROOT / ".agents/skills/meshmind-asset/references/model-sheet.md").read_text()
        for name, budget in load_profile().raw["budgets"].items():
            row = next(line for line in text.splitlines() if line.startswith(f"| `{name}`"))
            self.assertIn(f"{budget['tris_min']:,} to {budget['tris_max']:,}", row)
            self.assertIn(f"| {budget['max_materials']} |", row)

    def test_reviewer_cannot_edit(self) -> None:
        data = header(ROOT / ".agents/agents/asset-reviewer.md")
        self.assertNotRegex(data["tools"], r"Write|Edit|Bash|asset_export|bake")

    def test_versions_agree(self) -> None:
        self.assertEqual((ROOT / "VERSION").read_text().strip(), __version__)
        self.assertIn(f'\nversion = "{__version__}"', (ROOT / "pyproject.toml").read_text())
        self.assertIn(f"@v{__version__}", (ROOT / "examples/mcp_config.json").read_text())
        self.assertNotRegex((ROOT / "examples/mcp_config.json").read_text(), r"/home/|C:\\\\")

    def test_mcp_contract(self) -> None:
        for name, fields in CONTRACT.items():
            with self.subTest(name):
                self.assertIn(name, TOOLS)
                schema = TOOLS[name]["inputSchema"]
                self.assertEqual(set(fields["properties"]) - set(schema["properties"]), set())
                self.assertEqual(set(schema["required"]), set(fields["required"]))

    def test_serve_reads_the_environment(self) -> None:
        code = "from meshmind.__main__ import main; main(['serve'])"
        ask = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
        for value, expected in (("1", True), ("", False)):
            out = subprocess.run(
                [sys.executable, "-c", code], input=ask, capture_output=True, text=True, check=True,
                env={"PYTHONPATH": str(ROOT / "src"), "MESHMIND_ALLOW_EXEC_PYTHON": value, "PATH": ""},
            )
            self.assertEqual("blender_exec_python" in out.stdout, expected)


class TestSkillScripts(unittest.TestCase):
    def run_script(self, rel: str, *args: str) -> str:
        done = subprocess.run([sys.executable, "-B", str(ROOT / ".agents/skills" / rel), *args], capture_output=True, text=True, check=True)
        return done.stdout

    def test_check_glb_applies_the_node_transform(self) -> None:
        doc = {
            "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"name": "Group", "translation": [0, 1, 0], "children": [1]}, {"name": "SM_X", "mesh": 0, "scale": [2, 1, 1]}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"count": 6, "min": [0, 0, 0], "max": [1, 1, 1]}],
        }
        text = json.dumps(doc).encode()
        text += b" " * (-len(text) % 4)
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "x.glb"
            glb.write_bytes(struct.pack("<III", 0x46546C67, 2, 20 + len(text)) + struct.pack("<II", len(text), 0x4E4F534A) + text)
            data = json.loads(self.run_script("meshmind-finish/scripts/check_glb.py", str(glb), "--json"))
        self.assertEqual((data["size_m"], data["base_height_m"], data["triangles"]), ([2, 1, 1], 1, 2))

    def test_fetch_texture_only_talks_to_the_two_sites(self) -> None:
        script = str(ROOT / ".agents/skills/meshmind-finish/scripts/fetch_texture.py")
        code = f"import runpy, sys; runpy.run_path({script!r})['fetch'](sys.argv[1])"
        for url in ("https://www.sharetextures.com/x", "http://ambientcg.com/x", "file:///etc/passwd"):
            done = subprocess.run([sys.executable, "-B", "-c", code, url], capture_output=True, text=True)
            self.assertIn("Refused address", done.stderr)
        done = subprocess.run([sys.executable, "-B", script, "get", "polyhaven", "../x"], capture_output=True, text=True)
        self.assertIn("Invalid id", done.stderr)

    def test_orm_to_mask(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            orm = Path(tmp) / "T_X_ORM.png"
            Image.new("RGB", (2, 2), (200, 50, 255)).save(orm)
            self.run_script("meshmind-unity/scripts/orm_to_mask.py", str(orm))
            with Image.open(Path(tmp) / "T_X_MaskMap.png") as mask:
                self.assertEqual(mask.getpixel((0, 0)), (255, 200, 255, 205))


if __name__ == "__main__":
    unittest.main()
