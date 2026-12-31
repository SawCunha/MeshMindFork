"""Advanced geometry QA checks: floaters detection and Hausdorff distance.

Uses `trimesh` + `numpy` (and optionally `open3d` / `scipy`) when installed.
Degrades gracefully with clear availability flags when optional packages are absent.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from meshmind.schemas import ValidationIssue


COLLISION_PREFIXES = ("UCX_", "UBX_", "USP_", "UCP_")


@dataclass
class ComponentInfo:
    index: int
    face_count: int
    vertex_count: int
    bbox_min: list[float]
    bbox_max: list[float]
    distance_to_main_m: float = 0.0


@dataclass
class FloaterReport:
    available: bool
    component_count: int = 0
    floater_count: int = 0
    components: list[ComponentInfo] = field(default_factory=list)
    backend: str = "unavailable"
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HausdorffReport:
    available: bool
    max_distance_m: float | None = None
    mean_distance_m: float | None = None
    samples_per_mesh: int = 0
    backend: str = "unavailable"
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _load_trimesh_merged(path: Path) -> tuple[Any, Any]:
    """Load a mesh or scene with `trimesh` and return (trimesh_module, Trimesh)."""
    import trimesh  # type: ignore[import-not-found]

    loaded = trimesh.load(str(path))
    if isinstance(loaded, trimesh.Scene):
        geoms = []
        for node in loaded.graph.nodes_geometry:
            # A collision hull around the asset would connect every loose piece to it.
            if str(node).startswith(COLLISION_PREFIXES):
                continue
            matrix, name = loaded.graph[node]
            if isinstance(loaded.geometry[name], trimesh.Trimesh):
                geoms.append(loaded.geometry[name].copy().apply_transform(matrix))
        if not geoms:
            raise ValueError(f"No mesh geometry found in {path}")
        mesh = trimesh.util.concatenate(geoms)
    else:
        mesh = loaded
    return trimesh, mesh


def _bbox_gap_distance(min_a: list[float], max_a: list[float], min_b: list[float], max_b: list[float]) -> float:
    sq = 0.0
    for i in range(3):
        if max_a[i] < min_b[i]:
            d = min_b[i] - max_a[i]
            sq += d * d
        elif max_b[i] < min_a[i]:
            d = min_a[i] - max_b[i]
            sq += d * d
    return sq ** 0.5


def _reachable_from_main(bounds: list[tuple[list[float], list[float]]], gap: float) -> set[int]:
    """Components that touch the main one, directly or through others (knob -> leg -> top)."""
    reached = {0}
    frontier = [0]
    while frontier:
        current = frontier.pop()
        for idx in range(len(bounds)):
            if idx not in reached and _bbox_gap_distance(*bounds[current], *bounds[idx]) < gap:
                reached.add(idx)
                frontier.append(idx)
    return reached


def _split_components(mesh: Any) -> list[Any]:
    """Split a Trimesh into connected face components with a pure-Python fallback."""
    # Weld vertices shared across UV/normal seams (common in exported GLB cubes)
    # so hard edges are not misclassified as disconnected floaters.
    welded = mesh.copy()
    if hasattr(welded, "merge_vertices"):
        try:
            welded.merge_vertices(merge_tex=True, merge_norm=True)
        except TypeError:
            welded.merge_vertices()
    try:
        return list(welded.split(only_watertight=False))
    except ImportError:
        # Pure-Python union-find over face adjacency when scipy/networkx are absent.
        face_count = len(welded.faces)
        if face_count == 0:
            return []
        parent = list(range(face_count))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for a, b in welded.face_adjacency:
            union(int(a), int(b))

        groups: dict[int, list[int]] = {}
        for idx in range(face_count):
            groups.setdefault(find(idx), []).append(idx)
        return [welded.submesh([face_ids], append=True, repair=False) for face_ids in groups.values()]


def detect_floaters(
    mesh_path: Path,
    *,
    min_gap_m: float = 0.005,
    min_floater_ratio: float = 0.25,
) -> FloaterReport:
    """Detect disconnected floating components and compute distance to the main body."""
    path = Path(mesh_path)
    if not path.is_file():
        return FloaterReport(available=False, error=f"Mesh file not found: {path}")
    try:
        _, mesh = _load_trimesh_merged(path)
    except ImportError:
        return FloaterReport(
            available=False,
            backend="unavailable",
            error="Optional dependency 'trimesh' is not installed (install with: uv pip install -e '.[qa]').",
        )
    except (OSError, ValueError, RuntimeError) as exc:
        return FloaterReport(available=True, backend="trimesh", error=f"{type(exc).__name__}: {exc}")

    parts = _split_components(mesh)
    if not parts:
        return FloaterReport(available=True, backend="trimesh", component_count=0, floater_count=0)

    parts_sorted = sorted(parts, key=lambda p: len(p.faces), reverse=True)
    main = parts_sorted[0]
    main_faces = max(1, len(main.faces))
    main_bmin = [float(v) for v in main.bounds[0]]
    main_bmax = [float(v) for v in main.bounds[1]]

    all_bounds = [
        ([float(v) for v in p.bounds[0]], [float(v) for v in p.bounds[1]]) for p in parts_sorted
    ]
    reached = _reachable_from_main(all_bounds, min_gap_m)

    infos: list[ComponentInfo] = []
    floater_count = 0
    for idx, part in enumerate(parts_sorted):
        bmin, bmax = all_bounds[idx]
        dist = 0.0 if idx == 0 else _bbox_gap_distance(bmin, bmax, main_bmin, main_bmax)
        if idx not in reached and (len(part.faces) / main_faces) <= min_floater_ratio:
            floater_count += 1
        infos.append(
            ComponentInfo(
                index=idx,
                face_count=int(len(part.faces)),
                vertex_count=int(len(part.vertices)),
                bbox_min=[round(v, 5) for v in bmin],
                bbox_max=[round(v, 5) for v in bmax],
                distance_to_main_m=round(dist, 5),
            )
        )

    return FloaterReport(
        available=True,
        backend="trimesh",
        component_count=len(infos),
        floater_count=floater_count,
        components=infos,
    )


def compute_hausdorff_distance(
    source_path: Path,
    target_path: Path,
    *,
    samples: int = 2048,
) -> HausdorffReport:
    """Estimate symmetric Hausdorff distance (meters) between two meshes."""
    src = Path(source_path)
    tgt = Path(target_path)
    if not src.is_file() or not tgt.is_file():
        return HausdorffReport(
            available=False,
            error=f"Mesh file(s) not found: {src}, {tgt}",
        )
    try:
        import numpy as np  # type: ignore[import-not-found]
        _, mesh_a = _load_trimesh_merged(src)
        _, mesh_b = _load_trimesh_merged(tgt)
    except ImportError:
        return HausdorffReport(
            available=False,
            backend="unavailable",
            error="Optional dependencies 'trimesh'/'numpy' are not installed.",
        )
    except (OSError, ValueError, RuntimeError) as exc:
        return HausdorffReport(available=True, backend="trimesh", error=f"{type(exc).__name__}: {exc}")

    pts_a, _ = mesh_a.sample(samples, return_index=True)
    pts_b, _ = mesh_b.sample(samples, return_index=True)

    # Prefer Open3D or SciPy KD-tree when available; fall back to chunked NumPy pairwise distance.
    try:
        import open3d as o3d  # type: ignore[import-not-found]

        pcd_a = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts_a))
        pcd_b = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(pts_b))
        d_ab = np.asarray(pcd_a.compute_point_cloud_distance(pcd_b))
        d_ba = np.asarray(pcd_b.compute_point_cloud_distance(pcd_a))
        backend = "open3d"
    except ImportError:
        try:
            from scipy.spatial import cKDTree  # type: ignore[import-not-found]

            d_ab, _ = cKDTree(pts_b).query(pts_a)
            d_ba, _ = cKDTree(pts_a).query(pts_b)
            backend = "trimesh+scipy"
        except ImportError:
            d_ab = _chunked_min_distances(np, pts_a, pts_b)
            d_ba = _chunked_min_distances(np, pts_b, pts_a)
            backend = "trimesh+numpy"

    max_dist = float(max(np.max(d_ab), np.max(d_ba)))
    mean_dist = float(0.5 * (np.mean(d_ab) + np.mean(d_ba)))
    return HausdorffReport(
        available=True,
        backend=backend,
        max_distance_m=round(max_dist, 6),
        mean_distance_m=round(mean_dist, 6),
        samples_per_mesh=int(samples),
    )


def _chunked_min_distances(np: Any, a: Any, b: Any, chunk_size: int = 256) -> Any:
    mins = np.empty(len(a), dtype=np.float64)
    for start in range(0, len(a), chunk_size):
        chunk = a[start : start + chunk_size]
        diff = chunk[:, None, :] - b[None, :, :]
        dist_sq = np.sum(diff * diff, axis=2)
        mins[start : start + chunk_size] = np.sqrt(np.min(dist_sq, axis=1))
    return mins


def evaluate_advanced_geometry_issues(
    *,
    mesh_path: Path | None = None,
    reference_mesh_path: Path | None = None,
    max_hausdorff_m: float = 0.02,
    allow_floaters: bool = False,
    min_floater_gap_m: float = 0.005,
    hausdorff_samples: int = 2048,
) -> tuple[list[ValidationIssue], dict[str, Any]]:
    """Run optional floater & Hausdorff checks and convert findings into ValidationIssues."""
    issues: list[ValidationIssue] = []
    metrics: dict[str, Any] = {}

    if mesh_path is not None:
        floater_rep = detect_floaters(Path(mesh_path), min_gap_m=min_floater_gap_m)
        metrics["floaters"] = floater_rep.to_dict()
        if floater_rep.available and floater_rep.error is None:
            if not allow_floaters and floater_rep.floater_count > 0:
                issues.append(
                    ValidationIssue(
                        code="GEO_FLOATERS",
                        layer="geometry",
                        severity="error",
                        message=(
                            f"Detected {floater_rep.floater_count} disconnected floater "
                            f"component(s) (total components: {floater_rep.component_count})."
                        ),
                    )
                )

    if mesh_path is not None and reference_mesh_path is not None:
        hd_rep = compute_hausdorff_distance(
            Path(reference_mesh_path),
            Path(mesh_path),
            samples=hausdorff_samples,
        )
        metrics["hausdorff"] = hd_rep.to_dict()
        if hd_rep.available and hd_rep.error is None and hd_rep.max_distance_m is not None:
            if hd_rep.max_distance_m > max_hausdorff_m:
                issues.append(
                    ValidationIssue(
                        code="GEO_HAUSDORFF_EXCEEDED",
                        layer="geometry",
                        severity="error",
                        message=(
                            f"Hausdorff distance {hd_rep.max_distance_m:.5f} m exceeds "
                            f"threshold {max_hausdorff_m:.5f} m."
                        ),
                    )
                )

    return issues, metrics
