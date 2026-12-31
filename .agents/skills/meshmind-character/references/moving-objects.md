# Objects with parts that move

[practice] throughout: the physics documentation of the engines was not checked.

**A rigid part does not need a bone.** Make it a separate object with the pivot where it turns, and the engine moves it. Bones are for a mesh that bends.

| Object | How | Pivot | Movement |
| :-- | :-- | :-- | :-- |
| Door, lid, visor | Separate part | On the line of the hinge | Turns on one axis, with minimum and maximum |
| Drawer, piston, sliding door | Separate part | At the closed position | Slides on one axis, with a length |
| Lever, pedal | Separate part | At the base | Turns between two angles |
| Wheel, gear, fan | Separate part | At the center | Turns without limit |
| Robot arm, crane | Separate parts, one inside the other | At each joint | Each on its own axis |
| Short chain | One part per link | Where links touch | Physics of the engine |
| Rope, long chain, hose, tentacle | One mesh with a row of bones | Start of the rope | Springs or physics |
| Bow, spring, bag | One mesh with a few bones, or a blend shape | Fixed end | Own clip |

## Naming and record

`SM_Chest_Lid`, `SM_Car_Wheel_FL`. Beside the file, for the programmer:

```json
{
  "SM_Chest_Lid": {"type": "hinge", "axis": "X", "min_deg": 0, "max_deg": 100, "parent": "SM_Chest"},
  "SM_Desk_Drawer": {"type": "slide", "axis": "Y", "min_m": 0, "max_m": 0.38, "parent": "SM_Desk"}
}
```

Say in which program the axis was read: Blender has Z up; Unity and glTF have Y up.

## Check

- Move each part to its two ends. Nothing crosses, and what becomes visible (inside of a drawer, edge of a door) has faces and texture.
- The gap is real: 2 to 3 mm around a door or lid.
- Do not join the parts with `meshmind:mesh_join`.
- If clips are in the file, `meshmind:rig_inspect` lists the parts they move in `moving_parts`. A part missing there does not move.
