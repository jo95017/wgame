# wgame

A WW2 wargame. This repository currently contains the **vehicle graphics
assets** and the pipeline that builds them, and the start of a battlefield
demo: a seeded **Normandy world generator** in Rust
([FDR-002](docs/fdr/FDR-002-world-generator.md)), a live **Bevy scene** of
it ([FDR-003](docs/fdr/FDR-003-battlefield-scene.md)) and a playable
**battle** on it ([FDR-004](docs/fdr/FDR-004-battle.md)): command British
tank troops against a German-held village, or defend it as the Germans,
with air strikes,
reinforcements and fog of war. Infantry and artillery are still to come.

## Overview

Six vehicles, built procedurally in Blender and shipped in two forms:

| Vehicle | Faction | Size (W x H x L) | Triangles | Nodes |
|---------|---------|------------------|-----------|-------|
| Sherman Firefly VC | British | 2.69 x 2.81 x 7.75 m | 156,034 | hull + turret |
| Willys MB Jeep | British | 1.72 x 1.39 x 3.31 m | 58,100 | hull |
| Bedford QLD 3-ton 4x4 lorry | British | 2.29 x 3.00 x 5.96 m | 125,078 | hull |
| Sd.Kfz. 251/1 Ausf. D half-track | German | 2.18 x 2.13 x 5.81 m | 132,030 | hull |
| Panzer IV Ausf. H | German | 3.28 x 2.70 x 7.02 m | 182,832 | hull + turret |
| Hawker Typhoon Mk IB | RAF | 12.67 x 2.72 x 9.76 m | 81,840 | hull |

They are designed to be identified at a glance from a high camera at **24-96
pixels**, against Normandy summer terrain, and to hold up when the camera
comes in close: tracks are modelled link by link, and hatches, tools and
fittings are real geometry, and paint is faded, dusty, muddy and worn
([ADR-008](docs/adr/ADR-008-vertex-colour-weathering-and-shared-textures.md)).
They are heavy on purpose, to be simplified only
if the game's frame rate needs it. The development Mac still holds 60 fps with
them; a Raspberry Pi has not been tried. See
[ADR-004](docs/adr/ADR-004-faction-separation-by-luminance-direction.md) for the
colour system and [FDR-001](docs/fdr/FDR-001-vehicle-asset-set.md) for the set
as a whole.

## Layout

```
assets/
  src/                 Blender build scripts — the source of truth
    build.py           entry point
    wgame_assets/
      registry.py      the vehicles, with real dimensions and budgets
      core/            palette, geometry, materials, markings, export, render;
                       weathering, surface (the tiling textures), detail (bolts, tubes, lathed parts), wheels, tracks
      vehicles/        one module per vehicle
  gltf/                <name>.glb            models, one node per rigid group
    textures/          surface grain the models share, and the ground's turf
  sprites/             <name>.png + .json    16-heading atlas and manifest
  previews/            inspection renders, including the legibility sheets
tools/
  legibility_sheet.py  magnifies the distance renders so they can be judged
  view_model.py        opens a built .glb in Blender's GUI to inspect it
  overlay_reference.py lays a model's silhouette over a reference drawing
  render_target.py     renders the battlefield target frame from an export
  tonemap_chart.py     renders the tone-mapping chart through Blender's AgX
tests/                 validation, run without Blender
src/                   the Rust crate (Bevy 0.19.1)
  worldgen/            the seeded battlefield generator: terrain, fields,
                       streams, roads, villages, scatter, scenario, ground bake
  scenery/             meshes built from a world, and PLY output
  demo/                the live Bevy scene, its effects and capture mode
  bin/export_world.rs  writes a world out for an offline renderer
examples/
  tonemap_chart.rs     renders a colour chart through the demo's tone mapping
docs/adr, docs/fdr     decisions and feature records
```

## Setup

Requires **Blender 5.x** on `PATH` (developed against 5.2.2 LTS). Cycles will
use a Metal GPU if one is available and fall back to CPU with a printed notice.

The Rust crate needs stable Rust 1.88 or later (edition 2024).

The tests do not need Blender:

```sh
python3 -m venv .venv
.venv/bin/pip install pytest pillow
```

## Usage

Build everything:

```sh
blender -b -P assets/src/build.py -- --vehicles all --stages all
```

