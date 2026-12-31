#!/bin/sh
# Instalador do MeshMind (ambiente + skills/rules) para Linux e macOS.
#
# Na pasta do seu projeto:
#   curl -fsSL https://github.com/mateus-fraga/MeshMind/releases/latest/download/install.sh | sh
#   curl -fsSL .../install.sh | sh -s -- --para claude,agy      # com opções
#   curl -fsSL .../install.sh | MESHMIND_VERSAO=v0.3.0 sh        # uma versão específica
#
# Para atualizar, rode o mesmo comando.
#
# De um clone, com os arquivos dele e não os da versão publicada:
#   MESHMIND_VERSAO=local sh install.sh PASTA_DO_PROJETO
#   MESHMIND_VERSAO=local sh install.sh --install-deps           # ambiente de quem desenvolve o MeshMind
set -eu

REPO="mateus-fraga/MeshMind"

baixar() { # URL DESTINO
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
  elif command -v wget >/dev/null 2>&1; then wget -qO "$2" "$1"
  else echo "Erro: instale curl ou wget e rode de novo." >&2; return 1; fi
}

conferir_hash() { # ARQUIVO SHA256SUMS
  # Pega um download corrompido ou trocado no caminho. Não protege de uma release adulterada:
  # os dois arquivos vêm do mesmo lugar.
  esperado="$(awk '$2 == "meshmind-skills.tar.gz" { print $1 }' "$2")"
  if command -v sha256sum >/dev/null 2>&1; then obtido="$(sha256sum "$1" | cut -d ' ' -f 1)"
  elif command -v shasum >/dev/null 2>&1; then obtido="$(shasum -a 256 "$1" | cut -d ' ' -f 1)"
  else echo "Aviso: sem sha256sum nem shasum, o pacote não foi conferido." >&2; return 0; fi
  [ -n "$esperado" ] && [ "$esperado" = "$obtido" ] && return 0
  echo "Erro: o pacote baixado não confere com o SHA256SUMS da release. Nada foi instalado." >&2
  return 1
}

baixar_versao() { # VERSAO DESTINO [ARQUIVO]
  arquivo="${3:-meshmind-skills.tar.gz}"
  if [ -n "$1" ]; then
    url="https://github.com/$REPO/releases/download/$1/$arquivo"
  else
    url="https://github.com/$REPO/releases/latest/download/$arquivo"
  fi
  baixar "$url" "$2" 2>/dev/null && return 0
  if command -v gh >/dev/null 2>&1; then
    # shellcheck disable=SC2086
    gh release download ${1:-} --repo "$REPO" --pattern "$arquivo" --output "$2" --clobber && return 0
  fi
  echo "Erro: não consegui baixar $arquivo da release (${1:-mais recente})." >&2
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
    baixar_versao "$versao" "$tmp/SHA256SUMS" SHA256SUMS || exit 1
    conferir_hash "$tmp/meshmind.tar.gz" "$tmp/SHA256SUMS" || exit 1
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

# tests/test_checksum.sh carrega este arquivo só pelas funções.
[ "${MESHMIND_SO_FUNCOES:-}" = "1" ] || principal "$@"
