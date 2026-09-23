# ADR-007: +X is the vehicle's left (port) side

**Date:** 2026-09-23
**Supersedes:** the "Meaning" given for `+X` in ADR-002. ADR-002's axis mapping itself stands.

## Context

ADR-002 measured the Blender-to-glTF mapping and recorded it in a table whose
third column labelled `+X` as "right". The mapping was measured. The label was
not: it was inferred, and it is wrong.

The build frame faces `-Y` with `+Z` up, and Blender is right-handed. The
vehicle's right is therefore forward x up = (0,-1,0) x (0,0,1) = (-1,0,0),
which is `-X`. The glTF 2.0 specification, section 3.4, says the same for the
exported file: "glTF defines +Y as up, +Z as forward, and -X as right".

It was also confirmed by render rather than by arithmetic. An orthographic
camera on `+X` looking toward `-X`, set up by `tools/overlay_reference.py`,
shows every vehicle with its nose on the left of the image. Seeing a vehicle
with its nose to your left means you are looking at its left side.

The wrong label did real damage. The Firefly's commander's cupola and loader's
hatch were placed by it, so its turret roof was mirrored against both
reference drawings. `test_vehicle_is_not_mirrored`, written to catch exactly
that defect, used the same wrong convention and so passed.

## Decision

In the build frame, and in the exported glTF:

| Axis | Meaning |
|------|---------|
| `+X` | the vehicle's **left** (port) |
| `-X` | the vehicle's **right** (starboard) |

Every one-sided feature is placed by this, and the chirality test asserts it:
a part the registry names as `port` must lie entirely at `x > 0`.

## Consequences

- The Firefly's cupola moved to `-X` and its loader's hatch to `+X`. The
  registry already said the hatch is to port, which was right; only the
  coordinate it believed port to be was wrong.
- Object names follow the corrected convention: `_l` is built at `+X`, `_r`
  at `-X`. That touches the track runs, the Typhoon's wings, tailplanes,
  rockets and roundels. Nothing reads these names, but a wrong name repeats
  the error the next time someone reasons from it.
- Any vehicle with a side-specific detail, such as a steering wheel, a bow
  machine gun or a driver's visor, must place it by this record.
