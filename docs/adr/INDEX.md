# Architecture Decision Records

Cross-cutting decisions about how this project is built, and why. Each record
is settled: superseded by a later record rather than rewritten.

For what a feature *does today*, see [the FDR index](../fdr/INDEX.md).

| # | Decision | Date |
|---|----------|------|
| [ADR-001](ADR-001-procedural-blender-source-of-truth.md) | Procedural Blender Python is the source of truth for vehicle assets | 2026-09-22 |
| [ADR-002](ADR-002-build-frame-and-axis-convention.md) | Vehicles are built nose along Blender -Y, so they export facing glTF +Z | 2026-09-22 |
| [ADR-003](ADR-003-flat-pbr-materials-no-textures.md) | Flat PBR materials only, with no textures, UVs or vertex colours (superseded by ADR-008) | 2026-09-22 |
| [ADR-004](ADR-004-faction-separation-by-luminance-direction.md) | Factions separate from the terrain in opposite luminance directions | 2026-09-22 |
| [ADR-005](ADR-005-ship-both-models-and-sprite-atlases.md) | Ship both glTF models and pre-rendered sprite atlases | 2026-09-22 |
| [ADR-006](ADR-006-vehicles-export-as-a-node-hierarchy.md) | Vehicles export as a small node hierarchy, not a single mesh | 2026-09-23 |
| [ADR-007](ADR-007-plus-x-is-port.md) | +X is the vehicle's left (port) side; corrects ADR-002's label | 2026-09-23 |
| [ADR-008](ADR-008-vertex-colour-weathering-and-shared-textures.md) | Weathering in vertex colours, over a few shared textures; supersedes ADR-003 | 2026-12-22 |
