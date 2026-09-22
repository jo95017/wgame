# Changelog

## 2026-09-22

### Added

- Procedural vehicle asset pipeline, built by Blender from Python source under
  `assets/src/`. Three independent stages: `gltf`, `sprites`, `previews`.
- Five vehicles: Sherman Firefly VC, Willys MB Jeep, Bedford OY 3-ton lorry,
  Panzer IV Ausf. H, and a rocket-armed Hawker Typhoon Mk IB.
- Each vehicle ships as a single-mesh `.glb` and as a 16-heading orthographic
  sprite atlas with a JSON manifest carrying scale, pivot and sun metadata.
- A palette module encoding the art direction as checkable data, including the
  terrain colours the vehicles must be legible against.
- Export-time validation: orientation, bounding box against published
  dimensions, triangle budget, and a refusal to export anything carrying a node
  transform.
- `tools/legibility_sheet.py`, which magnifies the distance renders over
  terrain colours so an art change can actually be judged.
- 126 tests, run without Blender against the committed build products. They
  cover glTF structure, scale, budgets, material rules, atlas manifests, and
  whether each vehicle still stands out from terrain at 32 pixels.
- ADR-001 to ADR-005 and FDR-001 recording the decisions behind all of it.

### Notes

- The Blender-to-glTF axis mapping was measured rather than assumed. Blender
  `-Y` maps to glTF `+Z`, so vehicles are built nose along `-Y`.
- The Bevy-side orientation is documented from Bevy 0.19.1's documentation and
  has **not** been verified by running Bevy; there is no Bevy project here yet.
- The Jeep's recorded height was corrected from 1.40 m to 1.62 m: 1.40 was the
  figure for a folded windscreen, and the modelled configuration has it raised.
- The Typhoon's recorded height is the measured airborne bounding box, not the
  4.67 m quoted for it sitting on its tailwheel.

## 2026-09-22T20:45:12Z
- Project scaffold created by prepdir.
