---
name: unity-asset-export
description: Guia prático para exportar assets e personagens do MeshMind/Blender 5.x para Unity (URP/HDRP/Built-in), incluindo conversão ORM → Mask Map, LOD Groups, Lightmap UV2, Humanoid Avatar e BlendShapes.
---

# Exportação de Assets para Unity (URP / HDRP / Built-in)

Use esta skill sempre que o alvo de exportação do asset for **Unity** (`FBX` ou `GLB`/`glTFast`).

## Dependências
- **Obrigatórias:** asset já validado no pipeline `games_pc` (`blender`, `.venv` com `numpy`/`trimesh`).
- **Opcionais:** `gltf-validator` (para alvos `glTFast`).

## Checklist de Exportação

1. **Escolha de formato:**
   - **`FBX`:** preferido para importação nativa no Editor (abas Model/Rig/Animation/Materials, criação automática de `LOD Group` e opção *Generate Lightmap UVs*).
   - **`GLB` (`glTFast` — `com.unity.cloud.gltfast`):** preferido para carregamento em runtime, Draco/KTX/meshoptimizer e compatibilidade multiplataforma (URP/HDRP/Built-in).
2. **Coordenadas, escala e memória:**
   - Unity usa **`Y-up`, left-handed**, `1 unidade = 1 metro`.
   - No importador FBX da Unity, habilitar **Bake Axis Conversion** para manter o Transform raiz limpo.
   - Recomendar `Read/Write Enabled = Off` por padrão e `Mesh Compression = Off/Low` para *hero assets*.
3. **Normals & Tangents:**
   - Normal map: **OpenGL (`+Y`)** — compatível diretamente com Blender/glTF (sem flip no canal verde).
   - Usar `Normals = Import` + `Calculate Tangent Space` (**MikkTSpace**) quando houver normal maps.
4. **Conversão crítica de texturas (`glTF ORM` → `Unity Mask Map`):**
   - `glTF ORM`: `R = AO`, `G = Roughness`, `B = Metallic`.
   - `Unity Standard / URP Lit / HDRP Mask Map`:
     - **`R` = Metallic** (neutro `0.0`)
     - **`G` = AO** (neutro `1.0`)
     - **`B` = Detail Mask** (HDRP; neutro `1.0` / branco; não usado no URP)
     - **`A` = Smoothness = `1.0 - Roughness`**
   - Desabilitar `sRGB (Color Texture)` em `Mask Map`, `Metallic`, `Roughness`, `AO` e `Height`. Manter `sRGB` ligado apenas em `Base Color`/`Emissive`.
5. **LOD Groups:**
   - Nomear malhas sequenciais com sufixos **`_LOD0`, `_LOD1`, `_LOD2`** para criação automática de `LOD Group` na Unity (ex.: `screenRelativeTransitionHeight`: `0.5`, `0.25`).
6. **Lightmap UV (`UV2` / `TEXCOORD1`):**
   - Para assets estáticos com *baked GI*, incluir canal secundário sem sobreposição em `[0, 1]` com margem mínima de **≥ 2 texels** entre ilhas (≥ 4 px em 1024×1024).
7. **Rigging & BlendShapes:**
   - **Humanoid Avatar:** ≥ 15 ossos anatômicos mapeáveis; preservar *root bone* limpo para *Root Motion*.
   - **Generic:** definir explicitamente o *Root Node*.
   - **Skin Weights:** máximo **4 ossos por vértice** (`QualitySettings.skinWeights`).
   - **BlendShapes (Shape Keys):** exportados independentes da hierarquia (escala **`0..100`** na Unity vs. `0..1` no Blender).
