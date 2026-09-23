"""Willys MB Jeep, British and Commonwealth service, 1944.

This is the hardest asset in the set, and it is worth being explicit about
why. The Jeep is 3.3 m long against the Firefly's 7.9 m, so on a shared
ground scale it gets less than half the pixels, and at the bottom of the
supported range that is a shape about sixteen pixels long. There is no amount
of modelling detail that survives that. Only three things do: the overall
proportion, the value against the terrain, and the holes.

So the design leans on all three.

**Proportion** is left true. A Jeep that reads as small *is correct*; the
temptation to scale it up for legibility is refused, because every vehicle
shares one ground scale and inflating one of them breaks the relationship
between all of them. A player who cannot quite make out the Jeep is having
the right experience.

**Value** does the identifying. The body is the same olive as the rest of the
British vehicles, which keeps it a dark object on a light field.

**The holes** are the real trick. An open-topped vehicle seen from a high
camera shows its interior, and an interior in shadow is much darker than any
painted surface. That dark rectangle in the middle of a small pale-edged
shape is the single most distinctive thing about a Jeep from above, so the
crew compartment is modelled as a genuine open tub with a dark floor rather
than as a closed box. It costs about two hundred triangles and it is the
difference between "a jeep" and "a smudge".

The windscreen is modelled **up** rather than folded flat. Folded is arguably
the more common field configuration, but raised gives a vertical panel that
catches the sun and adds a third of the vehicle's height, and both of those
are legibility the asset cannot otherwise afford.
"""

from __future__ import annotations

import bpy

from ..core import assembly, markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

BODY_FRONT_Y = -1.58
BODY_REAR_Y = 1.48
BODY_WIDTH = 1.35
BONNET_Z = 0.86              # top of the bonnet, ahead of the cowl
FLOOR_Z = 0.74               # the crew compartment floor
SIDE_TOP_Z = 1.04            # top of the body sides
COWL_Y = -0.26               # where the bonnet ends and the cockpit begins

WHEEL_RADIUS = 0.33
WHEEL_WIDTH = 0.20
WHEEL_X = 0.67
WHEEL_Y = (-1.00, 0.95)

WINDSCREEN_Y = -0.30
WINDSCREEN_TOP_Z = 1.62

SPARE_Y = 1.60
SPARE_Z = 0.96


