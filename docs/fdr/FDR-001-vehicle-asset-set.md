# FDR-001: WW2 vehicle asset set

**Status:** Active
**Last reviewed:** 2026-12-22

## Overview

The game's first six vehicles — a Sherman Firefly, a Willys Jeep, a Bedford
lorry, a Panzer IV, an Sd.Kfz. 251 half-track and a rocket-armed Hawker
Typhoon — built procedurally in
Blender and shipped as both glTF models and pre-rendered sprite atlases. They
are designed to be identified instantly from a high camera at 24-96 pixels,
against Normandy summer terrain.

## Behavior

- Six vehicles, each available as a `.glb` and as a 16-heading orthographic
  sprite sheet with a JSON manifest.
- Vehicles export as one glTF node per rigid group. Most are a single
  `hull` node; the Firefly and the Panzer IV add a `turret` node that
  traverses, carrying its gun, cupola and stowage with it.
- Every vehicle is modelled at true scale and sits on a single shared ground
  scale; nothing is inflated for legibility.
- Ground vehicles rest on the origin plane, so the engine can place them on
  terrain with no per-asset offset. The Typhoon is modelled in flight.
- Models face glTF `+Z`, are `+Y` up, and carry no node transforms.
- British and German vehicles are distinguishable by value alone, without
  resolving their shapes.
- Vehicles carry national markings: Allied star, Balkenkreuz, RAF roundels
  and D-Day invasion stripes. The Bedford carries none.
- Vehicles look used: faded paint, dust, mud, grime, worn edges, exhaust
  soot and gun smoke, with fine grain and relief on every surface.
- Sprites and live geometry share one light rig, whose angles are recorded in
  every sprite manifest.
- The build validates each asset against published dimensions and a triangle
  budget, and refuses to ship one that has drifted.

## Design Decisions

### 1. Silhouette first, then full detail

**Decision:** Every vehicle is designed around what it looks like as a
24-48 pixel shape, and is then modelled as closely as its drawing allows:
link-by-link tracks, bolts, hatches, tools and interiors as real geometry,
58,000 to 183,000 triangles each. It is simplified only if the game needs it.
**Why:** At the target size a viewer resolves a shape and a colour, nothing
more; but the game's camera also comes in close, where the first models, at
1,000 to 3,400 triangles, looked bare. The Firefly is "a very long line out of a boxy hull with a lump on the
back of the turret"; the Panzer IV is "a hard-edged slab inside its skirts".
**Tradeoff:** Around fifty times the geometry per vehicle, with no reduced
versions for distance. In the game's opening view the development Mac still holds
60 fps. Captures that macOS left unthrottled showed about 0.5 ms more a frame
(4.5 to 5.0 ms), which may miss some GPU time. A Raspberry Pi has not been
tried.

### 2. The 17-pounder barrel is exaggerated in diameter but not in length

**Decision:** The Firefly's barrel is modelled at 1.25 times true diameter
and the Panzer IV's at 1.2.
**Why:** A true-scale barrel is 0.85 of a pixel on a 48-pixel vehicle and
aliases into an intermittent smudge, losing the vehicle's single most
identifying feature. Length carries the identification and costs nothing to
keep honest, so only diameter is changed. It was 1.9 times until the models
were detailed enough to be looked at closely.
**Tradeoff:** The guns are slightly too thick in a close-up, and thinner at
the smallest sizes than they were.

### 3. The Jeep is not scaled up

**Decision:** Kept at true 3.33 m length despite being the hardest asset to
read.
**Why:** Every vehicle shares one ground scale and inflating one breaks the
relationship between all of them. A Jeep that reads as small is correct.
**Tradeoff:** At the very bottom of the supported range it is close to a
smudge. Its legibility is carried by value contrast and by its open crew
compartment, which reads from above as a dark hole in a small pale shape.

### 4. The Typhoon's invasion stripes are real geometry

