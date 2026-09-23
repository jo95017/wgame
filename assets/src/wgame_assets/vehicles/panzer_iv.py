"""Panzer IV Ausf. H, late war, German.

The Panzer IV is the Firefly's opposite number and is built to contrast with
it on every axis that survives being small.

**Value and hue.** Dunkelgelb sits well above the terrain in luminance where
the British olive sits well below it. Two tanks of similar size and layout
therefore never have to be told apart by shape: one is a light object and the
other a dark one, and that read holds at any size and against grass or bare
earth alike.

**Silhouette.** Where the Sherman is round -- cast turret, rounded nose --
the Panzer IV is flat and angular everywhere, and the Schuerzen side skirts
extend that into the plan view, making the whole vehicle a hard-edged slab.
Seen from above, a rectangle with a short gun is a Panzer IV and a rounded
mass with a very long gun is a Firefly, and that distinction survives to the
bottom of the supported range.

**The camouflage is deliberately weak.** A late-war ambush scheme is a high
contrast pattern of red-brown and green over dunkelgelb, and reproducing it
faithfully would be actively harmful here: at 32-48 px a three-colour blotch
pattern shatters the vehicle into unrelated fragments, and the fragments read
as several small objects rather than one tank. The camo swatches are
therefore held close in value to the base colour. They do their job at the
top of the zoom range, where a plain yellow tank looks wrong, and do as close
to nothing as possible at the bottom, where anything else would be damage.
"""

from __future__ import annotations

import bpy

from ..core import assembly, markings, meshbuild, palette, running_gear
from ..core.materials import assign
from ..registry import VehicleSpec

HULL_FRONT_Y = -2.96
HULL_REAR_Y = 2.96
HULL_WIDTH = 2.40
HULL_FLOOR_Z = 0.42
HULL_DECK_Z = 1.02

SUPER_WIDTH = 2.88           # the superstructure overhangs the tracks
SUPER_FRONT_Y = -2.62
SUPER_REAR_Y = 2.48
SUPER_ROOF_Z = 1.55

TRACK_X = 1.20
TRACK_WIDTH = 0.40
TRACK_TOP_Z = 0.98
WHEEL_RADIUS = 0.235
WHEEL_FACE_X = TRACK_X + TRACK_WIDTH / 2.0
WHEEL_Y = (-2.05, -1.58, -0.95, -0.48, 0.48, 0.95, 1.58, 2.05)
RETURN_ROLLER_Y = (-1.50, -0.55, 0.45, 1.45)

# The side skirts. Thin, flat, and standing well proud of the hull, which is
# what turns the plan view into an unbroken rectangle.
SKIRT_X = 1.665
SKIRT_THICKNESS = 0.05
SKIRT_TOP_Z = 1.55
SKIRT_BOTTOM_Z = 0.88

TURRET_FRONT_Y = -1.07
TURRET_REAR_Y = 0.97
TURRET_WIDTH = 2.05
TURRET_ROOF_Z = 2.32

GUN_Z = 1.92
BARREL_BREECH_Y = -1.25
BARREL_MUZZLE_Y = -3.72
BARREL_RADIUS = 0.130        # exaggerated for the same reason as the Firefly's
BARREL_MUZZLE_RADIUS = 0.115
MUZZLE_BRAKE_RADIUS = 0.195
MUZZLE_BRAKE_LENGTH = 0.34


def _hull_profile() -> list[tuple[float, float]]:
    """The lower hull: a flat-bottomed tub with a short sloped nose plate."""
    return [
        (HULL_FRONT_Y, HULL_FLOOR_Z),
        (HULL_FRONT_Y, 0.72),
        (-2.50, HULL_DECK_Z),
        (HULL_REAR_Y, HULL_DECK_Z),
        (HULL_REAR_Y, HULL_FLOOR_Z),
    ]


def _superstructure_profile() -> list[tuple[float, float]]:
    """The fighting compartment, wider than the hull and sloped at the front."""
    return [
        (SUPER_FRONT_Y, HULL_DECK_Z),
        (-2.18, SUPER_ROOF_Z),
        (SUPER_REAR_Y, SUPER_ROOF_Z),
        (SUPER_REAR_Y, HULL_DECK_Z),
    ]


