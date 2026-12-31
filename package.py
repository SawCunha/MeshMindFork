#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Gera os artefatos de uma versão do MeshMind Skills em dist/.

Uso:
  uv run package.py

Saída:
  dist/meshmind-skills.tar.gz   usado por install.sh (Linux/macOS)
  dist/meshmind-skills.zip      usado por install.ps1 (Windows)
  dist/NOTES.md                 trecho desta versão no CHANGELOG.md
  dist/SHA256SUMS               hashes SHA-256 para verificação

Falha se VERSION não tiver seção correspondente em CHANGELOG.md.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import pathlib
import re
import shutil
import tarfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
DIST = ROOT / "dist"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()

INCLUDED_ITEMS = [
    "README.md",
    "MESHMIND.md",
    "CHANGELOG.md",
    "LICENSE",
    "NOTICE",
    "VERSION",
    "install.sh",
    "install.ps1",
    "pyproject.toml",
    "src",
    "profiles",
    "examples",
    "docs",
    "scripts",
    ".agents",
]


def _iter_files() -> list[tuple[pathlib.Path, str]]:
    files: list[tuple[pathlib.Path, str]] = []
    for item in INCLUDED_ITEMS:
        path = ROOT / item
        if not path.exists():
            continue
        candidates = sorted(path.rglob("*")) if path.is_dir() else [path]
        for f in candidates:
            if not f.is_file():
                continue
            if "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            arc_name = f"meshmind-skills-{VERSION}/{f.relative_to(ROOT).as_posix()}"
            files.append((f, arc_name))
    return files


def main() -> int:
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        raise SystemExit(f"Erro: VERSION precisa seguir semver (ex.: 0.1.0), não '{VERSION}'.")

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(
        rf"^## {re.escape(VERSION)}\b.*?\n(.*?)(?=^## |\Z)",
        changelog,
        flags=re.M | re.S,
    )
    if not match or not match.group(1).strip():
        raise SystemExit(
            f"Erro: escreva as mudanças da versão {VERSION} no CHANGELOG.md em '## {VERSION}'."
        )

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    (DIST / "NOTES.md").write_text(match.group(1).strip() + "\n", encoding="utf-8")

    tar_path = DIST / "meshmind-skills.tar.gz"
    zip_path = DIST / "meshmind-skills.zip"
    entries = _iter_files()

    with (
        zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf,
        # Sem data no cabeçalho: o mesmo conteúdo gera sempre o mesmo hash.
        tar_path.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w") as tf,
    ):
        for file_path, arc_name in entries:
            data = file_path.read_bytes()
            mode = 0o755 if file_path.suffix == ".sh" else 0o644
            zinfo = zipfile.ZipInfo(arc_name, (2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = mode << 16
            zf.writestr(zinfo, data)

            tinfo = tarfile.TarInfo(arc_name)
            tinfo.size = len(data)
            tinfo.mode = mode
            tf.addfile(tinfo, io.BytesIO(data))

    checksums = []
    for artifact in (tar_path, zip_path):
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        checksums.append(f"{digest}  {artifact.name}")
    (DIST / "SHA256SUMS").write_text("\n".join(checksums) + "\n", encoding="utf-8")

    print(f"Empacotado MeshMind Skills v{VERSION} ({len(entries)} arquivos) em {DIST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
