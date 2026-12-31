# MeshMind

> Geração automatizada de modelos 3D a partir de **texto ou imagem**, utilizando o **Blender 5.2 LTS** e seu motor, com interface **MCP (Model Context Protocol)** e pipeline focado em **Games / PC** (`games_pc`).

![Status](https://img.shields.io/badge/status-fase%201%20conclu%C3%ADda-brightgreen)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Blender](https://img.shields.io/badge/Blender-5.2%20LTS-orange)
![MCP](https://img.shields.io/badge/interface-MCP-purple)

> **Status do projeto:** **Fase 1 concluída** — núcleo MCP (`stdio`), perfil `games_pc`, segurança (`0600` + `HMAC-SHA256`, `--disable-autoexec`, `blender_exec_python` *opt-in*), `.provenance.json`, *Quality Gate* (`bmesh`/`trimesh`/`scipy`/`gltf-validator`), integração opcional **Sculta (`v0.6.0+`, MIT) → Blender**, *bake* Cycles/ORM, preview 4 vistas (`lit`/`clay`/`normals`/`culling_magenta`) e exportação `GLB`/`FBX` com verificação *round-trip*.

---

## Visão Geral

O **MeshMind** adota uma **arquitetura híbrida** orquestrada por um servidor **MCP**:

1. **Trilha Procedural / Agêntica (Blender nativo):** ferramentas tipadas usando `bpy`, `bmesh`, modificadores e *Geometry Nodes* para props *hard-surface*, peças modulares, móveis, cenários e ajustes precisos de escala/pivô.
2. **Trilha Neural (Adaptadores Image/Text-to-3D):** backends plugáveis (sem pesos incluídos no repositório) para formas orgânicas, criaturas, esculturas e reconstrução a partir de imagem de referência.
3. **Pipeline Unificado no Blender 5.2 LTS:** todo modelo gerado passa por **Reparo → Retopologia/LODs → UV Unwrap & Packing → Bake Cycles PBR/ORM → Quality Gate → Exportação (`GLB` / `FBX`)** acompanhado de `.provenance.json`.

---

## Perfil Inicial: `games_pc`

- **Formato principal:** `GLB` (glTF 2.0) com PBR `Metallic-Roughness` + empacotamento `ORM` (`R = AO`, `G = Roughness`, `B = Metallic`), e `FBX` opcional para Unreal/Unity.
- **Regras validadas:** escala em metros, transforms aplicados, pivô na base, sem *n-gons*/*non-manifold*/*floaters*, *texel density* consistente (`10.24 px/cm` baseline), *padding*/gutter proporcional à resolução e normal maps em OpenGL (`+Y`) ou DirectX (`-Y` para Unreal).
- **Extensível para múltiplos perfis:** `web_ar`, `mobile`, `vr`, `print_3d` (`.3mf`) e `vfx` (`.usd`/`.usdz`).

---

## Instalação, Uso Rápido e Atualização

### 1. Instalar o ambiente e dependências
```bash
./scripts/setup_env.sh --with-gltf-validator
# Opções extras: --with-mcp | --with-open3d | --with-blender | --all
```

Verificar ambiente e rodar testes:
```bash
.venv/bin/meshmind doctor
.venv/bin/pytest -v
```

### 2. Instalar as skills e rules em um projeto
```bash
# Validar skills/rules e checar dependências neste repositório
./scripts/install_skills.sh --conferir

# Instalar em outro projeto (Claude Code, OpenCode e/ou Antigravity)
./scripts/install_skills.sh /caminho/do/projeto --para claude,opencode,agy

# Simular sem alterar arquivos
./scripts/install_skills.sh /caminho/do/projeto --para agy --simular

# Desfazer a instalação
./scripts/install_skills.sh /caminho/do/projeto --remover
```

### 3. Como atualizar
```bash
# 1. Baixar as novidades do repositório
git pull

# 2. Atualizar o ambiente Python/dependências
./scripts/setup_env.sh --with-gltf-validator

# 3. Atualizar as skills e rules no projeto destino (lembra as escolhas anteriores)
./scripts/install_skills.sh /caminho/do/projeto
```
> **Edições locais preservadas:** ao atualizar skills ou rules que você modificou localmente, o instalador salva a versão anterior automaticamente em `.meshmind-skills/previous/` antes de atualizar.

### 4. Conectar o servidor MCP no Antigravity IDE
Copie o exemplo em [examples/mcp_config.json](./examples/mcp_config.json) para o seu `mcp_config.json` (ajustando o caminho do `.venv/bin/meshmind` se necessário).

---

## Documentação

A especificação completa da arquitetura, regras de topologia/UV/PBR, contratos das ferramentas MCP, *Quality Gate*, armadilhas *headless* do Blender 5.2 LTS, política de licenciamento e roadmap em 3 fases está em:

- **[MESHMIND.md](./MESHMIND.md)**

---

## Política de Licenciamento e Uso Comercial

- **Código do MeshMind:** licenciado sob **[Apache-2.0](./LICENSE)** (ver também **[NOTICE](./NOTICE)**).
- **Comercialização dos modelos 3D:** qualquer pessoa ou estúdio pode **usar e comercializar livremente** os modelos 3D gerados pelo pipeline padrão.
- **Pesos de IA:** este repositório **não** redistribui pesos de modelos. Backends padrão priorizam opções **`MIT`** (`Pixal3D`, `TRELLIS.2` com `BiRefNet-lite`/`rembg`, `PartCrafter`, `TripoSR`), mantendo modelos com restrições territoriais ou de receita (`Hunyuan3D`, `SF3D`) apenas como *opt-in* com aviso explícito.
- **Sem código `GPL`/`AGPL` no núcleo:** ferramentas externas `GPL-3.0` (como o **Blender** e um worker opcional de **`PyMeshLab`**) operam apenas como subprocessos/CLI isolados.

---

## Roadmap

- **Fase 1 — Núcleo MCP + Blender + Pipeline `games_pc`** *(concluída)*
- **Fase 2 — Adaptadores Neurais (`Pixal3D`, `TRELLIS.2`, `PartCrafter`, `TripoSR`, `UniRig`), *Pixel Match* e *Prop Sheets*** *(próxima etapa)*
- **Fase 3 — Multi-Perfil (`web_ar`, `mobile`, `vr`, `print_3d`, `vfx`) e otimização avançada (KTX2, Meshopt/Draco)**

---

## Contribuindo

Sugestões e discussões sobre arquitetura são bem-vindas via *Issues* enquanto o projeto está em fase de especificação. Antes de enviar código no futuro, certifique-se de respeitar a política de licenciamento em [MESHMIND.md](./MESHMIND.md#33-política-de-licenciamento-open-source-e-garantia-comercial) (não incluir código `GPL`/`AGPL` nem pesos de modelos no repositório).
