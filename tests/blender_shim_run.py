"""Run a worker script the way `blender --python` does: `bpy` first, then the script."""

import runpy
import sys

import bpy  # noqa: F401  # makes bmesh and mathutils importable

sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