Stages are independent and cost very different amounts. During modelling you
usually want one vehicle and the fast stages:

```sh
blender -b -P assets/src/build.py -- --vehicles firefly --stages gltf,previews
```

| Stage | What it does | Roughly |
|-------|--------------|---------|
| `gltf` | builds and exports the models, with validation | seconds |
| `previews` | hero, orthogonal and distance renders | ~10 s per vehicle |
| `sprites` | 16-heading atlas and manifest | ~15 s per vehicle |

Useful flags: `--pitch` (camera elevation, default 50), `--headings` (default
16), `--cell` (sprite cell pixels, default 256), `--samples` (Cycles samples,
default 128).

### Judging legibility

The point of the whole exercise is whether these read at distance, and a tiny
PNG cannot be judged on a modern display. This magnifies the distance renders
with nearest-neighbour and composites them over terrain colours:

```sh
.venv/bin/python tools/legibility_sheet.py --vehicles firefly
```

The result lands at `assets/previews/<name>/<name>_legibility.png`. Look at
this, not at the hero render, when deciding whether a change helped.

### Inspecting a model

The preview renders show the angles the game uses. They cannot tell you
whether a part is actually attached, or what is happening round the back, so
for that open the built file itself:

```sh
.venv/bin/python tools/view_model.py firefly
```

### Checking a model against a reference drawing

`tools/overlay_reference.py` renders a model's silhouette with an
orthographic camera at a drawing's own scale and lays it over the drawing, so
anything in the wrong place shows at once. Measure the drawing's scale from a
published dimension first, then anchor on a feature you trust:

```sh
.venv/bin/python tools/overlay_reference.py bedford side reference/bedford.png \
    --px-per-m 81 --anchor 66,397 --out /tmp/bedford_side.png
```

`side` looks at the vehicle's left side, nose to the left; `top` looks down;
`front` looks at the front. A flat silhouette only tests the outline: an edge hidden
inside it, such as the bottom of a skirt in front of the wheels, can be
wrong and still pass. `--shaded` renders the model lit in its own colours
so those edges can be checked too. `--nose` turns the model to match the drawing,
and `--level` rotates a drawing of an aircraft sitting tail-down until it is
level. Reference drawings live in `reference/`, which is not committed:
several are copyrighted.

### Running the demo

```sh
cargo run --release                     # seed 1944
cargo run --release -- --seed 7
cargo run --release -- --side german    # skip the opening screen
cargo run --release -- --capture out.png [--frames 120]
```

The demo generates the world in-process and opens paused on a screen
asking which side to command: click British or German, or press B or G.
The view starts behind your side's lines. The computer runs the other
side. Captures skip the screen and play the British unless `--side` says
otherwise.

| Action | Keys | Mouse | Trackpad |
|--------|------|-------|----------|
| Pan | WASD, arrows | right-drag, window edge | two-finger click-drag, window edge |
| Turn | Q / E | middle-drag | twist; Command + two-finger swipe across; Option + one-finger swipe across |
| Tilt | R / F (R towards overhead) | middle-drag | Command + two-finger swipe up/down; Option + one-finger swipe up/down |
| Zoom | | wheel | two-finger scroll, pinch |

The camera eases towards each move, stays above the ground, and keeps its
focus on the map. It zooms in to 7 m, close enough to look a tank in the eye,
and tilts lower the closer it is. Trees near the camera
are cut away; if a hedge right beside a vehicle still hides it, turn the view.

| Action | Input |
|--------|-------|
| See what a vehicle is | point at it, or select just one: a card at the bottom left shows its picture, name, side and what it is doing |
| Select | click one of your vehicles to select its unit; Shift-click adds or removes one vehicle |
| Deselect | Escape |
| Move | click the ground: the selection drives there in formation, and a ring briefly marks the point clicked |
| Add a waypoint | Shift-click the ground: the new leg starts where the current orders end |
| Engage a target | with vehicles selected, click an enemy: they fire at it in preference whenever they can see and reach it |
| Units | click a unit in the list at the right, or press its number 1-9; do it twice quickly to centre the camera on it |
| Hold fire | H: the selection stays silent until an enemy comes within 250 m (an ambush); H again to fire at will |
| See where vehicles are going | select them: each moving one shows its route and destination |
| Spot every vehicle | Tab toggles markers over them: blue British, red German, grey burnt out; a hollow ring marks the Typhoon |
| Pause | Space or P |
| Game speed | `[` and `]` halve and double it, from x0.25 to x8 |
| Follow the Typhoon | T toggles keeping the camera on its strikes |
| Jump the camera | click or drag on the minimap at the top right |
| See all the controls | ? or F1 |
| Fog of war | V toggles it |

