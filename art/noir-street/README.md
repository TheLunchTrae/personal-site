# Noir street

The source of the gumball street in
`public/scenes/noir-street/`: a plaza after the Junction, the first room of
Shadows of Evil, from the first gumball machine by its pillar, out
through the first door toward the canal, the elevated railway, and the giant
worm hanging in a burning sky. Everything is made here from code: geometry,
procedural materials, lighting, and the neon text. No game assets, and no
outside models, textures, or HDRIs. Reference images were used only for
layout and lighting. The neon lettering uses Pacifico and Teko, both under
the SIL Open Font License (`fonts/`).

No page mounts the street yet; see [docs/scenes.md](../../docs/scenes.md).
[docs/3d.md](../../docs/3d.md) explains the pipeline that bakes it and the
commands to run.

## What must match

`src/scenes/call-of-duty/gumball-scene.ts` and `noir-street.ts` draw the scene
and repeat some of its numbers:

- The machine's dimensions match the constants in `gumball-scene.ts`, so the
  plate, chute, tray, and gumballs line up. The `hero` and `hero-tall` cameras
  in `scene.json` are its two framings.
- Sign colors and names match `NEON` in `noir-street.ts`, and the home and
  story signs' colors match `GUM_COLORS` in `gumball-scene.ts`. Only Home and
  the story can be chosen, so the About and Projects signs are scenery.
- Lamp, manhole, and worm positions in `noir-street.ts` come from the `META`
  line that `build.py` prints, with Blender's (x, y, z) as three.js's
  (x, z, -y).

## What is real

The street is modeled all the way around, so a camera can cross the plaza, turn
back, pass under the railway, or stand on the quay. The buildings at the near
end, the canal, the wharf on its far bank, and the worm are geometry. Only the
towers past them are part of the backdrop. The buildings have no roofs or
backs, so a camera path stays between them and below 9 m, the height of the
lowest roofline.

The neon tubes, the machine's globe and eyes, and the glass of the street lamps
and the truck's headlamps are drawn live rather than baked, so they can glow and
bloom. The windows' glass is live too, so that it mirrors the street over the
baked rooms behind it. The corner around the machine reflects `environment.webp`, a panorama
from its spot, and each page's neon brightens when it is chosen.

`build.py` puts the street together from parts that each have their own file:

| Files                                              | What they model                                               |
| -------------------------------------------------- | ------------------------------------------------------------- |
| `gumball_machine.py`, `pillar.py`, `handbills.py`  | The machine, the pillar beside it, and the bills pasted on it |
| `ground.py`, `litter.py`                           | The cobbles, curbs, and puddles, and what lies on them        |
| `facades.py`                                       | The buildings, with a list of their shops, windows, and paint |
| `truck.py`, `cart.py`, `booth.py`, `furniture.py`  | The vehicles, the phone booth, the lamp posts, and the rest   |
| `railway.py`, `train.py`, `worm.py`                | The viaduct, its train, and the worm                          |
| `quay.py`, `barge.py`                              | The canal, the wharf across it, and the barge moored there    |
| `theatre.py`                                       | The playhouse at the end of the lane                          |
| `overhead.py`                                      | The lane's gate, the pennants, the wires, and the sign boxes  |
| `shapes.py`, `ironwork.py`, `props.py`, `goods.py` | The shapes they share                                         |
| `materials.py`, `prop_materials.py`                | The materials they share                                      |

## Graphics presets

The scene draws at Low, Medium, or High. `quality.ts` guesses one from what the
browser reports: Low for software renderers, small touch screens, and devices
with 4 GB of memory or less; High for GPUs it can name as strong with 8 GB or
more; Medium otherwise.
The presets differ in atlas size (1024, 2048, 4096), the ground's reflections
(the probe on Low, a mirror at three quarters of the screen's size on Medium and one and a half
times it on High),
skyline width, rain and ripple counts, pixel ratio, and multisampling.
