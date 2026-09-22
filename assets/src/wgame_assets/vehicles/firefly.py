"""Sherman Firefly VC, late 1944, British.

The Firefly is a Sherman with a 17-pounder anti-tank gun crammed into it, and
everything distinctive about its silhouette follows from that gun: a barrel
far longer than any other Sherman's, and a large counterweight box bolted to
the back of the turret to balance it.

That gives the asset a clear design target. At the sizes this game draws at,
the viewer is not going to resolve a Sherman's suspension or count its
hatches. What they can resolve is **a long thin line sticking a long way out
of a boxy hull, with a lump on the back of the turret**, and that reads as
"Firefly" and not as "Sherman" or "Panzer". So the barrel and the
counterweight get the attention, and the rest of the vehicle is built to be
correct without competing for notice.

The one place this departs from scale is barrel diameter. A 17-pounder barrel
is about 140 mm across. Over a 7.85 m vehicle drawn 48 pixels wide, that is
0.85 of a pixel: it would alias into a faint intermittent smudge and the
vehicle's single most identifying feature would be lost to the sampler. The
barrel is therefore modelled at roughly 1.9 times true diameter, which is
about 1.6 pixels and survives. Its *length* is left true, because length is
what carries the identification and it costs nothing to keep honest.
"""

from __future__ import annotations

import bpy

from ..core import markings, meshbuild, palette, running_gear
from ..core.materials import assign
from ..registry import VehicleSpec

# --- the layout, as named numbers rather than literals in the build ---------

HULL_FRONT_Y = -2.85
HULL_REAR_Y = 3.135
HULL_WIDTH = 2.30
HULL_FLOOR_Z = 0.45
HULL_ROOF_Z = 1.75
GLACIS_TOP_Y = -1.95          # where the sloped front plate meets the deck
ENGINE_DECK_END_Y = 2.60

# The cast final drive housing across the nose. A Sherman's rounded snout is
# one of its few genuinely distinctive features from the front and it is what
# stops the hull reading as a plain wedge in three-quarter views.
NOSE_RADIUS = 0.50
NOSE_LENGTH = 2.20
NOSE_Z = 0.72

TRACK_X = 1.12                # centre of each track run
TRACK_WIDTH = 0.42
TRACK_TOP_Z = 0.95
TRACK_FRONT_Y = -2.98
TRACK_REAR_Y = 2.98

WHEEL_RADIUS = 0.27
WHEEL_FACE_X = TRACK_X + TRACK_WIDTH / 2.0     # the track's outer face
WHEEL_Y = (-2.28, -1.52, -0.43, 0.33, 1.42, 2.18)
BOGIE_Y = (-1.90, -0.05, 1.80)

TURRET_Y = -0.25
TURRET_RADIUS = 0.88
TURRET_TOP_RADIUS = 0.80
TURRET_HEIGHT = 0.82
TURRET_ROOF_Z = HULL_ROOF_Z + TURRET_HEIGHT

GUN_Z = 2.05
MANTLET_Y = -1.15
BARREL_BREECH_Y = -1.30
BARREL_MUZZLE_Y = -4.40
BARREL_RADIUS = 0.135         # ~1.9x true scale; see the module docstring
BARREL_MUZZLE_RADIUS = 0.115
MUZZLE_BRAKE_RADIUS = 0.175
MUZZLE_BRAKE_LENGTH = 0.32

STAR_RADIUS = 0.58


