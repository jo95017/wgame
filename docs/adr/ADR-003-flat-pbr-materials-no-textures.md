# ADR-003: Flat PBR materials only, with no textures, UVs or vertex colours

**Date:** 2026-09-22
**Superseded by:** [ADR-008](ADR-008-vertex-colour-weathering-and-shared-textures.md), once the camera came close

## Context

The brief asked for assets that look realistic rather than low-poly or
cartoonish. The reflex response is surface detail: albedo maps, normal maps,
baked ambient occlusion, weathering masks.

At the stated display size that reflex is wrong. A vehicle occupies 24-96
pixels. A 1024-pixel albedo map on a 40-pixel vehicle contributes, at most, its
own average colour. Every byte of it is reduced by the sampler to something a
flat fill would have produced identically.

Texturing also has a cost beyond the wasted memory: it requires UV unwrapping,
which is the single hardest thing to do procedurally, and it requires the
engine to grow asset processing to match.

## Decision

Every material is a Principled BSDF with three values set — base colour,
roughness, metallic — and nothing else. No image textures, no UV maps, no
vertex colours, no node graphs. The export carries no `images` array, and a
test asserts that.

Visual detail comes instead from **geometry and material breaks**:

- Separate objects with separate palette swatches where a real vehicle changes
  colour or finish (turret against hull, canvas against paint, track against
  armour).
- Bevelled edges everywhere, so every hard edge catches a highlight.
- Smooth shading by angle, so curved surfaces read as curved at low polygon
  counts while panel edges stay crisp.
- National markings and camouflage as real flat geometry rather than decals.

## Consequences

Bevy loads these files into a `StandardMaterial` with no import settings, no
asset processing pipeline and no custom shader. That is the main benefit: the
engine side has nothing to configure and nothing to get wrong.

The whole five-vehicle set is a few hundred kilobytes of geometry and no
texture memory at all, which matters for a wargame that may want hundreds of
units on screen.

Detail that does survive is the detail that was worth having. Bevelling and
smooth shading do far more for the "not low-poly" requirement than polygon
count does: a twelve-sided road wheel shaded smooth reads as round, while a
thirty-two-sided one shaded flat reads as faceted.

The cost is a hard ceiling on close-up fidelity. There is no rust, no chipped
paint, no stencilled unit number, and there cannot be without revisiting this
decision. If the camera is ever allowed close enough that the vehicles look
plasticky, this is the record to supersede — most likely by adding textures to
a separate high-detail variant rather than by changing these assets.
