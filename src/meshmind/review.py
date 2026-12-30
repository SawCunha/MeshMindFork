"""Structured visual review round ('fresh eye') records with 3D annotation notes."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

ReviewVerdict = Literal["approved", "needs_revision", "rejected"]


@dataclass
class ReviewAnnotation:
    """3D annotation note replacing Blender's missing headless annotation-stroke API."""

    position_xyz: tuple[float, float, float]
    comment: str
    severity: Literal["error", "warning", "info"] = "warning"
    view_angle_deg: int | None = None


@dataclass
class ReviewRound:
    asset_name: str
    reviewer_role: str
    verdict: ReviewVerdict
    preview_images: list[str] = field(default_factory=list)
    annotations: list[ReviewAnnotation] = field(default_factory=list)
    summary: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def write_review_round(review: ReviewRound, output_path: Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path
