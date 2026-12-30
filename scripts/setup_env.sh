#!/usr/bin/env bash
set -euo pipefail

# MeshMind Phase 1 environment setup script.
# Usage:
#   ./scripts/setup_env.sh                 # uv .venv + editable install (qa, dev)
#   ./scripts/setup_env.sh --with-mcp      # also install optional `mcp` SDK
#   ./scripts/setup_env.sh --with-open3d   # also install optional `open3d`
#   ./scripts/setup_env.sh --with-blender  # check/install Blender into ~/.local/opt/blender
#   ./scripts/setup_env.sh --with-gltf-validator
#   ./scripts/setup_env.sh --all           # enable all optional steps above

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_VERSION="${MESHMIND_PYTHON:-3.13}"
BLENDER_URL="${MESHMIND_BLENDER_URL:-}"
BLENDER_INSTALL_DIR="${MESHMIND_BLENDER_DIR:-$HOME/.local/opt/blender}"
LOCAL_BIN_DIR="$HOME/.local/bin"

WITH_MCP=0
WITH_OPEN3D=0
WITH_BLENDER=0
WITH_GLTF_VALIDATOR=0
SKIP_VENV=0

for arg in "$@"; do
  case "$arg" in
    --with-mcp) WITH_MCP=1 ;;
    --with-open3d) WITH_OPEN3D=1 ;;
    --with-blender) WITH_BLENDER=1 ;;
    --with-gltf-validator) WITH_GLTF_VALIDATOR=1 ;;
    --skip-venv) SKIP_VENV=1 ;;
    --all)
      WITH_MCP=1
      WITH_OPEN3D=1
      WITH_BLENDER=1
      WITH_GLTF_VALIDATOR=1
      ;;
    -h|--help)
      sed -n '3,12p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

echo "==> MeshMind setup (root: $ROOT_DIR)"

if ! command -v uv >/dev/null 2>&1; then
  echo "ERROR: 'uv' not found in PATH. Install from https://docs.astral.sh/uv/" >&2
  exit 1
fi

if [[ "$SKIP_VENV" -eq 0 ]]; then
  echo "==> Creating/updating .venv with uv (target Python: $PYTHON_VERSION)"
  if ! uv venv --clear --python "$PYTHON_VERSION" "$ROOT_DIR/.venv" 2>/dev/null; then
    echo "    Python $PYTHON_VERSION not available locally; falling back to system python3."
    uv venv --clear "$ROOT_DIR/.venv"
  fi

  EXTRAS="qa,dev"
  if [[ "$WITH_MCP" -eq 1 ]]; then
    EXTRAS="${EXTRAS},mcp"
  fi

  echo "==> Installing MeshMind editable package with extras: [$EXTRAS]"
  uv pip install --python "$ROOT_DIR/.venv/bin/python" -e ".[${EXTRAS}]"

  if [[ "$WITH_OPEN3D" -eq 1 ]]; then
    echo "==> Installing optional open3d (MIT)"
    uv pip install --python "$ROOT_DIR/.venv/bin/python" open3d || \
      echo "WARNING: open3d install failed for this Python version; continuing with trimesh+numpy."
  fi
fi

if [[ "$WITH_BLENDER" -eq 1 ]]; then
  if command -v blender >/dev/null 2>&1; then
    echo "==> Blender already installed: $(command -v blender)"
    blender --version | head -n 1 || true
  elif [[ -n "$BLENDER_URL" ]]; then
    echo "==> Downloading Blender from: $BLENDER_URL"
    mkdir -p "$BLENDER_INSTALL_DIR" "$LOCAL_BIN_DIR"
    TMP_TAR="$(mktemp --suffix=.tar.xz)"
    curl -fL "$BLENDER_URL" -o "$TMP_TAR"
    tar -xJf "$TMP_TAR" -C "$BLENDER_INSTALL_DIR" --strip-components=1
    rm -f "$TMP_TAR"
    ln -sf "$BLENDER_INSTALL_DIR/blender" "$LOCAL_BIN_DIR/blender"
    echo "==> Linked Blender to $LOCAL_BIN_DIR/blender"
  else
    echo "NOTE: Blender is not installed."
    echo "      Pass MESHMIND_BLENDER_URL=<official_tar_xz_url> ./scripts/setup_env.sh --with-blender"
    echo "      or install Blender 5.2 LTS manually and export BLENDER_BIN=/path/to/blender."
  fi
fi

if [[ "$WITH_GLTF_VALIDATOR" -eq 1 ]]; then
  if command -v gltf-validator >/dev/null 2>&1; then
    echo "==> gltf-validator already installed: $(command -v gltf-validator)"
  elif command -v npm >/dev/null 2>&1; then
    echo "==> Installing gltf-validator globally via npm"
    npm install -g gltf-validator || \
      echo "WARNING: npm install -g gltf-validator failed."
  else
    echo "WARNING: npm not found; cannot install gltf-validator automatically."
  fi
fi

echo "==> Running MeshMind doctor"
if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
  "$ROOT_DIR/.venv/bin/python" -m meshmind doctor
else
  PYTHONPATH="$ROOT_DIR/src" python3 -m meshmind doctor
fi

echo "==> Setup complete."
