# MeshMind — Documento de Arquitetura e Especificação Técnica

> **Status:** Fases 1 e 2 concluídas (núcleo MCP, perfil `games_pc`, segurança `--disable-autoexec`, proveniência comercial, *Quality Gate*, inspeção GLB, *bake* ORM + *delighting*, preview 4 vistas, integração Sculta → Blender, adaptadores neurais plugáveis MIT/*opt-in*, *Pixel Match*, *Prop Sheets*, validação perceptual/Chamfer e export `GLB`/`FBX` com *round-trip*).  
> **Última atualização:** 31/12/2026.

---

## 1. Visão Geral e Decisões Consolidadas

O **MeshMind** é um sistema para geração automatizada de modelos 3D a partir de **texto ou imagem**, utilizando o **Blender** e seu motor de modelagem, *baking* e exportação.

### Decisões Arquiteturais Definidas
| Eixo | Decisão |
| :--- | :--- |
| **Perfil de saída inicial** | **Games / PC** (`games_pc`), projetado sobre um sistema de perfis extensível para múltiplos alvos futuros (`web_ar`, `mobile`, `vr`, `print_3d`, `vfx`). |
| **Estratégia de geração** | **C — Híbrida:** orquestração via **LLM + Blender (`bpy` / `bmesh` / Geometry Nodes)** combinada com **adaptadores neurais** (Image/Text-to-3D) para formas orgânicas e referências visuais. |
| **Interface de controle** | **MCP (Model Context Protocol)** expondo ferramentas estruturadas do Blender e do pipeline de qualidade. |
| **Motor 3D base** | **Blender 5.2 LTS** (suporte até 2028) operando em modo *headless* e/ou conectado via addon socket MCP. |
| **Formato de entrega principal** | **GLB (glTF 2.0)** com PBR `Metallic-Roughness` + `ORM`; **FBX** opcional para pipelines Unreal/Unity. |
| **Licença & Uso Comercial** | **`Apache-2.0` / `MIT`** (open-source no GitHub). **Garantia comercial:** qualquer pessoa pode comercializar os modelos 3D gerados pelo pipeline padrão (sem pesos no repositório, sem código `GPL`/`AGPL` copiado e com rastreio via `.provenance.json`). |

---

## 2. Arquitetura Híbrida (Visão Macro)

O servidor **MeshMind MCP** atua como orquestrador central: recebe o prompt (texto ou imagem), roteia cada componente para o motor mais adequado e **submete tudo ao mesmo pipeline determinístico de reparo, otimização, *bake* e validação no Blender**.

```mermaid
flowchart TD
    U["Entrada: Texto ou Imagem + Perfil (games_pc)"] --> MCP["MeshMind MCP Server"]
    MCP --> R{"Roteador Híbrido"}
    R -->|"Hard-surface, modular, CAD, cena, layout"| PROC["Trilha Procedural / Agêntica\n(bmesh, Modifiers, Geometry Nodes)"]
    R -->|"Orgânico, criatura, escultura, concept art"| NEUR["Trilha Neural (Adaptadores)\n(Pixal3D / TRELLIS.2 / SF3D / PartCrafter)"]
    NEUR --> RAW["Malha Bruta (high-poly / suja)"]
    RAW --> PIPE["Pipeline Unificado no Blender 5.2 LTS"]
    PROC --> PIPE
    PIPE --> FIX["1. Reparo Topológico\n(merge doubles, floaters, manifold, normais)"]
    FIX --> RETOPO["2. Retopologia e LODs\n(QEM Decimate / Voxel / QuadriFlow / Instant Meshes)"]
    RETOPO --> UV["3. UV Unwrap e Packing\n(Smart UV / xatlas, bounds [0,1], gutter)"]
    UV --> BAKE["4. Bake Cycles High-to-Low + ORM\n(Albedo, Normal, AO/Rough/Metal)"]
    BAKE --> QA["5. Quality Gate Automatizado\n(bmesh/Trimesh + UV/PBR + glTF-Validator)"]
    QA -->|"Reprovado"| FIX
    QA -->|"Aprovado"| EXP["6. Exportação e Preview\n(GLB / FBX + 4 vistas + Relatório JSON)"]
```

---

## 3. As Duas Trilhas de Geração

### 3.1 Trilha Procedural / Agêntica (Blender nativo)
- **Quando usar:** props *hard-surface*, armas, móveis, arquitetura modular, cenários, peças mecânicas, composições e ajustes precisos de escala/pivô.
- **Como funciona:** o agente LLM chama **ferramentas MCP estruturadas** (evitando depender exclusivamente de `exec()` arbitrário de `bpy`), manipulando primitivas, `bmesh`, modificadores (`Bevel`, `Boolean`, `Solidify`, `Weighted Normal`, `Subdivision Surface`), *Geometry Nodes* e materiais `Principled BSDF`.
- **Modo opcional de *Blockout / White-box* (pré-arte):** para cenas e peças modulares, validar primeiro proporções, escala métrica e *color-coding* semântico (estático / interativo / destrutível / colisão `UCX_`) antes de rodar *bake* pesado em Cycles ou acionar modelos neurais.
- **DSL / adaptador opcional (`sand3d`, `Apache-2.0`):** pode acelerar geração *hard-surface* e objetos articulados (juntas `hinge`/`slider`, *patterns* e seleção por nomes semânticos em 2–6× menos tokens que `bpy` puro). Como importa `bpy` (`GPL-3.0`), deve rodar **exclusivamente dentro do worker Blender 5.2 LTS isolado**, passando sempre pelo pipeline unificado `games_pc` do MeshMind.
- **Prototipagem base opcional (`sculta` `v0.6.0+`, `MIT`):** motor procedural/B-rep em Rust puro (~1.2–1.7 MB, zero GPU) ideal para gerar rapidamente a **malha base *hard-surface*/paramétrica *watertight*** (`--strict`) e entregar via `.glb` ao Blender 5.x (`sculta_prototype_to_blender` → `scene_import_mesh` com `normalize_on_import=True`) para retoques, retopologia, UV packing, *bake* Cycles/ORM e *Quality Gate*. *(Fixar sempre em `v0.6.0+`, pois versões ≤ `v0.5.1` eram `GPL-3.0-or-later`; manter rastreio de origem no `.provenance.json` via `upstream_generator` / `upstream_script_sha256`.)*
- **Vantagens:** topologia limpa desde a origem, hierarquia e nomes semânticos, dimensões reais em metros, pivôs corretos, baixo custo computacional (CPU) e 100% editável.

### 3.2 Trilha Neural (Adaptadores Image/Text-to-3D)
- **Quando usar:** formas orgânicas complexas, personagens/criaturas estilizadas, plantas, rochas, esculturas e reconstrução fiel a partir de imagem de referência.
- **Backends candidatos (plugáveis, sem pesos no repositório):**
  | Modelo | Entrada | Saída | VRAM / Backend | Status / Licença para Uso Comercial |
  | :--- | :--- | :--- | :--- | :--- |
  | **Pixal3D** *(padrão recomendado)* | Imagem | Mesh + PBR (GLB) | GPU NVIDIA no Linux; há versões de terceiros para AMD ROCm e Apple Silicon | **Padrão — MIT**. Só livre para uso comercial com a imagem **já recortada**: sem transparência, ele usa o `BRIA RMBG-2.0` (`CC BY-NC 4.0`). |
  | **TRELLIS.2** (4B) *(padrão recomendado)* | Imagem | Mesh + PBR completo (GLB) | ≥ 24 GB VRAM | **Padrão — MIT** *(obrigatório trocar o removedor de fundo `BRIA RMBG-2.0` [`CC BY-NC 4.0`] por **`BiRefNet-lite` (MIT)** ou **`rembg` (MIT)**; checar deps NVIDIA `nvdiffrast` e termos *gated* do **`DINOv3`**)*. |
  | **TRELLIS v1** (2B) | Imagem / Texto | Mesh / GLB / 3DGS | ~16–24 GB VRAM | **MIT** — livre para uso comercial. |
  | **PartCrafter** | Imagem | Meshes segmentadas por partes | ≥ 8 GB VRAM | **MIT** — ótimo para ativos editáveis por partes. |
  | **TripoSR** | Imagem | Mesh + cor / textura baked | ~6 GB VRAM | **MIT** — rápido para preview/prototipagem. |
  | **Stable Fast 3D (SF3D)** | Imagem | Low-poly (~27K tris), UV, *delit albedo*, PBR | ~7 GB VRAM | **Opcional — Stability Community** *(grátis comercialmente até US$ 1M/ano)*. |
  | **Hunyuan3D 2.0 / 2.1** | Imagem (texto via pipeline) | Mesh + PBR completo (GLB) | ~16–29 GB (ou ~6 GB *mmgp*) | **Apenas opt-in / aviso explícito — Tencent Community** *(exclui **UE, Reino Unido e Coreia do Sul** + teto de 1M MAU)*. |
  | **CraftsMan3D** | Texto / Imagem | Mesh refinada por normais | ~12–16 GB VRAM | **Fora do núcleo — AGPL-3.0** *(copyleft forte; não incluir nem copiar código)*. |

- **Recursos de produtividade previstos (Fase 2, inspirados no AssetFurnace e em conceitos do MeshLab):**
  - **Pixel Match:** projetar pixels reais da imagem de entrada sobre a malha *low-poly* para maior fidelidade visual *(referência conceitual: projeção raster → textura do MeshLab)* e consolidar atlas UV fragmentados *(conceito de **Texture Map Defragmentation**)*.
  - **Prop Sheets:** gerar múltiplos props em grade a partir de 1 imagem, separando cada item com LODs e empacotamento individual.

> **Regra de ouro:** nenhum asset vindo da trilha neural é entregue cru. Todos entram no pipeline de **Reparo → Retopologia → UV → Bake/Delight → Quality Gate** do Blender.

### 3.3 Política de Licenciamento Open-Source e Garantia Comercial
Para que qualquer usuário ou estúdio possa utilizar o **MeshMind** livremente — inclusive **vendendo e comercializando os modelos 3D gerados** — o projeto segue estas regras obrigatórias:

1. **Licença do repositório:** **`Apache-2.0`** ou **`MIT`**, acompanhado de um arquivo **`NOTICE`** listando todas as dependências e seus créditos/licenças.
2. **Sem código `GPL` / `AGPL` no núcleo (e regra de subprocesso isolado):**
   - Projetos com *copyleft* forte (`meshwire`, `CraftsMan3D`, extensão `scenario-labs/blender-plugin`, `MeshLab`/`VCGlib`) servem apenas como **referência conceitual de algoritmos e arquitetura** — **nunca copiar código**.
   - Ferramentas externas **`GPL-3.0`** (como o **Blender**, um worker opcional de **`PyMeshLab`** e o adaptador **`sand3d`** — cujo código é `Apache-2.0`, mas depende de `bpy`) devem rodar **exclusivamente em subprocesso/CLI isolado** (comunicação por arquivos em disco ou JSON `stdin/stdout`), **sem `import pymeshlab`/`import bpy`/`import sand3d` no processo principal** e sem redistribuir binários GPL no repositório. O núcleo do MeshMind deve funcionar 100% sem o worker opcional (`bmesh` + `Trimesh` + `Open3D` MIT).
   - *(Se no futuro houver um addon/extensão embutido diretamente na UI do Blender, mantê-lo isolado em pacote próprio `GPL-3.0-or-later`, separado do servidor MCP em `Apache-2.0`/`MIT`.)*
   - **Garantia sobre os arquivos de saída:** a GPL cobre o software, **não** os modelos 3D gerados (`.glb`, `.fbx`, `.obj`, `.3mf`, texturas), que permanecem **100% livres para uso e venda comercial**.
3. **Sem redistribuição de pesos nem datasets de terceiros no GitHub:** os modelos neurais são baixados sob demanda pelo usuário direto das fontes oficiais (ex.: Hugging Face), onde o usuário aceita os termos de cada modelo (ex.: *gate* do `DINOv3`). No caso do **`sand3d`**, o **código** é **`Apache-2.0`** (seguro para código gerado do zero pela LLM), mas os **datasets no Hugging Face** usam **`CC-BY-4.0` + `source_license`** (exigem atribuição se reutilizados diretamente, e `sand3d-automate` tem ressalva de direitos originais do Onshape) — portanto **não** devem ser embutidos no repositório.
4. **Pipeline padrão 100% comercialmente seguro:**
   - Pré-processamento de imagem (remoção de fundo) usa exclusivamente **`BiRefNet-lite` (MIT)** ou **`rembg` (MIT)** — **nunca** `BRIA RMBG-2.0` (`CC BY-NC 4.0`).
   - Backends padrão restritos a opções permissivas (**`Pixal3D` MIT**, **`TRELLIS.2` MIT**, **`PartCrafter` MIT**, **`TripoSR` MIT**).
   - Backends com restrições territoriais ou de receita (**`Hunyuan3D`**, **`SF3D`**) ficam **desligados por padrão (opt-in)** e exibem aviso claro de licença antes de rodar.
5. **Rastreabilidade por asset (`.provenance.json`):** todo modelo exportado gera um arquivo sidecar `.provenance.json` registrando backend, versão, *seed*, parâmetros, hash e **classificação de licença** (`commercial_safe: true/false`), permitindo que o usuário comprove a origem comercial do asset.

---

## 4. Especificação do Perfil Inicial: `games_pc`

Os parâmetros abaixo seguem as diretrizes **Khronos Asset Creation Guidelines 2.0**, **Polycount Wiki** e convenções de **Unreal / Unity / Godot**.

### 4.1 Topologia, Geometria e Cena
- **Polígonos:**
  - **Quads:** preferidos durante modelagem, subdivisão e malhas deformáveis (personagens/rigs).
  - **Tris:** permitidos e esperados na malha final exportada para GPU.
  - **N-gons (≥ 5 lados):** proibidos na malha final.
- **Integridade:**
  - Sem vértices duplicados, arestas *wire*, vértices/faces soltos (*floaters*) ou faces degeneradas (*zero-area faces* / *zero-length edges*).
  - Sem *non-manifold edges* (em sólidos fechados, cada aresta compartilha exatamente 2 faces).
  - Normais consistentes voltadas para fora (*winding order* uniforme).
- **Unidades, Eixos e Transforms:**
  - Escala: **1 unidade = 1 metro**.
  - Eixos: Blender/Unreal = `Z-up`; glTF 2.0/Unity/Godot = `Y-up` (exportador glTF com **`+Y Up`** habilitado).
  - Transforms aplicados antes do export: **`Scale = (1, 1, 1)`** e **`Rotation = (0, 0, 0)`**.
  - Pivô/Origem: centro da base (`Z = 0` no Blender / `Y = 0` na engine) para props/personagens apoiados no chão, ou eixo de articulação para peças móveis.

### 4.2 Orçamentos (Budgets) e LODs — `games_pc`
| Categoria de Asset | Triângulos (LOD0) | Materiais | Texturas |
| :--- | :---: | :---: | :---: |
| **Prop pequeno** | 100 – 1.500 | 1 | 512 – 1024 px |
| **Prop médio** | 1.000 – 6.000 | 1 – 2 | 1024 – 2048 px |
| **Ambiente / arquitetura grande** | 2.000 – 15.000 | 1 – 3 | 1024 – 2048 px |
| **Hero prop / arma** | 5.000 – 20.000 | 1 – 2 | 2048 – 4096 px |
| **Personagem** | 8.000 – 30.000 *(boss: 20k–60k)* | 2 – 3 | 2048 – 4096 px |

- **Cadeia de LODs (opcional/por categoria):** redução de **~50% por nível** (ex.: LOD0 100% → LOD1 50% → LOD2 25%), com *screen-size thresholds* de referência (ex.: LOD1 em `0.5`, LOD2 em `0.25`, *culling* `< 0.01–0.05`). Props muito pequenos (< 10k tris ou simples) podem dispensar LODs complexos.

### 4.3 UV Mapping e Texel Density
- UVs **sem sobreposição** em `[0, 1]` (sobreposição apenas intencional para *mirroring* ou *trim sheets*).
- **`UV2` opcional (*Lightmap UV*):** para arquitetura/ambientes grandes que utilizem *tiling* ou *trim sheets* no `UV0` e destino com *baked lighting* (Unity/Unreal), prever um segundo canal UV sem sobreposição (`UV2` / `UVMap_Lightmap`).
- **Texel Density (TD):** referência baseline **`10.24 px/cm` (1024 px/m)**; `5.12 px/cm` para *background*; `20.48 px/cm` para *hero assets* / *close-ups*.
- **Padding / Gutter mínimo (evita *mipmap bleed*):**
  | Resolução | Edge Padding (por ilha) | Gutter entre ilhas (2×) |
  | :---: | :---: | :---: |
  | **512×512** | 4 px | ≥ 8 px |
  | **1024×1024** | 8 px | ≥ 16 px |
  | **2048×2048** | 16 px | ≥ 32 px |
  | **4096×4096** | 32 px | ≥ 64 px |

### 4.4 Materiais PBR e Convenções de Textura
- **Workflow:** `Metallic-Roughness` compatível com **Principled BSDF v2** (Blender).
- **Hard/Soft Edges (*Smoothing Groups*):** controlar explicitamente arestas duras vs. suaves em props *hard-surface* antes do *bake* de normal map (no Blender 5.2 LTS, usar `set_sharp_from_angle` ou normais customizadas).
- **Empacotamento ORM:** `R = Ambient Occlusion`, `G = Roughness`, `B = Metallic`.
- **Color Spaces (obrigatório):**
  - **sRGB:** `Base Color / Albedo`, `Emissive`.
  - **Linear / Non-Color:** `Normal`, `Roughness`, `Metallic`, `AO`, `ORM`, `Height`, `Opacity`.
- **Normal Map:**
  - **OpenGL (`+Y`, Green Up):** padrão do Blender, glTF 2.0, Godot, Unity e Three.js.
  - **DirectX (`-Y`, Green Down):** quando o alvo explícito for **Unreal Engine** (inverter canal Verde).
- **Nomenclatura padrão:** `<Prefix>_<Asset>_<Descriptor>[_<Variant>]` (ASCII, sem espaços, sem `.001`, ≤ 63 chars no Blender):
  - Malhas/Materiais/Texturas/Colisão: `SM_`, `SK_`, `M_`, `MI_`, `T_`, `UCX_` (*collision proxy* convexo padrão Unreal).
  - Peças modulares/arquitetura: o `<Descriptor>` pode incluir dimensões explícitas (ex.: `SM_Wall_Interior_200x300cm`), inspirado no padrão de *blockout* documentado pela Unity.
  - Sufixos de textura: `_BC`, `_N`, `_R`, `_M`, `_AO`, `_ORM`, `_E`.

---

## 5. Perfis Futuros Previstos (Multi-Perfil)

A arquitetura de perfis será orientada por configuração (ex.: JSON/YAML) para permitir adicionar novos alvos sem reescrever o motor:

| Perfil | Formato Principal | Diferenciais Principais |
| :--- | :--- | :--- |
| **`games_pc`** *(atual)* | `.glb` / `.fbx` | Budgets PC/Console, ORM, LODs, Normal OpenGL (+Y) ou DirectX (-Y) |
| **`web_ar`** | `.glb` | `< 1k–30k tris`, texturas 512–1024 px, **KTX2** (ETC1S + UASTC) e **Meshopt/Draco** |
| **`mobile`** | `.glb` / `.usdz` | Budgets conservadores (50–8k tris), 1 material por prop, evitar *alpha overdraw* |
| **`vr`** | `.glb` / `.fbx` | Estéreo 72–90 fps, atlas compartilhado, KTX2, LODs agressivos |
| **`print_3d`** | `.3mf` *(pref.)* / `.stl` | Obrigatoriamente *watertight/manifold*, espessura mínima de parede, escala real |
| **`vfx`** | `.usd` / `.usdz` | High-poly, UDIMs (1001+), MaterialX / OpenPBR, validação `usdchecker` |

---

## 6. Ferramentas Previstas do MeshMind MCP Server

Em vez de depender somente de código `bpy` livre, o servidor MCP exporá **ferramentas tipadas e com saída JSON determinística**, seguindo os princípios validados no **`sand3d`**: **endereçamento semântico de faces/arestas/partes** (em vez de coordenadas cruas), **proibição de depender de `active_object`/seleção**, **unidades explícitas em metros** e emissão opcional de **`trace.json`** (bounds, volumes, nomes, materiais e juntas) para alimentar o *Quality Gate*.

> **Segurança do servidor MCP local:** autenticar o socket local via **token em arquivo `0600` + *handshake* `HMAC-SHA256`** e manter `blender_exec_python` **desabilitado por padrão (*opt-in* explícito)**, resetando para desligado ao reiniciar o Blender.

1. **Cena e Modelagem Estruturada**
   - `scene_inspect` — lista objetos, hierarquia, triângulos, materiais e dimensões.
   - `scene_reset` / `scene_import_mesh` — limpa/prepara a cena ou importa malha bruta.
   - `mesh_create_primitive` / `mesh_apply_modifier` / `mesh_bmesh_op` — modelagem paramétrica segura.
   - `material_assign_pbr` — cria/configura `Principled BSDF` dentro do padrão.
   - *(Opt-in, desligado por padrão)* `blender_exec_python` — fallback avançado em sandbox com logs e rollback.
2. **Geração Neural (Fase 2)**
   - `neural_list_backends` — lista backends disponíveis, hardware suportado e **status de licença comercial**.
   - `neural_generate_asset` — recebe texto ou imagem e gera malha bruta para entrar no pipeline (com opção de *Pixel Match* e *Prop Sheets*).
3. **Reparo, Retopologia e Otimização**
   - `mesh_repair` — `merge doubles`, remove degeneradas/*T-junctions*/floaters, recalcula normais, *fill holes*, suavização preservando volume (*Taubin*). *Fallback pesado opcional:* worker CLI isolado com filtros estilo MeshLab (`non-manifold edges/vertices`, `close holes`, remoção de componentes por diâmetro/nº de faces).
   - `mesh_retopo` — *fallback chain*: `QEM/Decimate` → `Voxel Remesh` → `QuadriFlow` (ou `Instant Meshes`). Para reconstrução *watertight* de nuvens/malhas muito quebradas: **Screened Poisson** via `Open3D` (MIT).
   - `mesh_generate_lods` — gera LOD0/LOD1/LOD2 conforme perfil (fazendo ***weld* de vértices em costuras UV antes de decimar**) e *collision proxy* opcional (`UCX_`/`UBX_` Unreal, `-convcolonly`/`-colonly` Godot), com suporte a **decimação QEM preservando UVs/textura** (inspirado em `quadric_edge_collapse_with_texture` do MeshLab).
   - `asset_normalize_transforms` — aplica escala/rotação, unidade em metros, posiciona pivô (e, em evolução futura para *props* interativos, metadados de juntas/pivôs *hinge*/*slider* com limites).
4. **UV e Bake PBR**
   - `uv_unwrap_and_pack` — `Smart UV Project` (ou `xatlas`), garantindo bounds `[0,1]` e *gutter* (+ desfragmentação/reempacotamento de atlas para UVs neurais fragmentadas).
   - `bake_pbr_maps` — *bake* em Cycles (`high-to-low` com `cage_extrusion`), *color spaces* corretos e empacotamento `ORM`.
5. **Qualidade, Preview e Exportação**
   - `asset_validate` — executa o *Quality Gate* completo (incluindo **distância de Hausdorff** entre *high-poly* e *LOD/low-poly* quando aplicável, inspeção de `extensions_required` no `.glb` sem abrir o Blender e **hash de geometria** antes/depois da etapa de materiais) e retorna relatório JSON com erros/alertas.
   - `render_preview_views` — renderiza 4 ângulos canônicos (45°, 135°, 225°, 315°) em modo *Lit/Clay/Normals/UV* (com ***culling* destacando faces invertidas em magenta**, modo opcional *Semantic/Blockout* e vista *"Asset Zoo"* em grade com escala métrica para kits/conjuntos) para autocrítica visual.
   - `asset_export` — exporta `GLB` (e `FBX` opcional) já validado, com **verificação *round-trip*** (reimportação em Blender *background*), nomeado e **sem poluir os objetos 3D com IDs/créditos**, mantendo tudo no sidecar **`.provenance.json`** (com filtro futuro *"Commercial use only"* e cache LRU sob demanda caso haja biblioteca de templates).

---

## 7. Quality Gate Automatizado (Camadas de Validação)

| Camada | O que valida | Ferramentas / Bibliotecas |
| :--- | :--- | :--- |
| **Geometria & Topologia** | `watertight`/`manifold`, *zero-area faces*, *T-junctions*, *floaters* (e distância até peça vizinha), polos 3/5+/6+, *winding order*, *boundary loops*, *genus*, orçamento de tris, transforms aplicados, **hash de geometria** pré/pós-materiais e **distância de Hausdorff** (*high-poly* vs *LOD*) | **Núcleo:** `bmesh`, `Trimesh`, `Open3D` (`MIT`), padrões inspirados em `bx_audit.py` (`scenario-labs/skills`) · **Opcional (subprocesso CLI isolado — `GPL-3.0`):** worker `PyMeshLab` *(nunca `import` no processo principal)* |
| **UV & Texel Density** | Presença de `UVMap`, bounds `[0,1]`, *overlap* (< 1–2%), *gutter* proporcional à resolução, consistência de TD | Blender API, `xatlas`, lógica inspirada em `uv_check.py` (`blender-kiln`) |
| **Materiais & PBR** | `Principled BSDF`, texturas *baked* (PNG/JPG), *color spaces* (`sRGB` vs `Non-Color`), empacotamento `ORM`, convenção Normal (OpenGL vs DirectX), *gloss* vs *roughness* e resoluções mistas | Blender API, validação estilo `pbr_set.py` (`scenario-labs/skills`) |
| **Conformidade de Arquivo** | Schema glTF 2.0, perfis JSON (3D Commerce), USD/USDZ, integridade de buffers, **`extensions_required`** e **reimportação *round-trip*** em Blender *background* | `glTF-Validator`, `glTF Asset Auditor`, `glTF-Transform`, `meshoptimizer`, `usdchecker` |
| **Licença & Proveniência** | Gera `.provenance.json` com backend, versão, *seed*, hash e flag **`commercial_safe`** | Pipeline interno MeshMind |
| **Revisão Visual Independente** | *Review round* com subagente revisor separado (**"fresh eye"**, sem ver o código que gerou a malha) avaliando *contact sheet* (colorido, *clay*, ***culling* magenta** e close-ups) + silhueta, SSIM e distância de Chamfer (Fase 2; CLIP e LPIPS ainda não são usados) | Render 4 ângulos + `neural_perceptual_check` |

---

## 8. Cuidados de Engenharia com Blender 5.2 LTS

- **Versão do Python (crítico):** **não existe wheel oficial de `bpy` para Python 3.12**. Padronizar o ambiente do worker em **Python 3.13 + `bpy 5.2 LTS`** (gerenciado via `uv`; o servidor MCP externo pode rodar em Python 3.15+, já que se comunica por subprocesso/socket).
- **Execução headless determinística:** `blender --background --factory-startup --python script.py --python-exit-code 1` (garantir exceções não tratadas para propagar exit code ≠ 0).
- **CI automatizado:** manter bateria de testes rodando em **Blender 5.2 LTS** (padrão validado em `scenario-labs/blender-plugin`, `scenario-labs/skills` e `meshwire`).
- **Performance da API:** preferir `bpy.data` (`foreach_get`/`foreach_set`) e `bmesh` (sempre dentro de `try / finally: bm.free()`) em vez de `bpy.ops` em loops.
- **Armadilhas headless reais em `--background` (Blender 5.2 LTS):**
  - `undo` / `redo` ficam **desabilitados** em modo *background* — implementar *rollback* próprio via checkpoint `.blend` temporário ou cópia da malha.
  - Operadores de *Sculpt* / pintura (`sculpt_mask_by_topology`, `face_sets_init`, `sculpt_face_set_create`, `paint.mask_flood_fill`, `sculpt.mesh_filter`) **dão crash** em headless (e `sculpt.brush_stroke` falha no `poll`) — usar sempre `bmesh` e modificadores (`Remesh`, `Decimate`, `Smooth`, etc.).
  - Não há API Python completa para *annotation strokes* de tela — registrar notas de revisão em **JSON estruturado** (coordenadas 3D + comentário).
- **Mudanças de API (4.x → 5.x):**
  - `mesh.use_auto_smooth` e `calc_normals_split()` foram removidos (usar `set_sharp_from_angle` ou normais customizadas).
  - Sockets do `Principled BSDF` v2 foram renomeados (não usar nomes legados sem mapeamento).
  - ID interno do EEVEE voltou para `BLENDER_EEVEE` no 5.0+ (em headless Linux, usar **EGL** ou **Vulkan** no 5.3+; não há suporte headless EEVEE no Windows).
  - `mat.use_nodes = True` foi depreciado no 5.x.
- **Baking em Cycles:** `bpy.ops.object.bake` só funciona em `CYCLES`, exige nó `ShaderNodeTexImage` selecionado/ativo no material *low-poly*, pode retornar `{'CANCELLED'}` sem lançar exceção, e exige salvar imagens explicitamente em disco antes do export.
- **Exportador glTF:** `Apply Modifiers` vem **desligado** por padrão — habilitar explicitamente quando aplicável.

---

## 9. Roadmap Sugerido (Em Fases)

- **Fase 1 — Núcleo MCP + Blender + Pipeline `games_pc`** *(concluída)*
  - Estrutura open-source (`Apache-2.0` ou `MIT` + `NOTICE`), perfis em JSON (`games_pc`), servidor MCP por `stdio`, sem porta aberta (`blender_exec_python` opt-in; token `0600` + `HMAC-SHA256` prontos para um transporte por socket), integração Blender 5.2 LTS headless/socket com testes em CI, ferramentas de reparo/retopologia/UV/bake ORM, *Quality Gate* automatizado (`bmesh`/`Trimesh` + `glTF-Validator` + `.provenance.json`), preview 4 vistas com *review round* independente ("fresh eye") e exportação `GLB`/`FBX`.
- **Fase 2 — Adaptadores Neurais (Imagem/Texto → 3D)** *(concluída)*
  - Interface de *plugins* **sem pesos no repositório**, priorizando backends MIT (**`Pixal3D`**, **`TRELLIS.2`** com `BiRefNet-lite`/`rembg`, **`PartCrafter`**, **`TripoSR`**), mantendo **`Hunyuan3D`** e **`SF3D`** apenas como opt-in com aviso explícito. Incluir **Pixel Match**, **Prop Sheets**, *delighting* e medidas de semelhança (silhueta, SSIM, Chamfer).
- **Fase 3 — Multi-Perfil e Otimização Avançada**
  - Ativar perfis `web_ar` (KTX2 + Meshopt/Draco via `glTF-Transform`/`meshoptimizer` + preview `<model-viewer>`), `mobile`, `vr`, `print_3d` (`.3mf`, opcional `build123d` para peças mecânicas exatas) e `vfx` (`.usd`/`.usdz` + `usdchecker`).

---

## 10. Referências Principais e Projetos Validados

- **Padrões:** [Khronos Asset Creation Guidelines 2.0](https://www.khronos.org/blog/introducing-asset-creation-guidelines-2.0-siggraph-2025) · [3DC-Asset-Creation](https://github.com/KhronosGroup/3DC-Asset-Creation) · [Polycount Edge Padding](https://wiki.polycount.com/wiki/Edge_padding) · [OpenUSD Toolset](https://openusd.org/release/toolset.html) · [3MF Spec](https://3mf.io/spec/) · [Khronos KTX Guide](https://github.com/KhronosGroup/3D-Formats-Guidelines/blob/main/KTXDeveloperGuide.md) · [Unity — E-book para Level Designers (conceitual: blockout/UV2/nomenclatura)](https://unity.com/pt/blog/games/e-book-for-level-designers)
- **Validadores e Otimização:** [glTF-Validator](https://github.com/KhronosGroup/glTF-Validator) · [glTF Asset Auditor](https://github.com/KhronosGroup/gltf-asset-auditor) · [glTF-Transform](https://github.com/donmccurdy/glTF-Transform) · [meshoptimizer](https://github.com/zeux/meshoptimizer) · [Trimesh](https://github.com/mikedh/trimesh) · [Open3D](https://github.com/isl-org/open3d) · [xatlas](https://github.com/jpcy/xatlas) · [Compressonator (MIT)](https://github.com/GPUOpen-Tools/compressonator)
- **Ecossistema Blender & MCP:** [Blender 5.2 LTS Release Notes](https://developer.blender.org/docs/release_notes/5.2/) · [scenario-labs/skills (`MIT` — `skills/dcc/blender/`, NÃO confundir com `blender-plugin` GPL)](https://github.com/scenario-labs/skills) · [Sandflow-ai/sand3d (Apache-2.0)](https://github.com/Sandflow-ai/sand3d) · [elithril/blender-kiln (MIT)](https://github.com/elithril/blender-kiln) · [arjun988/blender-skills (MIT)](https://github.com/arjun988/blender-skills) · [mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) · [BlenderProc](https://github.com/DLR-RM/BlenderProc) · [Infinigen](https://github.com/princeton-vl/infinigen) · [web3d-asset-compiler](https://github.com/ARafaykhalid/web3d-asset-compiler) · [blender-python-toolkit](https://github.com/AleBrito124356/blender-python-toolkit) · [google/model-viewer (Apache-2.0)](https://github.com/google/model-viewer) · [build123d (Apache-2.0)](https://github.com/build123d/build123d)
- **Modelos e Agentes IA 3D:** [Bingeljell/image-to-3dlab / AssetFurnace (Apache-2.0)](https://github.com/Bingeljell/image-to-3dlab) · [TRELLIS.2](https://github.com/microsoft/trellis.2) · [Hunyuan3D 2.1](https://github.com/tencent-hunyuan/hunyuan3d-2.1) · [PartCrafter](https://github.com/wgsxm/PartCrafter) · [TripoSR](https://github.com/vast-ai-research/triposr) · [LL3M](https://github.com/threedle/ll3m) · [SceneCraft](https://proceedings.mlr.press/v235/hu24g.html) · [BlenderLLM](https://github.com/FreedomIntelligence/BlenderLLM)
- **Apenas Referência Conceitual / Subprocesso Opcional (*copyleft* — NÃO copiar código):** [cnr-isti-vclab/meshlab (`GPL-3.0`, algoritmos)](https://github.com/cnr-isti-vclab/meshlab) · [PyMeshLab (`GPL-3.0` — apenas subprocesso CLI opcional)](https://github.com/cnr-isti-vclab/PyMeshLab) · [cnr-isti-vclab/meshlab2 (rewrite Qt6/QRhi — acompanhamento)](https://github.com/cnr-isti-vclab/meshlab2) · [scenario-labs/blender-plugin (`GPL-3.0-or-later` na extensão)](https://github.com/scenario-labs/blender-plugin) · [RFingAdam/meshwire (`AGPL-3.0-or-later`)](https://github.com/RFingAdam/meshwire)
