"""Clean-room Prop Sheet slicer for Phase 2 batch image-to-3D generation."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from meshmind.neural.pictures import open_rgba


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


def _content(cell: Any) -> tuple[bool, bool, bool]:
    """(empty, touches the edge, maybe not empty) of one RGBA cell. Transparent, or of one color, is empty."""
    from PIL import Image, ImageChops

    faint = False
    if cell.getchannel("A").getextrema()[0] < 13:
        found = cell.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
    else:
        rgb = cell.convert("RGB")
        plain = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
        bands = ImageChops.difference(rgb, plain).split()
        most = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2])
        # JPEG noise on a plain background stays within a few levels of 255.
        found = most.point(lambda v: 255 if v > 8 else 0).getbbox()
        faint = most.getextrema()[1] > 4
    if found is None:
        return True, False, faint
    width, height = cell.size
    return False, found[0] == 0 or found[1] == 0 or found[2] == width or found[3] == height, False


def slice_prop_sheet(
    image_path: Path,
    output_dir: Path,
    *,
    rows: int,
    cols: int,
    prefix: str = "SM_Prop",
    padding_px: int = 0,
    names: list[str] | None = None,
) -> dict[str, Any]:
    """Slice a grid prop-sheet image into individual PNG crops and write a manifest JSON.

    Requires Pillow (`PIL`), imported lazily so the MeshMind core stays dependency-free.
    """
    if rows < 1 or cols < 1:
        raise ValueError("rows and cols must be >= 1.")
    if padding_px < 0:
        raise ValueError("padding_px must be >= 0.")
    names = list(names or [])
    for name in (prefix, *names):
        # It becomes a file name and the name of the asset.
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,55}", name):
            raise ValueError(f"'{name}' is not a valid name: use letters without accents, digits, _ and -.")
    if len({n.lower() for n in names}) != len(names):
        raise ValueError("names has a repeated name.")

    source = Path(image_path)
    if not source.is_file():
        raise FileNotFoundError(f"Prop sheet image not found: {source}")

    try:
        import PIL  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required to slice prop sheets. Install it with: pip install pillow"
        ) from exc

    sheet = open_rgba(source)
    width, height = sheet.size
    if width < cols or height < rows:
        raise ValueError(f"Image size {width}x{height} is too small for {rows}x{cols} grid.")

    pieces = []
    empty: list[dict[str, int]] = []
    warnings: list[str] = []
    for row in range(rows):
        for col in range(cols):
            # Rounded at each line: a fixed cell size would lose the remainder and drift away.
            box = (
                round(col * width / cols) + padding_px,
                round(row * height / rows) + padding_px,
                round((col + 1) * width / cols) - padding_px,
                round((row + 1) * height / rows) - padding_px,
            )
            if box[2] <= box[0] or box[3] <= box[1]:
                raise ValueError(f"padding_px ({padding_px}) leaves an empty cell for {width // cols}x{height // rows}.")
            piece = sheet.crop(box)
            blank, cut, faint = _content(piece)
            if blank:
                if faint:
                    warnings.append(f"Row {row}, column {col}: almost the color of the background, taken as empty. Look at it.")
                empty.append({"row": row, "col": col})
                continue
            if cut:
                warnings.append(f"Row {row}, column {col}: the prop touches the edge of the cell and may be cut. Check rows and cols.")
            pieces.append((row, col, box, piece))
    if names and len(names) != len(pieces):
        raise ValueError(f"names has {len(names)} name(s), and the sheet has {len(pieces)} prop(s).")
    if not pieces:
        raise ValueError("Every cell of the sheet is empty.")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen = names or [f"{prefix}_{idx:02d}" for idx in range(len(pieces))]
    if source.resolve() in {(out_dir / f"{name}.png").resolve() for name in chosen}:
        raise ValueError(f"A prop named '{source.stem}' would overwrite the sheet: choose another name or folder.")
    cells: list[PropCell] = []
    for idx, (row, col, box, piece) in enumerate(pieces):
        name = chosen[idx]
        crop_path = out_dir / f"{name}.png"
        piece.save(crop_path)
        cells.append(
            PropCell(
                index=idx,
                row=row,
                col=col,
                name=name,
                bbox=list(box),
                image_path=str(crop_path),
                mesh_output_path=str(out_dir / f"{name}.glb"),
            )
        )

    manifest = {
        "source_image": str(source),
        "rows": rows,
        "cols": cols,
        "padding_px": padding_px,
        "cells": [c.to_dict() for c in cells],
        "empty_cells": empty,
        "warnings": warnings,
    }
    manifest_path = out_dir / "prop_sheet_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest
