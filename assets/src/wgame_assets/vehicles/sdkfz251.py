"""Sd.Kfz. 251/1 Ausf. D half-track troop carrier, German, 1944.

The Hanomag, the German army's armoured personnel carrier. The Ausf. D was
the last and most numerous version, and the 251/1 is the plain troop
carrier. It is the German counterpart to nothing in the British set, and its
silhouette owes nothing to a tank's, so it is built around what makes it a
251:

1. **The faceted hull.** An open-topped armoured box whose lower sides flare
   out to a waist above the tracks and whose upper sides slope back in, so
   that from the front it is a flattened hexagon. From above, that shows as
   an open compartment with a broad sloping rim.
2. **The long tapered hood.** The engine deck runs forward from the
   compartment, narrowing and dropping to a small nose between the front
   wheels.
3. **The sloped rear plate**, overhanging at the top.
4. **Front wheels and tracks.** Two steered wheels under the hood, then a
   track run whose large overlapping road wheels fill the side.
5. **The MG shield** on the front of the compartment.

Dimensions are measured from two drawings in the saved blog post in
reference/: the side view of the "251/1 Ausf D Standard Development"
drawing at 241.6 px/m (at 4x), which makes it 5.80 m over the towing hooks,
and the plan, front and rear views of the "251/1 Ausf D (Late)" drawing at
232 px/m, which make it 5.80 m long and 2.13 m wide against the printed 5.8
and 2.1. Both images are only 400 px wide, so figures here are good to a
few centimetres, no better.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, meshbuild, palette, running_gear
from ..core.materials import assign
from ..registry import VehicleSpec

Vec3 = tuple[float, float, float]

# --- the troop compartment --------------------------------------------------
#
# Its cross-section as (half-width, height) from the floor up round one side:
# the lower plate flaring out to the waist, then the upper plate sloping back
# in to the top edge.
FLOOR_Z = 0.80
WAIST = (1.06, 1.22)
TOP = (0.90, 1.77)
FLOOR_HALF_WIDTH = 0.58
WALL = 0.05

COMPARTMENT_FRONT_Y = -0.85
COMPARTMENT_TOP_FRONT_Y = -0.60   # the front plate leans forward at the top
REAR_TOP_Y = 2.89                 # the rear plate overhangs at the top...
REAR_FOOT_Y = 2.31                # ...and steps in to here at the floor

# --- the engine hood --------------------------------------------------------
#
# From the compartment forward to the nose, narrowing and dropping. Sections
# as (half-width, height) pairs from the belly up: foot, belly side, shoulder,
# upper shoulder, deck edge. The front view shows the armoured nose coming
# down to 0.45 m between the front wheels, below their axle.
HOOD_REAR = ((0.55, 0.35), (0.55, 0.80), (0.87, 0.98), (0.87, 1.30), (0.75, 1.54))
HOOD_NOSE = ((0.40, 0.45), (0.47, 0.72), (0.54, 1.01), (0.55, 1.05), (0.45, 1.25))
NOSE_Y = -2.74                    # the nose plate
NOSE_TOP_Y = -2.58                # where the deck meets it

# --- running gear -----------------------------------------------------------

FRONT_WHEEL_Y = -2.32
FRONT_WHEEL_RADIUS = 0.41
FRONT_WHEEL_X = 0.88
FRONT_WHEEL_WIDTH = 0.22

FENDER = (0.55, 1.08, -2.85, -1.60, 0.98)   # inner x, outer x, front y, rear y, top z
FENDER_LIP_Z = 0.72               # the fender's front edge turns down to here

# The lower hull under the compartment, between the tracks: vertical sides
# down to the belly plate, as the rear view shows, with a shelf out to each
# track's inner face standing for the suspension that carries it.
BELLY_HALF_WIDTH = 0.55
BELLY_Z = 0.30
SHELF_Z = (0.55, 0.88)

TRACK_X = 0.83
TRACK_WIDTH = 0.28
TRACK_FRONT_Y = -1.47             # round the drive sprocket
TRACK_REAR_Y = 2.00               # round the idler
TRACK_TOP_Z = 0.77
# The run wraps round a sprocket at the front and an idler at the rear, both
# clear of the ground, so its ends are round rather than pointed.
SPROCKET_RADIUS = 0.33
IDLER_RADIUS = 0.32
TRACK_GROUND = (-0.85, 1.40)      # the flat ground contact patch

ROAD_WHEEL_RADIUS = 0.28
# The large road wheels overlap in two rows; the outer row is proud of the
# inner, which is what makes the run read as interleaved.
OUTER_WHEEL_Y = (-0.17, 0.51, 1.24)
INNER_WHEEL_Y = (-0.55, 0.17, 0.88)

# --- fittings ---------------------------------------------------------------

# The Bosch headlight on the left front fender only, on the late Ausf. D.
HEADLIGHT = (0.80, -2.55, 1.10)

LOCKERS_Y = ((-0.99, -0.25), (-0.03, 0.72), (1.12, 1.84))


def _rear_y(z: float) -> float:
    """Where the sloped rear plate is at height ``z``."""
    travel = (z - FLOOR_Z) / (TOP[1] - FLOOR_Z)
    return REAR_FOOT_Y + (REAR_TOP_Y - REAR_FOOT_Y) * travel


def _front_y(z: float) -> float:
    """Where the compartment's front is at height ``z``.

    Below the engine deck it is buried in the hood, so only the part above
    the deck leans forward.
    """
    deck = HOOD_REAR[2][1]
    if z <= deck:
        return COMPARTMENT_FRONT_Y
    travel = (z - deck) / (TOP[1] - deck)
    return COMPARTMENT_FRONT_Y + (COMPARTMENT_TOP_FRONT_Y - COMPARTMENT_FRONT_Y) * travel


def _outer_section() -> list[tuple[float, float]]:
    """The compartment's outer cross-section, as a closed (x, z) polygon."""
    return [
        (FLOOR_HALF_WIDTH, FLOOR_Z),
        WAIST,
        TOP,
        (-TOP[0], TOP[1]),
        (-WAIST[0], WAIST[1]),
        (-FLOOR_HALF_WIDTH, FLOOR_Z),
    ]


