# Detalhes da instalação

O instalador cuida do `uv`, do Python (`>= 3.11`) e das skills/rules do **MeshMind**. Para atualizar, basta rodar o mesmo comando novamente.

[Voltar ao README](../README.md)

## Onde fica em cada agente

| Agente | `--para` | Skills | Rules | Instruções |
| :--- | :--- | :--- | :--- | :--- |
| **Claude Code** | `claude` | `.claude/skills/` | `.claude/rules/` | `CLAUDE.md` |
| **OpenCode** | `opencode` | `.agents/skills/` | `.opencode/rules/` | `AGENTS.md` |
| **Antigravity** | `agy` | `.agents/skills/` | `.agents/rules/` | `AGENTS.md` |

OpenCode e Antigravity compartilham `.agents/skills/`. O instalador adiciona apenas um bloco marcado (`<!-- meshmind-skills:inicio/fim -->`) em `CLAUDE.md` / `AGENTS.md`, preservando o resto do arquivo.

## Opções

```bash
sh install.sh [PASTA] [opções]
```

| Opção | Faz |
| :--- | :--- |
| `PASTA` | Instala em outra pasta (padrão: pasta atual) |
| `--para claude,opencode,agy` | Escolhe os agentes (`todos` também vale) |
| `--simular` | Mostra o que faria, sem mudar nada (*dry-run*) |
| `--conferir` | Valida skills/rules e dependências, sem mudar nada |
| `--remover` | Desfaz a instalação e limpa o bloco marcado |
| `--sem-rules` / `--com-rules` | Oculta ou força a cópia das rules |
| `--install-deps` | Roda `scripts/setup_env.sh` para instalar o ambiente Python/QA |
| `--with-mcp`, `--with-open3d`, `--with-blender`, `--with-gltf-validator` | Extras opcionais encaminhados ao `setup_env.sh` |

## Como atualizar

Rode o mesmo comando novamente:

```bash
curl -fsSL https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.sh | sh
```

Para usar uma versão específica publicada:

```bash
MESHMIND_VERSAO=v0.1.0 curl -fsSL https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.sh | sh
```

Para testar a partir de um clone local (sem baixar a release):

```bash
MESHMIND_VERSAO=local sh install.sh /caminho/do/projeto --para claude,agy
```

O instalador lembra as escolhas anteriores em `.meshmind-skills/install.json`. Se você tiver editado alguma skill ou rule localmente, a versão anterior é salva automaticamente em **`.meshmind-skills/previous/`** antes de atualizar (nada é apagado).

## Como fechar uma nova versão

1. Atualize `VERSION` (ex.: `0.2.0`).
2. Adicione a seção `## 0.2.0` correspondente em [CHANGELOG.md](../CHANGELOG.md).
3. Teste o empacotamento localmente: `uv run --no-project package.py` (gera `dist/meshmind-skills.tar.gz`, `.zip`, `NOTES.md` e `SHA256SUMS`).
4. Faça commit, crie a tag e dê push:
   ```bash
   git tag v0.2.0 && git push origin main --tags
   ```
O workflow [publish.yml](../.github/workflows/publish.yml) valida que a tag bate com `VERSION`, empacota os artefatos e publica a GitHub Release com `install.sh`, `install.ps1`, `.tar.gz`, `.zip` e `SHA256SUMS`.

## Ligar o servidor MCP no Antigravity IDE

Copie o exemplo em [examples/mcp_config.json](../examples/mcp_config.json) para o seu `mcp_config.json` (ajustando o caminho do `.venv/bin/meshmind`).

## Verificar o ambiente

```bash
.venv/bin/meshmind doctor
.venv/bin/pytest -v
```
