#!/bin/sh
# Instalador POSIX fino para as skills e rules do MeshMind.
# Segue o padrão de SawCunha/game-production-skills: garante uv + Python >= 3.11
# e delega toda a lógica para scripts/install_skills.py.
#
# Uso:
#   ./scripts/install_skills.sh [PASTA] --para claude,opencode,agy
#   ./scripts/install_skills.sh [PASTA] --simular
#   ./scripts/install_skills.sh [PASTA] --conferir
#   ./scripts/install_skills.sh [PASTA] --remover
#   ./scripts/install_skills.sh --install-deps --with-gltf-validator
set -eu

main() {
  SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
  if [ ! -f "$SCRIPT_DIR/install_skills.py" ]; then
    echo "Erro: install_skills.py não encontrado em $SCRIPT_DIR" >&2
    exit 1
  fi

  command -v uv >/dev/null 2>&1 || { PATH="$HOME/.local/bin:$PATH"; export PATH; }
  if ! command -v uv >/dev/null 2>&1; then
    echo "Instalando o uv (https://astral.sh/uv/install.sh)..."
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/meshmind-uv.XXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    curl -fsSL https://astral.sh/uv/install.sh -o "$tmp/uv.sh"
    sh "$tmp/uv.sh" </dev/null
    command -v uv >/dev/null 2>&1 || { echo "Erro: uv não apareceu no PATH." >&2; exit 1; }
  fi

  if ! uv python find '>=3.11' >/dev/null 2>&1; then
    echo "Instalando Python 3.13 pelo uv..."
    uv python install 3.13
  fi

  uv run --no-project --python '>=3.11' "$SCRIPT_DIR/install_skills.py" "$@"
}

main "$@"
