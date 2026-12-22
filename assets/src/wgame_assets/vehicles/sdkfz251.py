"""Sd.Kfz. 251/1 Ausf. D half-track troop carrier, German, late 1944.

A close-up model of the Hanomag. What makes it a 251:

* **The faceted hull**: an open-topped armoured box, widest at a waist above
  the tracks, with every plate sloping away from it.
* **The coffin nose**, tapering forward between two exposed wheels.
* **The interleaved road wheels**, filling the track run.
* **The overhanging rear plate** with its two doors.
* **The gun shield**, a V on the front of the compartment.

Measured from two drawings in the saved blog post in ``reference/``: the side
view of "251/1 Ausf D Standard Development" (60.4 px/m) and the plan, front
and rear of "251/1 Ausf D (Late)" (about 59 px/m across, 61 along). Both are
only 400 px wide, so outlines are good to about 2 cm and small fittings are
informed by the photographs in the same post, not measured.

The first model made the open top 1.80 m wide. The front, rear and plan views
all put it at 1.40 m: the upper plates lean in twice as far.
"""

from __future__ import annotations

import math

from mathutils import Matrix, Vector

import bpy

from ..core import assembly, markings, meshbuild, running_gear
from ..core.detail import Kit, lathe, prism, repeat, rounded_rect, seat
from ..core.palette import (
    EXHAUST_RUST,
    GERMAN_DUNKELGELB,
    GERMAN_DUNKELGELB_DUSTY,
    GERMAN_RUNNING_GEAR,
    GLASS,
    GUN_STEEL,
    MARKING_BLACK,
    MARKING_WHITE,
    RUBBER,
    TRACK_STEEL,
    WOOD,
)
from ..core.wheels import road_wheel
from ..registry import VehicleSpec

# --- hull -------------------------------------------------------------------

# The hull's section, as (half-width, height).
TOP = (0.705, 1.748)
WAIST = (1.050, 1.280)
FOOT = (0.530, 0.620)
WALL = 0.018
SKIRT_Z = 0.910               # bottom of the stowage bins, over the track

FRONT_WAIST_Y, FRONT_TOP_Y = -0.820, -0.575
REAR_FOOT_Y, REAR_TOP_Y = 2.310, 2.910
BINS_REAR_Y = 2.290
FLOOR_Z = 0.700

# The bonnet's port half, nose to compartment. Each station runs from the
# belly up: belly, inner edge, lower edge, shoulder, deck edge.
BONNET = (
    ((0.400, -2.710, 0.450), (0.415, -2.770, 0.600), (0.530, -2.635, 0.950), (0.538, -2.625, 0.975), (0.340, -2.520, 1.240)),
    ((0.440, -2.380, 0.450), (0.480, -2.380, 0.620), (0.550, -2.380, 0.970), (0.554, -2.380, 0.995), (0.381, -2.380, 1.261)),
    ((0.480, -1.380, 0.450), (0.610, -1.380, 0.940), (1.050, -1.380, 0.985), (1.050, -1.330, 1.030), (0.692, -1.330, 1.415)),
    ((0.500, -0.800, 0.420), (0.610, -0.800, 0.930), (1.050, -0.800, 0.950), (1.050, FRONT_WAIST_Y, WAIST[1]), (0.880, -0.700, 1.508)),
)

# --- running gear -----------------------------------------------------------

FRONT_WHEEL = (0.840, -2.300, 0.397)
TRACK_X = 0.810
TRACK_WIDTH = 0.280
TRACK_PITCH = 0.140
LINK_INNER = 0.045            # from the wheels' treads to the links' middle
PAD_DEPTH = 0.095             # from there to the ground
WHEEL_RADIUS = 0.250
WHEEL_Z = WHEEL_RADIUS + LINK_INNER + PAD_DEPTH
SPROCKET = (-1.137, 0.490, 0.280)
IDLER = (1.677, 0.430, 0.265)
OUTER_Y = (-0.177, 0.525, 1.223)
INNER_Y = (-0.540, 0.174, 0.876)

# --- fittings ---------------------------------------------------------------

FENDER_Z = 1.026
FENDER_FRONT_Y, FENDER_REAR_Y = -2.610, -1.960
LAMP = (0.690, -2.500, 1.205)
BINS_Y = ((-0.970, -0.243), (-0.030, 0.707), (1.137, 1.870))


def _front_y(z: float) -> float:
    """Where the leaning front plate is at height ``z``; upright below the waist."""
    travel = max(0.0, (z - WAIST[1]) / (TOP[1] - WAIST[1]))
    return FRONT_WAIST_Y + (FRONT_TOP_Y - FRONT_WAIST_Y) * travel


def _rear_y(z: float) -> float:
    """Where the overhanging rear plate is at height ``z``."""
    return REAR_FOOT_Y + (REAR_TOP_Y - REAR_FOOT_Y) * (z - FOOT[1]) / (TOP[1] - FOOT[1])


def _deck(x: float, y: float, lift: float = 0.0) -> Matrix:
    """A seat on the bonnet's top plate."""
    (_, y0, z0), (_, y1, z1) = BONNET[0][-1], BONNET[-1][-1]
    slope = (z1 - z0) / (y1 - y0)
    return seat((x, y, z0 + (y - y0) * slope), (0, -slope, 1)) @ Matrix.Translation((0, 0, lift))


def _front_plate(x: float, z: float) -> Matrix:
    """A seat on the plate in front of the driver: local Y runs up it."""
    slope = (FRONT_TOP_Y - FRONT_WAIST_Y) / (TOP[1] - WAIST[1])
    return seat((x, _front_y(z), z), (0, -1, slope))


