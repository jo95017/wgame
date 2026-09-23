# ADR-005: Ship both glTF models and pre-rendered sprite atlases

**Date:** 2026-09-22

## Context

A high-angle wargame at this display size can be rendered two ways. Live 3D
geometry gives free rotation, real lighting and correct occlusion. Pre-rendered
sprites give better apparent detail per pixel, because shading and antialiasing
are baked offline at high sample counts, and cost almost nothing to draw.

Committing to one early would have been a guess, since no engine code exists
yet and the choice depends on how many units end up on screen.

## Decision

Ship both, from one source.

The procedural Blender model is the master. The `gltf` stage exports it as a
`.glb`; the `sprites` stage renders the *same* model from an orthographic
camera through sixteen compass headings and packs a sheet with a JSON manifest.

Both representations are lit by one shared light rig, defined once in
`core/scene.py` and recorded in every manifest, so the engine can match it.

## Consequences

> **Note (2026-09-23):** this record stated that a vehicle exports as a
> single mesh in a single node. That no longer holds: vehicles export as
> a small node hierarchy so turrets can traverse. See
> [ADR-006](ADR-006-vehicles-export-as-a-node-hierarchy.md). The rest of
> this record, about shipping both models and sprites, stands.

The engine side can choose later, or use both — live geometry for units near
the camera, sprites for distant ones — without any new art.

Because both come from one master, they cannot drift apart in shape. The shared
light rig is what stops them drifting apart in appearance, and it is the part
most likely to be got wrong: if the engine's directional light does not match
the recorded sun angles, sprites and live models will visibly disagree.

Sprites are orthographic, so a sprite is correct anywhere on screen rather than
only where it was rendered. The cost is that each vehicle is framed to its own
bounding box, so the cells cover different amounts of ground and the engine
**must** scale each sprite by its manifest's `metres_per_pixel` to keep one
shared ground scale. Ignoring that draws a Jeep the size of a Sherman.

Sprites also freeze what the model can do. A turret cannot traverse
independently and a vehicle cannot pitch onto a slope. If either is needed,
that unit uses the glTF path.

The sprite stage is by far the most expensive part of the build — minutes of
GPU path tracing against seconds for the models — which is why the stages are
independently selectable.
