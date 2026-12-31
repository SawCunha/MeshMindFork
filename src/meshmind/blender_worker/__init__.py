"""Isolated Blender 5.2 LTS worker package (executed ONLY inside Blender's Python).

Never import this package from the main MeshMind MCP server process. The exception is
`subject_mask`, which needs only numpy and is shared with the image comparison.
"""
