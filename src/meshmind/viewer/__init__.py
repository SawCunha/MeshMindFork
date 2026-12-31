"""One HTML file that shows GLBs to turn in the browser, with no server and no internet.

The user approves a shape by turning it, on the computer or on the phone, instead of by four fixed views.
"""

from __future__ import annotations

import base64
import html
import io
import json
import re
import struct
from collections.abc import Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEXT = {
    "pt": {
        "rounds": "Rodadas", "views": "Vistas", "modes": "Aparência", "angle": "Ângulo", "front": "Frente",
        "side": "Lado", "back": "Trás", "top": "Topo", "real": "Material", "clay": "Só forma", "wire": "Malha",
        "size": "Medidas", "triangles": "Triângulos", "person": "Comparar com pessoa de 1,75 m",
        "parts": "Peças", "apart": "Separar", "part": "Peça", "failed": "Não foi possível abrir o modelo:",
    },
    "en": {
        "rounds": "Rounds", "views": "Views", "modes": "Look", "angle": "Angle", "front": "Front",
        "side": "Side", "back": "Back", "top": "Top", "real": "Material", "clay": "Shape only", "wire": "Wireframe",
        "size": "Size", "triangles": "Triangles", "person": "Compare with a person of 1.75 m",
        "parts": "Parts", "apart": "Take apart", "part": "Part", "failed": "The model could not be opened:",
    },
}


PAGE_TEXTURE_SIZE = 1024


def split_glb(content: bytes) -> tuple[dict, bytes]:
    length = struct.unpack_from("<I", content, 12)[0]
    document = json.loads(content[20:20 + length])
    start = 20 + length
    size = struct.unpack_from("<I", content, start)[0] if len(content) > start else 0
    return document, content[start + 8:start + 8 + size]


def join_glb(document: dict, binary: bytes) -> bytes:
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    chunks = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def lighten(content: bytes) -> bytes:
    """The same GLB with smaller textures: 2048 PNG maps make a page too heavy for a phone."""
    try:
        from PIL import Image

        document, binary = split_glb(content)
        images = {image["bufferView"]: image for image in document.get("images", []) if "bufferView" in image}
        packed = b""
        for index, view in enumerate(document.get("bufferViews", [])):
            start = view.get("byteOffset", 0)
            part = binary[start:start + view["byteLength"]]
            if index in images:
                picture = Image.open(io.BytesIO(part))
                picture = picture.convert("RGBA" if "A" in picture.getbands() or "transparency" in picture.info else "RGB")
                picture.thumbnail((PAGE_TEXTURE_SIZE, PAGE_TEXTURE_SIZE))
                kind = "PNG" if picture.mode == "RGBA" else "JPEG"
                small = io.BytesIO()
                picture.save(small, kind, quality=90)
                if small.tell() < len(part):
                    part = small.getvalue()
                    images[index]["mimeType"] = f"image/{kind.lower()}"
            packed += b"\0" * (-len(packed) % 4)
            view.update(byteOffset=len(packed), byteLength=len(part))
            packed += part
        document["buffers"] = [{"byteLength": len(packed)}]
        return join_glb(document, packed)
    except (ImportError, OSError, ValueError, KeyError, struct.error):
        return content  # as it is: heavier, but whole


def write_viewer(
    models: Sequence[tuple[str, Path]], output: Path, *, title: str = "", language: str = "pt"
) -> Path:
    """Write the page with one or more (label, GLB). The last one is shown first."""
    if not models:
        raise ValueError("Pass at least one GLB.")
    text = TEXT.get(language.lower()[:2], TEXT["en"])
    blocks, listed = [], []
    for number, (label, path) in enumerate(models):
        content = Path(path).read_bytes()
        if content[:4] != b"glTF":
            raise ValueError(f"Not a GLB file: {path}")
        content = lighten(content)
        blocks.append(f'<script type="text/plain" id="m{number}">{base64.b64encode(content).decode()}</script>')
        listed.append({"id": f"m{number}", "label": label})
    data = {"language": "pt-BR" if text is TEXT["pt"] else "en", "text": text, "models": listed}
    values = {key: html.escape(value) for key, value in text.items()}
    values.update(
        language=data["language"],
        title=html.escape(title or Path(models[-1][1]).stem),
        data=json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"),
        models="\n".join(blocks),
        script=(HERE / "viewer.bundle.js").read_text(encoding="utf-8"),
    )
    page = (HERE / "page.html").read_text(encoding="utf-8")
    # In one pass: a name like {{size}} inside a value is not replaced again.
    page = re.sub(r"\{\{(\w+)\}\}", lambda found: values[found[1]], page)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    return output
