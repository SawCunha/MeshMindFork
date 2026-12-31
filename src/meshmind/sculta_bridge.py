"""Optional subprocess bridge for `wrong-nebula/sculta` (v0.6.0+, MIT).

Generates fast, deterministic, watertight base meshes (`.glb`) on CPU without a GPU,
then hands them off to the isolated Blender 5.x worker for finishing, UV packing,
Cycles PBR/ORM baking, Quality Gate, and final engine export.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from meshmind.provenance import sha256_file

MINIMUM_RECOMMENDED_VERSION = "0.6.0"  # MIT license transition (<=0.5.1 was GPL-3.0-or-later)


def find_sculta_command() -> list[str] | None:
    """Return CLI prefix to invoke Sculta if installed locally, otherwise None."""
    native = shutil.which("sculta")
    if native:
        return [native]
    npx = shutil.which("npx")
    if npx:
        return [npx, "-y", "sculta-3d"]
    return None


@dataclass
class ScultaResult:
    ok: bool
    output_path: str | None = None
    script_sha256: str | None = None
    error: str | None = None
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""
    preview_path: str | None = None
    drawing_path: str | None = None

    @property
    def warnings(self) -> list[str]:
        """Lines Sculta marks as WARN, such as a list of meshes left out of the scene."""
        lines = (self.stdout + "\n" + self.stderr).splitlines()
        return [line.strip() for line in lines if "WARN" in line]


class ScultaBridge:
    """Runs Sculta in strict mode via CLI subprocess (loose `.glb` file handoff)."""

    def __init__(self, command: list[str] | None = None, *, timeout_seconds: int = 120) -> None:
        self.command = command if command is not None else find_sculta_command()
        self.timeout_seconds = timeout_seconds

    @property
    def available(self) -> bool:
        return bool(self.command)

    def build_eval_args(
        self,
        script_path: Path,
        output_path: Path | None,
        *,
        strict: bool = True,
        scene: bool = True,
        preview_path: Path | None = None,
        drawing_path: Path | None = None,
        size: int = 1024,
    ) -> list[str]:
        if not self.command:
            raise FileNotFoundError(
                "Sculta CLI not found. Install sculta v0.6.0+ (MIT) or ensure `npx` is available."
            )
        args = [*self.command, "eval"]
        if strict:
            args.append("--strict")
        if scene:
            # Without it Sculta exports only the part that the script changed last.
            args.append("--scene")
        if output_path:
            args.extend(["--out", str(output_path)])
        if preview_path:
            args.extend(["--critique", "--view", "quad", "--size", str(size)])
            args.extend(["--render", str(preview_path)])
        if drawing_path:
            args.extend(["--draw", str(drawing_path)])
        args.append(str(script_path))
        return args

    def eval_script(
        self,
        script_path: Path,
        output_path: Path | None,
        *,
        strict: bool = True,
        scene: bool = True,
        preview_path: Path | None = None,
        drawing_path: Path | None = None,
        size: int = 1024,
    ) -> ScultaResult:
        script = Path(script_path)
        wanted = [Path(p) for p in (output_path, preview_path, drawing_path) if p]
        if not script.is_file():
            return ScultaResult(ok=False, error=f"Sculta script not found: {script}", exit_code=2)
        if not self.command:
            return ScultaResult(
                ok=False,
                error="Sculta CLI not found. Install sculta v0.6.0+ (MIT) or ensure `npx` is available.",
                exit_code=127,
            )

        for path in wanted:
            path.parent.mkdir(parents=True, exist_ok=True)
            # A file from an earlier round must not pass for the result of this one.
            path.unlink(missing_ok=True)
        cmd = self.build_eval_args(
            script,
            output_path,
            strict=strict,
            scene=scene,
            preview_path=preview_path,
            drawing_path=drawing_path,
            size=size,
        )
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout_seconds,
            check=False,
        )
        ok = proc.returncode == 0 and all(p.is_file() for p in wanted)

        def made(path: Path | None) -> str | None:
            return str(path) if path and Path(path).is_file() else None

        return ScultaResult(
            ok=ok,
            output_path=made(output_path),
            preview_path=made(preview_path),
            drawing_path=made(drawing_path),
            script_sha256=sha256_file(script),
            error=None if ok else (proc.stderr.strip() or f"Sculta exited with code {proc.returncode}"),
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
