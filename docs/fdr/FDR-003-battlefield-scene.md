# FDR-003: Live battlefield scene

**Status:** Active
**Last reviewed:** 2026-12-22

## Overview

The Bevy scene of the generated battlefield: the world from FDR-002 drawn in
real time, lit and hazed after the Blender target frame but clearer than
it, so the battle can be read (decision 6), with the
scenario's frozen battle moment. It is the base the RTS camera, movement and
combat build on.

## Behavior

- Generates the world and scenario in-process from `--seed` (default 1944),
  so it shows exactly what `export_world` and the Blender target show.
- Everything sits under one map root rotated from map coordinates (z up) to
  Bevy's (y up), so all placement code works in map coordinates.
- Ground: the baked albedo and roughness with a full mip chain (Bevy does not
  generate mips for runtime images), averaged in linear light. Over it, turf
  relief and shading repeat every 3.4 m, for the camera close in.
- Foliage: the eight crown prototypes expanded into merged 256 m chunk
  meshes. Rasterised, ~6M triangles hold 60 fps on an M2 Max.
- Vehicles: the glTF models placed with the same rotation chain Blender uses;
  burnt vehicles have their paint charred once their scene spawns.
- Shadows: the cascades are refitted to how far off the camera is, so a
  vehicle close up has a sharp shadow and the wide view keeps its own.
- Effects: tracers, muzzle flashes, rocket motors and sparks as emissive
  meshes with point lights; the fire and smoke pillar as camera-facing
  billboards with generated smoke and flame textures.
- `--capture` renders off-screen, waits for all models, times the frames,
  retries a black frame and saves a screenshot.

## Design Decisions

### 1. Blender quantities convert by the inverse of the camera exposure

**Decision:** Lamp, sky and emission strengths from the target script are
multiplied by `1 / Exposure::BLENDER.exposure()` (about 998).
**Rationale:** Blender displays scene radiance directly; Bevy multiplies by
exposure first. 683 lm/W, the first attempt, left the scene dim and the fog
dominant.

### 2. Bevy's AgX is graded to match Blender's

**Decision:** Keep AgX in both; grade Bevy with exposure -0.2 and
post-saturation 1.18.
**Rationale:** Blender 5.2's AgX uses a 25-stop log window in E-Gamut with
its own LUT; Bevy's uses 16.5 stops and the AgXc matrices. On a chart of
known values rendered in both, the grading brings the mean error to 3.4/255
on greys and 4.3 on colours, with chroma matched. The user chose this over
switching both to Khronos PBR Neutral or porting Blender's AgX.

### 3. Haze is distance fog, after the target

**Decision:** Exponential distance fog, colour linear (0.15, 0.165, 0.16),
density 0.0002. Regressing the target on fog-free captures gave density
0.0006 and that colour; the density was cut for decision 6.
**Rationale:** The target's haze is a bounded volume. Bevy 0.19's volumetric
fog was tried and rejected: it ignored its ambient (sky) term and darkened
the ground to half the target's brightness.

### 4. Foliage casts no sun shadows

**Decision:** Foliage chunks are `NotShadowCaster`; buildings and vehicles
keep PCSS soft shadows. SSAO supplies the darkening at hedge and tree bases.
**Rationale:** Under the target's 18 degree sun a raised crown casts no
umbra. PCSS drew it as detached blobs that the target does not have.

### 5. Smoke is billboards, tuned rather than derived

**Decision:** Smoke puffs follow the target's column arithmetic but are
billboards whose colour is darker than the target's albedo.
**Rationale:** Fogged like ground at the same distance, the smoke came out
too light; the target's column rises out of its haze box.

### 6. Readability over the target's grey

**Decision:** The sun is 3.2 and the sky 1.5 (Blender strengths), against
the target's 1.4 and 1.6, and the haze is a third of the fitted density.
The grading of decision 2 is unchanged.
**Rationale:** Matched to the target, the scene was too flat and hazy to
see the battle in: the stronger sun gives hedges, trees and buildings
shading and shadows, and the thinner haze keeps far fields distinct.
Measured on the opening view, luminance standard deviation rose from 8.8
to 15.0 (out of 255); the mean fell from 81 to 74, the old haze having been
a light veil. It is still an overcast autumn palette. The scene no longer
matches the target frame, so its 6.5/10 score no longer applies.

### 7. Close-up ground detail is relief and shading, not colour

**Decision:** The turf layer is a normal map and an occlusion map on the
terrain's second texture coordinates. Colour still comes only from the bake.
**Rationale:** The bake spreads one texture over the whole map, a blur from
7 m. Bevy's standard material takes those two maps on their own coordinates,
so no custom shader is needed, and the wide view keeps its colours: mean
brightness was 71.2 with the layer and 71.4 without (out of 255).
**Tradeoff:** Roads, ploughland and flooded patches get the same relief as
grass.

## Known gaps

- Trees and hedges are plain rounded shapes, which shows close up.

Judged 6.5/10 against the target: the smoke is a flat slab without lit
lobes, TAA softens fine detail and breaks thin tracers into dots, saturation
is slightly high (chroma 12.1 against 10.2), and the explosion and sparks
have the wrong form.

## Future Work

- RTS camera, movement, selection, combat (git-bug d19052e sub-issues).
