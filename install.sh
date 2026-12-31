#!/bin/sh
# Instalador do MeshMind (ambiente + skills/rules) para Linux e macOS.
#
# Uso direto de um clone:
#   sh install.sh                         # valida/instala no projeto atual
#   sh install.sh PASTA_DO_PROJETO        # instala skills/rules em outro projeto
#   sh install.sh --para claude,agy       # escolhe os agentes
#   sh install.sh --install-deps          # instala também dependências Python/QA
#
# Uso remoto (quando houver release publicada em GitHub Releases):
#   curl -fsSL https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.sh | sh
#
# Para atualizar, rode o mesmo comando.
# MESHMIND_VERSAO escolhe uma release específica (ex.: v0.1.0) ou 'local' (arquivos ao lado deste script).
set -eu

REPO="mateus-fraga/MeshMind"

baixar() { # URL DESTINO
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
  elif command -v wget >/dev/null 2>&1; then wget -qO "$2" "$1"
  else echo "Erro: instale curl ou wget e rode de novo." >&2; return 1; fi
}

baixar_versao() { # VERSAO DESTINO
  if [ -n "$1" ]; then
    url="https://github.com/$REPO/releases/download/$1/meshmind-skills.tar.gz"
  else
    url="https://github.com/$REPO/releases/latest/download/meshmind-skills.tar.gz"
  fi
  baixar "$url" "$2" 2>/dev/null && return 0
  if command -v gh >/dev/null 2>&1; then
    # shellcheck disable=SC2086
    gh release download ${1:-} --repo "$REPO" --pattern meshmind-skills.tar.gz --output "$2" --clobber && return 0
  fi
  echo "Erro: não consegui baixar o pacote da release (${1:-mais recente})." >&2
  echo "Se estiver usando um clone local, rode com MESHMIND_VERSAO=local sh install.sh" >&2
  return 1
}

principal() {
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/meshmind-install.XXXXXX")"
  trap 'rm -rf "${tmp:?}"' EXIT
  trap 'exit 130' INT TERM

  script_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
  versao="${MESHMIND_VERSAO:-}"

  if [ "$versao" = "local" ]; then
    aqui="$script_dir"
    [ -f "$aqui/scripts/install_skills.py" ] || { echo "Erro: MESHMIND_VERSAO=local precisa de scripts/install_skills.py ao lado deste arquivo." >&2; exit 1; }
    echo "Usando arquivos locais de $aqui (não a versão publicada)"
  else
    case "$versao" in
      ''|v[0-9]*.[0-9]*.[0-9]*) ;;
      *) echo "Erro: MESHMIND_VERSAO precisa ser uma versão publicada (ex.: v0.1.0) ou 'local'." >&2; exit 1 ;;
    esac
    echo "Baixando MeshMind (${versao:-última versão publicada})"
    baixar_versao "$versao" "$tmp/meshmind.tar.gz" || exit 1
    mkdir "$tmp/meshmind"
    tar -xzf "$tmp/meshmind.tar.gz" -C "$tmp/meshmind" --strip-components=1
    aqui="$tmp/meshmind"
  fi

  command -v uv >/dev/null 2>&1 || { PATH="$HOME/.local/bin:$PATH"; export PATH; }
  if ! command -v uv >/dev/null 2>&1; then
    echo "Instalando o uv (https://astral.sh/uv/install.sh)..."
    baixar https://astral.sh/uv/install.sh "$tmp/uv.sh"
    sh "$tmp/uv.sh" </dev/null
    command -v uv >/dev/null 2>&1 || { echo "Erro: uv não apareceu no PATH. Abra um terminal novo e tente novamente." >&2; exit 1; }
  fi

  if ! uv python find '>=3.11' >/dev/null 2>&1; then
    echo "Instalando Python 3.13 pelo uv..."
    uv python install 3.13
  fi

  uv run --no-project --python '>=3.11' "$aqui/scripts/install_skills.py" "$@"
}

principal "$@"