def _turret_profile() -> list[tuple[float, float]]:
    """The turret in side view: flat sides, sloped front and rear plates.

    Angular on purpose. The Sherman's turret is a rounded casting and this
    one is a welded box, and holding on to that difference is most of what
    tells the two tanks apart once the gun length stops being resolvable.
    """
    return [
        (TURRET_FRONT_Y, SUPER_ROOF_Z),
        (TURRET_FRONT_Y + 0.12, TURRET_ROOF_Z),
        (TURRET_REAR_Y - 0.14, TURRET_ROOF_Z),
        (TURRET_REAR_Y, SUPER_ROOF_Z),
    ]


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Panzer IV and return its painted parts, ready to be joined."""
    parts: list[bpy.types.Object] = []

    # --- running gear -------------------------------------------------------
    profile = running_gear.track_profile(
        front_y=-2.86, rear_y=2.86, top_z=TRACK_TOP_Z, nose_radius=0.34
    )
    for track in running_gear.track_pair("track", profile, width=TRACK_WIDTH, x_center=TRACK_X):
        parts.append(assign(track, palette.TRACK_STEEL))

    # Eight small road wheels a side rather than the Sherman's six larger
    # ones. Individually unresolvable, but the pitch of the row differs
    # enough to change the texture of the vehicle's lower edge.
    for wheel in running_gear.bogie_row(
        "wheel",
        y_positions=WHEEL_Y,
        x_face=WHEEL_FACE_X,
        wheel_radius=WHEEL_RADIUS,
        wheel_width=0.06,
        segments=10,
    ):
        parts.append(assign(meshbuild.shade_smooth(wheel), palette.RUBBER))

    for roller in running_gear.bogie_row(
        "roller",
        y_positions=RETURN_ROLLER_Y,
        x_face=WHEEL_FACE_X,
        wheel_radius=0.12,
        wheel_width=0.05,
        z=0.92,
        segments=8,
    ):
        parts.append(assign(meshbuild.shade_smooth(roller), palette.RUBBER))

    # --- hull and superstructure -------------------------------------------
    hull = meshbuild.extrude_profile("hull", _hull_profile(), HULL_WIDTH)
    meshbuild.bevel(hull, width=0.035, segments=2)
    parts.append(assign(hull, palette.GERMAN_DUNKELGELB))

    superstructure = meshbuild.extrude_profile(
        "superstructure", _superstructure_profile(), SUPER_WIDTH
    )
    meshbuild.bevel(superstructure, width=0.04, segments=2)
    parts.append(assign(superstructure, palette.GERMAN_DUNKELGELB))

    # --- Schuerzen ----------------------------------------------------------
    for side, sign in (("r", 1.0), ("l", -1.0)):
        skirt = meshbuild.box(
            f"skirt_{side}",
            (SKIRT_THICKNESS, 4.80, SKIRT_TOP_Z - SKIRT_BOTTOM_Z),
            (sign * SKIRT_X, 0.05, (SKIRT_TOP_Z + SKIRT_BOTTOM_Z) / 2.0),
        )
        parts.append(assign(skirt, palette.GERMAN_DUNKELGELB_DUSTY))

    # --- turret -------------------------------------------------------------
    turret = meshbuild.extrude_profile("turret", _turret_profile(), TURRET_WIDTH)
    meshbuild.bevel(turret, width=0.04, segments=2)
    parts.append(assign(turret, palette.GERMAN_DUNKELGELB))

    for side, sign in (("r", 1.0), ("l", -1.0)):
        turret_skirt = meshbuild.box(
            f"turret_skirt_{side}",
            (SKIRT_THICKNESS, 1.70, 0.58),
            (sign * 1.14, -0.05, 1.90),
        )
        parts.append(assign(turret_skirt, palette.GERMAN_DUNKELGELB_DUSTY))

    cupola = meshbuild.cylinder(
        "cupola", 0.36, 0.30, center=(0.0, 0.58, TURRET_ROOF_Z + 0.15), axis="Z", segments=12
    )
    meshbuild.shade_smooth(cupola, angle=50.0)
    parts.append(assign(cupola, palette.GERMAN_DUNKELGELB))

    # --- gun ----------------------------------------------------------------
    mantlet = meshbuild.box("mantlet", (1.10, 0.34, 0.62), (0.0, TURRET_FRONT_Y - 0.10, GUN_Z))
    meshbuild.bevel(mantlet, width=0.035, segments=2)
    parts.append(assign(mantlet, palette.GERMAN_DUNKELGELB))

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

    # The KwK 40's double-baffle muzzle brake is chunky enough to register as
    # a distinct blob on the end of the barrel, which helps the short German
    # gun read as a gun rather than as an aerial.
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

    # --- stowage ------------------------------------------------------------
    stowage_box = meshbuild.box("stowage_box", (1.05, 0.44, 0.34), (0.0, 0.80, TURRET_ROOF_Z - 0.10))
    meshbuild.bevel(stowage_box, width=0.03, segments=2)
    parts.append(assign(stowage_box, palette.GERMAN_DUNKELGELB_DUSTY))

    for index, x in enumerate((-0.80, 0.80)):
        spare_track = meshbuild.box(
            f"spare_track_{index}", (0.46, 0.10, 0.30), (x, -2.42, 1.32)
        )
        parts.append(assign(spare_track, palette.TRACK_STEEL))

    # --- camouflage and markings -------------------------------------------
    # Irregular low-sided discs stand in for sprayed camo patches. They are
    # only applied to the horizontal surfaces, because those are the ones the
    # game camera sees, and they are kept clear of the cross.
    camo_patches = (
        ("camo_a", 0.66, (0.55, -1.78), SUPER_ROOF_Z, palette.GERMAN_CAMO_GREEN, 11),
        ("camo_b", 0.52, (-0.72, -2.08), SUPER_ROOF_Z, palette.GERMAN_CAMO_BROWN, 23),
        ("camo_c", 0.56, (-0.58, 2.16), SUPER_ROOF_Z, palette.GERMAN_CAMO_GREEN, 37),
        ("camo_d", 0.46, (0.40, -0.28), TURRET_ROOF_Z, palette.GERMAN_CAMO_BROWN, 51),
    )
    for name, radius, center, z, swatch, seed in camo_patches:
        patch = markings.camo_patch(
            name, radius, z + markings.DECAL_LIFT, center=center, seed=seed
        )
        parts.append(assign(patch, swatch))

    black, white = markings.balkenkreuz("cross", 0.52, SUPER_ROOF_Z, center=(0.0, 1.62))
    parts.append(assign(black, palette.MARKING_BLACK))
    parts.append(assign(white, palette.MARKING_WHITE))

    # One rigid body: nothing on this vehicle moves independently.
    return assembly.single(parts)
