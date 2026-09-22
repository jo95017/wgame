# ADR-004: Factions separate from the terrain in opposite luminance directions

**Date:** 2026-09-22

## Context

The brief asked for colours that "pop enough that they can be seen clearly"
while still looking realistic rather than cartoonish. Those pull against each
other. Authentic WW2 vehicle paint was specifically designed **not** to be
seen: olive drab photographed in daylight is close to neutral, and a neutral
vehicle on a neutral field is invisible. Faithful colours would fail the brief.

The obvious escape is to invent brighter colours, team-colour the factions, or
add outlines. All of those read as cartoonish, which the brief ruled out.

There is a third option, and it comes out of the history. British SCC15 olive
drab really is darker and cooler than sunlit summer pasture. German dunkelgelb
really is lighter and warmer than it. The two factions already sit on opposite
sides of the ground they fought over.

## Decision

Exaggerate that, rather than invent anything.

- **Allied armour is pushed down in luminance and rotated cool.** It reads as a
  dark, deliberate object on a bright field.
- **German armour is pushed up in luminance and rotated warm.** It reads as a
  light object on the same field.
- **Terrain sits between them**, and is recorded in the palette as a reference
  so the relationship is checkable rather than a matter of opinion.

Saturation is raised until the vehicles read, and no further. Hues are never
invented: every swatch is recognisably the historical colour.

Two supporting rules follow:

- **Within a vehicle, a value step separates major masses.** The Sherman's
  turret is painted a step lighter than its hull, because with one flat olive
  over everything a tank at 32 px collapses into an undifferentiated wedge and
  stops reading as a tank at all.
- **Camouflage is deliberately weakened.** A faithful late-war German ambush
  scheme shatters a 32 px vehicle into unrelated fragments. The camo swatches
  are held close in value to the base colour, so they work close up and do
  nothing at distance.

## Consequences

A player can tell a German tank from a British one without resolving either
one's shape, at any size, against grass or bare earth. That is a large amount
of gameplay information delivered by a colour choice rather than by a UI
element.

The set gained a useful third band by accident: the Bedford's pale canvas tilt
makes it the one British vehicle that is *lighter* than the terrain, so soft
transport reads differently from armour of the same nationality.

The rules are enforced by tests, both on the palette constants and on the
rendered sprite pixels, so they cannot be broken by one well-meant "that green
looks a bit dark" adjustment.

The cost is that the terrain colours are now load-bearing. If the game's ground
palette changes significantly, the reference constants must change with it and
the tests will fail until the vehicle colours are re-tuned. That is the
intended behaviour, but it is coupling that did not previously exist.
