"""Optional similarity metrics between a reference and a result.

They run on numpy, Pillow and trimesh. CLIP and LPIPS are not used: `perceptual_backends` only says
whether they are installed. The numbers help to compare two attempts at the same picture. They do
not say whether one is good, and they do not replace looking.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def available_perceptual_backends() -> dict[str, bool]:
    """Report which optional metric libraries are installed locally."""
    return {
        "pillow": importlib.util.find_spec("PIL") is not None,
        "numpy": importlib.util.find_spec("numpy") is not None,
        "trimesh": importlib.util.find_spec("trimesh") is not None,
        "scipy": importlib.util.find_spec("scipy") is not None,
        "clip": importlib.util.find_spec("clip") is not None
        or importlib.util.find_spec("open_clip") is not None,
        "lpips": importlib.util.find_spec("lpips") is not None,
    }


def compute_chamfer_distance(
    mesh_a_path: Path,
    mesh_b_path: Path,
    *,
    samples: int = 4096,
) -> dict[str, Any]:
    """Compute symmetric Chamfer distance (meters) from sampled points to the other surface."""
    caps = available_perceptual_backends()
    if not (caps["trimesh"] and caps["numpy"]):
        return {"available": False, "reason": "Requires optional qa extras: trimesh, numpy."}
    for path in (mesh_a_path, mesh_b_path):
        if not Path(path).is_file():
            raise FileNotFoundError(f"Mesh not found: {path}")
    if samples < 1:
        raise ValueError("samples must be >= 1.")

    import numpy as np

    from meshmind.geometry_qa import _distance_to_surface, _load_trimesh_merged

    mesh_a = _load_trimesh_merged(Path(mesh_a_path))[1]
    mesh_b = _load_trimesh_merged(Path(mesh_b_path))[1]
    # Two clouds of points are centimeters apart even on the same mesh: measure to the surface.
    mean_ab = float(np.mean(_distance_to_surface(np, mesh_a.sample(samples), mesh_b.triangles)))
    mean_ba = float(np.mean(_distance_to_surface(np, mesh_b.sample(samples), mesh_a.triangles)))
    diagonal = float(max(np.linalg.norm(mesh_a.extents), np.linalg.norm(mesh_b.extents)))
    warnings = []
    ratio = np.linalg.norm(mesh_a.extents) / max(float(np.linalg.norm(mesh_b.extents)), 1e-9)
    apart = float(np.linalg.norm(mesh_a.bounds.mean(axis=0) - mesh_b.bounds.mean(axis=0)))
    if not 0.8 < ratio < 1.25 or apart > 0.2 * diagonal:
        warnings.append(
            "The meshes have different sizes or places, and the distance measures mostly that. "
            "Normalize both the same way first."
        )
    return {
        "available": True,
        "samples": samples,
        "a_to_b_mean": mean_ab,
        "b_to_a_mean": mean_ba,
        "chamfer_distance": mean_ab + mean_ba,
        "relative_to_size": (mean_ab + mean_ba) / max(diagonal, 1e-9),
        "warnings": warnings,
    }


def _subject(path: Path, size: int) -> tuple[Any, Any, str, float]:
    """(picture, mask, how it was found, proportion): the subject alone, on gray, filling a square."""
    import numpy as np
    from PIL import Image

    from meshmind.blender_worker.subject_mask import bounds, subject_mask
    from meshmind.neural.pictures import open_rgba

    rgba = np.asarray(open_rgba(path), dtype=np.float32) / 255.0
    mask, how = subject_mask(rgba)
    if mask is None:
        mask = np.ones(rgba.shape[:2], dtype=bool)
    left, top, right, bottom = bounds(mask)
    solid = np.where(mask, rgba[..., 3] if how == "transparency" else 1.0, 0.0)[..., None]
    flat = rgba[..., :3] * solid + 0.5 * (1 - solid)
    side = max(right - left, bottom - top)
    square, shape = np.full((side, side, 3), 0.5, dtype=np.float32), np.zeros((side, side), dtype=np.float32)
    x, y = (side - (right - left)) // 2, (side - (bottom - top)) // 2
    square[y : y + bottom - top, x : x + right - left] = flat[top:bottom, left:right]
    shape[y : y + bottom - top, x : x + right - left] = mask[top:bottom, left:right]
    picture = Image.fromarray((square * 255).astype(np.uint8)).resize((size, size), Image.Resampling.BOX)
    outline = Image.fromarray((shape * 255).astype(np.uint8)).resize((size, size), Image.Resampling.BOX)
    outline = np.asarray(outline)
    return (
        np.asarray(picture, dtype=np.float32) / 255.0,
        # Something as thin as a wire covers no pixel by half.
        outline >= min(128, max(1, int(outline.max()))),
        how,
        (right - left) / (bottom - top),
    )


def check_image_similarity(
    reference_image: Path,
    rendered_image: Path,
    *,
    size: int = 256,
) -> dict[str, Any]:
    """Compare the subject of two pictures of the same view, whatever the background and the framing."""
    caps = available_perceptual_backends()
    if not (caps["pillow"] and caps["numpy"]):
        return {
            "available": False,
            "perceptual_backends": caps,
            "reason": "Requires pillow and numpy for image similarity.",
        }
    for path in (reference_image, rendered_image):
        if not Path(path).is_file():
            raise FileNotFoundError(f"Image not found: {path}")

    import numpy as np

    arr_a, mask_a, how_a, ratio_a = _subject(Path(reference_image), size)
    arr_b, mask_b, how_b, ratio_b = _subject(Path(rendered_image), size)
    either = mask_a | mask_b
    diff = (arr_a - arr_b)[either]
    flat_a, flat_b = arr_a[either].reshape(-1), arr_b[either].reshape(-1)
    denom = float(np.linalg.norm(flat_a) * np.linalg.norm(flat_b))

    # Structure: SSIM over blocks of 8 pixels of the brightness.
    luma = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    edge = size // 8 * 8
    blocks = [
        (arr @ luma)[:edge, :edge].reshape(edge // 8, 8, edge // 8, 8).swapaxes(1, 2).reshape(-1, 64)
        for arr in (arr_a, arr_b)
    ]
    inside = either[:edge, :edge].reshape(edge // 8, 8, edge // 8, 8).any(axis=(1, 3)).reshape(-1)
    a, b = blocks[0][inside], blocks[1][inside]
    mean_a, mean_b = a.mean(axis=1), b.mean(axis=1)
    covariance = ((a - mean_a[:, None]) * (b - mean_b[:, None])).mean(axis=1)
    ssim = ((2 * mean_a * mean_b + 1e-4) * (2 * covariance + 9e-4)) / (
        (mean_a**2 + mean_b**2 + 1e-4) * (a.var(axis=1) + b.var(axis=1) + 9e-4)
    )
    warnings = []
    for label, how in (("reference", how_a), ("render", how_b)):
        if how == "none":
            warnings.append(f"The {label} has no plain or transparent background: the whole picture was compared.")
    return {
        "available": True,
        "size": size,
        "rmse_norm": float(np.sqrt(np.mean(diff * diff))),
        "mae_norm": float(np.mean(np.abs(diff))),
        "cosine_similarity": float(np.dot(flat_a, flat_b) / denom) if denom > 0 else 1.0,
        "structure_ssim": float(ssim.mean()),
        "silhouette_iou": float((mask_a & mask_b).sum() / max(1, int(either.sum()))),
        "proportion_ratio": ratio_a / ratio_b,
        "warnings": warnings,
        "perceptual_backends": caps,
    }
