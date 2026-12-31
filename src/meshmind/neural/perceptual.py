"""Optional perceptual and geometric similarity metrics for Phase 2 validation.

Heavy ML metrics (CLIP / LPIPS) are never required or bundled in MeshMind.
When installed locally they are reported as available; otherwise lightweight
deterministic fallbacks (Chamfer distance via trimesh/scipy, normalized image
similarity via Pillow/numpy) are returned cleanly.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def available_perceptual_backends() -> dict[str, bool]:
    """Report which optional perceptual metric libraries are installed locally."""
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
    """Compute symmetric Chamfer distance between two meshes using optional QA dependencies."""
    caps = available_perceptual_backends()
    if not (caps["trimesh"] and caps["numpy"] and caps["scipy"]):
        return {
            "available": False,
            "reason": "Requires optional qa extras: trimesh, numpy, scipy.",
        }

    import numpy as np
    import trimesh
    from scipy.spatial import cKDTree

    mesh_a = trimesh.load(str(mesh_a_path), force="mesh")
    mesh_b = trimesh.load(str(mesh_b_path), force="mesh")
    pts_a, _ = trimesh.sample.sample_surface(mesh_a, samples)
    pts_b, _ = trimesh.sample.sample_surface(mesh_b, samples)

    tree_a = cKDTree(pts_a)
    tree_b = cKDTree(pts_b)
    dist_a_to_b, _ = tree_b.query(pts_a)
    dist_b_to_a, _ = tree_a.query(pts_b)

    mean_ab = float(np.mean(dist_a_to_b))
    mean_ba = float(np.mean(dist_b_to_a))
    return {
        "available": True,
        "samples": samples,
        "a_to_b_mean": mean_ab,
        "b_to_a_mean": mean_ba,
        "chamfer_distance": float(mean_ab + mean_ba),
    }


def check_image_similarity(
    reference_image: Path,
    rendered_image: Path,
    *,
    size: int = 256,
) -> dict[str, Any]:
    """Compute lightweight image similarity metrics between a reference and a render."""
    caps = available_perceptual_backends()
    if not (caps["pillow"] and caps["numpy"]):
        return {
            "available": False,
            "perceptual_backends": caps,
            "reason": "Requires pillow and numpy for fallback image similarity.",
        }

    import numpy as np
    from PIL import Image

    with Image.open(reference_image) as ref, Image.open(rendered_image) as ren:
        arr_a = np.asarray(ref.convert("RGB").resize((size, size)), dtype=np.float32) / 255.0
        arr_b = np.asarray(ren.convert("RGB").resize((size, size)), dtype=np.float32) / 255.0

    diff = arr_a - arr_b
    rmse = float(np.sqrt(np.mean(diff * diff)))
    mae = float(np.mean(np.abs(diff)))
    flat_a = arr_a.reshape(-1)
    flat_b = arr_b.reshape(-1)
    denom = float(np.linalg.norm(flat_a) * np.linalg.norm(flat_b))
    cosine = float(np.dot(flat_a, flat_b) / denom) if denom > 0 else 0.0

    return {
        "available": True,
        "size": size,
        "rmse_norm": rmse,
        "mae_norm": mae,
        "cosine_similarity": cosine,
        "perceptual_backends": caps,
    }
