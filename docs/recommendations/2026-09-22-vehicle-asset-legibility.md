# Vehicle asset legibility review

**Date:** 2026-09-22
**Scope:** the five initial vehicle assets and the pipeline that builds them
**Status:** findings and proposals only — no decisions recorded here

## What was reviewed

The five vehicles, judged at their real display sizes over terrain colours
using magnified nearest-neighbour contact sheets, plus the measured pixel
statistics behind the legibility tests.

## Findings

### 1. Mean luminance is the wrong contrast metric, and it fails good assets

Measured at 32 px over the terrain reference:

| Vehicle | mean | p10 | p90 | spread | pixels clearing threshold |
|---------|------|-----|-----|--------|---------------------------|
| firefly | 0.071 | 0.012 | 0.125 | 0.113 | 97% / 98% |
| jeep | 0.048 | 0.004 | 0.102 | 0.098 | 99% / 99% |
| bedford | 0.205 | 0.011 | 0.474 | 0.464 | 93% / 94% |
| panzer_iv | 0.189 | 0.031 | 0.350 | 0.318 | 90% / 88% |
| typhoon | 0.145 | 0.049 | 0.304 | 0.255 | 89% / 88% |

Grass is 0.176 and earth 0.191. The Bedford, Panzer IV and Typhoon all have
means sitting close to the ground, and all three are obviously visible: their
legibility comes from *internal* contrast, not from their average. Averaging a
dark cab with a pale canvas tilt produces a number close to the terrain and
calls a highly visible lorry invisible.

A vehicle whose tones straddle the background is **more** legible than one
uniformly slightly off it, and the mean inverts that. The test now counts the
fraction of pixels clearing a contrast threshold, which all five clear at
88-99%.

### 2. The single largest legibility win was a material break, not geometry

With one flat olive over the whole Sherman, the tank collapsed at 32-48 px
into an undifferentiated wedge and stopped reading as "hull with a turret".
Painting the turret group a step lighter — 1.36 times the hull's luminance,
still well below terrain — restored the read at every size, for the cost of
one palette entry. No amount of added geometry achieved this.

### 3. Competing light marks read as noise

The Firefly initially had two pale stowage boxes on the engine deck next to
its recognition star. At 32-48 px the three merged into one shapeless light
streak and none of them read. Moving the canvas roll onto the turret bustle
and darkening the remaining boxes gave the rear deck a single dominant light
mark, and also usefully bulked out the turret.

### 4. Regular polygons read as bugs, not as camouflage

The Panzer IV's first camouflage patches were regular hexagons and heptagons.
At close range they read unmistakably as a modelling error. Jittering both
radius and angular spacing from a seeded generator fixed it; the seeding
matters because assets that change silently between builds cannot be reviewed.

### 5. A hard colour break at a single station reads as an error

The Typhoon's rear fuselage was initially Ocean Grey against a Dark Green
forward fuselage. Both are correct Day Fighter Scheme colours, but the real
scheme is a disruptive pattern across the whole upper surface; half of it,
applied as a clean break at one fuselage station, looked like two aircraft
spliced together.

## Proposals

Not decisions. Each would need its own record if adopted.

1. **Verify the Bevy orientation.** Everything about the axis convention is
   measured on the Blender side and documented on the Bevy side. The Bevy half
   is unconfirmed until something loads a `.glb` and drives it forwards. This
   is the highest-value open item.

2. **Re-render sprites once a real game camera exists.** The 50 degree pitch
   is a guess. It is a build flag, so this is cheap, but the sprites shipped
   today encode a number nobody has looked through yet.

3. **Consider a depth or normal pass for the sprites.** Colour and alpha only
   means sprites cannot be lit dynamically or intersect terrain correctly.
   Roughly doubles atlas size; only worth it if sprites become the primary
   representation.

4. **Revisit the Jeep if the camera ever sits at the bottom of the range.** It
   is deliberately not upscaled and is the one asset genuinely close to its
   legibility floor. If it proves unusable, the fix is a gameplay one — a
   selection marker or unit icon — rather than inflating the model and
   breaking the shared ground scale.

5. **Add a destroyed or damaged state.** Wargames need to show losses and
   there is currently no way to. A burnt-out variant is mostly a palette
   exercise given the existing geometry.

6. **Consider a turret as a separate glTF node** if turret traverse is ever
   wanted. Currently everything is joined into one mesh for cheap spawning,
   which is right for sprites and limiting for live geometry.
