---
name: rigging-qa-blender
description: Guides a manual audit of a game character rig in Blender 5.x and reports each problem with its bone, vertex group or action, covering unapplied transforms, deform bone hierarchy, bone roll, left and right symmetry, unweighted vertices, more than 4 influences, broken constraints and drivers, IK flips, slotted actions and shape keys. Use when the user asks to check, review or debug an armature, rig, skinning or weight painting, says that a mesh deforms badly, that a knee or elbow flips, that vertices stay behind or that an animation breaks after export, or before exporting a rigged character to an engine. Not for static props (blender-pipeline-games-pc), mapping the Humanoid Avatar inside Unity (unity-asset-export), animating a character, or generating a rig automatically from a mesh.
---

# Checking a game rig in Blender

Goal: a list of what is wrong, where, and how to fix it. Answer in the language of the user.

This is a **manual** audit. The MeshMind tools show transforms and names (`meshmind:scene_inspect`) but do not read bones, weights or constraints. For those, the user looks in Blender with the steps in `references/checks.md`, or allows `meshmind:blender_exec_python`, which is off by default. Never report as checked something that nobody looked at.

## Steps

1. **Open it safely.** A `.blend` from outside may carry scripts. Keep Auto Run Python Scripts off and look at the Text Editor and the drivers before trusting it.
2. **Start from the complaint.** With a symptom, go to its row below. Without one, go through `references/checks.md` in order: the first items cause the others.
3. **Move it.** Put the character in the extreme poses of the game: squat, arms up, twisted torso. Most weight defects do not show in the rest pose.
4. **Report** in the format below. Fix only what the user asks for, in a copy of the file.
5. **Check again** after fixing, including the neighbors of what changed.

| Symptom | Look first at |
| :-- | :-- |
| Knee or elbow flips | Pole target angle, then a slight bend in the rest pose |
| Vertices stay behind | Vertices without weight, or a group whose bone was renamed |
| Limb shrinks when it twists | Missing twist bones, or weight in the wrong place |
| Mesh twists on one side only | Bone roll and `.L`/`.R` names |
| Fine in Blender, broken in the engine | Unapplied scale, more than 4 influences, animation not baked from the controls |
| Too many bones in the engine | Export without deform bones only: `references/export.md` |
| Animation gone after opening in 5.x | Action without a slot assigned to the object |

## Report

```
[error|warning] <object> / <bone, group or action>: what is wrong
  Cause: ...
  Fix: ...
Not checked: ...
```

An error breaks the game or the export. Everything else is a warning.