def _tub_section() -> list[tuple[float, float]]:
    """The compartment's walls and floor as one U-shaped (x, z) polygon.

    Outside from the top of one side round under the floor to the top of the
    other, then back inside. Lofting this, rather than a solid hexagon, is
    what leaves the compartment open.
    """
    inner_waist = (WAIST[0] - WALL, WAIST[1])
    inner_top = (TOP[0] - WALL, TOP[1])
    inner_floor = (FLOOR_HALF_WIDTH - WALL, FLOOR_Z + WALL)
    return [
        TOP,
        WAIST,
        (FLOOR_HALF_WIDTH, FLOOR_Z),
        (-FLOOR_HALF_WIDTH, FLOOR_Z),
        (-WAIST[0], WAIST[1]),
        (-TOP[0], TOP[1]),
        (-inner_top[0], inner_top[1]),
        (-inner_waist[0], inner_waist[1]),
        (-inner_floor[0], inner_floor[1]),
        inner_floor,
        inner_waist,
        inner_top,
    ]


def _locker_section() -> list[tuple[float, float]]:
    """A locker's (x, z) section, 4 cm proud of the flared lower plate."""
    (x0, z0), (x1, z1) = (FLOOR_HALF_WIDTH, FLOOR_Z), WAIST
    length = math.hypot(x1 - x0, z1 - z0)
    out_x, out_z = (z1 - z0) / length * 0.04, -(x1 - x0) / length * 0.04

    def on_plate(z: float) -> tuple[float, float]:
        return (x0 + (x1 - x0) * (z - z0) / (z1 - z0), z)

    bottom, top = on_plate(0.98), on_plate(1.20)
    return [bottom, top, (top[0] + out_x, top[1] + out_z), (bottom[0] + out_x, bottom[1] + out_z)]


def _ring(section: list[tuple[float, float]], y_at) -> list[Vec3]:
    """A cross-section placed in 3D, each point at the ``y`` its height gives."""
    return [(x, y_at(z), z) for x, z in section]


def _hood_section(side_points) -> list[tuple[float, float]]:
    """A symmetric hood section from one side's (half-width, height) points."""
    return [*side_points, *((-x, z) for x, z in reversed(side_points))]


