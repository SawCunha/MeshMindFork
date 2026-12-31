"""Isolated subprocess adapter for external Phase 2 neural 3D generators.

Never uses `shell=True`, never bundles model weights, and never imports `bpy`.
External tools are configured by the user through each backend's `MESHMIND_*_CMD`
environment variable (either a JSON argv array or a command string parsed with `shlex`).
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from meshmind.neural.base import BackendSpec, NeuralAdapter, NeuralRequest, NeuralResult
from meshmind.provenance import sha256_file

DEFAULT_NEURAL_TIMEOUT_SECONDS = 600


def parse_command_template(raw: str) -> list[str]:
    """Parse a command template from JSON argv array or shell-style string (no shell exec)."""
    text = raw.strip()
    if not text:
        return []
    if text.startswith("["):
        data = json.loads(text)
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            raise ValueError("JSON command template must be a list of strings.")
        return [x for x in data if x]
    return shlex.split(text)


def render_command(template: list[str], request: NeuralRequest) -> list[str]:
    """Substitute known request placeholders literally into individual argv elements.

    Never uses `str.format`, so `{` or `}` inside free-form prompts or file paths stay untouched.
    Optional flag pairs such as `["--seed", "{seed}"]` or `["--seed={seed}"]` are omitted cleanly
    when the corresponding request field is `None`.
    """
    optional_values: dict[str, str | None] = {
        "{image}": str(request.image_path) if request.image_path is not None else None,
        "{prompt}": request.prompt if request.prompt is not None else None,
        "{seed}": str(request.seed) if request.seed is not None else None,
    }
    always_values: dict[str, str] = {
        "{output}": str(request.output_path),
        "{bg_remover}": request.background_remover,
        "{backend}": request.backend_id,
    }

    argv: list[str] = []
    skip_next = False
    n = len(template)
    for idx, token in enumerate(template):
        if skip_next:
            skip_next = False
            continue
        # Drop `--flag {optional}` when `{optional}` is None.
        if (
            token.startswith("-")
            and "=" not in token
            and idx + 1 < n
            and template[idx + 1] in optional_values
            and optional_values[template[idx + 1]] is None
        ):
            skip_next = True
            continue
        # Drop `--flag={optional}` or bare `{optional}` when `{optional}` is None.
        if any(ph in token and val is None for ph, val in optional_values.items()):
            if token in optional_values or (token.startswith("-") and "=" in token):
                continue

        rendered = token
        for ph, val in optional_values.items():
            if ph in rendered:
                rendered = rendered.replace(ph, val or "")
        for ph, val in always_values.items():
            if ph in rendered:
                rendered = rendered.replace(ph, val)
        argv.append(rendered)
    return argv


class SubprocessNeuralAdapter(NeuralAdapter):
    """Generic CLI subprocess adapter driven by a backend's environment variable."""

    def __init__(
        self,
        spec: BackendSpec,
        command_template: list[str] | str | None = None,
        *,
        timeout_seconds: int | None = None,
    ) -> None:
        self.spec = spec
        if command_template is None:
            raw = os.environ.get(spec.env_var, "")
            self._template = parse_command_template(raw) if raw.strip() else []
        elif isinstance(command_template, str):
            self._template = parse_command_template(command_template)
        else:
            self._template = list(command_template)
        env_timeout = os.environ.get("MESHMIND_NEURAL_TIMEOUT", "").strip()
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else (int(env_timeout) if env_timeout.isdigit() else DEFAULT_NEURAL_TIMEOUT_SECONDS)
        )

    @property
    def command_template(self) -> list[str]:
        return list(self._template)

    def _executable_ok(self) -> bool:
        if not self._template:
            return False
        exe = self._template[0]
        return Path(exe).is_file() or shutil.which(exe) is not None

    def is_available(self) -> bool:
        return self._executable_ok()

    def unavailable_reason(self) -> str | None:
        if not self._template:
            return (
                f"Backend '{self.spec.id}' is not configured. "
                f"Set {self.spec.env_var} to the local CLI command."
            )
        if not self._executable_ok():
            return f"Executable '{self._template[0]}' for backend '{self.spec.id}' was not found."
        return None

    def _build_env(self, request: NeuralRequest) -> dict[str, str]:
        env = os.environ.copy()
        env["MESHMIND_NEURAL_BACKEND"] = self.spec.id
        env["MESHMIND_NEURAL_OUTPUT"] = str(request.output_path)
        env["MESHMIND_NEURAL_BG_REMOVER"] = request.background_remover
        env["MESHMIND_NEURAL_PIXEL_MATCH"] = "1" if request.pixel_match else "0"
        env["MESHMIND_NEURAL_PROP_SHEET"] = "1" if request.prop_sheet else "0"
        if request.image_path is not None:
            env["MESHMIND_NEURAL_IMAGE"] = str(request.image_path)
        if request.prompt is not None:
            env["MESHMIND_NEURAL_PROMPT"] = request.prompt
        if request.seed is not None:
            env["MESHMIND_NEURAL_SEED"] = str(request.seed)
        return env

    def generate(self, request: NeuralRequest) -> NeuralResult:
        reason = self.unavailable_reason()
        if reason is not None:
            return NeuralResult(
                ok=False,
                backend_id=self.spec.id,
                license_id=self.spec.license.license_id,
                commercial_safe=self.spec.license.commercial_safe,
                seed=request.seed,
                error=reason,
            )

        request.output_path.parent.mkdir(parents=True, exist_ok=True)
        argv = render_command(self._template, request)
        try:
            proc = subprocess.run(
                argv,
                env=self._build_env(request),
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return NeuralResult(
                ok=False,
                backend_id=self.spec.id,
                license_id=self.spec.license.license_id,
                commercial_safe=self.spec.license.commercial_safe,
                seed=request.seed,
                error=f"Backend '{self.spec.id}' timed out after {self.timeout_seconds}s.",
            )
        except OSError as exc:
            return NeuralResult(
                ok=False,
                backend_id=self.spec.id,
                license_id=self.spec.license.license_id,
                commercial_safe=self.spec.license.commercial_safe,
                seed=request.seed,
                error=f"Failed to launch backend '{self.spec.id}': {exc}",
            )

        if proc.returncode != 0:
            snippet = (proc.stderr or proc.stdout or "").strip()[-800:]
            return NeuralResult(
                ok=False,
                backend_id=self.spec.id,
                license_id=self.spec.license.license_id,
                commercial_safe=self.spec.license.commercial_safe,
                seed=request.seed,
                error=f"Backend '{self.spec.id}' exited with code {proc.returncode}: {snippet}",
            )

        if not request.output_path.is_file() or request.output_path.stat().st_size == 0:
            return NeuralResult(
                ok=False,
                backend_id=self.spec.id,
                license_id=self.spec.license.license_id,
                commercial_safe=self.spec.license.commercial_safe,
                seed=request.seed,
                error=(
                    f"Backend '{self.spec.id}' exited cleanly but did not write a non-empty "
                    f"mesh at {request.output_path}."
                ),
            )

        metadata: dict[str, Any] = {
            "background_remover": request.background_remover,
            "output_sha256": sha256_file(request.output_path),
            "output_bytes": request.output_path.stat().st_size,
            "pixel_match": request.pixel_match,
            "prop_sheet": request.prop_sheet,
        }
        return NeuralResult(
            ok=True,
            backend_id=self.spec.id,
            output_path=str(request.output_path),
            license_id=self.spec.license.license_id,
            commercial_safe=self.spec.license.commercial_safe,
            seed=request.seed,
            metadata=metadata,
        )