Every vehicle belongs to a unit, named by the structures of the time but
no real regiment: British tanks in troops ("1 Troop, B Squadron"),
German tanks and half-tracks in platoons ("2. Zug, 5. Kompanie"), Jeeps
and lorries in sections. Reinforcements arrive as the next unit. Vehicles
sent together move as a column along one route, fit for the least mobile
of them, behind the one furthest forward; at the end each turns off to its
place in the formation. They keep to the slowest one's pace, so they
arrive together. A vehicle sent alone finds its own route: tanks cross fields and, as a last resort,
hedges; half-tracks, lorries and Jeeps need gates and roads and are faster on
them. Routes steer clear of the enemy guns that could destroy the vehicle,
most of all close in: a lorry gives a German machine gun a wide berth, a
tank does not. A goal out of reach is approached as closely as the vehicle can get.
Burning and burnt-out vehicles do not move.

The battle runs by itself. Every armed vehicle fires at the nearest enemy it
can see and reach, once reloaded: tanks out to 850 m, the half-track's
machine gun to 500 m; Jeeps and lorries are unarmed. Hedges, woods,
buildings and the lie of the land block sight. A shot's chance of hitting
falls with range, and movement spoils it: firing on the move hits a third
as often, and a target at road speed is hit half as often. Whether a hit
destroys the target depends on the face it strikes: tanks are thickest in
front, so a head-on duel takes several hits and a flank or rear shot
usually decides it. A destroyed vehicle brews up in a fireball and burns
for a minute under a pillar of black smoke, then smokes on as a wreck. The
Firefly's 17-pounder is the surer tank killer; the machine gun only
threatens soft vehicles. The Firefly's turret traverses onto its target
before it fires. These are game values, not historical data.

A Typhoon flies sorties from the British rear: in at height, diving on a
German vehicle (tanks first), eight RP-3 rockets in pairs, then home and
back again after a minute or two. The rockets scatter widely; a direct hit
usually kills, and the blast can wreck soft vehicles nearby.

Every two and a half minutes (first at a minute and a half) each side with
fewer than ten vehicles left is sent reinforcements, which arrive by road
at its rear edge and drive up to its position; the player's arrivals then
wait for orders, and the computer's British drive on into the village. A news feed at the top of the screen reports kills, air strikes
and arrivals.

You see an enemy vehicle only while one of your vehicles (or, playing the
British, the Typhoon) can see it (within 900 m, with a clear line past hedges, woods, buildings
and the lie of the land), and for 8 seconds after; a gun firing gives
itself away. Burning and burnt-out vehicles stay in view. V toggles the
fog for sandbox play; the computer's side is never blinded by it.

The objective is the village the Germans hold, ringed on the ground: red
while they hold it, gold otherwise. The British take it by having vehicles
in it, and no live German vehicle, for 45 seconds; a panel at the top left
shows who holds it, the count, and whether your task is to take or hold
it. A computer German side moves up to meet British vehicles that come
near it, and brings back idle ones that stray; a computer British side
sends each idle tank into the village.
Taking it is announced; the battle carries on.

A capture shows the target's frozen battle moment instead of a live
battle. `--live` captures a running battle instead, after `--after`
seconds of game time, optionally at `--speed` and with `--follow-air`
keeping the camera on the Typhoon: for example
`cargo run --release -- --capture out.png --live --after 90 --speed 8`.
`--view X,Y,DISTANCE[,PITCH[,YAW]]` starts the camera on a map point instead
of the scenario's view, with the angles in degrees. `--capture` waits for every model to load,
times `--frames` frames, saves a 1600 x 900 screenshot and exits. It renders
off-screen, so it works when the window is hidden; frame times are only
meaningful when the window is visible.

`examples/tonemap_chart.rs` renders `tools/tonemap_chart.json` through the
demo's display transform, and `tools/tonemap_chart.py` renders it through
Blender's AgX; comparing the two calibrated the demo's colour grading (see
FDR-003).

