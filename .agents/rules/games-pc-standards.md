---
description: Convenções técnicas obrigatórias do perfil games_pc (geometria, UV, PBR, ORM e nomenclatura).
trigger: always_on
---

# Padrões `games_pc`

1. **Escala, eixos e transforms:** `1 unidade = 1 metro`; Blender `Z-up`, glTF/Unity `Y-up` (`+Y Up`); `Scale = (1, 1, 1)` e `Rotation = (0, 0, 0)` aplicados; pivô padrão no centro da base (`Z = 0`).
2. **Geometria:** proibido *n-gons* (≥ 5 lados), *non-manifold*, faces *zero-area* e *floaters* desconectados na malha final.
3. **UV e Texel Density:** `UVMap` obrigatório em `[0, 1]` sem sobreposição não intencional; *padding*/gutter proporcional à resolução (`512→4/8 px`, `1024→8/16 px`, `2048→16/32 px`, `4096→32/64 px`); baseline `10.24 px/cm`. Para *baked GI* estático, prever `UV2` (`UVMap_Lightmap`) com margem ≥ 2 texels.
4. **PBR, ORM e Color Spaces:**
   - Empacotamento glTF **ORM:** `R = AO`, `G = Roughness`, `B = Metallic`.
   - `sRGB`: apenas `Base Color` e `Emissive`.
   - `Non-Color` (Linear): `Normal`, `Roughness`, `Metallic`, `AO`, `ORM`, `Height`, `Opacity`.
   - Normal map: **OpenGL (`+Y`)** por padrão (Blender, glTF, Godot, Unity); **DirectX (`-Y`)** somente quando o alvo explícito for Unreal.
5. **Rigging para jogos:** limite padrão de **4 influências por vértice** (`max_influences_per_vertex = 4`), hierarquia com *root bone* limpo e separação de papéis (`DEF-`/`ORG-`/`MCH-`/`CTL_`).
6. **Nomenclatura:** ASCII, sem espaços, sem `.001`, ≤ 63 chars (`SM_`, `SK_`, `M_`, `MI_`, `T_`, `UCX_`; sufixos `_BC`, `_N`, `_R`, `_M`, `_AO`, `_ORM`, `_E`).
