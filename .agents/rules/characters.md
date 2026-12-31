---
description: Characters, creatures and parts that move
globs: "**/SK_*"
---

# Characters and parts that move

- `meshmind-character` has the method and the research: body, budget, skeleton, clothes, fabric, fur, clips, moving parts. It serves any animal, style and engine: ask, never assume one.
- The number of triangles is agreed with the user and may change during the work, always out loud. Pass it in `tris_max` and `part_limits`. Never raise it to make the gate pass.
- Tell apart what a source says, what was measured and what is only a suggestion. The references mark each one.
- At most 4 bones per vertex, weights adding up to 1, one root, scale 1, and every left bone with its right one: `rig_inspect` checks it in the GLB.
- Clothes, body and clips share the same skeleton and the same rest pose.
- A rigid part that moves is a separate object with the pivot where it turns, not a bone.
- Creating skeletons, weights, clothes, fur and clips has no tool here yet. Say so before starting.
- One AI model on the video card at a time: look at `gpu_status`, wait for the one that is open to end, and use `run_prefix` for those without a MeshMind tool.
- Numbers do not show how a body bends. Without somebody looking at the poses, write "not checked".
