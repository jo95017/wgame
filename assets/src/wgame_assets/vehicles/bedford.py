"""Bedford QLD 3-ton 4x4 general service lorry, British, 1944.

The QL is a forward-control lorry: the driver sits over the engine in a short
flat-fronted cab, with no bonnet ahead of it, and that blunt cab-over front
is the thing that makes it a QL rather than any other three-tonner. An
earlier version of this asset was an OY, the bonneted 4x2, and read as a
generic lorry.

Its other characteristics, and the model is built around them:

1. **A short, tall cab** that stops well short of the body behind it, with a
   gap between the two where the spare wheel stands upright.
2. **A square tilt.** Flat sides and a flat roof with only small rounded
   corners, over a body exactly as wide. Not a half-round arch.
3. **Single large wheels all round**, 4x4, the front pair under the cab and
   close under their arches.
4. **The roof hatch.** A ring on the cab roof over the passenger's seat,
   on the left: the observation hatch. It is the one one-sided feature big
   enough to see, so it doubles as the mirror check.

The canvas tilt is a pale khaki-green, distinctly a different green from the
paint. It is still the tallest and lightest mass in the British set, so the
lorry reads as a light object where the tanks read as dark ones: a supply
column can be told from an armoured one before any vehicle's shape resolves.

No recognition star. Soft-skins carried their stars on their sides, too small
to read here, and the aerial star on a cab roof was never right for this
vehicle.

Dimensions are measured from reference/bedfordfourview.jpg at 81.0 px/m,
which makes its side view the published 5.99 m long and its plan view 2.30 m
wide against a published 2.26.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

FRONT_Y = -2.995
REAR_Y = 2.995

# --- running gear -----------------------------------------------------------

WHEEL_RADIUS = 0.50
WHEEL_WIDTH = 0.28
WHEEL_X = 0.86
FRONT_AXLE_Y = -2.00
REAR_AXLE_Y = 1.65           # a 3.65 m wheelbase

FRAME_WIDTH = 0.95
FRAME_BOTTOM_Z = 0.62
FRAME_TOP_Z = 1.02

# --- cab --------------------------------------------------------------------

CAB_WIDTH = 1.73
CAB_REAR_Y = -1.39
CAB_ROOF_Z = 2.59
CAB_BOTTOM_Z = 0.95

# The wheel arch cut into the cab side. Its edge stands about 0.17 m above
# the tyre, under a fifth of the wheel's diameter, with a 0.15 m mudguard lip
# above that to 1.32 m: the drawing has both lines. An earlier version put
# the opening at 1.40 m, reading the lip's line as the opening's, and left
# half a wheel of empty space over the tyre.
#
# A shallow arc, centred below the cab floor so that its sides still clear
# the tyre where they meet the bottom edge of the cab.
ARCH_CENTER = (FRONT_AXLE_Y, 0.62)
ARCH_RADIUS = 0.55
MUDGUARD_DEPTH = 0.15

GRILLE_WIDTH = 0.74
MUDGUARD_X = 0.90
MUDGUARD_WIDTH = 0.40

# The observation hatch ring on the cab roof, to port (+X). In the plan view
# its inner edge just reaches the centre line.
HATCH_CENTER = (0.38, -1.85)
HATCH_RADIUS = 0.33

# --- body and tilt ----------------------------------------------------------

BODY_WIDTH = 2.26
BODY_FRONT_Y = -0.93
BODY_REAR_Y = 2.90
BODY_FLOOR_Z = 1.02
BODY_TOP_Z = 1.87
TILT_ROOF_Z = 2.99

# Standing upright between cab and body, on the starboard side, with its
# axle fore and aft. The tool locker sits beside it to port.
SPARE_WHEEL_CENTER = (-0.52, -1.14, 1.55)


def _cab_profile() -> list[tuple[float, float]]:
    """The cab's side outline, including the arch over the front wheel.

    Read from the bottom of the nose: up the flat front, back over the rounded
    top of the grille cowl to the near-upright windscreen, over the roof, down
    the back of the cab, then forward along its bottom edge and up and over
    the wheel arch.
    """
    arch = _wheel_well_profile()
    return [
        (-2.78, 0.85),
        (-2.85, 1.00),
        (-2.85, 1.60),
        (-2.66, 1.90),
        (-2.50, 1.95),
        (-2.45, 2.42),
        (-2.35, 2.55),
        (-2.20, CAB_ROOF_Z),
        (-1.50, CAB_ROOF_Z),
        (CAB_REAR_Y, 2.50),
        (CAB_REAR_Y, CAB_BOTTOM_Z),
        *arch,
    ]


def _mudguard_profile() -> list[tuple[float, float]]:
    """A curved mudguard over the front wheel, following the cab's arch."""
    outer = meshbuild.arc_points(ARCH_CENTER, ARCH_RADIUS + MUDGUARD_DEPTH, 25.0, 155.0, segments=10)
    inner = meshbuild.arc_points(ARCH_CENTER, ARCH_RADIUS, 155.0, 25.0, segments=10)
    return [*outer, *inner]


def _wheel_well_profile() -> list[tuple[float, float]]:
    """The arch opening itself, closed along the cab's bottom edge."""
    start = math.degrees(math.asin((CAB_BOTTOM_Z - ARCH_CENTER[1]) / ARCH_RADIUS))
    return meshbuild.arc_points(ARCH_CENTER, ARCH_RADIUS, start, 180.0 - start, segments=10)


def _running_gear() -> list[bpy.types.Object]:
    """Four single wheels and the chassis frame."""
    parts: list[bpy.types.Object] = []

    for axle, y in (("front", FRONT_AXLE_Y), ("rear", REAR_AXLE_Y)):
        for side, sign in (("l", 1.0), ("r", -1.0)):
            wheel = meshbuild.cylinder(
                f"wheel_{axle}_{side}", WHEEL_RADIUS, WHEEL_WIDTH,
                center=(sign * WHEEL_X, y, WHEEL_RADIUS), axis="X", segments=16,
            )
            meshbuild.shade_smooth(wheel)
            parts.append(assign(wheel, palette.RUBBER))

    frame = meshbuild.box(
        "frame",
        (FRAME_WIDTH, BODY_REAR_Y - (FRONT_Y + 0.25), FRAME_TOP_Z - FRAME_BOTTOM_Z),
        (0.0, (BODY_REAR_Y + FRONT_Y + 0.25) / 2.0, (FRAME_TOP_Z + FRAME_BOTTOM_Z) / 2.0),
    )
    parts.append(assign(frame, palette.BRITISH_OLIVE_DUSTY))

    bumper = meshbuild.box("bumper", (1.90, 0.12, 0.16), (0.0, -2.86, 0.76))
    meshbuild.bevel(bumper, width=0.02, segments=2)
    parts.append(assign(bumper, palette.BRITISH_OLIVE))

    return parts


