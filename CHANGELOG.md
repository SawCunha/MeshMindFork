# Changelog

## 0.2.0

- **Skill `blender-pipeline-games-pc` revisada após teste real (`TestMesh`):**
  - **Passo 0 — Briefing obrigatório:** pergunta dimensões, estilo, materiais, detalhes funcionais, categoria e resolução quando o pedido for aberto.
  - **Sculta como *first-choice* para *hard-surface*:** instrução explícita via MCP (`sculta_prototype_to_blender`) ou CLI (`npx -y sculta-3d eval --strict --out base.glb script.sculta` + `--render`).
  - **Checagem real de ambiente:** inclui `/snap/bin/blender` e proíbe fallback silencioso para script Python 2D improvisado.
  - **Entrega visual obrigatória:** sempre exibir o render 3D real, tabela de métricas, `.blend` final (para `File > Open`) e `.glb` (com aviso para abrir via `File > Import > glTF 2.0`).
  - **Tabela de Import/Export do Blender 5.x:** `bpy.ops.import_scene.gltf`/`fbx` e `bpy.ops.wm.obj_import`/`stl_import`/`ply_import`/`usd_import`.

## 0.1.2

- **Correção no destino padrão do instalador:** `scripts/install_skills.py` agora usa o diretório atual (`cwd`) em vez do diretório temporário extraído da release (`/tmp/meshmind-install.*`), garantindo que `curl ... | sh` instale as skills e rules na pasta real do projeto.
- **Evita criar `.venv` descartável em `/tmp`:** ao rodar fora de um clone (`target != ROOT`), instala dependências globais aplicáveis (ex.: `gltf-validator` via npm) e orienta sobre `.venv` no clone local.
- **Detecção correta de opcionais e `gltf-validator`:** reconhece o pacote npm global `gltf-validator` (que não expõe binário CLI), `sculta` via fallback `npx -y sculta-3d` e distingue claramente `py:open3d` e `py:mcp` como `[OPCIONAL]`.

## 0.1.1

- **Instalação automática de dependências:** `scripts/install_skills.py` agora detecta e instala automaticamente dependências faltantes (`trimesh`, `numpy`, `scipy` e `gltf-validator` quando `npm` está disponível) via `scripts/setup_env.sh`, com flag `--sem-deps` para pular.
- **Correção no empacotamento da release:** `package.py` passou a incluir `src/` no `.tar.gz`/`.zip`, permitindo `uv pip install -e '.[qa,dev]'` na instalação de 1 linha sem clone.

## 0.1.0

- **Fase 1 concluída:** núcleo MCP (`stdio`), perfil `games_pc`, segurança (`0600` + `HMAC-SHA256`, `--disable-autoexec`, `blender_exec_python` *opt-in*) e `.provenance.json`.
- **Pipeline Blender 5.x headless:** reparo, retopologia, LODs, UV unwrap/pack, *bake* Cycles PBR/ORM (`ADJACENT_FACES`), preview 4 vistas (`lit`, `clay`, `normals`, `culling_magenta`) e exportação `GLB`/`FBX` com verificação *round-trip* e proteção para *Shape Keys*.
- **Quality Gate:** `bmesh`, `trimesh`/`scipy` (*floaters* e Hausdorff) e inspeção GLB / `gltf-validator`.
- **Integração opcional Sculta (`v0.6.0+`, MIT) → Blender:** `sculta_status` e `sculta_prototype_to_blender` com rastreamento `upstream_*` no `.provenance.json`.
- **Skills, Rules e Instalador:** 4 rules (`licensing-and-isolation`, `blender-5x-headless`, `games-pc-standards`, `error-analysis`), 3 skills (`blender-pipeline-games-pc`, `unity-asset-export`, `rigging-qa-blender`) e instaladores multi-agente (`install.sh` / `install.ps1`) com `package.py` e publicação via GitHub Releases.
