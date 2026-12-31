# Brief: items and defaults

Fill in every line. "Ask" marks what changes the shape when the user left it open.

| Item | Default | Ask? |
| :-- | :-- | :-- |
| Dimensions | Real-world size of the object, in meters | Only if it must fit something (a wall gap, a character) |
| Style | Realistic and simple, matching the assets the project already has | When the project has no assets to match |
| Parts and function | The usual parts of the object | Yes, for moving parts: which side opens, where the handle is |
| Materials | One or two, named by surface (`M_WoodDark`, `M_MetalBrushed`) | No |
| Wear | Light | No |
| Category | From the table below | No |
| Texture size | The smallest listed for the category | No |
| Format | FBX when the engine is Unity or Unreal, GLB otherwise | When the engine is unknown |

| Category | Triangles (LOD0) | Materials | Textures |
| :-- | :-- | :-- | :-- |
| `prop_small` (mug, book) | 100 to 1,500 | 1 | 512, 1024 |
| `prop_medium` (chair, crate, chest, door) | 1,000 to 6,000 | 2 | 1024, 2048 |
| `environment_large` (wall, stairs) | 2,000 to 15,000 | 3 | 1024, 2048 |
| `hero_prop` (weapon, key object) | 5,000 to 20,000 | 2 | 2048, 4096 |
| `character` | 8,000 to 30,000 | 3 | 2048, 4096 |
| `boss` | 20,000 to 60,000 | 3 | 2048, 4096 |

**Realistic, but simple?** The default is wood with grain and metal with brushing from a dense mesh, which `meshmind-finish` explains in its surface detail page. "Go straight to the end" skips the stops, not the grain. Leave it out only when the user is in a hurry or wants a stylized look, and say so.

These are copies of the profile, for planning. `meshmind:profile_get` has the values in force.

Below the minimum is a warning, not an error: a table made of five boxes does not need 1,000 triangles. Spend triangles on the silhouette and on rounded edges, never on flat faces.

## Example

Request: "Faz uma mesa de centro pro meu jogo."

> Vou assumir: 1,10 x 0,60 x 0,42 m, tampo de madeira escura, pés de metal, estilo realista simples, `prop_medium` com textura de 1024 e saída em FBX para a Unity. Uma dúvida muda a forma: a mesa tem prateleira embaixo? Sugiro que não.