### Raspberry Pi 5

Each `v*` tag builds a Pi 5 package on GitHub Actions
(`.github/workflows/pi-release.yml`) and attaches it to the release. On
the Pi, with Raspberry Pi OS (Bookworm or Trixie, 64-bit, desktop):

```sh
wget https://github.com/jo95017/wgame/releases/latest/download/wgame-pi5.tar.gz
tar xzf wgame-pi5.tar.gz
./wgame/install.sh               # puts a wgame launcher on the desktop
```

`install.sh` copies the game to `~/.local/share/wgame` and puts a launcher
on the desktop with its icon (`pi/wgame.png`, rendered from `pi/wgame.svg`).
It also removes the menu entry that v0.1.1 installed instead.
Run a newer package's `install.sh` to update; `install.sh --uninstall`
removes it all. To play without installing, run `./wgame/wgame-pi`
(`--side german` and the other options pass through).

`wgame-pi` runs the game with `--low --texture 1024`: hard shadows over two
cascades, 4x MSAA, and no bloom, TAA or ambient occlusion. `--low` works on
any machine. The game draws through Vulkan, which Raspberry Pi OS ships by
default; the first start spends a while generating the world.

### Rendering the target frame

The demo was matched against a path-traced frame of the same world:

```sh
cargo run --release --bin export_world -- .dream-loop/world
TARGET_SIZE=1600x900 nice -n 10 blender -b --factory-startup \
    -P tools/render_target.py -- .dream-loop/target.png 64
```

It renders on the CPU with six threads at low priority by default, and
takes about two minutes at that size on an M2 Max. `TARGET_DEVICE=GPU`
uses Metal, but a heavy scene on the GPU has hung the desktop, so it is
opt-in.

### Exporting the battlefield

```sh
cargo run --release --bin export_world -- <out-dir> [seed] [texture-size]
```

Writes the world for seed `seed` (default 1944) in map coordinates (x east,
y north, z up, metres): `layout.json` with everything placed on the map,
`heights.bin`, the baked ground textures `albedo.png` and `rough.png`
(`texture-size` squared, default 4096), one PLY per scenery layer, and the
foliage as instances — eight `foliage_proto_<n>.ply` crowns placed by
`foliage.bin`, whose record layout is given in `layout.json`. The same seed
always gives byte-identical output.

When rendering the export in Blender, instance the foliage and use CPU Cycles
with a fixed thread count. A Metal render of a heavy scene has starved the
window server and hung the desktop.

### Tests

```sh
.venv/bin/python -m pytest tests/ -q
cargo test --release
```

These run against the committed build products, so they need the assets to have
been built but not Blender itself. They cover orientation, scale against
published dimensions, triangle budgets, material rules, atlas manifest
consistency, and — most usefully — whether each vehicle still stands out from
the terrain when downsampled to 32 pixels.

## Using the assets in Bevy

Target is **Bevy 0.19.1**.

The models are glTF with standard PBR materials, so they load with no import
settings, given the `textures` folder beside them. Bevy makes no mipmaps for
their textures; add them (as `convert::finish_textures` does) or the grain
shimmers at a distance:

```rust
commands.spawn((
    WorldAssetRoot(asset_server.load(
        GltfAssetLabel::Scene(0).from_asset("gltf/firefly.glb"),
    )),
    Transform::from_xyz(0.0, 0.0, 0.0),
));
```

Two things to get right:

**Turrets traverse.** A vehicle exports as one node per rigid group. Most
are a single `<name>_hull` node. The Firefly also has a `firefly_turret`
node, a child of the hull, whose origin is the turret ring: rotate it about
its own up axis to traverse, and the gun, cupola and counterweight follow.
See [ADR-006](docs/adr/ADR-006-vehicles-export-as-a-node-hierarchy.md).

**Orientation.** Vehicles face **glTF +Z**, which is the forward axis in the
glTF specification, with +Y up and +X to port. Bevy's own forward is **-Z**.
The battle demo loads the models as they are, with no coordinate conversion,
and turns +Z to each vehicle's heading (`demo::scene::vehicle_rotation`);
that is verified by test and in captures (see
[ADR-002](docs/adr/ADR-002-build-frame-and-axis-convention.md)). `bevy_gltf`'s
`convert_coordinates` setting would apply the conversion to Bevy's forward
instead; that route has not been tried.

