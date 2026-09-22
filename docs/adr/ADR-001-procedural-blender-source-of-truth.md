# ADR-001: Procedural Blender Python is the source of truth for vehicle assets

**Date:** 2026-09-22

## Context

The project needs 3D vehicle assets. The conventional approach is to model them
by hand in a DCC tool and commit the binary result, with the `.blend` file as
the master and an exported `.glb` as the product.

That approach has a specific cost in a repository worked on by an agent and a
single developer. A binary master cannot be diffed, reviewed, or changed
programmatically. "Make every British vehicle a little darker" becomes an
afternoon of manual work in five files rather than one edit to one constant.
Worse, there is no way to tell from a commit what actually changed.

The assets also have an unusually tight relationship with a small number of
numeric decisions: a shared palette, a shared light rig, a shared ground scale,
one barrel-diameter exaggeration factor. Those want to live in code.

## Decision

The source of truth for every vehicle is a Python module under
`assets/src/wgame_assets/vehicles/`, executed by Blender in background mode.
No `.blend` file is committed and no mesh is ever edited by hand.

The build is a single command with independent stages:

```
blender -b -P assets/src/build.py -- --vehicles all --stages gltf,sprites,previews
```

Outputs (`.glb`, sprite sheets, manifests, preview renders) are committed as
build products, because they are the deliverable and because the tests run
against them without needing Blender.

## Consequences

Every art decision is reviewable as a diff and changeable as an edit. A palette
change propagates to all five vehicles and their sprites in one build. Shared
structure genuinely is shared: the Sherman and the Panzer IV use the same track
and road wheel code with different parameters.

Dimensions become checkable. Because the geometry is generated from named
constants, the exported bounding box can be asserted against published figures,
and it is — the build refuses to export a vehicle whose size has drifted.

The cost is a ceiling on organic detail. Procedural code is good at boxes,
extruded profiles and bodies of revolution and bad at a hand-sculpted cast
turret or a draped tarpaulin. That ceiling is acceptable here only because the
target display size is 24-96 pixels; for a project needing close-up hero assets
this decision would be wrong.

The second cost is that the toolchain is now a dependency of the art. Blender's
Python API changes between versions, and a future Blender may break the build.
The API surface used is small and deliberately conservative, and the validation
in the export stage means a break is loud rather than silent.
