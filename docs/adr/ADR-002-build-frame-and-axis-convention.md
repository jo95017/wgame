# ADR-002: Vehicles are built nose along Blender -Y, so they export facing glTF +Z

**Date:** 2026-09-22
**Superseded in part by:** [ADR-007](ADR-007-plus-x-is-port.md). The `+X` row's "right" is wrong; `+X` is the vehicle's left.
**Verified in Bevy, 2026-09-25:** loaded as they are, with no coordinate conversion, the models face glTF +Z with +Y up in Bevy 0.19.1. The battle demo turns +Z to each vehicle's heading (`demo::scene::vehicle_rotation`), checked by the test `vehicles_face_their_heading_and_stand_up` and in captures. `convert_coordinates` was not used, so what it does to these models is still unverified.

## Context

Three coordinate conventions meet in this pipeline and all three disagree.

- **Blender** is Z-up, right-handed.
- **glTF 2.0** is Y-up, right-handed, and its specification names **+Z as the
  forward axis**.
- **Bevy** is Y-up, right-handed, and treats **-Z as forward**.

An orientation mistake here is unusually expensive to find. A vehicle facing
the wrong way is entirely plausible when viewed alone, and only reveals itself
when a column drives backwards across a map, at which point it looks like an
engine bug. A *mirrored* vehicle is worse still: it can survive to release.

Reasoning about this from documentation was not considered good enough, because
the question is what Blender's exporter actually does, not what the formats say
in isolation.

## Decision

The mapping was **measured**, not assumed, by exporting markers at known
positions and reading the node translations back out of the resulting `.glb`:

| Blender | glTF | Meaning |
|---------|------|---------|
| `-Y`    | `+Z` | forward |
| `+X`    | `+X` | right   |
| `+Z`    | `+Y` | up      |

So `glTF(x, y, z) = Blender(x, z, -y)`.

Every vehicle is therefore built with its nose along **Blender -Y** and its
wheels or tracks on **z = 0**, which exports to a model facing **glTF +Z**: the
forward direction the specification names.

All placement is baked into vertex data. No object carries a transform, and the
export stage refuses any that does.

## Consequences

The exported files are correct by the glTF specification rather than correct
for whichever engine happened to load them first. A model facing +Z is what any
conforming consumer expects.

In Bevy 0.19, glTF's +Z forward and Bevy's -Z forward differ, and `bevy_gltf`'s
`convert_coordinates` setting governs whether the conversion is applied. With
conversion enabled the vehicles face Bevy's forward correctly. This is
documented from Bevy's own documentation and has **not** been verified by
running Bevy, because this repository contains no Bevy project yet. Whoever
builds the game side should confirm it and update this record.

Because nothing carries a transform, a vehicle's bounding box can be read
straight from the glTF accessors' `min`/`max`, with no matrix arithmetic. That
is what makes the dimension and orientation tests cheap enough to run on every
file on every commit, using only the standard library.

The cost is that any part needing rotation must have that rotation baked into
its vertices at construction. The Typhoon's propeller blades do exactly this,
which is more code than setting an object's rotation would have been.