def _lower_body_profile() -> list[tuple[float, float]]:
    """Bonnet ahead of the cowl, open floor behind it.

    The step down at :data:`COWL_Y` is what creates the open tub. Everything
    forward of it is solid to the bonnet line; everything behind it stops at
    the floor, and the side walls are added separately on top.
    """
    return [
        (BODY_FRONT_Y, 0.34),
        (BODY_FRONT_Y, BONNET_Z),
        (COWL_Y, BONNET_Z),
        (COWL_Y, FLOOR_Z),
        (BODY_REAR_Y, FLOOR_Z),
        (BODY_REAR_Y, 0.34),
    ]


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Jeep and return its painted parts, ready to be joined."""
    parts: list[bpy.types.Object] = []

    # --- wheels -------------------------------------------------------------
    for index, y in enumerate(WHEEL_Y):
        for side, sign in (("r", 1.0), ("l", -1.0)):
            wheel = meshbuild.cylinder(
                f"wheel_{side}{index}",
                WHEEL_RADIUS,
                WHEEL_WIDTH,
                center=(sign * WHEEL_X, y, WHEEL_RADIUS),
                axis="X",
                segments=14,
            )
            meshbuild.shade_smooth(wheel)
            parts.append(assign(wheel, palette.RUBBER))

    # --- body ---------------------------------------------------------------
    body = meshbuild.extrude_profile("body", _lower_body_profile(), BODY_WIDTH)
    meshbuild.bevel(body, width=0.035, segments=2)
    parts.append(assign(body, palette.BRITISH_OLIVE))

    # The floor of the open tub, painted dark. This is the "hole" the module
    # docstring is about: from a high camera it is the vehicle's most
    # distinctive feature, and it only works because it is genuinely darker
    # than the painted bodywork rather than merely shaded.
    tub_floor = meshbuild.box(
        "tub_floor",
        (BODY_WIDTH - 0.22, BODY_REAR_Y - COWL_Y - 0.14, 0.05),
        (0.0, (COWL_Y + BODY_REAR_Y) / 2.0, FLOOR_Z + 0.015),
    )
    parts.append(assign(tub_floor, palette.MARKING_BLACK))

    # Side and rear walls around the tub.
    wall_length = BODY_REAR_Y - COWL_Y
    wall_height = SIDE_TOP_Z - FLOOR_Z
    for side, sign in (("r", 1.0), ("l", -1.0)):
        wall = meshbuild.box(
            f"side_{side}",
            (0.11, wall_length, wall_height),
            (sign * (BODY_WIDTH / 2.0 - 0.055), (COWL_Y + BODY_REAR_Y) / 2.0, FLOOR_Z + wall_height / 2.0),
        )
        meshbuild.bevel(wall, width=0.025, segments=2)
        parts.append(assign(wall, palette.BRITISH_OLIVE))

    rear_wall = meshbuild.box(
        "rear_wall",
        (BODY_WIDTH, 0.12, wall_height),
        (0.0, BODY_REAR_Y - 0.06, FLOOR_Z + wall_height / 2.0),
    )
    meshbuild.bevel(rear_wall, width=0.025, segments=2)
    parts.append(assign(rear_wall, palette.BRITISH_OLIVE))

    # --- front end ----------------------------------------------------------
    # The seven-slot grille is far below the resolution limit, so the whole
    # radiator face is simply a dark plate. At distance that is what a grille
    # looks like anyway, and it usefully darkens the nose.
    grille = meshbuild.box(
        "grille", (BODY_WIDTH - 0.12, 0.07, 0.42), (0.0, BODY_FRONT_Y - 0.03, 0.60)
    )
    parts.append(assign(grille, palette.MARKING_BLACK))

    for index, x in enumerate((-1.0, 1.0)):
        headlamp = meshbuild.cylinder(
            f"headlamp_{index}", 0.10, 0.06,
            center=(x * 0.40, BODY_FRONT_Y - 0.03, 0.74), axis="Y", segments=10,
        )
        meshbuild.shade_smooth(headlamp)
        parts.append(assign(headlamp, palette.GLASS))

    # --- cockpit ------------------------------------------------------------
    screen_height = WINDSCREEN_TOP_Z - BONNET_Z
    frame = meshbuild.box(
        "windscreen_frame",
        (BODY_WIDTH - 0.14, 0.07, screen_height),
        (0.0, WINDSCREEN_Y, BONNET_Z + screen_height / 2.0),
    )
    meshbuild.bevel(frame, width=0.02, segments=2)
    parts.append(assign(frame, palette.BRITISH_OLIVE))

    glass = meshbuild.box(
        "windscreen_glass",
        (BODY_WIDTH - 0.28, 0.04, screen_height - 0.14),
        (0.0, WINDSCREEN_Y, BONNET_Z + screen_height / 2.0 + 0.02),
    )
    parts.append(assign(glass, palette.GLASS))

    for index, x in enumerate((-0.32, 0.32)):
        seat = meshbuild.box(
            f"seat_{index}", (0.44, 0.16, 0.34), (x, 0.42, FLOOR_Z + 0.17)
        )
        meshbuild.bevel(seat, width=0.03, segments=2)
        parts.append(assign(seat, palette.BRITISH_OLIVE_DARK))

    # --- stowage ------------------------------------------------------------
    # The rear-mounted spare wheel is a real silhouette feature: it breaks the
    # flat tail and is instantly recognisable in a side view.
    spare = meshbuild.cylinder(
        "spare_wheel", WHEEL_RADIUS - 0.02, 0.16,
        center=(0.0, SPARE_Y, SPARE_Z), axis="Y", segments=14,
    )
    meshbuild.shade_smooth(spare)
    parts.append(assign(spare, palette.RUBBER))

    jerrycan = meshbuild.box("jerrycan", (0.20, 0.40, 0.46), (0.46, SPARE_Y - 0.10, 0.60))
    meshbuild.bevel(jerrycan, width=0.025, segments=2)
    parts.append(assign(jerrycan, palette.BRITISH_OLIVE_DUSTY))

    # A small star on the bonnet. Undersized relative to the tank's, because
    # the bonnet is small and a correctly proportioned marking here would
    # cover most of the front of the vehicle and read as a white Jeep.
    star = markings.star("star", 0.34, BONNET_Z, center=(0.0, -0.95))
    parts.append(assign(star, palette.MARKING_WHITE))

    # One rigid body: nothing on this vehicle moves independently.
    return assembly.single(parts)
