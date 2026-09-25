# Glossary

Terms used across this project's code and decision records. Vehicle names and
ordinary WW2 vocabulary are not listed unless we use them in a specific way.

## Pipeline

**Build frame** — the coordinate convention every vehicle is constructed in:
`+X` left (port), `-Y` forward (the nose), `+Z` up, with `z = 0` at the ground the
wheels or tracks touch. Chosen so the export lands facing glTF `+Z`. See
ADR-002, and ADR-007 for which side `+X` is.

**Stage** — one independently runnable part of the build: `gltf`, `sprites` or
`previews`. They differ in cost by two orders of magnitude, which is why they
are selectable separately.

**Spec** — a `VehicleSpec` in `registry.py`: a vehicle's real dimensions,
faction, triangle budget and tolerance. The authoritative record of what a
vehicle *should* be, read by both the build and the tests so they cannot
disagree.

**Tolerance** — the fraction by which an exported bounding box may differ from
its spec before the build refuses it. Per-vehicle, because a tank has published
dimensions and an aircraft's airborne height does not.

**Swatch** — one entry in the palette: an sRGB hex colour plus its roughness
and metallic values. Colour and finish travel together because "olive drab" is
not only a hue.

**Profile** — a closed 2D polygon in the side-view plane, extruded along `X`
into a solid. The main geometry primitive here: a tank hull is a side profile
with a width, not a stack of boxes.

**Loft** — a solid built by passing a cross-section through a series of
stations along an axis, each with its own size and position. `loft_ellipse`
lofts ovals along `Y` (the Typhoon's fuselage, radiator, spinner and
canopy); `loft_profile` lofts a side-view profile along `X` (its wings and
tailplanes, whose tips round off). Unlike an extruded profile, a loft can
change shape along its length.

**Reference overlay** — a model's silhouette rendered orthographically at a
reference drawing's scale and laid over the drawing by
`tools/overlay_reference.py`, to show at a glance anything in the wrong
place. See FDR-001, decision 9.

**Decal lift** — the small vertical offset that keeps a flat marking clear of
the surface it sits on, so it never z-fights at the ranges the game draws at.

## Art direction

**Terrain reference** — the grass and bare-earth colours the vehicles must be
legible against, recorded in the palette so contrast claims are checkable
rather than matters of opinion.

**Faction separation** — the rule that Allied vehicles sit below the terrain in
luminance and German vehicles above it, so the two diverge from the background
in opposite directions and therefore maximally from each other. See ADR-004.

**Value step** — a deliberate luminance difference between two masses of the
same vehicle, such as the Sherman's turret against its hull. Without one, a
tank at 32 pixels collapses into an undifferentiated wedge.

**Legibility sheet** — the magnified, nearest-neighbour contact sheet produced
by `tools/legibility_sheet.py`, showing a vehicle at its real display sizes
over terrain colours. The artefact to judge an art change by.

**Silhouette budget** — the informal rule that a feature earns its place only
if it survives to the bottom of the supported display range, or is free enough
that it costs nothing there.

## Sprites

**Heading** — one of the sixteen compass directions a vehicle is rendered
facing. Index 0 has the vehicle facing the viewer; successive indices turn it
clockwise on screen.

**Cell** — one heading's square region within a sprite sheet, 256 pixels by
default.

**Manifest** — the JSON written beside each sheet, carrying the frame
rectangles, pivot, sun angles and the scale metadata. A sheet without it is
unusable.

**`metres_per_pixel`** — how much ground one sprite pixel covers for that
vehicle. Each vehicle is framed to its own bounding box, so this differs per
vehicle and the engine must honour it to keep one shared ground scale.

**Pivot** — where the vehicle's ground origin falls inside its cell. Always the
exact centre, by construction.

## Battle demo

**Map coordinates** — metres, `x` east, `y` north, `z` up, origin at the
map centre. Everything in the demo is placed in them, under one map root
rotated into Bevy's `y`-up frame.

**Target frame** — the path-traced Blender render (`tools/render_target.py`)
that the live scene was matched against in the dream-loop rounds.

**Frozen moment** — the scenario's single mid-battle instant (tracers,
flashes, rockets) that the target frame shows; captures without `--live`
show it, the live game does not.

**Live capture** — a screenshot of a running battle taken off-screen at a
chosen game time (`--capture --live --after`), for checking behaviour
without a person watching.

**Unit** — a named group of vehicles of one side and kind: a British
**troop** of up to four tanks (four troops to a squadron), a German
**Zug** of tanks or half-tracks (three to a Kompanie), or a **section** of
Jeeps or lorries. Names follow those structures but no real regiment.

**Roster** — the list of British units at the right of the screen.

**Column** — how a group sent together moves: along one route behind its
**leader**, the member furthest forward, fanning out to its formation at
the end.

**Pace** — the top speed shared by vehicles ordered together: the slowest
one's road speed.

**Face** — the front, side or rear of a vehicle a shot strikes, judged
from the target's heading; kill chance depends on it.

**Engage** — an order to fire at one enemy in preference, given by
clicking it with vehicles selected. **Hold fire** keeps a unit silent until
an enemy is within 250 m.

**Fog of war** — the player's view only: a German vehicle is **concealed**
unless a British vehicle or the Typhoon can see it, or saw it or its gun in
the last 8 seconds.

**Objective** — the German-held village the British must take by holding
it uncontested for 45 seconds.

**Sortie** — one Typhoon attack: inbound, dive, rockets, pull-out, home.
