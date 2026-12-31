"""Isolated subprocess bridge to Blender 5.2 LTS (no `import bpy` in the main process)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from meshmind.schemas import WorkerResult
from meshmind.security import ExecutionPolicy

DEFAULT_TIMEOUT_SECONDS = 300
# Cycles on CPU: a 4096 bake takes far longer than any other step.
COMMAND_TIMEOUT_SECONDS = {"bake_pbr_maps": 3600, "render_preview_views": 1800}

WORKER_ENTRYPOINT = Path(__file__).resolve().parent / "blender_worker" / "entrypoint.py"


def find_blender_executable(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    env_bin = os.environ.get("BLENDER_BIN")
    if env_bin:
        return env_bin if Path(env_bin).exists() or shutil.which(env_bin) else None
    found = shutil.which("blender")
    if found:
        return found
    # Installed, but not on PATH: Snap, macOS app bundle and the Windows installer.
    program_files = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    candidates = [
        Path("/snap/bin/blender"),
        Path("/Applications/Blender.app/Contents/MacOS/Blender"),
        *sorted(program_files.glob("Blender Foundation/Blender 5*/blender.exe"), reverse=True),
    ]
    return next((str(c) for c in candidates if c.is_file()), None)


class BlenderBridge:
    """Runs Blender 5.2 LTS deterministically via CLI subprocess and JSON files."""

    def __init__(
        self,
        blender_bin: str | None = None,
        *,
        policy: ExecutionPolicy | None = None,
        timeout_seconds: int | None = None,
        allow_autoexec: bool = False,
    ) -> None:
        self.blender_bin = find_blender_executable(blender_bin)
        self.policy = policy or ExecutionPolicy()
        env_timeout = os.environ.get("MESHMIND_BLENDER_TIMEOUT", "")
        self.timeout_seconds = timeout_seconds or (int(env_timeout) if env_timeout.isdigit() else None)
        self.allow_autoexec = allow_autoexec

    @property
    def available(self) -> bool:
        return self.blender_bin is not None

    def build_command_args(self, request_path: Path, response_path: Path) -> list[str]:
        if not self.blender_bin:
            raise FileNotFoundError(
                "Blender executable not found. Install Blender 5.2 LTS or set BLENDER_BIN."
            )
        return [
            self.blender_bin,
            "--background",
            "--factory-startup",
            "--enable-autoexec" if self.allow_autoexec else "--disable-autoexec",
            "--python",
            str(WORKER_ENTRYPOINT),
            "--python-exit-code",
            "1",
            "--",
            "--request",
            str(request_path),
            "--response",
            str(response_path),
        ]

    def run(self, command: str, params: dict[str, Any] | None = None) -> WorkerResult:
        if command == "blender_exec_python":
            self.policy.require_exec_python()
        if not self.blender_bin:
            return WorkerResult(
                ok=False,
                command=command,
                error="Blender executable not found. Install Blender 5.2 LTS or set BLENDER_BIN.",
                exit_code=127,
            )

        with tempfile.TemporaryDirectory(prefix="meshmind_blender_") as tmp_dir:
            req_path = Path(tmp_dir) / "request.json"
            resp_path = Path(tmp_dir) / "response.json"
            req_path.write_text(
                json.dumps({"command": command, "params": params or {}}, indent=2),
                encoding="utf-8",
            )
            cmd = self.build_command_args(req_path, resp_path)
            timeout = self.timeout_seconds or COMMAND_TIMEOUT_SECONDS.get(
                command, DEFAULT_TIMEOUT_SECONDS
            )
            try:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return WorkerResult(
                    ok=False,
                    command=command,
                    error=(
                        f"Blender did not finish '{command}' in {timeout} s. Lower the resolution "
                        "or samples, or raise MESHMIND_BLENDER_TIMEOUT (seconds)."
                    ),
                    exit_code=124,
                )
            if resp_path.is_file():
                payload = json.loads(resp_path.read_text(encoding="utf-8"))
                return WorkerResult(
                    ok=bool(payload.get("ok", False)) and proc.returncode == 0,
                    command=command,
                    data=dict(payload.get("data", {})),
                    error=payload.get("error"),
                    exit_code=proc.returncode,
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                )
            return WorkerResult(
                ok=False,
                command=command,
                error=f"Blender exited ({proc.returncode}) without writing response JSON.",
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
            )
