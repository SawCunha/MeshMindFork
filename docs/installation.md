# Detalhes da instalação

O instalador cuida do `uv`, do Python (`>= 3.11`) e do que entra no seu projeto. Para atualizar, rode o mesmo comando.

[Voltar ao README](../README.md)

## Onde fica em cada agente

| | Claude Code (`claude`) | OpenCode (`opencode`) | Antigravity (`agy`) |
| :--- | :--- | :--- | :--- |
| Skills | `.claude/skills/` | `.agents/skills/` | `.agents/skills/` |
| Subagentes | `.claude/agents/` | `.opencode/agents/` | `.agents/agents/` |
| Rule | `.claude/rules/` | não tem | `.agents/rules/` |
| Hooks | `.claude/hooks/` e `.claude/settings.json` | não tem | não tem |
| Servidor MCP | `.mcp.json` | `opencode.json` | `.agents/plugins/meshmind/mcp_config.json` |
| Instruções | bloco no `CLAUDE.md` | bloco no `AGENTS.md` | bloco no `AGENTS.md` |

Nos arquivos que são seus (`CLAUDE.md`, `AGENTS.md`, `settings.json`, `.mcp.json`, `opencode.json`), só a parte do MeshMind entra ou sai.

## O que os hooks fazem

- **Antes de uma ferramenta:** perguntam antes de `blender_exec_python`, de um script solto no Blender e de editar um `.provenance.json`. Recusam editar `.blend`, `.glb` e `.fbx` como texto.
- **Depois de uma ferramenta do MeshMind:** lembram de mostrar a prévia e de validar o que foi exportado.
- **No fim da resposta:** se um asset exportado não passou no Quality Gate, o agente recebe o aviso uma vez.

São lembretes, não uma trava de segurança. Para desligar: `--sem-hooks`.

## Opções

| Opção | Faz |
| :--- | :--- |
| `PASTA` | Instala em outra pasta (padrão: pasta atual) |
| `--para claude,opencode,agy` | Escolhe os agentes (`todos` também vale) |
| `--simular` | Mostra o que faria, sem mudar nada |
| `--conferir` | Confere os arquivos instalados. Sai com 1 se algo faltar ou tiver mudado |
| `--remover` | Desfaz a instalação. O que você editou vai para `previous/` |
| `--forcar` | Troca também arquivos seus de mesmo nome, guardando uma cópia |
| `--sem-rules`, `--sem-agentes`, `--sem-hooks`, `--sem-mcp` | Deixa aquela parte de fora; `--com-...` traz de volta |

As escolhas ficam em `.meshmind-skills/install.json` e valem na próxima atualização.

## Versão específica ou clone

```bash
# uma versão publicada
curl -fsSL https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.sh | MESHMIND_VERSAO=v0.3.0 sh

# os arquivos de um clone
MESHMIND_VERSAO=local sh install.sh /caminho/do/projeto --para claude,agy
```

A variável vem antes do `sh`, não do `curl`: é o `sh` que a lê.

## Ambiente de quem desenvolve o MeshMind

Dentro do clone:

```bash
MESHMIND_VERSAO=local sh install.sh --install-deps
.venv/bin/meshmind doctor
.venv/bin/python -m unittest discover -s tests
```

`--with-mcp`, `--with-open3d`, `--with-blender` e `--with-gltf-validator` acrescentam extras. O último instala um pacote global do npm.

Sem Blender instalado, os testes de pipeline rodam com o pacote `bpy`, em Python 3.13:

```bash
pip install "bpy==5.2.6" trimesh numpy scipy
BLENDER_BIN=tests/blender_shim.sh python -m unittest tests.test_pipeline
```

## Como fechar uma nova versão

1. Atualize `VERSION`, `pyproject.toml`, `src/meshmind/__init__.py` e `examples/mcp_config.json` (ex.: `0.3.0`).
2. Adicione a seção `## 0.3.0` correspondente em [CHANGELOG.md](../CHANGELOG.md).
3. Teste o empacotamento localmente: `uv run --no-project package.py` (gera `dist/meshmind-skills.tar.gz`, `.zip`, `NOTES.md` e `SHA256SUMS`).
4. Faça commit, crie a tag e dê push:
   ```bash
   git tag v0.3.0 && git push origin main --tags
   ```
O workflow [publish.yml](../.github/workflows/publish.yml) valida que a tag bate com `VERSION`, empacota os artefatos e publica a GitHub Release com `install.sh`, `install.ps1`, `.tar.gz`, `.zip` e `SHA256SUMS`.

## Ligar o servidor MCP à mão

Use [examples/mcp_config.json](../examples/mcp_config.json). No Antigravity, o instalador já cria o plugin de workspace em `.agents/plugins/meshmind/` (`plugin.json` + `mcp_config.json`), descoberto automaticamente ao abrir o projeto. Se preferir ativar globalmente em todos os projetos, copie o conteúdo para `~/.gemini/config/mcp_config.json`. Quem usa `opencode.jsonc` acrescenta `meshmind` em `mcp`, com `"type": "local"` e o mesmo comando em `command`.

A primeira partida baixa o servidor e as dependências, e pode demorar.

| Variável | Para quê |
| :--- | :--- |
| `BLENDER_BIN` | Caminho do Blender, quando ele não é encontrado sozinho |
| `MESHMIND_BLENDER_TIMEOUT` | Limite de cada etapa do Blender, em segundos |
| `MESHMIND_GLTF_VALIDATOR` | Pasta do pacote npm `gltf-validator`, se não for global |
| `MESHMIND_ALLOW_EXEC_PYTHON=1` | Libera `blender_exec_python` |
| `MESHMIND_<GERADOR>_CMD` e outras | Geradores a partir de imagem: [neural.md](neural.md) |