def _compartment() -> list[bpy.types.Object]:
    """The open troop compartment, its end plates, and its fittings."""
    parts: list[bpy.types.Object] = []

    tub = meshbuild.loft_rings(
        "compartment", [_ring(_tub_section(), _front_y), _ring(_tub_section(), _rear_y)]
    )
    parts.append(assign(tub, palette.GERMAN_DUNKELGELB))

    # The lower hull between the tracks, from the hood back to the foot of
    # the rear plate. The shelf reaches each track's inner face, so nothing
    # hangs unattached when the vehicle is seen from the front or rear.
    shelf_x = TRACK_X - TRACK_WIDTH / 2.0
    belly_side = [
        (BELLY_HALF_WIDTH, BELLY_Z),
        (BELLY_HALF_WIDTH, SHELF_Z[0]),
        (shelf_x, SHELF_Z[0]),
        (shelf_x, SHELF_Z[1]),
    ]
    belly_section = [*belly_side, *((-x, z) for x, z in reversed(belly_side))]
    belly = meshbuild.loft_rings(
        "belly",
        [[(x, y, z) for x, z in belly_section] for y in (COMPARTMENT_FRONT_Y, REAR_FOOT_Y)],
    )
    parts.append(assign(belly, palette.GERMAN_DUNKELGELB))

    # Front and rear plates, each a thin slab of the full outer section.
    for name, place, inward in (("front_plate", _front_y, WALL), ("rear_plate", _rear_y, -WALL)):
        plate = meshbuild.loft_rings(
            name,
            [
                _ring(_outer_section(), place),
                _ring(_outer_section(), lambda z, place=place, inward=inward: place(z) + inward),
            ],
        )
        parts.append(assign(plate, palette.GERMAN_DUNKELGELB))

    # Bench seats along both sides, facing inward.
    for side, sign in (("l", 1.0), ("r", -1.0)):
        bench = meshbuild.box(
            f"bench_{side}", (0.34, 2.40, 0.36), (sign * 0.62, 1.00, FLOOR_Z + 0.23)
        )
        parts.append(assign(bench, palette.GERMAN_DUNKELGELB_DUSTY))

        # The stowage lockers on the lower hull sides, above the tracks, lying
        # flat on the flared plate. Upright boxes poked through the wall into
        # the compartment.
        section = [(sign * x, z) for x, z in _locker_section()]
        for index, (front, rear) in enumerate(LOCKERS_Y):
            locker = meshbuild.loft_rings(
                f"locker_{side}{index}",
                [[(x, y, z) for x, z in section] for y in (front, rear)],
            )
            parts.append(assign(locker, palette.GERMAN_DUNKELGELB_DUSTY))

    # The MG shield, a V pointing forward on the front of the compartment,
    # with the MG 42 through it. The barrel is thickened for the same reason
    # as the tanks' guns.
    shield = meshbuild.plan_wall(
        "mg_shield",
        [(0.30, -0.18, TOP[1], 2.12), (0.0, -0.46, TOP[1], 2.15), (-0.30, -0.18, TOP[1], 2.12)],
        0.03,
    )
    parts.append(assign(shield, palette.GERMAN_DUNKELGELB))

    barrel = meshbuild.cylinder(
        "mg_barrel", 0.035, 0.60, center=(0.0, -0.70, 1.97), axis="Y", segments=8
    )
    parts.append(assign(barrel, palette.GUN_STEEL))

    return parts


