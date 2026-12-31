"""Find the subject of a picture. Only numpy: runs inside Blender and in the MCP server."""

from __future__ import annotations

from typing import Any

import numpy as np  # type: ignore[import-not-found]


def subject_mask(rgba: Any) -> tuple[Any | None, str]:
    """(mask, how) of a picture with values from 0 to 1. The mask is None when nothing separates it.

    Transparency is trusted first. Without it, a border of one color is taken as the background.
    """
    alpha = rgba[..., 3]
    if alpha.min() < 0.05 and alpha.max() > 0.5:
        return alpha > 0.05, "transparency"
    rgb = rgba[..., :3]
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    background = np.median(border, axis=0)
    if float(np.mean(np.abs(border - background).max(axis=1) < 0.06)) < 0.8:
        return None, "none"
    mask = np.abs(rgb - background).max(axis=2) > 0.1
    if not 0.005 < float(mask.mean()) < 0.995:
        return None, "none"
    # A white spot in the middle of the subject is not the white background around it.
    enclosed = np.ones_like(mask)
    for axis in (0, 1):
        for step in (1, -1):
            view = np.flip(mask, axis) if step < 0 else mask
            reached = np.maximum.accumulate(view, axis=axis)
            enclosed &= np.flip(reached, axis) if step < 0 else reached
    return mask | enclosed, "plain background"


def bounds(mask: Any) -> tuple[int, int, int, int]:
    """(left, first row, right, last row), the ends not included. Loose specks do not count."""
    solid = mask
    for shrink in (True, False):  # what disappears when shrunk by a pixel and grown back is dust
        padded = np.pad(solid, 1, constant_values=False)
        around = [np.roll(padded, (dy, dx), (0, 1)) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        solid = (np.logical_and if shrink else np.logical_or).reduce(around)[1:-1, 1:-1]
    if solid.any():
        mask = solid
    rows, cols = np.where(mask.any(axis=1))[0], np.where(mask.any(axis=0))[0]
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1
