"""Bedford OY 3-ton general service lorry, British, 1944.

The lorry is the easiest vehicle in the set to make legible and it is worth
saying why, because the reason generalises.

Every other British vehicle here is dark olive on a lighter field. The
Bedford carries a canvas tilt over its cargo bed, and canvas is *pale* --
pale enough to sit above the terrain in value where the tanks sit below it.
So the lorry is the one Allied vehicle that reads as a light object, and it
reads as one instantly, from any angle, at any size, with no help from
markings at all.

That gives the asset set a useful third value band: German vehicles light and
warm, British armour dark and cool, British soft-skin transport light and
neutral. A player can tell a supply column from an armoured one before
resolving a single vehicle's shape, which is exactly the kind of information
a wargame wants to give away cheaply.

The tilt is also the tallest thing in the ground set at 3 m, taller than
either tank, so it has a longer shadow and breaks a skyline. The silhouette
is therefore built around it: a tall pale arched box with a smaller darker
cab in front, which is a shape nothing else in the set resembles.
"""

from __future__ import annotations

import bpy

from ..core import assembly, markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

FRONT_Y = -3.075
REAR_Y = 3.075

CHASSIS_WIDTH = 2.00
CHASSIS_TOP_Z = 1.12
CHASSIS_FLOOR_Z = 0.62

BONNET_REAR_Y = -2.10
BONNET_TOP_Z = 1.78
CAB_REAR_Y = -1.20
CAB_ROOF_Z = 2.24
CAB_WIDTH = 2.10

BED_FRONT_Y = -1.14
TILT_WIDTH = 2.26
TILT_SHOULDER_Z = 1.85       # where the flat sides give way to the arch
TILT_RADIUS = 1.13           # half the tilt width, giving a true half-round top

WHEEL_RADIUS = 0.48
WHEEL_WIDTH = 0.22
FRONT_AXLE_Y = -2.05
REAR_AXLE_Y = 1.78
FRONT_WHEEL_X = 0.94
REAR_WHEEL_INNER_X = 0.74
REAR_WHEEL_OUTER_X = 0.98


def _chassis_profile() -> list[tuple[float, float]]:
    """The chassis rail and bed floor, running the full length under everything."""
    return [
        (FRONT_Y + 0.10, CHASSIS_FLOOR_Z),
        (FRONT_Y + 0.10, CHASSIS_TOP_Z),
        (REAR_Y, CHASSIS_TOP_Z),
        (REAR_Y, CHASSIS_FLOOR_Z),
    ]


