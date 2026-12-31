"""Profile loader and validator for MeshMind target profiles (games_pc, etc.)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProfileError(ValueError):
    """Raised when a profile cannot be found or is invalid."""


def default_profiles_dir() -> Path:
    """Locate `profiles/`: inside the installed package, or at the repository root."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "profiles"
        if (candidate / "games_pc.json").is_file():
            return candidate
    return Path.cwd() / "profiles"


@dataclass(frozen=True)
class AssetBudget:
    category: str
    tris_min: int
    tris_max: int
    max_materials: int
    texture_resolutions: tuple[int, ...]


@dataclass(frozen=True)
class Profile:
    name: str
    version: str
    description: str
    raw: dict[str, Any]

    def get_budget(self, category: str) -> AssetBudget:
        budgets = self.raw.get("budgets", {})
        if category not in budgets:
            available = ", ".join(sorted(budgets.keys()))
            raise ProfileError(
                f"Unknown category '{category}' in profile '{self.name}'. "
                f"Available: {available}"
            )
        entry = budgets[category]
        return AssetBudget(
            category=category,
            tris_min=int(entry["tris_min"]),
            tris_max=int(entry["tris_max"]),
            max_materials=int(entry["max_materials"]),
            texture_resolutions=tuple(int(r) for r in entry["texture_resolutions"]),
        )

    def get_padding(self, resolution: int) -> tuple[int, int]:
        """Return (edge_padding_px, gutter_px) for a texture resolution."""
        padding_map = self.raw.get("uv", {}).get("padding_px", {})
        key = str(resolution)
        if key not in padding_map:
            raise ProfileError(
                f"No padding rule for resolution {resolution} in profile '{self.name}'."
            )
        entry = padding_map[key]
        return int(entry["edge"]), int(entry["gutter"])

    def get_normal_convention(self, engine: str = "default") -> str:
        conventions = self.raw.get("pbr", {}).get("normal_convention", {})
        return str(conventions.get(engine.lower(), conventions.get("default", "opengl")))

    @property
    def geometry(self) -> dict[str, Any]:
        return dict(self.raw.get("geometry", {}))

    @property
    def naming(self) -> dict[str, Any]:
        return dict(self.raw.get("naming", {}))

    @property
    def pbr(self) -> dict[str, Any]:
        return dict(self.raw.get("pbr", {}))

    @property
    def uv(self) -> dict[str, Any]:
        return dict(self.raw.get("uv", {}))

    @property
    def export(self) -> dict[str, Any]:
        return dict(self.raw.get("export", {}))

    @property
    def lods(self) -> dict[str, Any]:
        return dict(self.raw.get("lods", {}))

    @property
    def preview(self) -> dict[str, Any]:
        return dict(self.raw.get("preview", {}))


def list_profiles(profiles_dir: Path | None = None) -> list[str]:
    directory = profiles_dir or default_profiles_dir()
    if not directory.is_dir():
        return []
    return sorted(p.stem for p in directory.glob("*.json"))


def load_profile(name: str = "games_pc", profiles_dir: Path | None = None) -> Profile:
    directory = profiles_dir or default_profiles_dir()
    path = directory / f"{name}.json"
    if not path.is_file():
        raise ProfileError(f"Profile '{name}' not found at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    required_keys = {"name", "version", "units", "geometry", "budgets", "uv", "pbr", "naming"}
    missing = sorted(required_keys - set(data.keys()))
    if missing:
        raise ProfileError(f"Profile '{name}' is missing required keys: {', '.join(missing)}")
    return Profile(
        name=str(data["name"]),
        version=str(data["version"]),
        description=str(data.get("description", "")),
        raw=data,
    )
