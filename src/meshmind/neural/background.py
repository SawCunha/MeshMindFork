"""Background removal before a neural backend, so that the license of the remover is known.

Pixal3D, TRELLIS.2 and TripoSR remove the background by themselves with BRIA RMBG-2.0, which is not for
commercial use, unless the picture arrives already cut out. Asking for another remover does not
reach them: their command line has no option for it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from meshmind.neural.pictures import open_rgba

# Model of the `rembg` command (MIT) for each remover that MeshMind allows.
REMBG_MODELS = {"birefnet-lite": "birefnet-general-lite", "rembg": "u2net"}


def is_cut_out(image: Path) -> bool | None:
    """Whether the picture has a transparent background. None when it cannot be told."""
    try:
        low, high = open_rgba(image).getchannel("A").getextrema()
    except (ImportError, OSError, ValueError):
        return None
    return low < 13 and high > 127


def rembg_command() -> str | None:
    configured = os.environ.get("MESHMIND_REMBG_BIN", "").strip()
    return configured if configured and Path(configured).is_file() else shutil.which("rembg")


def cut_out(image: Path, output: Path, remover: str, *, timeout: float = 600) -> str | None:
    """Run rembg. Returns the error, or None when the cutout is ready."""
    command = [str(rembg_command()), "i", "-m", REMBG_MODELS[remover], str(image), str(output)]
    try:
        done = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"rembg did not run: {exc}"
    if done.returncode != 0 or not output.is_file():
        return f"rembg failed: {(done.stderr or done.stdout).strip()[-400:]}"
    if is_cut_out(output) is False:
        return "rembg found no subject in the picture."
    return None
