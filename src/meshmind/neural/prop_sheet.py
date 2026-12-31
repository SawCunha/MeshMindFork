"""Clean-room Prop Sheet slicer for Phase 2 batch image-to-3D generation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PropCell:
    index: int
    row: int
    col: int
    name: str
    bbox: list[int]
    image_path: str
    mesh_output_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def slice_prop_sheet(
    image_path: Path,
    output_dir: Path,
    *,
    rows: int,
    cols: int,
    prefix: str = "SM_Prop",
    padding_px: int = 0,
) -> dict[str, Any]:
    """Slice a grid prop-sheet image into individual PNG crops and write a manifest JSON.

    Requires Pillow (`PIL`), imported lazily so the MeshMind core stays dependency-free.
    """
    if rows < 1 or cols < 1:
        raise ValueError("rows and cols must be >= 1.")
    if padding_px < 0:
        raise ValueError("padding_px must be >= 0.")

    source = Path(image_path)
    if not source.is_file():
        raise FileNotFoundError(f"Prop sheet image not found: {source}")

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required to slice prop sheets. Install it with: pip install pillow"
        ) from exc

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cells: list[PropCell] = []
    with Image.open(source) as img:
        width, height = img.size
        cell_w = width // cols
        cell_h = height // rows
        if cell_w < 1 or cell_h < 1:
            raise ValueError(f"Image size {width}x{height} is too small for {rows}x{cols} grid.")

        idx = 0
        for row in range(rows):
            for col in range(cols):
                left = col * cell_w + padding_px
                top = row * cell_h + padding_px
                right = (col + 1) * cell_w - padding_px
                bottom = (row + 1) * cell_h - padding_px
                if right <= left or bottom <= top:
                    raise ValueError(
                        f"padding_px ({padding_px}) leaves an empty cell for {cell_w}x{cell_h}."
                    )
                name = f"{prefix}_{idx:02d}"
                crop_path = out_dir / f"{name}.png"
                mesh_path = out_dir / f"{name}.glb"
                img.crop((left, top, right, bottom)).save(crop_path)
                cells.append(
                    PropCell(
                        index=idx,
                        row=row,
                        col=col,
                        name=name,
                        bbox=[left, top, right, bottom],
                        image_path=str(crop_path),
                        mesh_output_path=str(mesh_path),
                    )
                )
                idx += 1

    manifest = {
        "source_image": str(source),
        "rows": rows,
        "cols": cols,
        "padding_px": padding_px,
        "cells": [c.to_dict() for c in cells],
    }
    manifest_path = out_dir / "prop_sheet_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest
