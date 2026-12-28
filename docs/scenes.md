# 3D scenes

No page mounts these scenes yet. `mise run screenshot` draws them; see
[3d.md](3d.md#screenshots).

| Path                            | What it is                                                                       |
| ------------------------------- | -------------------------------------------------------------------------------- |
| `src/scenes/call-of-duty/`      | The noir street with its gumball menu, and its graphics presets                  |
| `src/scenes/baked-surface.ts`   | The materials for baked meshes and window glass, with live reflections and haze  |
| `src/scenes/packed-textures.ts` | Packs a model's images for a phone's graphics memory as they load                |
| `src/scenes/stops.ts`           | The places a scene can stop at: home and story                                   |
| `art/noir-street/`              | The Blender scripts that model the street; its README says what must match       |
| `public/scenes/noir-street/`    | The baked street: models in three sizes, panoramas, and the stills shown at load |

No page imports `src/scenes/`, so none of it, three.js included, reaches a
page's bundle. `knip.jsonc` treats each file there as an entry and ignores its
unused exports for the same reason.

A page that mounts the street supplies two fonts: `scene-kit.ts` reads a title
and a typewriter font from `--font-call-of-duty-title` and
`--font-call-of-duty-type`. Without them, its labels use the system face.

The street holds up from close by anywhere between its buildings, and best around
the gumball machine, which has the finest textures. The cameras in
`art/noir-street/scene.json` cover both.