def _hood() -> list[bpy.types.Object]:
    """The engine hood, tapering from the compartment forward to the nose."""
    parts: list[bpy.types.Object] = []

    nose = _hood_section(HOOD_NOSE)
    deck = HOOD_NOSE[2][1]
    nose_ring = [(x, NOSE_TOP_Y if z >= deck else NOSE_Y, z) for x, z in nose]
    rear_ring = [(x, COMPARTMENT_FRONT_Y + WALL, z) for x, z in _hood_section(HOOD_REAR)]
    hood = meshbuild.loft_rings("hood", [nose_ring, rear_ring])
    parts.append(assign(hood, palette.GERMAN_DUNKELGELB))

    # The side panels between the rear of each front fender and the
    # compartment, bringing the body out to full width over the front of the
    # track. In side view the panel's top edge rises from the fender to the
    # compartment; in plan it fills the wedge beside the hood.
    panel_front, panel_rear = FENDER[3] + 0.11, COMPARTMENT_FRONT_Y + WALL
    for side, sign in (("l", 1.0), ("r", -1.0)):
        rings = [
            [(sign * x, y, z) for x, z in section]
            for y, section in (
                (panel_front, ((0.80, 0.94), (WAIST[0], 0.94), (WAIST[0], 1.00), (0.80, 1.00))),
                (panel_rear, ((0.80, 0.94), (WAIST[0], 0.94), (WAIST[0], WAIST[1]), (0.80, 1.40))),
            )
        ]
        panel = meshbuild.loft_rings(f"side_panel_{side}", rings)
        parts.append(assign(panel, palette.GERMAN_DUNKELGELB))

    inner_x, outer_x, front_y, rear_y, top_z = FENDER
    for side, sign in (("l", 1.0), ("r", -1.0)):
        fender = meshbuild.box(
            f"fender_{side}",
            (outer_x - inner_x, rear_y - front_y, 0.04),
            (sign * (inner_x + outer_x) / 2.0, (front_y + rear_y) / 2.0, top_z - 0.02),
        )
        parts.append(assign(fender, palette.GERMAN_DUNKELGELB))

        lip = meshbuild.box(
            f"fender_lip_{side}",
            (outer_x - inner_x, 0.04, top_z - FENDER_LIP_Z),
            (sign * (inner_x + outer_x) / 2.0, front_y + 0.02, (top_z + FENDER_LIP_Z) / 2.0),
        )
        parts.append(assign(lip, palette.GERMAN_DUNKELGELB))

    # The one part in glass, so the mirror test can find it: the Bosch light
    # is on the left fender only.
    headlight = meshbuild.cylinder(
        "headlight", 0.09, 0.12, center=HEADLIGHT, axis="Y", segments=10
    )
    meshbuild.shade_smooth(headlight)
    parts.append(assign(headlight, palette.GLASS))

    return parts


def _running_gear() -> list[bpy.types.Object]:
    """Front wheels, the two track runs and their road wheels."""
    parts: list[bpy.types.Object] = []

    for side, sign in (("l", 1.0), ("r", -1.0)):
        wheel = meshbuild.cylinder(
            f"front_wheel_{side}", FRONT_WHEEL_RADIUS, FRONT_WHEEL_WIDTH,
            center=(sign * FRONT_WHEEL_X, FRONT_WHEEL_Y, FRONT_WHEEL_RADIUS), axis="X", segments=14,
        )
        meshbuild.shade_smooth(wheel)
        parts.append(assign(wheel, palette.RUBBER))

    # The front axle, which the wheels hang from and which runs under the nose.
    axle_half = FRONT_WHEEL_X - FRONT_WHEEL_WIDTH / 2.0
    axle = meshbuild.box(
        "front_axle", (2.0 * axle_half, 0.10, 0.10), (0.0, FRONT_WHEEL_Y, FRONT_WHEEL_RADIUS - 0.02)
    )
    parts.append(assign(axle, palette.GERMAN_RUNNING_GEAR))

    profile = running_gear.rounded_track_profile(
        front_y=TRACK_FRONT_Y, rear_y=TRACK_REAR_Y, top_z=TRACK_TOP_Z,
        front_radius=SPROCKET_RADIUS, rear_radius=IDLER_RADIUS,
        ground_front_y=TRACK_GROUND[0], ground_rear_y=TRACK_GROUND[1],
    )
    for track in running_gear.track_pair("track", profile, width=TRACK_WIDTH, x_center=TRACK_X):
        parts.append(assign(track, palette.TRACK_STEEL))

    face = TRACK_X + TRACK_WIDTH / 2.0
    # Both rows stand proud of the track face, the outer row further, so the
    # inner wheels show between the outer ones instead of vanishing inside
    # the track.
    for row, positions, x_face in (("outer", OUTER_WHEEL_Y, face + 0.05), ("inner", INNER_WHEEL_Y, face)):
        for wheel in running_gear.bogie_row(
            f"road_wheel_{row}", y_positions=positions, x_face=x_face,
            wheel_radius=ROAD_WHEEL_RADIUS, wheel_width=0.05, z=0.42,
        ):
            parts.append(assign(meshbuild.shade_smooth(wheel), palette.GERMAN_RUNNING_GEAR))

    return parts


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the half-track as one rigid body: nothing on it moves independently."""
    return assembly.single([*_running_gear(), *_hood(), *_compartment()])
