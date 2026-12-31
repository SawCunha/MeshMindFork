# Changelog

## 0.1.1

- **Instalação automática de dependências:** `scripts/install_skills.py` agora detecta e instala automaticamente dependências faltantes (`trimesh`, `numpy`, `scipy` e `gltf-validator` quando `npm` está disponível) via `scripts/setup_env.sh`, com flag `--sem-deps` para pular.
- **Correção no empacotamento da release:** `package.py` passou a incluir `src/` no `.tar.gz`/`.zip`, permitindo `uv pip install -e '.[qa,dev]'` na instalação de 1 linha sem clone.

## 0.1.0

- **Fase 1 concluída:** núcleo MCP (`stdio`), perfil `games_pc`, segurança (`0600` + `HMAC-SHA256`, `--disable-autoexec`, `blender_exec_python` *opt-in*) e `.provenance.json`.
- **Pipeline Blender 5.x headless:** reparo, retopologia, LODs, UV unwrap/pack, *bake* Cycles PBR/ORM (`ADJACENT_FACES`), preview 4 vistas (`lit`, `clay`, `normals`, `culling_magenta`) e exportação `GLB`/`FBX` com verificação *round-trip* e proteção para *Shape Keys*.
- **Quality Gate:** `bmesh`, `trimesh`/`scipy` (*floaters* e Hausdorff) e inspeção GLB / `gltf-validator`.
- **Integração opcional Sculta (`v0.6.0+`, MIT) → Blender:** `sculta_status` e `sculta_prototype_to_blender` com rastreamento `upstream_*` no `.provenance.json`.
- **Skills, Rules e Instalador:** 4 rules (`licensing-and-isolation`, `blender-5x-headless`, `games-pc-standards`, `error-analysis`), 3 skills (`blender-pipeline-games-pc`, `unity-asset-export`, `rigging-qa-blender`) e instaladores multi-agente (`install.sh` / `install.ps1`) com `package.py` e publicação via GitHub Releases.
