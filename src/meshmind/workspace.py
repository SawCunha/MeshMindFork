"""One folder per asset, with each kind of file in its place."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

FOLDERS = {
    "delivery": "what goes into the game: FBX or GLB, .provenance.json and textures/",
    "source": "what is edited: .sculta, .blend, the picture sent by the user",
    "textures": "downloaded or created sets, one folder each",
    "preview": "what the user looks at: the page to turn the model, pictures",
    "work": "tests, logs, GLBs of each round. Can be thrown away",
}
PLACES = {
    ".sculta": "source", ".blend": "source", ".sbs": "textures", ".fbx": "delivery",
    ".png": "preview", ".jpg": "preview", ".jpeg": "preview", ".webp": "preview", ".svg": "preview", ".html": "preview",
    ".log": "work", ".tmp": "work", ".py": "work",
}


def _place(path: Path) -> str | None:
    name = path.name.lower()
    if name.endswith((".sheet.md", ".md")):
        return None
    if name.endswith(".provenance.json"):
        return "delivery"
    if name.endswith(".sources.json"):
        return "source"  # beside the mesh that it describes
    if name.rstrip("0123456789").endswith(".blend") and not name.endswith(".blend"):
        return "work"  # backup of Blender
    if path.suffix.lower() == ".glb":
        if Path(f"{path}.provenance.json").is_file():
            return "delivery"
        return "source" if path.with_name(f"{path.name}.sources.json").is_file() else "work"
    return PLACES.get(path.suffix.lower())


def asset_folder(root: Path, *, tidy: bool = False, dry_run: bool = False) -> dict[str, Any]:
    """Create the folders of an asset. With tidy, put the loose files of its root in them.

    Nothing is deleted or replaced, and files already inside a folder are not touched.
    """
    root = Path(root).expanduser().resolve()
    marks = [".git", "Assets", "ProjectSettings", "package.json", "pyproject.toml"]
    if root == Path.home() or root.parent == root or any((root / mark).exists() for mark in marks):
        raise ValueError(f"{root} is not the folder of one asset. Use one of its own, such as {root / 'SM_Name'}.")
    if tidy and not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")
    if not dry_run:
        for name in FOLDERS:
            (root / name).mkdir(parents=True, exist_ok=True)
    moved, unknown = {}, []
    loose = sorted(p for p in root.iterdir() if p.is_file() and not p.name.startswith(".")) if root.is_dir() else []
    # Decided before anything moves: the place of a GLB depends on the files beside it.
    for path, place in [(p, _place(p)) for p in loose]:
        if place is None:
            if path.suffix.lower() != ".md":
                unknown.append(path.name)
            continue
        if not tidy:
            unknown.append(path.name)
            continue
        target, number = root / place / path.name, 2
        while target.exists():
            target = root / place / f"{path.stem}_{number}{path.suffix}"
            number += 1
        if not dry_run:
            shutil.move(path, target)
        moved[path.name] = os.path.relpath(target, root).replace(os.sep, "/")
    sheets = sorted(p.name for p in root.glob("*.sheet.md")) if root.is_dir() else []
    return {
        "folder": str(root), "paths": {name: str(root / name) for name in FOLDERS}, "sheet": sheets[0] if sheets else None,
        "moved": moved, "loose": unknown, "dry_run": dry_run,
    }
