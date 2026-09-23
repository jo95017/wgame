"""Willys MB Jeep, British and Commonwealth service, 1944.

This is the hardest asset in the set, and it is worth being explicit about
why. The Jeep is 3.3 m long against the Firefly's 7.8 m, so on a shared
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
painted surface. That dark rectangle in the middle of a small shape is the
single most distinctive thing about a Jeep from above, so the crew
compartment is modelled as a genuine open tub with a dark floor rather than
as a closed box.

The windscreen is **folded flat on the bonnet**, a common field
configuration and the fix proposed in review. The reference drawing shows it
raised, in both its side and plan views. It was modelled raised in the first
round to buy height, but raised glass has to be either opaque, which is
wrong, or translucent, which ADR-003 rules out.

Folded, it is modelled as the **frame alone, with no glass**: an empty
rectangle lying on the bonnet. Glass is close to invisible at any distance
this game draws, so leaving the pane out is the honest way to show it
without alpha blending, and the bonnet star shows through the frame as it
would through the glass.

Dimensions are measured from reference/jeep-willys-1942.gif, whose side and
plan views are both 3.33 m long at 299 px/m. At that scale the tub is 1.58 m
wide against a published 1.57, wider than the tyres, which is why a Jeep's
wheels cannot be seen from above.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

# --- running gear -----------------------------------------------------------

WHEEL_RADIUS = 0.36
WHEEL_WIDTH = 0.20
WHEEL_X = 0.61                # 1.42 m over the tyres
WHEEL_Y = (-1.12, 0.91)       # an 80 inch wheelbase

SILL_Z = 0.50                 # the bottom edge of the body

# --- front ------------------------------------------------------------------

BODY_FRONT_Y = -1.37
# The bonnet is narrow, about 1.06 m, with the flat front wings running
# outboard of it to the full width over the tyres. An earlier version made it
# 1.30 m, reading the wings in the plan view as part of it. Behind it the
# scuttle widens out to meet the body.
BONNET_WIDTH = 1.06
BONNET_Z = 1.07
SCUTTLE_Y = -0.57             # where the bonnet ends and the scuttle begins
SCUTTLE_WIDTH = 1.26
COWL_Y = -0.33                # where the scuttle ends and the tub begins

FENDER_TOP_Z = 0.87
FENDER_REAR_Y = -0.60
FENDER_OUTER_X = 0.73

# Folded forward from its hinge at the cowl, lying on the bonnet. About
# 0.6 m from hinge to top rail, as the raised screen measures in the side
# view; the first folded version was 0.44 m.
SCREEN_REAR_Y = -0.30
SCREEN_FRONT_Y = -0.90
SCREEN_WIDTH = 1.26
SCREEN_RAIL = 0.06

# --- tub --------------------------------------------------------------------

TUB_WIDTH = 1.58
TUB_REAR_Y = 1.44
TUB_TOP_Z = 1.04
FLOOR_Z = 0.60
WALL_THICKNESS = 0.06

# The rear wheel arch: a wide, flat arc whose edge rises to 0.92 m over the
# wheel centre, about 0.2 m above the tyre, and runs out through the tail at
# about 0.7 m, as the side view draws it. An earlier version cut a tall
# half-circle to within 6 cm of the top of the body, which read as a hole.
REAR_ARCH_CENTER = (WHEEL_Y[1], 0.17)
REAR_ARCH_RADIUS = 0.75

# Inside the tub each rear wheel is enclosed in a squared box running along
# the side, flat-topped just below the rim, with the rear bench seat between
# the pair: the layout of a restored MB photographed from the driver's seat.
# The box is hollow and open underneath, so the tyre sits inside it. An
# earlier version put a curved hump over the tyre with the floor running
# through it at full width, and the tyre came up through the floor.
WHEEL_HOUSE_INNER_X = WHEEL_X - WHEEL_WIDTH / 2.0 - 0.04
WHEEL_HOUSE_FRONT_Y = 0.52          # just behind the front seats
WHEEL_HOUSE_TOP_Z = 0.97
PLATE = 0.03

# The steering wheel is on the left (+X): the Willys MB is left-hand drive.
# From the side view its rim runs from (y -0.17, z 1.35) to (0.15, 1.05):
# 0.44 m across, leaning back about 44 degrees from horizontal, with the
# column running down and forward into the scuttle along its axis.
STEERING_X = 0.31
STEERING_CENTER = (STEERING_X, -0.01, 1.20)
STEERING_NORMAL = (0.0, 0.68, 0.73)   # the way the driver sees it
STEERING_RADIUS = 0.22
COLUMN_LENGTH = 0.47

# The spare wheel hangs on the tail to starboard, the jerrycan to port.
SPARE_CENTER = (-0.26, 1.55, 1.04)
SPARE_RADIUS = 0.37
JERRYCAN_CENTER = (0.34, 1.53, 0.88)


def _bonnet_profile() -> list[tuple[float, float]]:
    """The bonnet, from the sill up to its top, as far back as the scuttle.

    It stops where the scuttle begins rather than running on under it: two
    top faces at the same height render as a flickering or black patch.
    """
    return [
        (BODY_FRONT_Y, SILL_Z + 0.10),
        (BODY_FRONT_Y, BONNET_Z),
        (SCUTTLE_Y, BONNET_Z),
        (SCUTTLE_Y, SILL_Z),
        (BODY_FRONT_Y + 0.30, SILL_Z),
    ]


def _rear_arch(radius: float) -> list[tuple[float, float]]:
    """The rear arch at ``radius``, from the tail round to the front sill.

    The arch is wide enough to run out through the back of the body, so it
    starts where it crosses the tail rather than at sill level there.
    """
    cy, cz = REAR_ARCH_CENTER
    rear = math.degrees(math.acos(min((TUB_REAR_Y - cy) / radius, 1.0)))
    front = 180.0 - math.degrees(math.asin((SILL_Z - cz) / radius))
    return meshbuild.arc_points(REAR_ARCH_CENTER, radius, rear, front, segments=8)


def _tub_side_profile() -> list[tuple[float, float]]:
    """A tub side: the scooped door opening, then over the rear wheel arch.

    The dip behind the cowl is the Jeep's doorless side opening, the one
    shape on the body anyone would recognise in silhouette.
    """
    return [
        (COWL_Y, SILL_Z),
        (COWL_Y, TUB_TOP_Z),
        (-0.24, 0.98),
        (-0.18, 0.86),
        (-0.10, 0.76),
        (0.18, 0.76),
        (0.28, 0.86),
        (0.40, 0.97),
        (0.55, TUB_TOP_Z),
        (TUB_REAR_Y, TUB_TOP_Z),
        *_rear_arch(REAR_ARCH_RADIUS),
    ]


def _wheel_house_side_profile() -> list[tuple[float, float]]:
    """The inboard face of a rear wheel box, which also closes the arch.

    The box's rectangle, from its front plate back to the rear wall, joined
    to the part of the arch opening ahead of the box, so that from outside
    no view through the arch reaches the tub.
    """
    rear_inside = TUB_REAR_Y - WALL_THICKNESS
    ahead = [(y, z) for y, z in _rear_arch(REAR_ARCH_RADIUS) if y < WHEEL_HOUSE_FRONT_Y]
    cy, cz = REAR_ARCH_CENTER
    front_z = cz + math.sqrt(REAR_ARCH_RADIUS**2 - (WHEEL_HOUSE_FRONT_Y - cy) ** 2)
    return [
        (WHEEL_HOUSE_FRONT_Y, WHEEL_HOUSE_TOP_Z),
        (WHEEL_HOUSE_FRONT_Y, front_z),
        *reversed(ahead),
        (ahead[-1][0], SILL_Z),
        (rear_inside, SILL_Z),
        (rear_inside, WHEEL_HOUSE_TOP_Z),
    ]


def _running_gear() -> list[bpy.types.Object]:
    """Four wheels, and the front bumper on its dumb irons."""
    parts: list[bpy.types.Object] = []

    for index, y in enumerate(WHEEL_Y):
        for side, sign in (("l", 1.0), ("r", -1.0)):
            wheel = meshbuild.cylinder(
                f"wheel_{side}{index}", WHEEL_RADIUS, WHEEL_WIDTH,
                center=(sign * WHEEL_X, y, WHEEL_RADIUS), axis="X", segments=14,
            )
            meshbuild.shade_smooth(wheel)
            parts.append(assign(wheel, palette.RUBBER))

    # The bumper and the dumb irons behind it, reaching 0.3 m ahead of the
    # grille as the side view shows.
    bumper = meshbuild.box("bumper", (1.22, 0.22, 0.12), (0.0, -1.555, 0.50))
    meshbuild.bevel(bumper, width=0.02, segments=2)
    parts.append(assign(bumper, palette.BRITISH_OLIVE))

    return parts


def _front() -> list[bpy.types.Object]:
    """Bonnet, grille, lamps, flat front wings and the folded windscreen."""
    parts: list[bpy.types.Object] = []

    bonnet = meshbuild.extrude_profile("bonnet", _bonnet_profile(), BONNET_WIDTH)
    meshbuild.bevel(bonnet, width=0.03, segments=2)
    parts.append(assign(bonnet, palette.BRITISH_OLIVE))

    scuttle = meshbuild.box(
        "scuttle",
        (SCUTTLE_WIDTH, COWL_Y - SCUTTLE_Y, BONNET_Z - SILL_Z),
        (0.0, (SCUTTLE_Y + COWL_Y) / 2.0, (BONNET_Z + SILL_Z) / 2.0),
    )
    meshbuild.bevel(scuttle, width=0.02, segments=2)
    parts.append(assign(scuttle, palette.BRITISH_OLIVE))

    # The slotted grille is far below the resolution limit, so the whole
    # radiator face is a dark plate. At distance that is what a grille looks
    # like anyway, and it usefully darkens the nose.
    grille = meshbuild.box("grille", (0.60, 0.04, 0.42), (0.0, BODY_FRONT_Y - 0.02, 0.81))
    parts.append(assign(grille, palette.MARKING_BLACK))

    for side, sign in (("l", 1.0), ("r", -1.0)):
        headlamp = meshbuild.cylinder(
            f"headlamp_{side}", 0.09, 0.06,
            center=(sign * 0.39, BODY_FRONT_Y - 0.03, 0.97), axis="Y", segments=10,
        )
        meshbuild.shade_smooth(headlamp)
        parts.append(assign(headlamp, palette.GLASS))

        # The Jeep's flat front wings, level over the tyres.
        wing_inner_x = BONNET_WIDTH / 2.0 - 0.02
        wing = meshbuild.box(
            f"front_wing_{side}",
            (FENDER_OUTER_X - wing_inner_x, FENDER_REAR_Y - BODY_FRONT_Y, 0.05),
            (
                sign * (FENDER_OUTER_X + wing_inner_x) / 2.0,
                (BODY_FRONT_Y + FENDER_REAR_Y) / 2.0,
                FENDER_TOP_Z - 0.025,
            ),
        )
        meshbuild.bevel(wing, width=0.015, segments=2)
        parts.append(assign(wing, palette.BRITISH_OLIVE))

    # The folded screen as an empty frame: four rails, no pane.
    screen_length = SCREEN_REAR_Y - SCREEN_FRONT_Y
    screen_y = (SCREEN_FRONT_Y + SCREEN_REAR_Y) / 2.0
    rail_z = BONNET_Z + 0.03
    rails = (
        ("front", (SCREEN_WIDTH, SCREEN_RAIL, 0.04), (0.0, SCREEN_FRONT_Y + SCREEN_RAIL / 2.0)),
        ("rear", (SCREEN_WIDTH, SCREEN_RAIL, 0.04), (0.0, SCREEN_REAR_Y - SCREEN_RAIL / 2.0)),
        ("l", (SCREEN_RAIL, screen_length, 0.04), ((SCREEN_WIDTH - SCREEN_RAIL) / 2.0, screen_y)),
        ("r", (SCREEN_RAIL, screen_length, 0.04), (-(SCREEN_WIDTH - SCREEN_RAIL) / 2.0, screen_y)),
        # The screen is two panes side by side, split by a centre bar.
        ("centre", (SCREEN_RAIL * 0.7, screen_length, 0.04), (0.0, screen_y)),
    )
    for name, size, (x, y) in rails:
        rail = meshbuild.box(f"windscreen_rail_{name}", size, (x, y, rail_z))
        parts.append(assign(rail, palette.BRITISH_OLIVE))

    # The aerial recognition star-in-circle, painted on the bonnet where the
    # plan view shows it, with a point toward the windscreen so that it
    # stands upright seen from the front.
    circle, star = markings.star_in_circle_on_slope(
        "star", 0.21, center=(0.0, -0.98),
        slope_start=(BODY_FRONT_Y, BONNET_Z), slope_end=(COWL_Y, BONNET_Z),
        rotation=180.0,
    )
    parts.append(assign(circle, palette.MARKING_WHITE))
    parts.append(assign(star, palette.MARKING_WHITE))

    return parts


def _tub() -> list[bpy.types.Object]:
    """The open crew tub: dark floor, scooped sides, seats and the wheel."""
    parts: list[bpy.types.Object] = []

    # The floor, painted dark: the "hole" the module docstring is about. It
    # only works because it is genuinely darker than the bodywork rather than
    # merely shaded.
    # Full width ahead of the rear wheel boxes, and between them behind.
    front_floor = meshbuild.box(
        "tub_floor_front",
        (TUB_WIDTH - 2.0 * WALL_THICKNESS, WHEEL_HOUSE_FRONT_Y - COWL_Y, 0.05),
        (0.0, (COWL_Y + WHEEL_HOUSE_FRONT_Y) / 2.0, FLOOR_Z),
    )
    rear_floor = meshbuild.box(
        "tub_floor_rear",
        (2.0 * WHEEL_HOUSE_INNER_X, TUB_REAR_Y - WHEEL_HOUSE_FRONT_Y, 0.05),
        (0.0, (WHEEL_HOUSE_FRONT_Y + TUB_REAR_Y) / 2.0, FLOOR_Z),
    )
    for part in (front_floor, rear_floor):
        parts.append(assign(part, palette.MARKING_BLACK))

    for side, sign in (("l", 1.0), ("r", -1.0)):
        wall = meshbuild.extrude_profile(
            f"side_{side}", _tub_side_profile(), WALL_THICKNESS,
            x_center=sign * (TUB_WIDTH - WALL_THICKNESS) / 2.0,
        )
        # Not bevelled: the outline has the door cut-out and the arch in it,
        # and bevelling every one of those edges cost about four hundred
        # triangles on a vehicle budgeted at two thousand.
        parts.append(assign(wall, palette.BRITISH_OLIVE))

        seat_x = sign * 0.44
        cushion = meshbuild.box(f"seat_{side}", (0.38, 0.50, 0.14), (seat_x, 0.27, 0.78))
        back = meshbuild.box(f"seat_back_{side}", (0.38, 0.08, 0.42), (seat_x, 0.52, 1.00))
        for part in (cushion, back):
            parts.append(assign(part, palette.BRITISH_OLIVE_DUSTY))

    # Rear wheel boxes: an inboard face, a flat top and a front plate, open
    # underneath around the tyre.
    wall_inner_face = TUB_WIDTH / 2.0 - WALL_THICKNESS
    box_width = wall_inner_face - WHEEL_HOUSE_INNER_X
    box_length = TUB_REAR_Y - WALL_THICKNESS - WHEEL_HOUSE_FRONT_Y
    for side, sign in (("l", 1.0), ("r", -1.0)):
        face = meshbuild.extrude_profile(
            f"wheel_box_side_{side}", _wheel_house_side_profile(), PLATE,
            x_center=sign * (WHEEL_HOUSE_INNER_X - PLATE / 2.0),
        )
        parts.append(assign(face, palette.BRITISH_OLIVE))

        top = meshbuild.box(
            f"wheel_box_top_{side}",
            (box_width + PLATE, box_length, PLATE),
            (
                sign * (WHEEL_HOUSE_INNER_X + box_width / 2.0 - PLATE / 2.0),
                WHEEL_HOUSE_FRONT_Y + box_length / 2.0,
                WHEEL_HOUSE_TOP_Z - PLATE / 2.0,
            ),
        )
        parts.append(assign(top, palette.BRITISH_OLIVE))

        front = meshbuild.box(
            f"wheel_box_front_{side}",
            (box_width, PLATE, WHEEL_HOUSE_TOP_Z - FLOOR_Z),
            (
                sign * (WHEEL_HOUSE_INNER_X + box_width / 2.0),
                WHEEL_HOUSE_FRONT_Y + PLATE / 2.0,
                (WHEEL_HOUSE_TOP_Z + FLOOR_Z) / 2.0,
            ),
        )
        parts.append(assign(front, palette.BRITISH_OLIVE))

    # The rear bench, between the wheel boxes.
    bench_width = 2.0 * WHEEL_HOUSE_INNER_X - 0.08
    bench = meshbuild.box("rear_seat", (bench_width, 0.42, 0.12), (0.0, 1.10, 0.80))
    bench_back = meshbuild.box("rear_seat_back", (bench_width, 0.08, 0.32), (0.0, 1.33, 1.02))
    for part in (bench, bench_back):
        parts.append(assign(part, palette.BRITISH_OLIVE_DUSTY))

    rear_wall = meshbuild.box(
        "rear_wall",
        (TUB_WIDTH, WALL_THICKNESS, TUB_TOP_Z - SILL_Z),
        (0.0, TUB_REAR_Y - WALL_THICKNESS / 2.0, (TUB_TOP_Z + SILL_Z) / 2.0),
    )
    meshbuild.bevel(rear_wall, width=0.015, segments=2)
    parts.append(assign(rear_wall, palette.BRITISH_OLIVE))

    parts.extend(_steering())

    return parts


def _steering() -> list[bpy.types.Object]:
    """A black rimmed steering wheel with three spokes, on its column.

    Tilted as drawn rather than lying flat, and a rim rather than a solid
    disc: a flat disc floating above the floor read as a small table.
    """
    parts: list[bpy.types.Object] = []
    axis = STEERING_NORMAL
    rim = meshbuild.ring(
        "steering_wheel", STEERING_CENTER, STEERING_RADIUS, STEERING_RADIUS - 0.03, 0.03, axis
    )
    meshbuild.shade_smooth(rim, angle=50.0)
    parts.append(assign(rim, palette.MARKING_BLACK))

    # Spokes at twelve, four and eight o'clock, in the rim's own plane.
    across = (1.0, 0.0, 0.0)
    up = (0.0, axis[2], -axis[1])
    for index, angle in enumerate((90.0, 210.0, 330.0)):
        cos_a, sin_a = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        tip = tuple(
            STEERING_CENTER[i] + (cos_a * across[i] + sin_a * up[i]) * (STEERING_RADIUS - 0.02)
            for i in range(3)
        )
        spoke = meshbuild.rod(f"steering_spoke_{index}", STEERING_CENTER, tip, 0.012, segments=5)
        parts.append(assign(spoke, palette.MARKING_BLACK))

    # The one part painted in the dark olive, so the mirror test can find it.
    column_end = tuple(STEERING_CENTER[i] - axis[i] * COLUMN_LENGTH for i in range(3))
    column = meshbuild.rod("steering_column", STEERING_CENTER, column_end, 0.025, segments=8)
    parts.append(assign(column, palette.BRITISH_OLIVE_DARK))

    return parts


def _stowage() -> list[bpy.types.Object]:
    """The spare wheel and jerrycan on the tail."""
    parts: list[bpy.types.Object] = []

    spare = meshbuild.cylinder(
        "spare_wheel", SPARE_RADIUS, 0.18, center=SPARE_CENTER, axis="Y", segments=14
    )
    meshbuild.shade_smooth(spare)
    parts.append(assign(spare, palette.RUBBER))

    jerrycan = meshbuild.box("jerrycan", (0.36, 0.16, 0.48), JERRYCAN_CENTER)
    meshbuild.bevel(jerrycan, width=0.02, segments=2)
    parts.append(assign(jerrycan, palette.BRITISH_OLIVE_DUSTY))

    return parts


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Jeep as one rigid body: nothing on it moves independently."""
    return assembly.single([*_running_gear(), *_front(), *_tub(), *_stowage()])
