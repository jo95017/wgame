# FDR-002: Normandy world generator

**Status:** Active
**Last reviewed:** 2026-09-24

## Overview

A seeded generator for the battlefield of the graphics demo: a 1.5 km square
of damp Normandy bocage in late 1944. It produces pure data, a `World`, which
both the live Bevy demo and an offline Blender renderer draw, so the two show
the same fields, hedges and villages.

## Behavior

- `worldgen::generate(seed)` builds the whole map in well under a second:
  - rolling terrain and meandering streams;
  - irregular hedged fields (pasture, ploughland, stubble, crops, orchards,
    woods, marsh);
  - villages and farms, some damaged or ruined and smoking;
  - roads and lanes, with bridges where they cross streams;
  - scattered trees, hedgerow foliage, shell craters, tank tracks and rubble.
- `scenario::generate` places the opening situation (British and German
  vehicles, their condition) and one frozen mid-battle moment, with shots, a
  Typhoon rocket run and a camera, for the dream-loop comparison frame.
- `bake::bake` paints the ground albedo and roughness at about 0.4 m per texel,
  with furrows, ruts, crater bowls and hedge banks baked in as shading.
- `scenery::build` turns a world into meshes in map space, split into 256 m
  chunks: terrain, trunks, masonry and water. Foliage is instanced: eight
  prototype crowns and one placement per blob (`scenery::foliage::foliage`).
- `export_world` writes all of it to disk for an offline renderer. See the
  README.

## Design Decisions

### 1. One generator, two renderers

**Decision:** The world is renderer-independent data. The live demo and the
Blender target renderer both consume it.
**Rationale:** The dream-loop compares screenshots of the live demo against a
Blender render. The comparison only means anything if both draw the same
world.

### 2. Own seeded RNG and reproducible output

**Decision:** A self-contained SplitMix64 and hash-based noise. No platform,
time or crate-version dependent randomness.
**Rationale:** A seed must give the same world on every machine and in every
consumer. The export is byte-identical across runs.

### 3. Foliage as instances, not merged meshes

**Decision:** Foliage blobs are placements of a few shared crown prototypes,
each with its own scale, yaw and tint.
**Rationale:** Merged into meshes, the ~79k blobs were 6.3M triangles and
167 MB, and a Cycles render of them helped hang the desktop. As instances they
cost the memory of eight 80-triangle crowns plus a 3.5 MB table.
**Trade-off:** Only eight crown shapes. Yaw, non-uniform scale and tint vary
per blob, so repeats are hard to see at game distances.

## Future Work

- The live Bevy demo: scene, RTS camera, movement, combat (issue d19052e).