def _bonnet_profile() -> list[tuple[float, float]]:
    """The engine cover, sloping up from the radiator to the windscreen."""
    return [
        (FRONT_Y, CHASSIS_TOP_Z),
        (FRONT_Y, BONNET_TOP_Z - 0.16),
        (FRONT_Y + 0.55, BONNET_TOP_Z),
        (BONNET_REAR_Y, BONNET_TOP_Z),
        (BONNET_REAR_Y, CHASSIS_TOP_Z),
    ]


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Bedford and return its painted parts, ready to be joined."""
    parts: list[bpy.types.Object] = []

    # --- wheels -------------------------------------------------------------
    # Twin rears, which is both correct for a 3-tonner and a useful cue: a
    # doubled dark patch at the back is visible from above and distinguishes
    # a lorry from a staff car at sizes where nothing else does.
    wheel_stations: list[tuple[str, float, float]] = [
        ("front_r", FRONT_WHEEL_X, FRONT_AXLE_Y),
        ("front_l", -FRONT_WHEEL_X, FRONT_AXLE_Y),
        ("rear_ri", REAR_WHEEL_INNER_X, REAR_AXLE_Y),
        ("rear_ro", REAR_WHEEL_OUTER_X, REAR_AXLE_Y),
        ("rear_li", -REAR_WHEEL_INNER_X, REAR_AXLE_Y),
        ("rear_lo", -REAR_WHEEL_OUTER_X, REAR_AXLE_Y),
    ]
    for name, x, y in wheel_stations:
        wheel = meshbuild.cylinder(
            f"wheel_{name}", WHEEL_RADIUS, WHEEL_WIDTH,
            center=(x, y, WHEEL_RADIUS), axis="X", segments=14,
        )
        meshbuild.shade_smooth(wheel)
        parts.append(assign(wheel, palette.RUBBER))

    # --- chassis and cab ----------------------------------------------------
    chassis = meshbuild.extrude_profile("chassis", _chassis_profile(), CHASSIS_WIDTH)
    meshbuild.bevel(chassis, width=0.03, segments=2)
    parts.append(assign(chassis, palette.BRITISH_OLIVE_DUSTY))

    bonnet = meshbuild.extrude_profile("bonnet", _bonnet_profile(), 1.72)
    meshbuild.bevel(bonnet, width=0.04, segments=2)
    parts.append(assign(bonnet, palette.BRITISH_OLIVE))

    radiator = meshbuild.box("radiator", (1.30, 0.10, 0.54), (0.0, FRONT_Y - 0.02, 1.38))
    parts.append(assign(radiator, palette.MARKING_BLACK))

    cab = meshbuild.box(
        "cab",
        (CAB_WIDTH, BONNET_REAR_Y - CAB_REAR_Y, CAB_ROOF_Z - CHASSIS_TOP_Z),
        (0.0, (BONNET_REAR_Y + CAB_REAR_Y) / 2.0, (CAB_ROOF_Z + CHASSIS_TOP_Z) / 2.0),
    )
    meshbuild.bevel(cab, width=0.045, segments=2)
    parts.append(assign(cab, palette.BRITISH_OLIVE))

    windscreen = meshbuild.box(
        "windscreen", (CAB_WIDTH - 0.24, 0.07, 0.52), (0.0, BONNET_REAR_Y - 0.02, CAB_ROOF_Z - 0.34)
    )
    parts.append(assign(windscreen, palette.GLASS))

    for index, x in enumerate((-1.0, 1.0)):
        mudguard = meshbuild.box(
            f"mudguard_{index}", (0.36, 1.20, 0.14), (x * 0.96, FRONT_AXLE_Y, WHEEL_RADIUS + 0.42)
        )
        meshbuild.bevel(mudguard, width=0.03, segments=2)
        parts.append(assign(mudguard, palette.BRITISH_OLIVE))

        headlamp = meshbuild.cylinder(
            f"headlamp_{index}", 0.13, 0.07,
            center=(x * 0.80, FRONT_Y - 0.02, 1.34), axis="Y", segments=10,
        )
        meshbuild.shade_smooth(headlamp)
        parts.append(assign(headlamp, palette.GLASS))

    # --- cargo bed and tilt -------------------------------------------------
    bed_length = REAR_Y - BED_FRONT_Y
    bed_center_y = (REAR_Y + BED_FRONT_Y) / 2.0

    # The tilt is a flat-sided box with a true half-round top, which is what a
    # canvas cover stretched over hoops actually is. The half cylinder is
    # buried to its axis in the box below it, so only the arch shows.
    tilt_body = meshbuild.box(
        "tilt_body",
        (TILT_WIDTH, bed_length, TILT_SHOULDER_Z - CHASSIS_TOP_Z),
        (0.0, bed_center_y, (TILT_SHOULDER_Z + CHASSIS_TOP_Z) / 2.0),
    )
    parts.append(assign(tilt_body, palette.BRITISH_CANVAS))

    tilt_arch = meshbuild.cylinder(
        "tilt_arch", TILT_RADIUS, bed_length,
        center=(0.0, bed_center_y, TILT_SHOULDER_Z), axis="Y", segments=20,
    )
    meshbuild.shade_smooth(tilt_arch, angle=50.0)
    parts.append(assign(tilt_arch, palette.BRITISH_CANVAS))

    # Hoop ribs, as shallow raised bands. They do nothing at 32 px and a great
    # deal at 96, where an unbroken canvas arch otherwise looks like moulded
    # plastic rather than fabric over a frame.
    for index in range(4):
        offset = BED_FRONT_Y + bed_length * (index + 0.6) / 4.4
        rib = meshbuild.cylinder(
            f"tilt_rib_{index}", TILT_RADIUS + 0.035, 0.07,
            center=(0.0, offset, TILT_SHOULDER_Z), axis="Y", segments=20,
        )
        meshbuild.shade_smooth(rib, angle=50.0)
        parts.append(assign(rib, palette.BRITISH_CANVAS))

    tailgate = meshbuild.box(
        "tailgate", (TILT_WIDTH - 0.10, 0.10, 0.62), (0.0, REAR_Y - 0.05, CHASSIS_TOP_Z + 0.30)
    )
    meshbuild.bevel(tailgate, width=0.03, segments=2)
    parts.append(assign(tailgate, palette.BRITISH_OLIVE))

    # The dark rear opening under the tilt, which reads as depth from behind
    # and keeps the tail from being a flat pale slab.
    rear_shadow = meshbuild.box(
        "rear_opening", (TILT_WIDTH - 0.24, 0.06, 0.78), (0.0, REAR_Y - 0.12, CHASSIS_TOP_Z + 1.02)
    )
    parts.append(assign(rear_shadow, palette.MARKING_BLACK))

    # The recognition star goes on the cab roof: the only flat horizontal
    # British-olive surface the game camera reliably sees on this vehicle,
    # and it would be invisible on the pale tilt.
    star = markings.star("star", 0.52, CAB_ROOF_Z, center=(0.0, -1.66))
    parts.append(assign(star, palette.MARKING_WHITE))

    # One rigid body: nothing on this vehicle moves independently.
    return assembly.single(parts)
