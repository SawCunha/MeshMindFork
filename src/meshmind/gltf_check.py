"""Native GLB header/JSON inspector and optional `gltf-validator` subprocess wrapper."""

from __future__ import annotations

import functools
import json
import os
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
    triangles_by_node: dict[str, int] = field(default_factory=dict)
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
            "triangles_by_node": self.triangles_by_node,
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


# The npm package `gltf-validator` is a library without a command, so it runs through node.
_NODE_VALIDATOR = (
    "const v=require(process.argv[1]),b=require('fs').readFileSync(process.argv[2]);"
    "v.validateBytes(new Uint8Array(b)).then(r=>console.log(JSON.stringify(r)))"
    ".catch(e=>{console.error(e);process.exit(1)})"
)


@functools.lru_cache(maxsize=1)
def find_gltf_validator() -> tuple[str, ...] | None:
    """Command prefix that validates a GLB: Khronos binary, or node with the npm package.

    MESHMIND_GLTF_VALIDATOR may point to the folder of the npm package.
    """
    exe = shutil.which("gltf-validator")
    if exe:
        return (exe, "-o", "-t")
    node = shutil.which("node")
    if not node:
        return None
    folders = [os.environ.get("MESHMIND_GLTF_VALIDATOR", "")]
    npm = shutil.which("npm")
    if npm and not folders[0]:
        try:
            root = subprocess.run(
                [npm, "root", "-g"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20, check=False
            )
            folders.append(str(Path(root.stdout.strip()) / "gltf-validator"))
        except (OSError, subprocess.TimeoutExpired):
            pass
    for folder in folders:
        if folder and (Path(folder) / "package.json").is_file():
            return (node, "-e", _NODE_VALIDATOR, str(Path(folder).resolve()))
    return None


def run_gltf_validator(path: Path, timeout_seconds: int = 60) -> dict[str, Any] | None:
    """Validate with the Khronos validator if it is installed; otherwise return None."""
    command = find_gltf_validator()
    if not command:
        return None
    try:
        proc = subprocess.run(
            [*command, str(path)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not proc.stdout.strip():
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def _triangles_by_node(doc: dict[str, Any]) -> dict[str, int]:
    accessors = doc.get("accessors", [])
    result: dict[str, int] = {}
    for index, node in enumerate(doc.get("nodes", [])):
        if "mesh" not in node:
            continue
        total = 0
        for prim in doc["meshes"][node["mesh"]].get("primitives", []):
            if prim.get("mode", 4) != 4:
                continue
            source = prim.get("indices", prim.get("attributes", {}).get("POSITION"))
            total += accessors[source]["count"] // 3 if source is not None else 0
        name = str(node.get("name", f"node_{index}"))
        result[name] = result.get(name, 0) + total
    return result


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
        triangles_by_node=_triangles_by_node(doc),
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