**Lighting.** The sprites bake a specific sun, recorded in every manifest:
52 degrees elevation, 135 degrees azimuth, slightly warm. Match it in the
engine's `DirectionalLight` or live models and sprites will not agree.

If you use the sprites, scale each one by its manifest's `metres_per_pixel`.
Each vehicle is framed to its own bounding box, so drawing every sheet at the
same pixel size makes a Jeep the size of a Sherman.

## Status

On `main`, with the battle merged in. All six vehicles build and
validate; 160 Python tests pass. The world generator, the battlefield scene
and a playable battle are built, with 121 Rust tests passing. The scene
scored 6.5/10 against its Blender target frame when that work paused;
its light and haze have since been made clearer than the target, to make
the battle easier to see.
Artillery, infantry and support weapons are next, each filed in git-bug
for design first. Work is tracked in git-bug — see
[the git-bug workflow](docs/git-bug-workflow.md).

An accuracy pass is **done** for the shapes. The governing rule for it came out of
review and is worth repeating, because it overrides earlier decisions:

> A simple shape still has to be recognisable to someone who knows the
> original, so it must carry the distinctive characteristics of the design.

Where that conflicts with a legibility tweak, accuracy wins. All six
vehicles have now been measured against reference drawings and checked with
`tools/overlay_reference.py`.

| Vehicle | State |
|---------|-------|
| Sherman Firefly | High detail. Re-measured against a four-view. Sharp final-drive nose, 35 degree glacis, corrected bogie spacing, and its turret roof un-mirrored. |
| Hawker Typhoon | High detail. Re-measured against a three-view. One-skin body with an open radiator duct, cranked wing (it had been built flat), cannon, exhausts, eight RP-3 rockets. The rockets' spacing along the wing is an estimate. |
| Bedford lorry | High detail. A QLD: tapering forward-control cab, curved mudguards clear of it, one headlamp as drawn, roped canvas tilt open at the back, no star. |
| Panzer IV | High detail. Re-measured against a 175 px/m Ausf. H drawing, autumn 1943 variant. The superstructure overhangs the tracks (it had been built too narrow); Schürzen on rails; the turret now traverses. |
| Sd.Kfz. 251/1 | High detail. The open top is 1.40 m across (it had been built 1.80 m). Interior, interleaved wheels, MG 42. The drawings are only 400 px wide, so small fittings are the least certain in the set. |
| Willys Jeep | High detail. Re-measured against a four-view. Windscreen folded flat on the bonnet, body raised to its true height, tub wider than the tyres, star-in-circle on the bonnet, steering wheel on the left. |

Decisions already taken, so they are not reopened by accident:

- **`+X` is the vehicle's left.** It was documented as the right until
  [ADR-007](docs/adr/ADR-007-plus-x-is-port.md), and the Firefly's turret roof
  had been built mirrored because of it.
- **No propeller haze disc.** The Typhoon's propeller is a spinner only. This
  keeps every material opaque across the whole set.
- **Tracks and suspension are modelled in full.** They were solid runs until
  the high-detail pass.
- **The Jeep's windscreen is folded, as an empty frame.** The reference shows
  it raised; folded is a common field configuration, and leaving out the
  glass avoids both opaque glass and alpha blending.
- **Recognition marking is the star-in-circle**, drawn as a star inside a
  *ring* with hull colour showing between — not a filled disc. The Bedford
  carries none.

Known weak points:

- The palette is provisional. Accurate shapes carry more self-shadow than the
  first models did, and dunkelgelb was lightened to keep the Panzer IV above
  the terrain
  ([ADR-004](docs/adr/ADR-004-faction-separation-by-luminance-direction.md)).
  The palette is to be revisited as a whole once the shapes settle.
- The hero preview camera crops the Bedford's tilt and the Jeep's tail.

Also outstanding: no game code, no Bevy-side verification of the axis
convention (the one unverified link in the chain — see
[ADR-002](docs/adr/ADR-002-build-frame-and-axis-convention.md)), no damaged or
destroyed variants, and the sprite camera pitch is a guess at 50 degrees until
a real game camera exists.
