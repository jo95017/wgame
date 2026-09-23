"""Sherman Firefly VC, late 1944, British.

The Firefly is a Sherman with a 17-pounder anti-tank gun crammed into it, and
everything distinctive about its silhouette follows from that gun: a barrel
far longer than any other Sherman's, and a large counterweight box bolted to
the back of the turret to balance it.

But a long gun on a generic box is not a Sherman, and the governing rule for
this asset set is that a simple shape still has to be recognisable to someone
who knows the original. For a Sherman that means four things, and the hull is
built around them:

1. **A large sloped glacis.** The front plate is the dominant feature of the
   hull, not a chamfer on a box. It runs at about 43 degrees and covers most
   of the front of the vehicle.
2. **A rounded cast nose.** The three-piece final drive housing is bolted
   across the front, low and protruding, and it is the reason a Sherman's
   front never reads as a flat wedge.
3. **Hull flush with the tracks.** A Sherman's sponsons extend out to the
   track's outer face. An earlier version narrowed the hull so the tracks
   would show as dark strips from above, which bought a little legibility at
   the cost of the vehicle's proportions and made it read as a narrow box
   sitting on wide tracks. Accuracy of a distinctive characteristic wins.
4. **A trapezoidal side view.** Sloped glacis forward, flat deck, sloped
   tail. Not a rectangle.

The one place this departs from scale is barrel diameter. A 17-pounder barrel
is about 140 mm across. Over a 7.85 m vehicle drawn 48 pixels wide, that is
0.85 of a pixel: it would alias into a faint intermittent smudge and the
vehicle's single most identifying feature would be lost to the sampler. The
barrel is therefore modelled at roughly 1.9 times true diameter, which is
about 1.6 pixels and survives. Its *length* is left true, because length is
what carries the identification and it costs nothing to keep honest.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, markings, meshbuild, palette, running_gear
from ..core.materials import assign
from ..registry import VehicleSpec

# --- hull -------------------------------------------------------------------
# The hull is flush with the track outer faces, which is what a Sherman
# actually looks like: 2.62 m over the sponsons against tracks 2.67 m over
# their outer edges. The tracks read as a thin dark line at the very edge of
# the plan view rather than as separate strips either side of a narrow box.

HULL_REAR_Y = 3.135
HULL_WIDTH = 2.62
HULL_FLOOR_Z = 0.52
HULL_ROOF_Z = 1.83
# The hull top is flat over the fighting compartment and then slopes DOWN
# toward the tail. That rearward slope is a real and quite visible part of a
# Sherman's side profile.
#
# It was flat here for two rounds, justified by a comment claiming the slope
# was "about 80 mm over two and a half metres, invisible at any supported
# zoom". Both halves of that were wrong: the 80 mm was asserted from memory
# and never checked, and "invisible at this zoom" is the wrong test anyway.
# The rule for this set is that the shape must be recognisable to someone who
# knows the original, and a flat deck was one of the things making this hull
# read as a box.
DECK_BREAK_Y = 0.90           # where the flat compartment roof gives way
ENGINE_DECK_END_Y = 2.90
ENGINE_DECK_END_Z = 1.42
REAR_PLATE_TOP_Z = 1.35

# The cast final drive housing and the glacis are ONE continuous surface, not
# a cylinder pushed through a flat plate. Modelling them separately left a
# hard crease where the two intersected.
#
# So the nose is spliced into the hull's own outline as an arc, and the
# glacis is *derived* as the tangent to that arc rather than positioned
# independently. Given the casting and an angle, there is exactly one glacis
# that meets it smoothly, and this computes it - which means the two can
# never drift back apart into a crease.
NOSE_CENTER = (-2.60, 0.72)
NOSE_RADIUS = 0.52
GLACIS_ANGLE_DEGREES = 43.0   # from horizontal; the real plate is 47 from vertical

# --- running gear -----------------------------------------------------------

TRACK_X = 1.12
TRACK_WIDTH = 0.42
TRACK_TOP_Z = 0.98
TRACK_FRONT_Y = -2.95
# Carried back nearly flush with the hull tail, so no part of the hull hangs
# below or behind the track line.
TRACK_REAR_Y = 3.10

WHEEL_RADIUS = 0.27
WHEEL_FACE_X = TRACK_X + TRACK_WIDTH / 2.0
WHEEL_Y = (-2.28, -1.52, -0.43, 0.33, 1.42, 2.18)
BOGIE_Y = (-1.90, -0.05, 1.80)

# --- turret -----------------------------------------------------------------

TURRET_Y = -0.20
TURRET_RADIUS = 0.95
TURRET_TOP_RADIUS = 0.86
TURRET_HEIGHT = 0.75
TURRET_ROOF_Z = HULL_ROOF_Z + TURRET_HEIGHT

# The counterweight bolts straight onto the back of the round turret. An
# earlier version put a separate bustle box between the two, which added a
# third mass behind the turret and turned the Firefly's one distinctive
# feature into a muddle of blocks.
COUNTERWEIGHT_FRONT_Y = 0.68
COUNTERWEIGHT_REAR_Y = 1.38

# --- gun --------------------------------------------------------------------

GUN_Z = 2.20
MANTLET_Y = -1.12
BARREL_BREECH_Y = -1.25
BARREL_MUZZLE_Y = -4.40
BARREL_RADIUS = 0.135         # ~1.9x true scale; see the module docstring
BARREL_MUZZLE_RADIUS = 0.115
MUZZLE_BRAKE_RADIUS = 0.175
MUZZLE_BRAKE_LENGTH = 0.32

# Star radius. The circle around it is 1.42 times this, so the whole
# marking comes out about 1.31 m across, comfortably inside the 15-60 inch
# range the aerial recognition marking was painted at.
STAR_RADIUS = 0.46


def _glacis_axes() -> tuple[tuple[float, float], tuple[float, float]]:
    """Unit vectors along the glacis and out of it, in the ``(y, z)`` plane."""
    angle = math.radians(GLACIS_ANGLE_DEGREES)
    along = (math.cos(angle), math.sin(angle))      # up the plate, toward the rear
    return along, (-along[1], along[0])             # outward normal: forward and up


def glacis_bottom() -> tuple[float, float]:
    """Where the glacis meets the nose casting: the point of tangency."""
    _, normal = _glacis_axes()
    return (
        NOSE_CENTER[0] + NOSE_RADIUS * normal[0],
        NOSE_CENTER[1] + NOSE_RADIUS * normal[1],
    )


def glacis_top() -> tuple[float, float]:
    """Where the glacis reaches the hull roof and the flat deck begins."""
    along, _ = _glacis_axes()
    bottom = glacis_bottom()
    travel = (HULL_ROOF_Z - bottom[1]) / along[1]
    return (bottom[0] + along[0] * travel, HULL_ROOF_Z)


def _nose_arc() -> list[tuple[float, float]]:
    """The nose casting's outline, from the hull floor round up to the glacis.

    The arc stops exactly where the glacis becomes tangent, so the two join
    with no crease at all.
    """
    _, normal = _glacis_axes()
    tangent_degrees = math.degrees(math.atan2(normal[1], normal[0]))

    # Where the casting drops to floor level, on the forward side.
    sine = (HULL_FLOOR_Z - NOSE_CENTER[1]) / NOSE_RADIUS
    floor_degrees = 180.0 - math.degrees(math.asin(sine))

    return meshbuild.arc_points(
        NOSE_CENTER, NOSE_RADIUS, floor_degrees, tangent_degrees, segments=12
    )


def engine_deck_slope() -> tuple[tuple[float, float], tuple[float, float]]:
    """The sloping engine deck, as the two ``(y, z)`` points it runs between.

    Exported because anything placed on the deck has to follow it: a marking
    or a stowage box positioned at a fixed height would float off the back or
    sink into the front.
    """
    return (DECK_BREAK_Y, HULL_ROOF_Z), (ENGINE_DECK_END_Y, ENGINE_DECK_END_Z)


def deck_height(y: float) -> float:
    """Height of the hull top at a station along the vehicle."""
    if y <= DECK_BREAK_Y:
        return HULL_ROOF_Z
    if y >= ENGINE_DECK_END_Y:
        return ENGINE_DECK_END_Z
    travel = (y - DECK_BREAK_Y) / (ENGINE_DECK_END_Y - DECK_BREAK_Y)
    return HULL_ROOF_Z + (ENGINE_DECK_END_Z - HULL_ROOF_Z) * travel


def _hull_profile() -> list[tuple[float, float]]:
    """The hull's side outline.

    Read from the bottom of the glacis: up the sloped front plate, back along
    the flat compartment roof, down the sloping engine deck, down the rear
    plate, then forward along the floor. The floor sits below the track top
    and is hidden behind the tracks in any side view, which is correct and
    saves modelling a separate narrower lower hull that nobody can see.
    """
    return [
        *_nose_arc(),
        glacis_top(),
        (DECK_BREAK_Y, HULL_ROOF_Z),
        (ENGINE_DECK_END_Y, ENGINE_DECK_END_Z),
        (HULL_REAR_Y, REAR_PLATE_TOP_Z),
        (HULL_REAR_Y, HULL_FLOOR_Z),
        # Closes along the floor to the first arc point, which already sits
        # at floor level at the front of the nose casting.
    ]


def _build_running_gear() -> list[bpy.types.Object]:
    """Tracks, road wheels and suspension blocks."""
    parts: list[bpy.types.Object] = []

    profile = running_gear.track_profile(
        front_y=TRACK_FRONT_Y,
        rear_y=TRACK_REAR_Y,
        top_z=TRACK_TOP_Z,
        nose_radius=0.42,
    )
    for track in running_gear.track_pair("track", profile, width=TRACK_WIDTH, x_center=TRACK_X):
        parts.append(assign(track, palette.TRACK_STEEL))

    for wheel in running_gear.bogie_row(
        "wheel",
        y_positions=WHEEL_Y,
        x_face=WHEEL_FACE_X,
        wheel_radius=WHEEL_RADIUS,
        wheel_width=0.06,
    ):
        parts.append(assign(meshbuild.shade_smooth(wheel), palette.RUBBER))

    # The suspension blocks are painted in the dusty variant, not the base
    # olive. Vehicles are filthy along the bottom edge and clean on top, and
    # reproducing that as a light band low down doubles as value separation:
    # it stops the hull and the tracks merging into one dark mass at distance.
    for housing in running_gear.bogie_housings(
        "bogie",
        y_positions=BOGIE_Y,
        x_center=WHEEL_FACE_X - 0.05,
        size=(0.09, 0.74, 0.46),
        z=0.52,
    ):
        parts.append(assign(housing, palette.BRITISH_OLIVE_DUSTY))

    return parts


def _build_hull() -> list[bpy.types.Object]:
    """Hull, nose casting, glacis hatches and applique armour."""
    parts: list[bpy.types.Object] = []

    hull = meshbuild.extrude_profile("hull", _hull_profile(), HULL_WIDTH)
    meshbuild.bevel(hull, width=0.045, segments=2)
    # Smoothed at a deliberately shallow angle. The nose arc turns about 6
    # degrees per facet and must read as round; the engine deck break turns
    # about 12 and must stay a crisp line, as must every plate joint. Nine
    # degrees separates them.
    meshbuild.shade_smooth(hull, angle=9.0)
    parts.append(assign(hull, palette.BRITISH_OLIVE))

    # Driver and co-driver hatches, lying flush ON the glacis rather than on
    # the deck. They are on the sloped plate on the real vehicle, and putting
    # them there is what makes the glacis read as a surface with things on it
    # rather than as a bare chamfer.
    hatch_profile = meshbuild.slope_plate_profile(
        glacis_bottom(), glacis_top(), position=0.58, half_length=0.30, thickness=0.09
    )
    for index, x in enumerate((-0.58, 0.58)):
        hatch = meshbuild.extrude_profile(
            f"crew_hatch_{index}", hatch_profile, 0.62, x_center=x
        )
        meshbuild.bevel(hatch, width=0.03, segments=2)
        parts.append(assign(hatch, palette.BRITISH_OLIVE))

    # Applique armour patches over the sponson ammunition stowage: a real
    # late-production feature, and a cheap value break on an otherwise blank
    # hull side.
    half_width = HULL_WIDTH / 2.0
    for index, (side, y) in enumerate(((-1.0, -0.95), (1.0, -0.95), (-1.0, 0.35), (1.0, 0.35))):
        plate = meshbuild.box(
            f"applique_{index}", (0.05, 0.72, 0.52), (side * half_width, y, 1.42)
        )
        meshbuild.bevel(plate, width=0.02, segments=2)
        parts.append(assign(plate, palette.BRITISH_OLIVE_DUSTY))

    return parts


def _build_turret() -> list[bpy.types.Object]:
    """Cast turret, bustle, the Firefly counterweight, and roof fittings."""
    parts: list[bpy.types.Object] = []

    turret = meshbuild.cylinder(
        "turret",
        TURRET_RADIUS,
        TURRET_HEIGHT,
        center=(0.0, TURRET_Y, HULL_ROOF_Z + TURRET_HEIGHT / 2.0),
        axis="Z",
        segments=20,
        end_radius=TURRET_TOP_RADIUS,
    )
    meshbuild.shade_smooth(turret, angle=50.0)
    parts.append(assign(turret, palette.BRITISH_OLIVE_TURRET))

    # The counterweight. Historically a plain welded box, and the second
    # thing after the barrel that says "Firefly" rather than "Sherman", so it
    # is modelled at full size and left as a single hard-edged block that
    # catches a highlight against the rounded turret ahead of it.
    weight_length = COUNTERWEIGHT_REAR_Y - COUNTERWEIGHT_FRONT_Y
    counterweight = meshbuild.box(
        "counterweight",
        (0.92, weight_length, 0.60),
        (0.0, (COUNTERWEIGHT_FRONT_Y + COUNTERWEIGHT_REAR_Y) / 2.0, HULL_ROOF_Z + 0.32),
    )
    meshbuild.bevel(counterweight, width=0.03, segments=2)
    parts.append(assign(counterweight, palette.BRITISH_OLIVE_TURRET))

    # The commander's cupola is offset to starboard (-X) and the loader's
    # hatch to port (+X), as the plan view shows. That asymmetry is real, and
    # it is also the only feature that lets a test tell a correctly built
    # vehicle from a mirrored one. Both were once on the wrong side, placed
    # under the mistaken belief that +X was starboard.
    cupola = meshbuild.cylinder(
        "cupola", 0.30, 0.16, center=(-0.42, -0.55, TURRET_ROOF_Z + 0.08), axis="Z", segments=14
    )
    meshbuild.shade_smooth(cupola, angle=50.0)
    parts.append(assign(cupola, palette.BRITISH_OLIVE_TURRET))

    hatch = meshbuild.cylinder(
        "loader_hatch", 0.24, 0.07,
        center=(0.40, -0.50, TURRET_ROOF_Z + 0.035), axis="Z", segments=12,
    )
    meshbuild.shade_smooth(hatch, angle=50.0)
    parts.append(assign(hatch, palette.BRITISH_OLIVE_DARK))

    return parts


def _build_gun() -> list[bpy.types.Object]:
    """Mantlet, the 17-pounder barrel, and its muzzle brake."""
    parts: list[bpy.types.Object] = []

    mantlet = meshbuild.cylinder(
        "mantlet", 0.42, 0.46, center=(0.0, MANTLET_Y, GUN_Z), axis="Y", segments=16
    )
    meshbuild.shade_smooth(mantlet, angle=50.0)
    parts.append(assign(mantlet, palette.BRITISH_OLIVE_TURRET))

    barrel = meshbuild.cylinder(
        "barrel",
        BARREL_RADIUS,
        abs(BARREL_MUZZLE_Y - BARREL_BREECH_Y),
        center=(0.0, (BARREL_BREECH_Y + BARREL_MUZZLE_Y) / 2.0, GUN_Z),
        axis="Y",
        segments=12,
        end_radius=BARREL_MUZZLE_RADIUS,
    )
    meshbuild.shade_smooth(barrel, angle=50.0)
    parts.append(assign(barrel, palette.GUN_STEEL))

    # The muzzle brake is wider than the barrel and so is the part of the gun
    # most likely to survive downscaling. It anchors the far end of the line.
    brake = meshbuild.cylinder(
        "muzzle_brake",
        MUZZLE_BRAKE_RADIUS,
        MUZZLE_BRAKE_LENGTH,
        center=(0.0, BARREL_MUZZLE_Y - MUZZLE_BRAKE_LENGTH / 2.0, GUN_Z),
        axis="Y",
        segments=12,
    )
    meshbuild.shade_smooth(brake, angle=50.0)
    parts.append(assign(brake, palette.GUN_STEEL))

    return parts


def _build_stowage() -> list[bpy.types.Object]:
    """Stowage, exhaust and the recognition star."""
    parts: list[bpy.types.Object] = []
    slope_start, slope_end = engine_deck_slope()

    # No canvas roll on the turret. It was there to pull a second light mark
    # away from the recognition star, but with the separate bustle removed the
    # turret finally reads as one round mass with one block behind it, and a
    # pale lump on the roof undid exactly that. The star is now the only light
    # mark on the vehicle, which is what it should be.
    # Flanking the star on the rear deck rather than sitting just behind the
    # counterweight, where in side view they stacked against it and turned
    # the turret's one clean block back into a pile of boxes.
    # Stowage boxes lie ON the sloping deck rather than being axis-aligned
    # boxes placed at its average height, which left them dug in at the front
    # edge and floating at the back.
    stow_profile = meshbuild.slope_plate_profile(
        slope_start, slope_end, position=0.575, half_length=0.33, thickness=0.26
    )
    # Moved outboard to clear the recognition circle, which is much wider
    # than the bare star was and which the boxes were sitting on top of.
    for index, x in enumerate((-1.04, 1.04)):
        stow = meshbuild.extrude_profile(f"stowage_{index}", stow_profile, 0.44, x_center=x)
        meshbuild.bevel(stow, width=0.03, segments=2)
        parts.append(assign(stow, palette.BRITISH_OLIVE_DUSTY))

    exhaust = meshbuild.box("exhaust", (0.95, 0.20, 0.26), (0.0, 3.05, 1.00))
    parts.append(assign(exhaust, palette.EXHAUST_RUST))

    # The star lies on the engine deck, which now slopes, so it is projected
    # onto that slope rather than drawn at one fixed height.
    circle, star = markings.star_in_circle_on_slope(
        "star", STAR_RADIUS, center=(0.0, 2.10), slope_start=slope_start, slope_end=slope_end
    )
    parts.append(assign(circle, palette.MARKING_WHITE))
    parts.append(assign(star, palette.MARKING_WHITE))

    return parts


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Firefly as a hull with a traversing turret.

    The turret is a separate group, and everything bolted to it travels with
    it: the gun, the mantlet, the cupola, and the counterweight on the back.
    That last one is the whole reason for the split. The counterweight exists
    to balance the 17-pounder, so it is part of the turret and has to swing
    with it; welded to the hull it would be nonsense.

    The pivot is the turret ring, so the engine traverses the turret by
    rotating this node about its own Z with no offset to look up.
    """
    return [
        assembly.Group(
            assembly.ROOT,
            [*_build_running_gear(), *_build_hull(), *_build_stowage()],
        ),
        assembly.Group(
            "turret",
            [*_build_turret(), *_build_gun()],
            pivot=(0.0, TURRET_Y, HULL_ROOF_Z),
            parent=assembly.ROOT,
        ),
    ]
