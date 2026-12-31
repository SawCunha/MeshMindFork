#!/bin/sh
# Stands in for the Blender executable, using the `bpy` module from PyPI (Python 3.13).
#   pip install "bpy==5.2.6" && BLENDER_BIN=tests/blender_shim.sh python -m unittest discover -s tests
script=""
while [ $# -gt 0 ]; do
  case "$1" in
    --python) script="$2"; shift 2 ;;
    --) break ;;
    *) shift ;;
  esac
done
exec "${MESHMIND_BPY_PYTHON:-python3}" "$(dirname "$0")/blender_shim_run.py" "$script" "$@"
