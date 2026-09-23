"""Panzer IV Ausf. H, late war, German.

The Panzer IV is the Firefly's opposite number and is built to contrast with
it on every axis that survives being small.

**Value and hue.** Dunkelgelb sits well above the terrain in luminance where
the British olive sits well below it. Two tanks of similar size and layout
therefore never have to be told apart by shape: one is a light object and the
other a dark one, and that read holds at any size and against grass or bare
earth alike.

**Silhouette.** Where the Sherman is round -- cast turret, broad hull
flush with its tracks -- the Panzer IV is flat and angular everywhere, a
narrow box set between its tracks with flat track guards either side. The
Schuerzen, hung well out on brackets, extend that into the plan view and
make the whole vehicle a hard-edged slab.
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

# Dimensions are measured from two Ausf. H references in reference/: the
# side and front views of a DEF.MODEL painting guide, at 105.4 px/m (7.02 m
# over the gun), and the plan view of J.L. Rue's four-view. The first model
# was not built from a drawing, and three of its defects were structural.

HULL_FRONT_Y = -2.96
HULL_REAR_Y = 2.96
HULL_FLOOR_Z = 0.42
HULL_DECK_Z = 1.02

# The hull and superstructure are ONE width and sit BETWEEN the tracks, 1.85 m
# across against 2.85 m over the tracks. That inset is the Panzer IV's
# signature from above and from the front: a narrow box with a flat track
# guard running along each side of it. The first model made the
# superstructure 2.88 m, overhanging the tracks, which is the Sherman's
# layout and reads as the wrong tank.
HULL_WIDTH = 1.85
SUPER_WIDTH = HULL_WIDTH
SUPER_FRONT_Y = -2.60
SUPER_FRONT_TOP_Y = -2.40     # the driver's plate stands nearly upright
SUPER_REAR_Y = 2.48
SUPER_ROOF_Z = 1.72

TRACK_X = 1.21
TRACK_WIDTH = 0.43
TRACK_TOP_Z = 0.98
TRACK_FRONT_Y = -2.76         # round the sprocket
TRACK_REAR_Y = 2.83           # round the idler
TRACK_END_HEIGHT = 0.58
TRACK_GROUND_INSET = 0.80

# The track guards: flat plates over each track, level with its top run.
GUARD_Z = 1.00
GUARD_THICKNESS = 0.04
GUARD_FRONT_Y = -2.95
GUARD_REAR_Y = 2.70

WHEEL_RADIUS = 0.235
WHEEL_FACE_X = TRACK_X + TRACK_WIDTH / 2.0
# Eight wheels at an even pitch of about half a metre. The first model
# grouped them as four pairs with a wide gap in the middle; the drawing has
# no gap.
WHEEL_Y = (-1.83, -1.34, -0.84, -0.35, 0.16, 0.65, 1.16, 1.65)
RETURN_ROLLER_Y = (-1.50, -0.55, 0.45, 1.45)

# The side skirts. Thin, flat, and standing well proud of the hull on a
# hanger rail carried by brackets from the superstructure side. Without the
# rail and brackets they read as panels floating beside the tank.
#
# Not a rectangle. The skirts hang low, their bottom edge level with the top
# of the road wheels, just clearing them; all four corners are chamfered, the
# lower ones rising steeply toward each end; and a short front panel angles
# in toward the front of the track guard. That outline is what makes a
# Schuerzen-hung Panzer IV recognisable in side view. An earlier version
# stopped them at 0.75 m, a misreading of the drawing that left the whole
# lower band missing. Given as a plan-view path of (x, y, bottom, top), for
# the +X side.
SKIRT_X = 1.665
SKIRT_THICKNESS = 0.05
SKIRT_RAIL_Z = 1.65
SKIRT_PATH = (
    (1.45, -2.67, 1.00, 1.26),     # the angled front panel's leading edge
    (SKIRT_X, -2.37, 0.75, 1.53),
    (SKIRT_X, -1.73, 0.51, 1.64),
    (SKIRT_X, -1.02, 0.51, 1.70),
    (SKIRT_X, 1.23, 0.51, 1.70),
    (SKIRT_X, 1.90, 0.51, 1.59),
    (SKIRT_X, 2.46, 0.80, 1.50),
)
# The rail stops where the chamfered top edge drops below it.
SKIRT_RAIL_Y = (-1.60, 1.60)
SKIRT_BRACKET_Y = (-1.40, -0.45, 0.60, 1.50)

TURRET_FRONT_Y = -1.00
TURRET_REAR_Y = 0.97
TURRET_WIDTH = 1.80
TURRET_ROOF_Z = 2.25

# The turret Schuerzen wrap the whole turret on short standoff brackets:
# angled faces closing in to the turret front either side of the mantlet,
# long flat sides, cut-off rear corners, and the back enclosing the stowage
# bin. Read off the plan view as a path in (x, y), and stretched fore and aft
# to the side view's length, since the plan drawing is the coarser of the two.
TURRET_SKIRT_X = 1.24
TURRET_SKIRT_REAR_Y = 1.84
TURRET_SKIRT_BOTTOM_Z = 1.79
TURRET_SKIRT_OUTLINE = (
    (0.60, -0.98),
    (1.02, -0.72),
    (TURRET_SKIRT_X, -0.40),
    (TURRET_SKIRT_X, 0.95),
    (1.05, 1.55),
    (0.60, TURRET_SKIRT_REAR_Y),
    (-0.60, TURRET_SKIRT_REAR_Y),
    (-1.05, 1.55),
    (-TURRET_SKIRT_X, 0.95),
    (-TURRET_SKIRT_X, -0.40),
    (-1.02, -0.72),
    (-0.60, -0.98),
)

GUN_Z = 1.99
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
    """The fighting compartment, as wide as the hull, with a near-upright front plate."""
    return [
        (SUPER_FRONT_Y, HULL_DECK_Z),
        (SUPER_FRONT_TOP_Y, SUPER_ROOF_Z),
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
        front_y=TRACK_FRONT_Y,
        rear_y=TRACK_REAR_Y,
        top_z=TRACK_TOP_Z,
        nose_radius=TRACK_END_HEIGHT,
        ground_inset=TRACK_GROUND_INSET,
    )
    for track in running_gear.track_pair("track", profile, width=TRACK_WIDTH, x_center=TRACK_X):
        parts.append(assign(track, palette.TRACK_STEEL))

    # Eight small road wheels a side rather than the Sherman's six larger
    # ones, evenly pitched. Individually unresolvable, but the pitch of the
    # row differs enough to change the texture of the vehicle's lower edge.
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

    # Track guards, one over each track, running the length of the hull.
    # Dusty rather than base dunkelgelb, like every low surface in the set:
    # they collect what the tracks throw up. It also matters for value. The
    # guards sit low and largely in the hull's and the skirts' shadow, and
    # replacing the first model's broad sunlit roof with them pulled the
    # vehicle's mean below the terrain, which ADR-004 forbids.
    guard_length = GUARD_REAR_Y - GUARD_FRONT_Y
    guard_inner_x = HULL_WIDTH / 2.0
    guard_outer_x = TRACK_X + TRACK_WIDTH / 2.0 + 0.02
    for side, sign in (("l", 1.0), ("r", -1.0)):
        guard = meshbuild.box(
            f"track_guard_{side}",
            (guard_outer_x - guard_inner_x, guard_length, GUARD_THICKNESS),
            (
                sign * (guard_inner_x + guard_outer_x) / 2.0,
                (GUARD_FRONT_Y + GUARD_REAR_Y) / 2.0,
                GUARD_Z + GUARD_THICKNESS / 2.0,
            ),
        )
        parts.append(assign(guard, palette.GERMAN_DUNKELGELB_DUSTY))

    # --- Schuerzen ----------------------------------------------------------
    # Panels hung from a rail, the rail carried on brackets from the
    # superstructure side. The gap between panel and hull is real; the
    # brackets are what make it read as deliberate.
    rail_length = SKIRT_RAIL_Y[1] - SKIRT_RAIL_Y[0]
    rail_centre_y = (SKIRT_RAIL_Y[0] + SKIRT_RAIL_Y[1]) / 2.0
    for side, sign in (("l", 1.0), ("r", -1.0)):
        path = [(sign * x, y, bottom, top) for x, y, bottom, top in SKIRT_PATH]
        skirt = meshbuild.plan_wall(f"skirt_{side}", path, SKIRT_THICKNESS)
        parts.append(assign(skirt, palette.GERMAN_DUNKELGELB_DUSTY))

        rail = meshbuild.box(
            f"skirt_rail_{side}",
            (0.06, rail_length, 0.06),
            (sign * (SKIRT_X - 0.05), rail_centre_y, SKIRT_RAIL_Z),
        )
        parts.append(assign(rail, palette.GERMAN_DUNKELGELB))

        bracket_span = SKIRT_X - HULL_WIDTH / 2.0
        for index, y in enumerate(SKIRT_BRACKET_Y):
            bracket = meshbuild.box(
                f"skirt_bracket_{side}{index}",
                (bracket_span, 0.06, 0.06),
                (sign * (HULL_WIDTH / 2.0 + bracket_span / 2.0), y, SKIRT_RAIL_Z),
            )
            parts.append(assign(bracket, palette.GERMAN_DUNKELGELB))

    # --- turret -------------------------------------------------------------
    turret = meshbuild.extrude_profile("turret", _turret_profile(), TURRET_WIDTH)
    meshbuild.bevel(turret, width=0.04, segments=2)
    parts.append(assign(turret, palette.GERMAN_DUNKELGELB))

    turret_skirt = meshbuild.plan_wall(
        "turret_skirt",
        [(x, y, TURRET_SKIRT_BOTTOM_Z, TURRET_ROOF_Z) for x, y in TURRET_SKIRT_OUTLINE],
        SKIRT_THICKNESS,
    )
    parts.append(assign(turret_skirt, palette.GERMAN_DUNKELGELB_DUSTY))

    standoff_z = (TURRET_SKIRT_BOTTOM_Z + TURRET_ROOF_Z) / 2.0 + 0.12
    standoff_span = TURRET_SKIRT_X - TURRET_WIDTH / 2.0 + 0.05
    for side, sign in (("l", 1.0), ("r", -1.0)):
        for index, y in enumerate((-0.20, 0.60)):
            standoff = meshbuild.box(
                f"turret_standoff_{side}{index}",
                (standoff_span, 0.06, 0.06),
                (sign * (TURRET_SKIRT_X - standoff_span / 2.0), y, standoff_z),
            )
            parts.append(assign(standoff, palette.GERMAN_DUNKELGELB))

    cupola = meshbuild.cylinder(
        "cupola", 0.36, 0.30, center=(0.0, 0.58, TURRET_ROOF_Z + 0.15), axis="Z", segments=12
    )
    meshbuild.shade_smooth(cupola, angle=50.0)
    parts.append(assign(cupola, palette.GERMAN_DUNKELGELB))

    # --- gun ----------------------------------------------------------------
    # A narrow box mantlet with a cylindrical sleeve ahead of it, both far
    # smaller than the first model's 1.1 m slab.
    mantlet = meshbuild.box("mantlet", (0.56, 0.20, 0.30), (0.0, TURRET_FRONT_Y - 0.08, GUN_Z))
    meshbuild.bevel(mantlet, width=0.03, segments=2)
    parts.append(assign(mantlet, palette.GERMAN_DUNKELGELB))

    sleeve = meshbuild.cylinder(
        "gun_sleeve", 0.17, 0.42, center=(0.0, TURRET_FRONT_Y - 0.39, GUN_Z), axis="Y", segments=12
    )
    meshbuild.shade_smooth(sleeve, angle=50.0)
    parts.append(assign(sleeve, palette.GERMAN_DUNKELGELB))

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
    # The stowage bin fills the space behind the turret, inside the skirt's
    # cut-off rear corners.
    bin_rear_y = TURRET_SKIRT_REAR_Y - 0.14
    stowage_box = meshbuild.box(
        "stowage_box", (1.20, bin_rear_y - TURRET_REAR_Y, 0.34),
        (0.0, (TURRET_REAR_Y + bin_rear_y) / 2.0, TURRET_ROOF_Z - 0.19),
    )
    meshbuild.bevel(stowage_box, width=0.03, segments=2)
    parts.append(assign(stowage_box, palette.GERMAN_DUNKELGELB_DUSTY))

    # Spare track links hung across the nose, as the front view shows: a
    # wide run on the lower nose plate and a shorter one on the plate above.
    # Rusted brown, as the reference draws them, not bare dark steel: two
    # bands this size in near-black were enough on their own to pull the
    # tank's mean value below the terrain.
    nose_plate = ((HULL_FRONT_Y, 0.72), (-2.50, HULL_DECK_Z))
    driver_plate = ((SUPER_FRONT_Y, HULL_DECK_Z), (SUPER_FRONT_TOP_Y, SUPER_ROOF_Z))
    for index, (plate, width) in enumerate(((nose_plate, 1.25), (driver_plate, 0.95))):
        links = meshbuild.slope_plate_profile(
            plate[0], plate[1], position=0.45, half_length=0.14, thickness=0.09
        )
        spare_track = meshbuild.extrude_profile(f"spare_track_{index}", links, width)
        parts.append(assign(spare_track, palette.EXHAUST_RUST))

    # --- camouflage and markings -------------------------------------------
    # Irregular low-sided discs stand in for sprayed camo patches. They are
    # only applied to the horizontal surfaces, because those are the ones the
    # game camera sees, and they are kept clear of the cross.
    # Each roof patch stays inside the superstructure's half-width of 0.925.
    # They were laid out for the first model's 2.88 m roof, and on the
    # narrower one three of them hung off its edge in mid-air.
    camo_patches = (
        ("camo_a", 0.45, (0.40, -1.70), SUPER_ROOF_Z, palette.GERMAN_CAMO_GREEN, 11),
        ("camo_b", 0.40, (-0.45, -2.05), SUPER_ROOF_Z, palette.GERMAN_CAMO_BROWN, 23),
        ("camo_c", 0.45, (-0.40, 2.10), SUPER_ROOF_Z, palette.GERMAN_CAMO_GREEN, 37),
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
