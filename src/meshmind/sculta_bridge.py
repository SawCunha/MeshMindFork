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


class ScultaBridge:
    """Runs Sculta in strict mode via CLI subprocess (loose `.glb` file handoff)."""

    def __init__(self, command: list[str] | None = None, *, timeout_seconds: int = 120) -> None:
        self.command = command if command is not None else find_sculta_command()
        self.timeout_seconds = timeout_seconds

    @property
    def available(self) -> bool:
        return bool(self.command)

    def build_eval_args(self, script_path: Path, output_path: Path, *, strict: bool = True) -> list[str]:
        if not self.command:
            raise FileNotFoundError(
                "Sculta CLI not found. Install sculta v0.6.0+ (MIT) or ensure `npx` is available."
            )
        args = [*self.command, "eval"]
        if strict:
            args.append("--strict")
        args.extend(["--out", str(output_path), str(script_path)])
        return args

    def eval_script(
        self,
        script_path: Path,
        output_path: Path,
        *,
        strict: bool = True,
    ) -> ScultaResult:
        script = Path(script_path)
        out = Path(output_path)
        if not script.is_file():
            return ScultaResult(ok=False, error=f"Sculta script not found: {script}", exit_code=2)
        if not self.command:
            return ScultaResult(
                ok=False,
                error="Sculta CLI not found. Install sculta v0.6.0+ (MIT) or ensure `npx` is available.",
                exit_code=127,
            )

        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = self.build_eval_args(script, out, strict=strict)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        ok = proc.returncode == 0 and out.is_file()
        return ScultaResult(
            ok=ok,
            output_path=str(out) if out.is_file() else None,
            script_sha256=sha256_file(script),
            error=None if ok else (proc.stderr.strip() or f"Sculta exited with code {proc.returncode}"),
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