def _cab() -> list[bpy.types.Object]:
    """Cab, grille, glazing, mudguards, lamps and the roof hatch."""
    parts: list[bpy.types.Object] = []

    cab = meshbuild.extrude_profile("cab", _cab_profile(), CAB_WIDTH)
    meshbuild.bevel(cab, width=0.05, segments=2)
    parts.append(assign(cab, palette.BRITISH_OLIVE))

    grille = meshbuild.box("grille", (GRILLE_WIDTH, 0.04, 0.60), (0.0, -2.87, 1.30))
    parts.append(assign(grille, palette.MARKING_BLACK))

    windscreen = meshbuild.box("windscreen", (1.40, 0.04, 0.42), (0.0, -2.49, 2.17))
    parts.append(assign(windscreen, palette.GLASS))

    for side, sign in (("l", 1.0), ("r", -1.0)):
        window = meshbuild.box(
            f"side_window_{side}", (0.04, 0.80, 0.42), (sign * CAB_WIDTH / 2.0, -1.98, 2.16)
        )
        parts.append(assign(window, palette.GLASS))

        mudguard = meshbuild.extrude_profile(
            f"mudguard_{side}", _mudguard_profile(), MUDGUARD_WIDTH, x_center=sign * MUDGUARD_X
        )
        meshbuild.shade_smooth(mudguard, angle=30.0)
        parts.append(assign(mudguard, palette.BRITISH_OLIVE))

        # The inner wall of the wheel well, just inboard of the tyre, under
        # the mudguard's inner edge. The arch is cut through the whole cab,
        # so without it the gap over the tyre looked straight through the
        # vehicle from any angle.
        well_wall_x = MUDGUARD_X - MUDGUARD_WIDTH / 2.0 - 0.02
        well = meshbuild.extrude_profile(
            f"wheel_well_{side}", _wheel_well_profile(), 0.04, x_center=sign * well_wall_x
        )
        parts.append(assign(well, palette.BRITISH_OLIVE))

        headlamp = meshbuild.cylinder(
            f"headlamp_{side}", 0.12, 0.10,
            center=(sign * 0.93, -2.62, 0.97), axis="Y", segments=10,
        )
        meshbuild.shade_smooth(headlamp)
        parts.append(assign(headlamp, palette.GLASS))

    # The one part painted in the dark olive, so the mirror test can find it.
    hatch = meshbuild.cylinder(
        "roof_hatch", HATCH_RADIUS, 0.10,
        center=(HATCH_CENTER[0], HATCH_CENTER[1], CAB_ROOF_Z + 0.05), axis="Z", segments=16,
    )
    meshbuild.shade_smooth(hatch, angle=50.0)
    parts.append(assign(hatch, palette.BRITISH_OLIVE_DARK))

    return parts


def _between_cab_and_body() -> list[bpy.types.Object]:
    """The upright spare wheel and the tool locker beside it."""
    parts: list[bpy.types.Object] = []

    spare = meshbuild.cylinder(
        "spare_wheel", WHEEL_RADIUS, 0.26, center=SPARE_WHEEL_CENTER, axis="Y", segments=16
    )
    meshbuild.shade_smooth(spare)
    parts.append(assign(spare, palette.RUBBER))

    locker = meshbuild.box("tool_locker", (0.85, 0.26, 0.62), (0.45, -1.14, 1.34))
    meshbuild.bevel(locker, width=0.02, segments=2)
    parts.append(assign(locker, palette.BRITISH_OLIVE))

    return parts


def _body() -> list[bpy.types.Object]:
    """The cargo body, the square tilt over it, and the open back."""
    parts: list[bpy.types.Object] = []
    length = BODY_REAR_Y - BODY_FRONT_Y
    centre_y = (BODY_FRONT_Y + BODY_REAR_Y) / 2.0

    body = meshbuild.box(
        "body",
        (BODY_WIDTH, length, BODY_TOP_Z - BODY_FLOOR_Z),
        (0.0, centre_y, (BODY_TOP_Z + BODY_FLOOR_Z) / 2.0),
    )
    meshbuild.bevel(body, width=0.03, segments=2)
    parts.append(assign(body, palette.BRITISH_OLIVE))

    # Square in section: flat sides and roof, with only a small radius where
    # they meet. The first model gave it a half-round top, which is a
    # different kind of cover.
    tilt = meshbuild.box(
        "tilt",
        (BODY_WIDTH, length, TILT_ROOF_Z - BODY_TOP_Z),
        (0.0, centre_y, (TILT_ROOF_Z + BODY_TOP_Z) / 2.0),
    )
    meshbuild.bevel(tilt, width=0.14, segments=3)
    parts.append(assign(tilt, palette.BRITISH_TILT_GREEN))

    # The dark opening under the rolled rear flap, which reads as depth from
    # behind and keeps the tail from being a flat pale slab.
    opening = meshbuild.box(
        "rear_opening", (BODY_WIDTH - 0.30, 0.04, 0.70), (0.0, BODY_REAR_Y + 0.01, BODY_TOP_Z + 0.40)
    )
    parts.append(assign(opening, palette.MARKING_BLACK))

    return parts


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Bedford as one rigid body: nothing on it moves independently."""
    return assembly.single(
        [*_running_gear(), *_cab(), *_between_cab_and_body(), *_body()]
    )
