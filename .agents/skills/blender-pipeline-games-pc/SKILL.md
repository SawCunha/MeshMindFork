---
name: blender-pipeline-games-pc
description: Runbook completo do pipeline games_pc do MeshMind (briefing detalhado → Sculta como base hard-surface → Blender 5.x finalize/repair/retopo/LODs/UV/bake ORM → preview 3D real → Quality Gate → export .blend + GLB/FBX com round-trip e .provenance.json).
---

# Pipeline `games_pc` (MeshMind + Blender 5.x)

Use esta skill sempre que gerar, finalizar, validar ou exportar um prop/asset 3D no perfil **`games_pc`**.

## Dependências
- **Obrigatórias:** `blender` (5.2/5.3 LTS — em Linux/Snap verificar `command -v blender || ls /snap/bin/blender`), `.venv` criado via `./scripts/setup_env.sh`.
- **Recomendadas:** `trimesh`, `numpy`, `scipy` (extra `qa`), `gltf-validator`.
- **Preferencial para malha base *hard-surface*:** `sculta` `v0.6.0+` (MIT) ou `npx -y sculta-3d`.

## Passo 0 — Briefing obrigatório (antes de modelar)

Se o pedido do usuário não especificar detalhes essenciais, **faça perguntas curtas e objetivas antes de gerar o modelo**:
- **Dimensões reais em metros** (largura × altura × profundidade).
- **Estilo visual** (realista, estilizado, low-poly, modular).
- **Materiais e cores principais** (ex.: madeira escura, metal escovado, desgaste).
- **Detalhes funcionais / peças** (ex.: no caso de uma porta: batente, dobradiças, tipo/lado/altura da maçaneta, formato dos vãos).
- **Categoria `games_pc` e resolução de textura** (`prop_small`, `prop_medium`, `hero_prop`; `512` / `1024` / `2048`).

Só pule este passo se o usuário já tiver especificado esses pontos ou disser explicitamente para assumir defaults.

## Sequência padrão (MCP MeshMind ou CLI)

1. **Verificar ambiente (sem fallback silencioso!):**
   - Com MCP: chamar `blender_status` e `sculta_status`.
   - Sem MCP: checar `command -v blender || ls /snap/bin/blender` e `command -v sculta || command -v npx`.
   - **Proibido** substituir Blender/Sculta silenciosamente por script Python 2D improvisado. Se Blender ou Sculta estiverem bloqueados/ausentes, informe o erro e peça confirmação antes de usar alternativa.
2. **Origem da malha base (Sculta *first-choice* para *hard-surface*):**
   - **Props *hard-surface*/paramétricos (móveis, portas, caixas, peças mecânicas):** **priorize o Sculta**:
     - Via MCP: `sculta_prototype_to_blender` (`strict=true`, `normalize_on_import=true`, `pivot="bottom_center"`).
     - Via CLI (sem MCP): `npx -y sculta-3d eval --strict --out base.glb script.sculta` (e opcionalmente `--render preview_base.png` para validar a forma em 3D antes de finalizar no Blender).
   - **Procedural nativo no Blender:** `scene_reset` + `mesh_create_primitive` + `mesh_apply_modifier` (quando Sculta não suportar a geometria ou o usuário pedir).
   - **Importação externa:** `scene_import_mesh`.
3. **Preparação e integridade (Blender 5.x):**
   - `asset_normalize_transforms` (aplica escala/rotação, pivô em `Z = 0`).
   - `mesh_repair` (`merge_distance=1e-4`, `dissolve_degenerate`, recalcular normais).
   - Se acima do budget: `mesh_retopo` (`decimate` ou `voxel`) e `mesh_generate_lods` (`[1.0, 0.5, 0.25]`).
4. **Materiais e UV:**
   - `material_assign_pbr` (`Principled BSDF` v2 Metallic-Roughness).
   - `uv_unwrap_and_pack` respeitando `texture_resolution` e `gutter_px` de `profiles/games_pc.json`.
5. **Bake PBR/ORM (Cycles CPU):**
   - `bake_pbr_maps` (`margin_type="ADJACENT_FACES"`, `edge_padding_px` proporcional à resolução).
   - Confirmar geração de `_BC.png`, `_N.png`, `_AO.png`, `_R.png` e **`_ORM.png`** (`R=AO, G=Roughness, B=Metallic`).
6. **Exportação (`.blend` + `GLB`/`FBX`) + Round-trip + Proveniência:**
   - Salvar sempre o **`.blend` final** (para o usuário abrir com duplo clique / `File > Open` no Blender).
   - `asset_export` (`format="glb"`, `roundtrip_verify=true`, `write_provenance=true`; informar `upstream_generator`/`upstream_script_sha256` se veio do Sculta).
   - Se o objeto possuir **Shape Keys**, `export_apply` é desabilitado automaticamente.
7. **Quality Gate:**
   - `asset_validate` (`profile="games_pc"`, categoria adequada, `glb_path`).
   - Corrigir qualquer issue com `severity == "error"` antes de concluir.
8. **Entrega visual obrigatória ("fresh eye"):**
   - Gerar `render_preview_views` em `mode="lit"` (45°, 135°, 225°, 315°) e, para auditar faces invertidas/normais, `mode="culling_magenta"` / `mode="normals"`.
   - **Abrir/exibir as imagens de preview** na resposta final junto com tabela resumida (dimensões, tris, materiais, status do Quality Gate) e links clicáveis para `.blend`, `.glb`, texturas e `.provenance.json`.
   - Informar explicitamente ao usuário como abrir o `.glb` no Blender: **`File > Import > glTF 2.0 (.glb/.gltf)`** (e não `File > Open`, que só abre `.blend`).

## Referência rápida de Import / Export no Blender 5.x

| Formato | Import (`bpy.ops`) | Export (`bpy.ops`) | Observação |
| :--- | :--- | :--- | :--- |
| **`.glb` / `.gltf`** | `bpy.ops.import_scene.gltf(filepath=...)` | `bpy.ops.export_scene.gltf(filepath=..., export_format="GLB", export_yup=True)` | Requer add-on nativo `io_scene_gltf2` habilitado. **Nunca** use `File > Open` para `.glb`. |
| **`.fbx`** | `bpy.ops.import_scene.fbx(filepath=...)` | `bpy.ops.export_scene.fbx(filepath=...)` | Útil para Unity/Unreal. |
| **`.obj`** | `bpy.ops.wm.obj_import(filepath=...)` | `bpy.ops.wm.obj_export(filepath=...)` | Substituiu `import_scene.obj` no Blender 4.0+. |
| **`.stl`** | `bpy.ops.wm.stl_import(filepath=...)` | `bpy.ops.wm.stl_export(filepath=...)` | Substituiu `import_mesh.stl` no Blender 4.2+. |
| **`.ply`** | `bpy.ops.wm.ply_import(filepath=...)` | `bpy.ops.wm.ply_export(filepath=...)` | Cores por vértice. |
| **`.usd`** | `bpy.ops.wm.usd_import(filepath=...)` | `bpy.ops.wm.usd_export(filepath=...)` | Pipelines VFX/USD. |