**Decision:** The wing is one skin with an edge at every stripe boundary, and
its faces are painted black, white or camouflage by where they lie.
**Why:** They are the highest contrast feature in the whole asset set and the
reason the aircraft is identifiable in a single frame. Applying them as decals
over a tapered, cambered surface would have needed an unwrapped wing.
**Tradeoff:** More geometry and more code than a texture, and changing the
stripe layout means rebuilding the wing's skin.

### 5. German camouflage is sprayed, and softer than the real scheme

**Decision:** Green and brown are sprayed over the dunkelgelb of the Panzer
IV and the half-track in broad soft-edged bands, held close to it in value.
**Why:** A faithful high-contrast pattern shatters a 32-pixel vehicle into
fragments that read as several small objects rather than one tank. See
ADR-004. It used to be a few patches laid on the skirts and turret, which
looked like stickers close up.
**Tradeoff:** Anyone who knows the scheme will find it a little pale.

### 6. Per-vehicle sprite framing, with scale in the manifest

**Decision:** Each vehicle's sprite cell is fitted to its own bounding box
across all headings, and the metres-per-pixel is written into its manifest.
**Why:** One shared framing would waste most of the Jeep's cell to accommodate
the Typhoon's 12.67 m span.
**Tradeoff:** The engine **must** honour `metres_per_pixel` per vehicle.
Drawing every sheet at the same pixel size puts a Jeep and a fighter at the
same apparent scale.

### 7. A turret is a separate node, everything else is one

**Decision:** vehicles are built as named rigid groups, each becoming one
glTF node. Only a traversing turret earns a second node.
**Why:** the Firefly's counterweight balances the 17-pounder and is bolted
to the turret, so it has to swing with it, and that is impossible inside a
single joined mesh. See ADR-006.
**Tradeoff:** every measurement of a vehicle had to learn about node
transforms, including the mirror-detection test, whose marker lives inside
the turret group.

### 8. Value steps within a vehicle

**Decision:** The Sherman's turret is painted a step lighter than its hull;
low surfaces (suspension, the Panzer IV's track guards) are painted a dusty
variant; the lorry's tilt is a pale khaki-green canvas, lighter than the
terrain.
**Why:** One flat olive over a whole tank collapses at 32 px into a wedge that
no longer reads as a hull with a turret on it. This was found by inspecting
magnified distance renders, not predicted.
**Tradeoff:** Slightly less uniform than a real freshly painted vehicle,
though well within what wear and replacement produce in practice.

### 9. Shapes are measured from reference drawings

**Decision:** Every vehicle with a reference drawing in `reference/` is
measured from it, not from memory, and checked by laying its silhouette over
the drawing at the drawing's scale with `tools/overlay_reference.py`.
**Why:** Careful measuring by eye got individual heights right to a few
centimetres and still missed whole components in the wrong place: the
Typhoon's wing and tailplane were each 0.8 m too far aft, the Firefly's rear
bogie 0.4 m, and the Bedford was a different model of lorry. The overlay
showed each at a glance.
**Tradeoff:** The drawings cannot be committed, since several are
copyrighted, so a check can only be re-run on a machine that has them.

### 10. Weathering is computed, not painted

**Decision:** One pass ages every vehicle by the same rules: dust settles on
what faces up, mud on what is low, grime where parts shelter each other. A
vehicle module only lists its stains, such as where its exhaust points. The
Typhoon gets no mud.
**Why:** It survives any change of shape, and keeps the set looking as if it
fought in one place. See ADR-008.
**Tradeoff:** No one-off damage or markings of an individual vehicle.

## Related

- **ADRs:** ADR-001, ADR-002, ADR-004, ADR-005, ADR-006, ADR-007, ADR-008

## Open Questions

- The Bevy-side orientation has not been verified by running Bevy, because
  there is no Bevy project in this repository yet. See ADR-002.
- The camera pitch is a build parameter defaulting to 50 degrees. The right
  value depends on the game camera, which does not exist yet; sprites will need
  re-rendering once it does.
- No damaged, destroyed or crew-served variants exist.
- Sprites carry colour and alpha only. A depth or normal pass would let the
  engine light sprites dynamically and would let them intersect terrain
  correctly, at roughly double the atlas size.
