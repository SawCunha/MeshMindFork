"""Open a picture the way a person sees it."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def open_rgba(path: Path) -> Any:
    """Pillow RGBA image: turned as the camera recorded, and with 16-bit gray brought to 8."""
    from PIL import Image, ImageOps

    with Image.open(path) as opened:
        opened.load()
        picture = ImageOps.exif_transpose(opened) or opened
        if picture.mode.startswith("I"):
            # A plain convert() cuts at 255 and turns the whole picture white.
            top = 65535 if picture.mode != "I" or picture.getextrema()[1] > 255 else 255
            picture = picture.convert("F").point(lambda v: v * (255 / top)).convert("L")
        return picture.convert("RGBA")


def is_turned(path: Path) -> bool:
    """Whether the file asks the viewer to turn it. Blender ignores that."""
    try:
        from PIL import Image

        with Image.open(path) as opened:
            return opened.getexif().get(0x0112, 1) != 1
    except (ImportError, OSError, ValueError):
        return False