def _hull_profile() -> list[tuple[float, float]]:
    """The hull's side outline: sloped glacis, flat deck, cut-off tail.

    The engine deck is modelled flat rather than with the Sherman's slight
    rearward slope. The slope is about 80 mm over two and a half metres,
    invisible at any supported zoom, and a flat deck gives the recognition
    star a plane to sit on without needing to be tilted to match.
    """
    return [
        (HULL_FRONT_Y, 0.95),
        (GLACIS_TOP_Y, HULL_ROOF_Z),
        (ENGINE_DECK_END_Y, HULL_ROOF_Z),
        (HULL_REAR_Y, 1.15),
        (HULL_REAR_Y, HULL_FLOOR_Z),
        (HULL_FRONT_Y, HULL_FLOOR_Z),
    ]


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Firefly and return its painted parts, ready to be joined."""
    parts: list[bpy.types.Object] = []

    # --- running gear -------------------------------------------------------
    # Painted first so it sits at the bottom of the material list, which keeps
    # the dark track primitive adjacent in the exported file.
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
        wheel_width=0.07,
    ):
        parts.append(assign(meshbuild.shade_smooth(wheel), palette.RUBBER))

    # The suspension blocks are painted in the dusty variant, not the base
    # olive. Vehicles are filthy along the bottom edge and clean on top, and
    # reproducing that as a light band low down doubles as value separation:
    # it stops the hull and the tracks merging into one dark mass at distance.
    for housing in running_gear.bogie_housings(
        "bogie",
        y_positions=BOGIE_Y,
        x_center=WHEEL_FACE_X - 0.04,
        size=(0.10, 0.74, 0.46),
        z=0.52,
    ):
        parts.append(assign(housing, palette.BRITISH_OLIVE_DUSTY))

    # --- hull ---------------------------------------------------------------
    hull = meshbuild.extrude_profile("hull", _hull_profile(), HULL_WIDTH)
    meshbuild.bevel(hull, width=0.045, segments=2)
    parts.append(assign(hull, palette.BRITISH_OLIVE))

    nose = meshbuild.cylinder(
        "nose", NOSE_RADIUS, NOSE_LENGTH, center=(0.0, HULL_FRONT_Y, NOSE_Z), axis="X", segments=14
    )
    meshbuild.shade_smooth(nose, angle=50.0)
    parts.append(assign(nose, palette.BRITISH_OLIVE))

    # Driver and co-driver hatches. Too small to resolve at 32 px, but they
    # are the only thing breaking up the front deck at the top of the
    # supported zoom range, where a blank plate looks unfinished.
    for index, x in enumerate((-0.52, 0.52)):
        hatch_plate = meshbuild.cylinder(
            f"crew_hatch_{index}", 0.26, 0.06,
            center=(x, -1.62, HULL_ROOF_Z + 0.03), axis="Z", segments=10,
        )
        meshbuild.shade_smooth(hatch_plate, angle=50.0)
        parts.append(assign(hatch_plate, palette.BRITISH_OLIVE_DARK))

    # --- turret -------------------------------------------------------------
    turret = meshbuild.cylinder(
        "turret",
        TURRET_RADIUS,
        TURRET_HEIGHT,
        center=(0.0, TURRET_Y, HULL_ROOF_Z + TURRET_HEIGHT / 2.0),
        axis="Z",
        segments=18,
        end_radius=TURRET_TOP_RADIUS,
    )
    meshbuild.shade_smooth(turret, angle=50.0)
    parts.append(assign(turret, palette.BRITISH_OLIVE_TURRET))

    bustle = meshbuild.box("bustle", (1.35, 0.85, 0.66), (0.0, 0.62, 2.08))
    meshbuild.bevel(bustle, width=0.04, segments=2)
    parts.append(assign(bustle, palette.BRITISH_OLIVE_TURRET))

    # The counterweight. Historically a plain welded box, and the second
    # thing after the barrel that says "Firefly" rather than "Sherman", so it
    # is modelled at full size and left as a hard-edged block that catches a
    # highlight against the rounded turret behind it.
    counterweight = meshbuild.box("counterweight", (0.74, 0.58, 0.58), (0.0, 1.18, 2.14))
    meshbuild.bevel(counterweight, width=0.03, segments=2)
    parts.append(assign(counterweight, palette.BRITISH_OLIVE_TURRET))

    cupola = meshbuild.cylinder(
        "cupola", 0.30, 0.17, center=(0.42, -0.60, TURRET_ROOF_Z + 0.085), axis="Z", segments=12
    )
    meshbuild.shade_smooth(cupola, angle=50.0)
    parts.append(assign(cupola, palette.BRITISH_OLIVE_TURRET))

    hatch = meshbuild.cylinder(
        "hatch", 0.24, 0.07, center=(-0.40, -0.55, TURRET_ROOF_Z + 0.035), axis="Z", segments=12
    )
    meshbuild.shade_smooth(hatch, angle=50.0)
    parts.append(assign(hatch, palette.BRITISH_OLIVE_DARK))

    # --- gun ----------------------------------------------------------------
    mantlet = meshbuild.cylinder(
        "mantlet", 0.42, 0.45, center=(0.0, MANTLET_Y, GUN_Z), axis="Y", segments=14
    )
    meshbuild.shade_smooth(mantlet, angle=50.0)
    parts.append(assign(mantlet, palette.BRITISH_OLIVE_TURRET))

    barrel_length = BARREL_MUZZLE_Y - BARREL_BREECH_Y
    barrel = meshbuild.cylinder(
        "barrel",
        BARREL_RADIUS,
        abs(barrel_length),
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

    # --- stowage and fittings ----------------------------------------------
    # The pale canvas roll rides on the turret bustle, not on the engine deck.
    # On the deck it sat close enough to the recognition star that at 32-48 px
    # the two merged into one shapeless light streak and neither read for what
    # it was. Moving it onto the turret separates the two light marks, gives
    # the rear deck to the star alone, and adds usefully to the turret mass,
    # which is the silhouette feature that most needed the help.
    bedroll = meshbuild.box("bedroll", (0.92, 0.48, 0.24), (0.0, 0.98, 2.53))
    meshbuild.bevel(bedroll, width=0.04, segments=2)
    parts.append(assign(bedroll, palette.BRITISH_CANVAS))

    for index, (size, center) in enumerate(
        (
            ((0.62, 0.80, 0.28), (0.74, 1.62, HULL_ROOF_Z + 0.14)),
            ((0.52, 0.58, 0.24), (-0.74, 1.55, HULL_ROOF_Z + 0.12)),
        )
    ):
        stow = meshbuild.box(f"stowage_{index}", size, center)
        meshbuild.bevel(stow, width=0.03, segments=2)
        parts.append(assign(stow, palette.BRITISH_OLIVE_DUSTY))

    exhaust = meshbuild.box("exhaust", (0.95, 0.22, 0.28), (0.0, 3.02, 1.00))
    parts.append(assign(exhaust, palette.EXHAUST_RUST))

    star = markings.star("star", STAR_RADIUS, HULL_ROOF_Z, center=(0.0, 2.15))
    parts.append(assign(star, palette.MARKING_WHITE))

    return parts
