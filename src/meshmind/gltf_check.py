"""Native GLB header/JSON inspector and optional `gltf-validator` subprocess wrapper."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GLB_MAGIC = 0x46546C67  # b"glTF"
GLB_CHUNK_JSON = 0x4E4F534A  # b"JSON"


class GltfFormatError(ValueError):
    """Raised when a GLB file has an invalid header or JSON chunk."""


@dataclass
class GltfInspection:
    path: str
    version: int
    total_bytes: int
    extensions_required: list[str] = field(default_factory=list)
    extensions_used: list[str] = field(default_factory=list)
    mesh_count: int = 0
    material_count: int = 0
    texture_count: int = 0
    image_count: int = 0
    node_count: int = 0
    validator_available: bool = False
    validator_errors: int = 0
    validator_warnings: int = 0
    validator_messages: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "version": self.version,
            "total_bytes": self.total_bytes,
            "extensions_required": self.extensions_required,
            "extensions_used": self.extensions_used,
            "mesh_count": self.mesh_count,
            "material_count": self.material_count,
            "texture_count": self.texture_count,
            "image_count": self.image_count,
            "node_count": self.node_count,
            "validator_available": self.validator_available,
            "validator_errors": self.validator_errors,
            "validator_warnings": self.validator_warnings,
            "validator_messages": self.validator_messages,
        }


def read_glb_json(path: Path) -> tuple[int, int, dict[str, Any]]:
    """Parse a GLB 2.0 binary container and return (version, length, json_chunk)."""
    data = Path(path).read_bytes()
    if len(data) < 20:
        raise GltfFormatError(f"GLB file is too small ({len(data)} bytes): {path}")
    magic, version, length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        raise GltfFormatError(f"Invalid GLB magic header (expected glTF): {path}")
    if version != 2:
        raise GltfFormatError(f"Unsupported GLB version {version} (expected 2): {path}")
    if length > len(data):
        raise GltfFormatError(
            f"Truncated GLB file: header declares {length} bytes, file has {len(data)}."
        )
    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != GLB_CHUNK_JSON:
        raise GltfFormatError(f"First GLB chunk is not JSON (got {chunk_type:#x}): {path}")
    chunk_end = 20 + chunk_length
    if chunk_end > len(data):
        raise GltfFormatError("Truncated GLB JSON chunk.")
    raw_json = data[20:chunk_end].decode("utf-8").rstrip(" \x00")
    return version, length, json.loads(raw_json)


def run_gltf_validator(path: Path, timeout_seconds: int = 60) -> dict[str, Any] | None:
    """Invoke external `gltf-validator` CLI if installed; otherwise return None."""
    exe = shutil.which("gltf-validator")
    if not exe:
        return None
    proc = subprocess.run(
        [exe, "-o", "-t", str(path)],
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    if not proc.stdout.strip():
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def inspect_glb(path: Path, *, run_validator: bool = True) -> GltfInspection:
    path = Path(path)
    version, total_bytes, doc = read_glb_json(path)
    result = GltfInspection(
        path=str(path),
        version=version,
        total_bytes=total_bytes,
        extensions_required=list(doc.get("extensionsRequired", [])),
        extensions_used=list(doc.get("extensionsUsed", [])),
        mesh_count=len(doc.get("meshes", [])),
        material_count=len(doc.get("materials", [])),
        texture_count=len(doc.get("textures", [])),
        image_count=len(doc.get("images", [])),
        node_count=len(doc.get("nodes", [])),
    )
    if run_validator:
        report = run_gltf_validator(path)
        if report is not None:
            issues = report.get("issues", {})
            result.validator_available = True
            result.validator_errors = int(issues.get("numErrors", 0))
            result.validator_warnings = int(issues.get("numWarnings", 0))
            result.validator_messages = list(issues.get("messages", []))
    return result