def _rear_plate(x: float, z: float) -> Matrix:
    """A seat on the rear plate: local Y runs up it, local X to starboard."""
    lean = (REAR_TOP_Y - REAR_FOOT_Y) / (TOP[1] - FOOT[1])
    normal = Vector((0, 1, -lean)).normalized()
    up = Vector((0, lean, 1)).normalized()
    across = up.cross(normal)
    return Matrix.Translation((x, _rear_y(z), z)) @ Matrix((across, up, normal)).transposed().to_4x4()


def _upper_side(side: float, y: float, z: float) -> Matrix:
    """A seat on the inward-leaning upper side plate: local Y runs up it."""
    t = (z - WAIST[1]) / (TOP[1] - WAIST[1])
    normal = Vector((side * (TOP[1] - WAIST[1]), 0, WAIST[0] - TOP[0])).normalized()
    up = Vector((side * (TOP[0] - WAIST[0]), 0, TOP[1] - WAIST[1])).normalized()
    across = up.cross(normal)
    spot = (side * (WAIST[0] + (TOP[0] - WAIST[0]) * t), y, z)
    return Matrix.Translation(spot) @ Matrix((across, up, normal)).transposed().to_4x4()


def _mirrored(half: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """A closed ring from its port half."""
    return [*half, *[(-x, y, z) for x, y, z in reversed(half)]]


# --- running gear -----------------------------------------------------------


def _link(name: str) -> bpy.types.Object:
    """One cast track link with its rubber pad.

    Local Z points out of the track. The two sides of the link are open, and
    a pair of horns stands inward between the inner and outer wheels.
    """
    half, p = TRACK_WIDTH / 2, TRACK_PITCH
    parts = [
        meshbuild.box("bridge", (half * 2, p * 0.44, 0.034), (0, 0, 0.004)),
        meshbuild.cylinder("pin", 0.016, half * 1.96, center=(0, p * 0.5, 0), segments=8),
    ]
    for x in (-0.118, -0.045, 0.045, 0.118):
        parts.append(meshbuild.box("arm", (0.034, p * 0.94, 0.030), (x, 0, 0)))
    for x in (-0.055, 0.055):
        parts.append(meshbuild.loft_rings("horn", [
            [(x - 0.012, -0.030, -0.01), (x + 0.012, -0.030, -0.01), (x + 0.012, 0.030, -0.01), (x - 0.012, 0.030, -0.01)],
            [(x - 0.006, -0.010, -0.085), (x + 0.006, -0.010, -0.085), (x + 0.006, 0.010, -0.085), (x - 0.006, 0.010, -0.085)],
        ]))
    return meshbuild.join(parts, name)


def _track_wheel(kit: Kit, at: Matrix, radius: float, *, holes: int) -> None:
    """A rubber-rimmed disc wheel with a ring of lightening holes."""
    steel = GERMAN_RUNNING_GEAR
    rim = radius - 0.030
    kit.both(lathe("wheel_tyre", [(rim, -0.024), (radius - 0.004, -0.024), (radius, -0.018), (radius, 0.018), (radius - 0.004, 0.024), (rim, 0.024)], segments=40, axis="X", closed=True), RUBBER, at=at)
    disc = [(0.0, -0.020), (rim, -0.020), (rim, 0.026), (rim - 0.012, 0.026), (rim - 0.022, 0.012), (0.082, 0.012), (0.074, 0.030), (0.046, 0.034), (0.042, 0.052), (0.0, 0.056)]
    kit.both(lathe("wheel_disc", disc, segments=40, axis="X"), steel, at=at)
    middle = (rim + 0.060) / 2
    dish = lathe("hole", [(0.030, 0.0), (0.030, 0.003), (0.0, 0.003)], segments=14)
    lip = lathe("hole_lip", [(0.029, 0.0), (0.035, 0.0), (0.033, 0.006), (0.029, 0.006)], segments=14, closed=True)

    def ring(count: int, distance: float, along: float, shift: float = 0.0) -> list[Matrix]:
        return [Matrix.Rotation(2 * math.pi * (i + shift) / count, 4, "X") @ Matrix.Translation((along, 0, distance)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(count)]

    kit.both(repeat(dish, ring(holes, middle, 0.0115), "wheel_holes"), MARKING_BLACK, at=at)
    kit.both(repeat(lip, ring(holes, middle, 0.0115), "wheel_lips"), steel, at=at)
    bolt = lathe("bolt", [(0.008, 0.0), (0.008, 0.008), (0.0, 0.010)], segments=6)
    kit.both(repeat(bolt, ring(6, 0.060, 0.031, 0.5), "wheel_bolts"), steel, at=at, smooth=None)


def _build_track(kit: Kit) -> None:
    steel = GERMAN_RUNNING_GEAR
    lie = WHEEL_RADIUS + LINK_INNER
    path = running_gear.track_path(
        [(SPROCKET[0], SPROCKET[1], SPROCKET[2] + 0.030), (IDLER[0], IDLER[1], IDLER[2] + LINK_INNER), (INNER_Y[0], WHEEL_Z, lie), (OUTER_Y[-1], WHEEL_Z, lie)],
        # The top run lies along the tops of the road wheels.
        rollers=[(y, WHEEL_Z + lie) for y in sorted((*INNER_Y, *OUTER_Y))],
        sag=0.006,
    )
    seats = running_gear.link_seats(path, TRACK_X, TRACK_PITCH)
    kit.both(repeat(_link("track"), seats, "track"), TRACK_STEEL, smooth=30.0)
    shoe = meshbuild.box("shoe", (0.215, 0.092, 0.040), (0, 0, 0.032))
    kit.both(repeat(shoe, seats, "track_shoes"), TRACK_STEEL, smooth=None)
    pad = prism("pad", rounded_rect(0.200, 0.084, 0.014), 0.050, PAD_DEPTH, taper=0.94)
    kit.both(repeat(pad, seats, "track_pads"), RUBBER)

    # Outer wheels straddle the inner ones, which is what interleaves them.
    for ys, offsets in ((OUTER_Y, (0.100, -0.100)), (INNER_Y, (0.030, -0.030))):
        for y in ys:
            _track_wheel(kit, Matrix.Translation((TRACK_X + offsets[0], y, WHEEL_Z)), WHEEL_RADIUS, holes=8)
            kit.both(lathe("wheel_back", [(0.0, -0.024), (WHEEL_RADIUS, -0.024), (WHEEL_RADIUS, 0.024), (0.0, 0.024)], segments=32, axis="X"), RUBBER, at=Matrix.Translation((TRACK_X + offsets[1], y, WHEEL_Z)))
            kit.both(meshbuild.cylinder("wheel_axle", 0.034, 0.36, center=(TRACK_X - 0.12, y, WHEEL_Z), segments=14), steel)
            # The trailing arm to its torsion bar.
            kit.both(meshbuild.rod("swing_arm", (0.585, y, WHEEL_Z), (0.585, y - 0.17, 0.52), 0.034, segments=10), steel)
    _track_wheel(kit, Matrix.Translation((TRACK_X + 0.030, *IDLER[:2])), IDLER[2], holes=8)
    kit.both(lathe("idler_back", [(0.0, -0.024), (IDLER[2], -0.024), (IDLER[2], 0.024), (0.0, 0.024)], segments=32, axis="X"), RUBBER, at=Matrix.Translation((TRACK_X - 0.030, *IDLER[:2])))
    kit.both(meshbuild.cylinder("idler_axle", 0.040, 0.34, center=(TRACK_X - 0.13, *IDLER[:2]), segments=14), steel)

    # The sprocket drives on rollers, not teeth.
    at = Matrix.Translation((TRACK_X, *SPROCKET[:2]))
    r = SPROCKET[2]
    drum = [(0.0, -0.12), (r - 0.03, -0.12), (r - 0.03, 0.105), (r - 0.045, 0.118), (r - 0.060, 0.105), (0.105, 0.080), (0.100, 0.118), (0.060, 0.124), (0.052, 0.145), (0.0, 0.150)]
    kit.both(lathe("sprocket", drum, segments=48, axis="X"), steel, at=at)
    turns = [Matrix.Rotation(2 * math.pi * i / 12, 4, "X") for i in range(12)]
    kit.both(repeat(meshbuild.box("rib", (0.020, 0.018, 0.105), (0.100, 0, 0.158)), turns, "sprocket_ribs"), steel, at=at, bevel=0.004)
    kit.both(repeat(meshbuild.cylinder("roller", 0.024, 0.250, center=(0, 0, r - 0.022), segments=12), turns, "sprocket_rollers"), TRACK_STEEL, at=at)
    bolt = lathe("bolt", [(0.010, 0.0), (0.010, 0.010), (0.0, 0.012)], segments=6)
    spots = [Matrix.Rotation(2 * math.pi * i / 8, 4, "X") @ Matrix.Translation((0.116, 0, 0.080)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(8)]
    kit.both(repeat(bolt, spots, "sprocket_bolts"), steel, at=at, smooth=None)


def _build_front_axle(kit: Kit) -> None:
    steel = GERMAN_RUNNING_GEAR
    x, y, z = FRONT_WHEEL
    road_wheel(kit, "front_wheel", Matrix.Translation((x, y, z)), radius=z, width=0.190, rim=0.245, paint=GERMAN_DUNKELGELB, lugs=44, studs=8, dish=0.045, mirror=True)
    kit.box("axle_beam", (1.30, 0.075, 0.085), (0, y, z - 0.045), steel, bevel=0.012)
    kit.both(meshbuild.cylinder("axle_hub", 0.085, 0.13, center=(x - 0.135, y, z), segments=20), steel, bevel=0.010)
    for leaf in range(5):
        kit.box("front_leaf", (1.16 - leaf * 0.19, 0.060, 0.012), (0, y - 0.015, z + 0.090 - leaf * 0.013), steel, bevel=0.0)
    kit.box("spring_seat", (0.14, 0.10, 0.12), (0, y - 0.015, z + 0.030), steel, bevel=0.010)
    kit.bar("track_rod", [(-0.66, y + 0.12, z - 0.02), (0.66, y + 0.12, z - 0.02)], 0.016, steel, segments=8)
    for side in (-1.0, 1.0):
        kit.bar("radius_rod", [(side * 0.60, y, z - 0.05), (side * 0.20, -1.50, 0.42)], 0.022, steel, segments=8)
        # Front towing hook, on the frame below the nose.
        hook = [(side * 0.30 + 0.0, -2.62, 0.560), (side * 0.30, -2.80, 0.570), (side * 0.30, -2.872, 0.600), (side * 0.30, -2.885, 0.650), (side * 0.30, -2.840, 0.680), (side * 0.30, -2.800, 0.655)]
        kit.bar("front_hook", hook, 0.018, steel, segments=8)


# --- hull -------------------------------------------------------------------


def _build_bonnet(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    kit.add(meshbuild.loft_rings("bonnet", [_mirrored(list(station)) for station in BONNET]), paint, bevel=0.006, smooth=8.0)

    # Two-leaf engine hatch in the deck.
    for side in (-1.0, 1.0):
        leaf = [(side * 0.008, -0.425), (side * 0.300, -0.425), (side * 0.335, -0.390), (side * 0.485, 0.390), (side * 0.455, 0.425), (side * 0.008, 0.425)]
        if side < 0:
            leaf.reverse()
        kit.add(prism("engine_hatch", leaf, 0.0, 0.014), paint, at=_deck(0, -1.605), bevel=0.004)
        for y, x in ((-1.875, 0.352), (-1.350, 0.452)):
            at = _deck(side * x, y, 0.012)
            kit.box("hatch_hinge", (0.095, 0.060, 0.018), (0, 0, 0.004), paint, at=at, bevel=0.005)
            kit.add(meshbuild.cylinder("hinge_pin", 0.012, 0.075, center=(0, 0, 0.016), axis="Y", segments=10), paint, at=at)
        kit.bar("hatch_handle", [(side * 0.045, -0.05, 0.012), (side * 0.045, -0.05, 0.045), (side * 0.045, 0.05, 0.045), (side * 0.045, 0.05, 0.012)], 0.007, paint, at=_deck(0, -1.86))
        kit.bolts("deck_bolts", [_deck(side * (0.345 + (y + 2.45) * 0.294 - 0.03), y) for y in (-2.45, -2.25, -2.03, -1.75, -1.52, -1.15, -0.95, -0.80)], paint, radius=0.011, height=0.008)
        # Lifting eyes, and conical bolts along the lower bonnet side.
        kit.bar("lift_eye", [(side * 0.33, -2.45, 1.245), (side * 0.36, -2.45, 1.285), (side * 0.39, -2.45, 1.245)], 0.009, paint)
        # Side cooling-air flap.
        a, b, c = Vector((side * 0.64, -2.06, 1.02)), Vector((side * 0.90, -1.52, 1.045)), Vector((side * 0.55, -1.80, 1.32))
        normal = (b - a).cross(c - a)
        if normal.z < 0:
            normal.negate()
        kit.bolts("bonnet_bolts", [seat(tuple(a.lerp(b, t) + normal.normalized() * -0.002), tuple(normal)) for t in (0.0, 0.33, 0.66, 1.0)], paint, radius=0.012, height=0.008)
    kit.add(lathe("radiator_cap", [(0.086, 0.0), (0.086, 0.014), (0.074, 0.022), (0.0, 0.024)], segments=28), paint, at=_deck(0, -2.195))
    kit.bar("deck_joint", [tuple(_deck(x, -2.095).translation) for x in (-0.462, 0.462)], 0.005, paint)

    # The nose plate: a fold low down, its starting-handle cover, and bolts.
    (_, y0, z0), (_, y1, z1) = BONNET[0][1], BONNET[0][4]
    lean = seat((0, y0, z0), (0, -(z1 - z0), y1 - y0))
    kit.add(prism("crank_cover", [(0.0, -0.034), (0.050, 0.0), (0.030, 0.036), (-0.030, 0.036), (-0.050, 0.0)], 0.0, 0.012), paint, at=lean @ Matrix.Translation((0, 0.115, 0)), bevel=0.004)
    for side in (-1.0, 1.0):
        kit.bolts("nose_bolts", [lean @ Matrix.Translation((side * x, up, 0.0)) for x, up in ((0.375, 0.04), (0.435, 0.22), (0.450, 0.36), (0.375, 0.50), (0.315, 0.64))], paint, radius=0.011, height=0.008)
    kit.bar("nose_fold", [(-0.413, y0 - 0.001, z0), (0.413, y0 - 0.001, z0)], 0.006, paint)


def _build_fenders(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB_DUSTY
    inner, outer = 0.540, 1.050
    middle, width = (inner + outer) / 2, outer - inner
    top = [(FENDER_FRONT_Y, FENDER_Z - 0.055), (FENDER_FRONT_Y + 0.035, FENDER_Z), (FENDER_REAR_Y - 0.03, FENDER_Z), (FENDER_REAR_Y + 0.125, 0.690), (FENDER_REAR_Y + 0.113, 0.684), (FENDER_REAR_Y - 0.040, FENDER_Z - 0.013), (FENDER_FRONT_Y + 0.042, FENDER_Z - 0.013), (FENDER_FRONT_Y + 0.012, FENDER_Z - 0.060)]
    kit.both(meshbuild.extrude_profile("fender", top, width, x_center=middle), paint, smooth=20.0)
    lip = [(FENDER_FRONT_Y, FENDER_Z - 0.060), (FENDER_FRONT_Y + 0.035, FENDER_Z), (FENDER_REAR_Y - 0.03, FENDER_Z), (FENDER_REAR_Y - 0.005, FENDER_Z - 0.070), (FENDER_FRONT_Y + 0.05, FENDER_Z - 0.070)]
    kit.both(meshbuild.extrude_profile("fender_lip", lip, 0.012, x_center=outer - 0.006), paint)
    kit.both(meshbuild.box("fender_apron", (width - 0.02, 0.010, 0.315), (middle, -2.455, FENDER_Z - 0.170)), paint)
    # Behind the open bay, the front edge of the track guard.
    kit.both(meshbuild.extrude_profile("guard_front", [(-1.405, 0.985), (-1.545, 0.690), (-1.532, 0.684), (-1.390, 0.975)], 0.42, x_center=0.838), paint)

    for side in (-1.0, 1.0):
        x = side * 1.005
        kit.bar("width_rod", [(x, -2.535, FENDER_Z), (x, -2.535, 1.395)], 0.006, TRACK_STEEL)
        kit.add(lathe("width_ball", [(0.0, -0.022), (0.016, -0.016), (0.022, 0.0), (0.016, 0.016), (0.0, 0.022)], segments=12), MARKING_WHITE, at=Matrix.Translation((x, -2.535, 1.410)))
        kit.bolts("fender_bolts", [seat((side * dx, y, FENDER_Z)) for dx, y in ((0.60, -2.52), (0.95, -2.30), (0.95, -2.05), (0.66, -2.05), (0.62, -2.30))], paint, radius=0.011, height=0.007)
        kit.bar("fender_stay", [(side * 0.56, -2.02, 0.80), (side * 1.02, -2.02, 1.005)], 0.012, paint)

    # Bosch headlamp on the port fender only. Nothing else is glass, so the
    # mirroring test can find it.
    kit.bar("lamp_stalk", [(LAMP[0], LAMP[1], FENDER_Z), (LAMP[0], LAMP[1], LAMP[2] - 0.075)], 0.015, paint, segments=10)
    kit.box("lamp_foot", (0.11, 0.09, 0.012), (LAMP[0], LAMP[1], FENDER_Z + 0.006), paint, bevel=0.003)
    kit.add(lathe("lamp", [(0.0, 0.085), (0.035, 0.080), (0.065, 0.048), (0.082, 0.0), (0.086, -0.042), (0.077, -0.048)], segments=28, axis="Y"), GERMAN_DUNKELGELB, at=Matrix.Translation(LAMP))
    kit.add(lathe("lamp_glass", [(0.079, -0.042), (0.055, -0.056), (0.0, -0.063)], segments=28, axis="Y"), GLASS, at=Matrix.Translation(LAMP))
    kit.bar("lamp_wire", [(LAMP[0] + 0.02, LAMP[1] + 0.05, LAMP[2] - 0.06), (0.63, -2.42, 1.06), (0.58, -2.34, FENDER_Z + 0.008)], 0.006, RUBBER)
    # Starboard fender: spade and pickaxe head.
    kit.bar("spade_haft", [(-0.98, -2.42, FENDER_Z + 0.024), (-0.98, -2.02, FENDER_Z + 0.024)], 0.015, WOOD, segments=8)
    kit.add(prism("spade", rounded_rect(0.15, 0.17, 0.04), 0.0, 0.010), TRACK_STEEL, at=Matrix.Translation((-0.95, -2.49, FENDER_Z + 0.016)))
    # The drum silencer in the open bay behind the port wheel.
    kit.add(lathe("silencer", [(0.0, -0.085), (0.125, -0.085), (0.140, -0.070), (0.140, 0.070), (0.125, 0.085), (0.0, 0.085)], segments=32), EXHAUST_RUST, at=Matrix.Translation((0.845, -1.700, 0.775)))
    kit.bar("exhaust", [(0.845, -1.70, 0.70), (0.845, -1.70, 0.62), (0.90, -1.66, 0.58), (1.00, -1.62, 0.575)], 0.026, EXHAUST_RUST, segments=12)


def _build_compartment(kit: Kit) -> None:
    paint, dusty = GERMAN_DUNKELGELB, GERMAN_DUNKELGELB_DUSTY
    outside = [TOP, WAIST, FOOT, (-FOOT[0], FOOT[1]), (-WAIST[0], WAIST[1]), (-TOP[0], TOP[1])]
    inside = [(-TOP[0] + WALL * 1.3, TOP[1]), (-WAIST[0] + WALL * 1.3, WAIST[1]), (-FOOT[0] + WALL, FOOT[1] + WALL), (FOOT[0] - WALL, FOOT[1] + WALL), (WAIST[0] - WALL * 1.3, WAIST[1]), (TOP[0] - WALL * 1.3, TOP[1])]
    section = [*outside, *inside]
    kit.add(meshbuild.loft_rings("tub", [[(x, place(z), z) for x, z in section] for place in (_front_y, _rear_y)]), paint, smooth=10.0)

    def plate(name: str, place, inward: float, points) -> None:
        kit.add(meshbuild.loft_rings(name, [[(x, place(z) + shift, z) for x, z in points] for shift in (0.0, inward)]), paint, smooth=10.0)

    plate("rear_plate", _rear_y, -WALL, outside)
    plate("front_plate", _front_y, WALL, [TOP, WAIST, (-WAIST[0], WAIST[1]), (-TOP[0], TOP[1])])
    kit.box("bulkhead", (1.90, 0.02, 0.30), (0, -0.785, 1.17), paint, bevel=0.0)
    kit.box("bulkhead_low", (1.05, 0.02, 0.42), (0, -0.785, 0.83), paint, bevel=0.0)

    # The roof over the driver, its rear edge cut back in an arc.
    arc = [(0.620 * t, -0.430 + 0.270 * t * t) for t in (1 - i / 9 for i in range(19))]
    roof = [(-TOP[0], FRONT_TOP_Y), (TOP[0], FRONT_TOP_Y), (TOP[0], -0.160), *arc, (-TOP[0], -0.160)]
    kit.add(prism("roof", roof, TOP[1] - 0.004, TOP[1] + 0.012), paint, smooth=None)
    kit.bar("roof_rim", [(x, y, TOP[1] + 0.014) for x, y in arc], 0.012, paint)
    kit.bolts("roof_bolts", [seat((x, y, TOP[1] + 0.012)) for x, y in ((-0.60, -0.50), (-0.36, -0.52), (0.0, -0.53), (0.36, -0.52), (0.60, -0.50), (-0.66, -0.25), (0.66, -0.25))], paint, radius=0.011, height=0.007)

    # Stowage bins, flush with the waist, filling in over the track.
    def bin_ring(y: float, low: float) -> list[tuple[float, float, float]]:
        inner = FOOT[0] + (WAIST[0] - FOOT[0]) * (low - FOOT[1]) / (WAIST[1] - FOOT[1])
        return [(WAIST[0], y, WAIST[1] - 0.001), (WAIST[0], y, low), (inner, y, low)]

    kit.both(meshbuild.loft_rings("bins", [bin_ring(-0.800, 0.950), bin_ring(-0.160, SKIRT_Z), bin_ring(BINS_REAR_Y, SKIRT_Z)]), dusty, smooth=None)
    for side in (-1.0, 1.0):
        face = Matrix(((0, 0, side, side * WAIST[0]), (side, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        for y0, y1 in BINS_Y:
            middle, width = (y0 + y1) / 2, y1 - y0
            at = face @ Matrix.Translation((side * middle, 1.085, 0))
            kit.add(prism("bin_door", rounded_rect(width, 0.250, 0.012), -0.004, 0.010), dusty, at=at, bevel=0.003)
            kit.box("bin_sill", (width, 0.028, 0.014), (0, -0.112, 0.012), dusty, at=at, bevel=0.003)
            kit.add(prism("latch_plate", rounded_rect(0.155, 0.120, 0.010), 0.008, 0.016), dusty, at=at @ Matrix.Translation((0, 0.050, 0)), bevel=0.002)
            kit.bar("latch", [(-0.030, 0.030, 0.014), (-0.030, 0.030, 0.034), (0.030, 0.030, 0.034), (0.030, 0.030, 0.014)], 0.006, TRACK_STEEL, at=at)
            kit.add(lathe("latch_lock", [(0.014, 0.0), (0.014, 0.014), (0.0, 0.016)], segments=12), TRACK_STEEL, at=at @ Matrix.Translation((0, 0.072, 0.014)))
        kit.bolts("waist_bolts", [_upper_side(side, y, WAIST[1] + 0.022) for y in (-0.70, -0.45, -0.18, 0.08, 0.36, 0.66, 0.94, 1.22, 1.50, 1.80, 2.08, 2.40)], paint, radius=0.013, height=0.009)
        # The joint between the two halves of the hull.
        kit.bar("hull_joint", [tuple(_upper_side(side, -0.160, z).translation) for z in (WAIST[1], TOP[1])], 0.007, paint)
        # Vision slits beside the driver, with a bullet splash above each.
        at = _upper_side(side, -0.385, 1.590)
        kit.add(prism("side_visor", rounded_rect(0.235, 0.110, 0.015), 0.0, 0.016), paint, at=at, bevel=0.004)
        kit.box("side_slit", (0.130, 0.012, 0.004), (0, 0, 0.017), MARKING_BLACK, at=at, bevel=0.0)
        for y in (0.010, 1.265):
            kit.bar("tarp_hook", [(-0.035, 0, 0.004), (-0.020, 0.010, 0.022), (0.020, 0.010, 0.022), (0.035, 0, 0.004)], 0.007, paint, at=_upper_side(side, y, 1.635))
        for y in (0.055, 2.000):
            kit.bar("top_eye", [(side * TOP[0], y - 0.026, TOP[1]), (side * TOP[0], y - 0.016, TOP[1] + 0.030), (side * TOP[0], y + 0.016, TOP[1] + 0.030), (side * TOP[0], y + 0.026, TOP[1])], 0.008, paint)
        for mark, colour in zip(markings.balkenkreuz("cross", 0.115, 0.0), (MARKING_BLACK, MARKING_WHITE)):
            kit.add(mark, colour, at=_upper_side(side, 1.72, 1.505), smooth=None)
        # Rolled top edge of the open sides.
        kit.bar("top_edge", [(side * (TOP[0] - 0.012), -0.16, TOP[1]), (side * (TOP[0] - 0.012), REAR_TOP_Y - 0.02, TOP[1])], 0.013, paint)

    # Driver's and commander's visors.
    for x in (-0.395, 0.395):
        at = _front_plate(x, 1.622)
        kit.add(prism("visor_frame", rounded_rect(0.450, 0.165, 0.02), 0.0, 0.018), paint, at=at, bevel=0.005)
        hood = [(0.0, 0.070), (0.052, 0.040), (0.052, -0.030), (0.030, -0.060), (0.0, -0.060)]
        rings = [[(px, up, out) for out, up in hood] for px in (-0.185, 0.185)]
        kit.add(meshbuild.loft_rings("visor", rings), paint, at=at, bevel=0.007)
        kit.box("visor_slit", (0.200, 0.012, 0.006), (0, 0.005, 0.052), MARKING_BLACK, at=at, bevel=0.0)
        for px in (-0.205, 0.205):
            kit.box("visor_arm", (0.022, 0.060, 0.034), (px, 0.035, 0.020), paint, at=at, bevel=0.005)
    kit.bolts("front_bolts", [_front_plate(x, 1.545) for x in (-0.72, -0.10, 0.10, 0.72)], paint, radius=0.012, height=0.008)


def _build_inside(kit: Kit) -> None:
    paint, dusty = GERMAN_DUNKELGELB, GERMAN_DUNKELGELB_DUSTY
    kit.box("floor", (1.06, 3.10, 0.02), (0, 0.76, FLOOR_Z), dusty, bevel=0.0)
    rib = meshbuild.box("rib", (0.30, 0.010, 0.006), (0, 0, FLOOR_Z + 0.012))
    kit.add(repeat(rib, [Matrix.Translation((0, 0.25 + i * 0.075, 0)) for i in range(28)], "floor_tread"), dusty, smooth=None)
    for side in (-1.0, 1.0):
        # Slatted benches in two lengths, with lockers below and rests behind.
        for y0, y1 in ((0.235, 1.385), (1.425, 2.290)):
            middle, length = (y0 + y1) / 2, y1 - y0
            for slat in range(5):
                kit.box("bench_slat", (0.066, length, 0.022), (side * (0.205 + slat * 0.076), middle, 1.045), WOOD, bevel=0.004)
            kit.box("bench_box", (0.36, length - 0.03, 0.31), (side * 0.36, middle, 0.870), paint, bevel=0.006)
            kit.box("bench_rest", (0.030, length - 0.04, 0.26), (side * 0.812, middle, 1.350), RUBBER, bevel=0.010)
        # Rifle rack and roof bows' sockets along the upper side.
        for y in (0.30, 1.05, 1.80, 2.45):
            kit.add(meshbuild.rod("side_frame", (side * 0.985, y, 1.300), (side * 0.690, y, 1.700), 0.014, segments=8), paint)
        # Front seats.
        x = side * 0.360
        kit.box("seat_base", (0.40, 0.38, 0.09), (x, -0.060, 0.985), RUBBER, bevel=0.025, segments=2)
        kit.box("seat_back", (0.38, 0.07, 0.46), (x, 0.145, 1.225), RUBBER, bevel=0.025, segments=2)
        for dx in (-0.14, 0.14):
            kit.bar("seat_leg", [(x + dx, -0.06, 0.95), (x + dx, -0.06, FLOOR_Z)], 0.014, paint)
    # Dashboard and steering wheel, port side: the 251 is left-hand drive.
    kit.box("dashboard", (1.30, 0.05, 0.20), (0, -0.700, 1.360), paint, bevel=0.010)
    for x in (0.16, 0.30, 0.52):
        kit.add(lathe("dial", [(0.036, 0.0), (0.036, 0.010), (0.0, 0.011)], segments=16), MARKING_BLACK, at=seat((x, -0.675, 1.375), (0, 1, 0)))
    wheel = seat((0.360, -0.400, 1.370), (0, 0.55, 0.84))
    loop = [(0.190 + math.cos(a) * 0.013, math.sin(a) * 0.013) for a in (2 * math.pi * i / 8 for i in range(8))]
    kit.add(lathe("steering_wheel", loop, segments=36, closed=True), RUBBER, at=wheel, smooth=60.0)
    for a in (0.5, 2.6, 4.71):
        kit.bar("wheel_spoke", [(0, 0, 0), (math.cos(a) * 0.188, math.sin(a) * 0.188, 0)], 0.009, RUBBER, at=wheel)
    kit.bar("steering_column", [(0.360, -0.400, 1.370), (0.360, -0.680, 0.945)], 0.020, paint, segments=8)
    for x in (0.02, 0.09):
        kit.bar("lever", [(x, -0.38, FLOOR_Z), (x, -0.27, 1.10)], 0.011, TRACK_STEEL)
    kit.box("radio", (0.34, 0.24, 0.24), (-0.46, -0.560, 1.18), paint, bevel=0.010)


def _build_rear(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    for side in (-1.0, 1.0):
        # Local X runs to starboard on this plate, hence the sign.
        at = _rear_plate(0, 1.272)
        leaf = [(px - side * 0.262, py) for px, py in rounded_rect(0.505, 1.030, 0.015)]
        kit.add(prism("rear_door", leaf, 0.0, 0.016), paint, at=at, bevel=0.004)
        for up in (-0.350, 0.290):
            kit.box("door_hinge", (0.085, 0.075, 0.022), (-side * 0.520, up, 0.014), paint, at=at, bevel=0.005)
            kit.add(meshbuild.cylinder("door_pin", 0.015, 0.100, center=(-side * 0.532, up, 0.028), axis="Y", segments=10), paint, at=at)
        kit.bolts("door_bolts", [at @ Matrix.Translation((-side * px, py, 0.016)) for px in (0.050, 0.470) for py in (-0.470, -0.230, 0.080, 0.440)], paint, radius=0.011, height=0.007)
        kit.bar("rear_grab", [(-side * 0.72, 0.20, 0.0), (-side * 0.72, 0.21, 0.040), (-side * 0.66, 0.29, 0.040), (-side * 0.66, 0.30, 0.0)], 0.009, paint, at=at)
        # Reflectors, and the guards' rear edges behind the track.
        kit.both(meshbuild.box("rear_guard", (0.300, 0.012, 0.300), (0.890, BINS_REAR_Y + 0.004, 0.800)), GERMAN_DUNKELGELB_DUSTY) if side > 0 else None
    at = _rear_plate(0, 1.272)
    kit.bar("door_handle", [(-0.085, 0.02, 0.016), (-0.085, 0.02, 0.050), (-0.085, -0.10, 0.050)], 0.011, TRACK_STEEL, at=at, segments=8)
    kit.box("number_plate", (0.22, 0.012, 0.115), (0.905, BINS_REAR_Y + 0.016, 0.985), MARKING_WHITE, bevel=0.0)
    kit.add(lathe("tail_lamp", [(0.040, 0.0), (0.040, 0.030), (0.030, 0.040), (0.0, 0.042)], segments=20), paint, at=seat((0.90, BINS_REAR_Y + 0.010, 1.135), (0, 1, 0)))

    # Chassis tail, cross-member and the towing coupling.
    kit.box("chassis", (0.98, 3.12, 0.22), (0, 0.750, 0.520), GERMAN_RUNNING_GEAR, bevel=0.010)
    kit.box("tail_beam", (1.03, 0.060, 0.190), (0, 2.330, 0.495), paint, bevel=0.010)
    kit.bolts("tail_bolts", [seat((x, 2.360, z), (0, 1, 0)) for x in (-0.46, -0.30, 0.30, 0.46) for z in (0.445, 0.545)], paint, radius=0.013)
    kit.box("coupling", (0.20, 0.130, 0.110), (0, 2.420, 0.610), GERMAN_RUNNING_GEAR, bevel=0.012)
    for z in (0.560, 0.660):
        kit.add(prism("coupling_jaw", rounded_rect(0.170, 0.150, 0.050), z - 0.012, z + 0.012), GERMAN_RUNNING_GEAR, at=Matrix.Translation((0, 2.520, 0)), bevel=0.005)
    kit.bar("coupling_pin", [(0, 2.545, 0.520), (0, 2.545, 0.720)], 0.018, TRACK_STEEL, segments=10)


def _machine_gun(kit: Kit, at: Matrix) -> None:
    """An MG 42, muzzle toward -Y."""
    steel = GUN_STEEL
    jacket = [(-0.024, 0.030), (0.024, 0.030), (0.030, 0.0), (0.024, -0.030), (-0.024, -0.030), (-0.030, 0.0)]
    kit.add(meshbuild.loft_rings("mg_jacket", [[(x, y, z) for x, z in jacket] for y in (-0.62, -0.10)]), steel, at=at, bevel=0.004)
    for y in (-0.55, -0.45, -0.35, -0.25):
        kit.box("mg_slot", (0.062, 0.060, 0.016), (0, y, 0.004), MARKING_BLACK, at=at, bevel=0.0)
    kit.add(lathe("mg_muzzle", [(0.012, -0.61), (0.018, -0.63), (0.026, -0.70), (0.012, -0.70)], segments=16, axis="Y", closed=True), steel, at=at)
    kit.box("mg_receiver", (0.058, 0.400, 0.085), (0, 0.090, -0.002), steel, at=at, bevel=0.010)
    kit.box("mg_cover", (0.075, 0.180, 0.030), (0, 0.010, 0.050), steel, at=at, bevel=0.008)
    kit.add(meshbuild.loft_rings("mg_stock", [[(x * w, y, z * h - drop) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for y, w, h, drop in ((0.29, 0.020, 0.024, 0.0), (0.40, 0.020, 0.030, 0.012), (0.52, 0.022, 0.062, 0.030))]), WOOD, at=at, bevel=0.008)
    kit.box("mg_grip", (0.026, 0.045, 0.110), (0, 0.215, -0.090), WOOD, at=at, bevel=0.008)
    kit.add(meshbuild.cylinder("mg_drum", 0.075, 0.095, center=(0.085, 0.010, -0.010), axis="Y", segments=22), steel, at=at, bevel=0.006)


def _build_armament(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    # Two plates meeting in a forward-pointing V, leaning back, with a slot
    # between them for the gun.
    for side in (-1.0, 1.0):
        foot_in, foot_out = Vector((side * 0.030, -0.300, 1.775)), Vector((side * 0.335, -0.095, 1.775))
        lean = Vector((0, 0.170, 0.350))
        low, high = 0.16, 1.0
        shape = [foot_in, foot_out, foot_out + lean * 0.88, foot_out.lerp(foot_in, 0.18) + lean * 0.97, foot_in + lean * high, foot_in + lean * low]
        normal = (foot_out - foot_in).cross(lean).normalized() * 0.012
        rings = [[tuple(p + normal * s) for p in shape] for s in (0.0, 1.0)]
        kit.add(meshbuild.loft_rings("shield", rings), paint, smooth=None)
        brace = [tuple(foot_out.lerp(foot_in, 0.4) + lean * 0.7 + Vector((0, 0.012, 0))), (side * 0.12, 0.06, 1.80)]
        kit.bar("shield_brace", brace, 0.010, paint)
    kit.box("gun_pivot", (0.16, 0.34, 0.030), (0, -0.140, 1.775), paint, bevel=0.008)
    kit.bar("gun_post", [(0, -0.120, 1.780), (0, -0.120, 1.930)], 0.020, GUN_STEEL, segments=10)
    _machine_gun(kit, Matrix.Translation((0, -0.120, 1.985)))
    # The anti-aircraft swing arm on the rear plate.
    kit.bar("swing_post", [(0, 2.800, 1.640), (0, 2.800, 1.945)], 0.022, paint, segments=12)
    kit.bar("swing_arm", [(0, 2.800, 1.915), (0, 2.330, 1.975)], 0.013, paint, segments=8)
    kit.bar("swing_stay", [(0, 2.790, 1.780), (0, 2.330, 1.965)], 0.010, paint, segments=8)
    kit.bar("swing_fork", [(0, 2.325, 1.950), (0, 2.310, 2.030)], 0.014, GUN_STEEL, segments=8)
    kit.box("swing_bracket", (0.13, 0.030, 0.12), (0, 2.850, 1.690), paint, bevel=0.006)


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the half-track as one rigid body: nothing on it moves independently."""
    kit = Kit("hull")
    _build_track(kit)
    _build_front_axle(kit)
    _build_bonnet(kit)
    _build_fenders(kit)
    _build_compartment(kit)
    _build_inside(kit)
    _build_rear(kit)
    _build_armament(kit)
    return assembly.single(kit.parts)
