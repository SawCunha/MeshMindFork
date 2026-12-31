---
name: blender-pipeline-games-pc
description: Runbook completo do pipeline games_pc do MeshMind (Sculta/primitiva → normalize → repair → retopo/LODs → UV → bake Cycles ORM → preview 4 vistas → Quality Gate → export GLB/FBX com round-trip e .provenance.json).
---

# Pipeline `games_pc` (MeshMind + Blender 5.x)

Use esta skill sempre que gerar, finalizar, validar ou exportar um prop/asset 3D no perfil **`games_pc`**.

## Dependências
- **Obrigatórias:** `blender` (5.2/5.3 LTS), `.venv` criado via `./scripts/setup_env.sh`.
- **Recomendadas:** `trimesh`, `numpy`, `scipy` (extra `qa`), `gltf-validator`.
- **Opcionais:** `sculta` `v0.6.0+` (MIT) ou `npx -y sculta-3d` para malha base *hard-surface*.

## Sequência padrão (via ferramentas MCP do MeshMind)

1. **Verificar ambiente:** chamar `blender_status` (e `sculta_status` se for prototipar em Sculta).
2. **Origem da malha base:**
   - **Protótipo *hard-surface*/paramétrico:** usar `sculta_prototype_to_blender` (`strict=true`, `normalize_on_import=true`, `pivot="bottom_center"`).
   - **Procedural nativo:** usar `scene_reset` + `mesh_create_primitive` + `mesh_apply_modifier`.
   - **Importação externa:** usar `scene_import_mesh`.
3. **Preparação e integridade:**
   - `asset_normalize_transforms` (aplica escala/rotação, pivô em `Z = 0`).
   - `mesh_repair` (`merge_distance=1e-4`, `dissolve_degenerate`, recalcular normais).
   - Se acima do budget: `mesh_retopo` (`decimate` ou `voxel`) e `mesh_generate_lods` (`[1.0, 0.5, 0.25]`).
4. **Materiais e UV:**
   - `material_assign_pbr` (padrão `Principled BSDF` v2 Metallic-Roughness).
   - `uv_unwrap_and_pack` respeitando `texture_resolution` e `gutter_px` de `profiles/games_pc.json`.
5. **Bake PBR/ORM (Cycles CPU):**
   - `bake_pbr_maps` (`margin_type="ADJACENT_FACES"`, `edge_padding_px` compatível com a resolução).
   - Confirma geração de `_BC.png`, `_N.png`, `_AO.png`, `_R.png` e **`_ORM.png`** (`R=AO, G=Roughness, B=Metallic`).
6. **Exportação + Round-trip + Proveniência:**
   - `asset_export` (`format="glb"`, `roundtrip_verify=true`, `write_provenance=true`; informar `upstream_generator`/`upstream_script_sha256` se veio do Sculta).
   - Se o objeto possuir **Shape Keys**, `export_apply` é desabilitado automaticamente.
7. **Quality Gate:**
   - `asset_validate` (`profile="games_pc"`, categoria adequada, `glb_path`).
   - Corrigir qualquer issue com `severity == "error"` antes de concluir.
8. **Preview visual ("fresh eye"):**
   - `render_preview_views` em `mode="lit"` (45°, 135°, 225°, 315°) e, para auditar normais/faces invertidas, `mode="culling_magenta"` / `mode="normals"`.
   - Registrar parecer em `ReviewRound` (`review.py`) quando aplicável.
