# ADR-006: Vehicles export as a small node hierarchy, not a single mesh

**Date:** 2026-09-23

## Context

[ADR-005](ADR-005-ship-both-models-and-sprite-atlases.md) and FDR-001 recorded
that every vehicle was joined into one object and exported as a single glTF
mesh in a single node. The reasoning was sound as far as it went: Bevy spawns
an entity per glTF node, a wargame may want hundreds of vehicles on screen,
and one node per vehicle keeps that cheap.

It also made turret traverse impossible, which was noticed the moment someone
asked why the Firefly's counterweight did not move with its turret. The
counterweight exists to balance the 17-pounder; it is bolted to the turret and
has to swing with it. Welded to the hull it is nonsense.

There is no cheaper fix. A turret can only rotate independently if it is a
separate node, so no amount of repositioning geometry inside one mesh helps.

## Decision

A vehicle is described as a small number of named **groups**, each of which
becomes one joined mesh and one glTF node. A group declares the point it
rotates about and the group it hangs from.

The Firefly is `hull` plus `turret`. Everything else in the set is a single
`hull` group and exports exactly as it did before.

**Pivots are baked out of the geometry and into the node.** The build
subtracts a group's pivot from its vertices and puts it back as the node's
translation, so the turret's local origin is its own turret ring and the
engine traverses it by rotating that node with no offset to look up.

The node count stays deliberately tiny: two for a tank, one for everything
else. This is not a general rigging system, and a joint per hatch would give
back exactly the entity-count benefit the original decision was protecting.

## Consequences

Turrets traverse. The Panzer IV gains the same treatment when it is reworked,
and an elevating gun would be a third node if that is ever wanted.

Bevy still spawns one entity for most vehicles and two for a tank, which is
a negligible change from the original position.

The cost is paid in the measurement code, and it is a real cost. Every check
that treats a vehicle's geometry as a single rigid lump had to learn about the
hierarchy:

- The export validator previously **rejected any object carrying a
  transform**, precisely because the glb reader ignored node transforms. It
  now permits translations, and forbids rotations and scales. Rotations would
  break the translation-only accumulation that every measurement depends on;
  scales would let a vehicle of the wrong size pass its dimension checks.
- `glb.scene_bounds` and `glb.bounds_for_material` now walk the scene graph
  and accumulate node translations. This mattered more than it looks: the
  mirror-detection marker is the Firefly's loader hatch, which lives in the
  turret group, so without the walk that test would have started measuring
  the hatch relative to the turret ring and quietly stopped detecting
  anything.
- Ground contact is measured across the whole assembly in world space. The
  old local-mesh measurement would have read the turret relative to its own
  ring and concluded the tank was floating two metres in the air.
- Camera framing spans children, or the turret and gun fall outside the shot.

The general lesson is worth stating plainly: introducing a transform anywhere
invalidates every piece of code that assumed there were none, and those
assumptions were spread across four modules and three tests.
