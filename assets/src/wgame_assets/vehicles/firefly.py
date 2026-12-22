"""Sherman Firefly VC, late 1944, British.

The Firefly is a Sherman with a 17-pounder anti-tank gun crammed into it, and
everything distinctive about its silhouette follows from that gun: a barrel
far longer than any other Sherman's, and a large armoured radio box bolted to
the back of the turret, which also balances it.

This is a close-up model. Its dimensions, down to individual fittings, are
read off ``reference/firefly-fourview.gif`` at 347.6 px/m. All four views
share that scale. In the build frame the drawing's datums are: side view
``y = (px - 1661) / 347.6``, ``z = (1036 - py) / 347.6``; plan view
``y = (px - 1664.7) / 347.6``, ``x = (py - 2622) / 347.6``.

Two things depart from the drawing on purpose:

* **Sandshields are left off.** Late-war Fireflies routinely lost them, and
  without them the suspension and the top run of the track can be seen.
* **The barrel is slightly thicker than life**, by :data:`BARREL_SCALE`, so
  that it holds together at a distance.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector, noise

from ..core import assembly, markings, meshbuild, running_gear
from ..core.detail import Kit, lathe, place, prism, repeat, rounded_rect, seat, smooth_path, tube
from ..core.palette import (
    BRITISH_OLIVE,
    BRITISH_OLIVE_DARK,
    BRITISH_OLIVE_DUSTY,
    BRITISH_OLIVE_TURRET,
    EXHAUST_RUST,
    GLASS,
    GUN_STEEL,
    MARKING_WHITE,
    RUBBER,
    TRACK_STEEL,
    WOOD,
)
from ..core.weathering import Stain
from ..registry import VehicleSpec

# --- hull -------------------------------------------------------------------

HULL_HALF_WIDTH = 1.31
DECK_HALF_WIDTH = 0.80        # the engine deck, between the sponsons
LOWER_HALF_WIDTH = 0.80
SPONSON_Z = 1.27
ROOF_Z = 1.945
GLACIS_FOOT = (-2.50, 1.27)
GLACIS_TOP = (-1.52, ROOF_Z)
TAIL_TOP_Y = 2.66
TAIL_FOOT_Y = 2.86

# --- running gear -----------------------------------------------------------

TRACK_X = 1.07
SHOE_WIDTH = 0.40
TRACK_PITCH = 0.1524          # six inches
SPROCKET = (-2.79, 0.77)
IDLER = (2.53, 0.77)
WHEEL_RADIUS = 0.255
WHEEL_Z = 0.345
WHEEL_Y = (-2.24, -1.42, -0.69, 0.13, 0.95, 1.76)
BOGIE_Y = (-1.83, -0.28, 1.355)
ROLLER_OFFSET = 0.43          # the return roller trails its bogie
HALF_TRACK = 0.032            # track centre line to the face the wheels touch

# --- turret -----------------------------------------------------------------

TURRET_Y = -0.20              # the ring the turret turns on
TURRET_BASE_Z = 2.01
TURRET_ROOF_Z = 2.68
# Plan outlines at the base and the roof, clockwise from the front seen from
# above with the nose up the page: (x, y). Port and starboard differ, because
# the bustle swells round the aerial mount to port.
BASE_OUTLINE = (
    (0.00, -1.19), (0.48, -1.15), (0.70, -0.97), (0.87, -0.74), (0.97, -0.50), (1.00, -0.25),
    (0.98, 0.00), (0.90, 0.22), (0.79, 0.42), (0.65, 0.58), (0.56, 0.72), (0.50, 0.84),
    (0.00, 0.84),
    (-0.46, 0.84), (-0.52, 0.72), (-0.63, 0.56), (-0.75, 0.40), (-0.88, 0.20), (-0.98, 0.00),
    (-1.00, -0.25), (-0.97, -0.50), (-0.87, -0.74), (-0.70, -0.97), (-0.48, -1.15),
)
ROOF_OUTLINE = (
    (0.00, -0.83), (0.45, -0.82), (0.64, -0.74), (0.75, -0.58), (0.83, -0.38), (0.86, -0.18),
    (0.84, 0.04), (0.78, 0.22), (0.67, 0.38), (0.55, 0.50), (0.47, 0.57), (0.40, 0.62),
    (0.00, 0.62),
    (-0.38, 0.62), (-0.45, 0.56), (-0.53, 0.47), (-0.64, 0.34), (-0.76, 0.18), (-0.84, 0.00),
    (-0.86, -0.20), (-0.83, -0.40), (-0.75, -0.58), (-0.64, -0.74), (-0.45, -0.82),
)

# --- gun --------------------------------------------------------------------

GUN_Z = 2.275
BARREL_SCALE = 1.25           # diameter only; its length is true
MUZZLE_Y = -4.72

STAR_RADIUS = 0.36


# --- soot and exhaust ---------------------------------------------------------

STAINS = (
    Stain((0.35, 2.62, 1.15), (0.30, 2.52, 1.75), 0.50),
    Stain((0.0, MUZZLE_Y, GUN_Z), (0.0, MUZZLE_Y + 0.75, GUN_Z), 0.16),
)


# --- surfaces ---------------------------------------------------------------


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _side_z(y: float) -> float:
    """Height of the hull's outer top edge: level, then falling to the tail."""
    return ROOF_Z if y <= -0.60 else _lerp(ROOF_Z, 1.49, (y + 0.60) / (2.68 + 0.60))


def _centre_z(y: float) -> float:
    """Height of the engine deck between the sponsons."""
    return ROOF_Z if y <= 0.60 else _lerp(ROOF_Z, 1.665, (y - 0.60) / (TAIL_TOP_Y - 0.60))


def deck_z(x: float, y: float) -> float:
    """Height of the hull top anywhere behind the glacis.

    The sponson tops fall away sideways as well as aft, as the rear view
    shows, so this depends on both.
    """
    outboard = max(0.0, abs(x) - DECK_HALF_WIDTH) / (HULL_HALF_WIDTH - DECK_HALF_WIDTH)
    return _lerp(_centre_z(y), _side_z(y), min(outboard, 1.0))


def deck_seat(x: float, y: float, turn: float = 0.0, lift: float = 0.0) -> Matrix:
    """A seat on the hull top, square to it."""
    step = 0.01
    slope_x = (deck_z(x + step, y) - deck_z(x - step, y)) / (2 * step)
    slope_y = (deck_z(x, y + step) - deck_z(x, y - step)) / (2 * step)
    return seat((x, y, deck_z(x, y)), (-slope_x, -slope_y, 1.0), turn) @ Matrix.Translation((0, 0, lift))


def glacis_seat(x: float, y: float, turn: float = 0.0, lift: float = 0.0) -> Matrix:
    """A seat on the glacis, at a plan-view position. Local Y runs up it."""
    rise = (GLACIS_TOP[1] - GLACIS_FOOT[1]) / (GLACIS_TOP[0] - GLACIS_FOOT[0])
    z = GLACIS_FOOT[1] + (y - GLACIS_FOOT[0]) * rise
    return seat((x, y, z), (0.0, -rise, 1.0), turn) @ Matrix.Translation((0, 0, lift))


def _turret_outlines(count: int) -> tuple[list[Vector], list[Vector]]:
    """The base and roof outlines, smoothed and evenly matched point for point."""
    resampled = []
    for outline in (BASE_OUTLINE, ROOF_OUTLINE):
        knots = [Vector((x, y, 0.0)) for x, y in outline]
        total = len(knots)
        points = []
        for index in range(count):
            position = index * total / count
            k = int(position)
            t = position - k
            a, b, c, d = (knots[(k + o) % total] for o in (-1, 0, 1, 2))
            points.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
        resampled.append(points)
    return resampled[0], resampled[1]


def _turret_point(base: Vector, roof: Vector, t: float) -> Vector:
    """A point on the casting, ``t`` of the way from its base to its roof.

    The front slopes back in a straight line. The sides stand nearly upright
    and roll over into the roof, which is what makes it look cast.
    """
    shoulder = 1.0 - math.sqrt(max(0.0, 1.0 - max(0.0, (t - 0.62) / 0.38) ** 2))
    upright = 0.22 * t + 0.78 * shoulder
    frontness = min(1.0, max(0.0, (-0.55 - base.y) / 0.45))
    frontness = frontness * frontness * (3 - 2 * frontness)
    inset = _lerp(upright, 0.92 * t + 0.08 * shoulder, frontness)
    point = base.lerp(roof, inset)
    point.z = _lerp(TURRET_BASE_Z, TURRET_ROOF_Z - 0.012, t)
    return point


def turret_seat(y: float, z: float, side: float) -> Matrix:
    """A seat on the turret's side wall. Local X runs aft, local Y up."""
    base, roof = _turret_outlines(240)
    t = (z - TURRET_BASE_Z) / (TURRET_ROOF_Z - TURRET_BASE_Z)
    wall = [
        (_turret_point(b, r, t), _turret_point(b, r, min(t + 0.03, 1.0)))
        for b, r in zip(base, roof)
    ]
    index = min(
        (i for i in range(len(wall)) if wall[i][0].x * side > 0.3),
        key=lambda i: abs(wall[i][0].y - y),
    )
    here, above = wall[index]
    aft = wall[(index + 2) % len(wall)][0] - wall[index - 2][0]
    if aft.y < 0.0:
        aft.negate()
    aft.normalize()
    normal = aft.cross(above - here).normalized()
    if normal.x * side < 0.0:
        normal.negate()
    up = normal.cross(aft) if side > 0 else aft.cross(normal)
    if up.z < 0.0:
        up.negate()
    basis = Matrix((up.cross(normal), up, normal)).transposed().to_4x4()
    return Matrix.Translation(here) @ basis


# --- small fittings, each modelled flat and dropped on a seat ---------------


def _periscope(kit: Kit, at: Matrix, *, guard: bool = True, paint=BRITISH_OLIVE) -> None:
    """A rotating periscope head: a disc, a hooded block, glass and a guard."""
    kit.add(lathe("scope_disc", [(0.105, 0.0), (0.105, 0.012), (0.095, 0.02), (0.0, 0.02)], segments=20), paint, at=at)
    kit.box("scope_head", (0.17, 0.085, 0.052), (0.0, 0.0, 0.042), paint, at=at)
    kit.box("scope_glass", (0.135, 0.008, 0.030), (0.0, -0.045, 0.044), GLASS, at=at, bevel=0.0)
    if guard:
        for y in (-0.055, 0.055):
            kit.bar("scope_guard", [(-0.10, y, 0.0), (-0.090, y, 0.082), (0.090, y, 0.082), (0.10, y, 0.0)], 0.007, paint, at=at)


def _handle(kit: Kit, at: Matrix, *, length: float = 0.14, height: float = 0.045, paint=BRITISH_OLIVE, radius: float = 0.009) -> None:
    half = length / 2.0
    kit.bar("handle", smooth_path([(-half, 0, -0.005), (-half * 0.92, 0, height * 0.8), (0, 0, height), (half * 0.92, 0, height * 0.8), (half, 0, -0.005)], per=3), radius, paint, at=at)


def _shackle(kit: Kit, x: float, y: float, z: float) -> None:
    """A towing eye with a D-shackle hanging from it."""
    kit.box("tow_eye", (0.035, 0.11, 0.10), (x, y, z), BRITISH_OLIVE)
    loop = [(x + math.sin(a) * 0.052, y - math.copysign(0.02, -y), z - 0.075 - math.cos(a) * 0.062) for a in (math.radians(d) for d in range(-150, 151, 30))]
    kit.bar("shackle", loop, 0.014, BRITISH_OLIVE_DUSTY)
    kit.add(meshbuild.cylinder("shackle_pin", 0.013, 0.10, center=(x, y - math.copysign(0.02, -y), z - 0.02), segments=8), BRITISH_OLIVE_DUSTY)


# --- running gear -----------------------------------------------------------


def _spoked_wheel(kit: Kit, name: str, y: float, z: float, radius: float, *, tyre: float, width: float) -> None:
    """An open six-spoke wheel, both sides of the tank, with a rubber tyre."""
    half = width / 2.0
    rim = radius - tyre
    at = Matrix.Translation((TRACK_X, y, z))
    if tyre > 0.0:
        kit.both(lathe(f"{name}_tyre", [(rim, -half), (radius - 0.012, -half), (radius, -half + 0.015), (radius, half - 0.015), (radius - 0.012, half), (rim, half)], segments=32, axis="X", closed=True), RUBBER, at=at)
    kit.both(lathe(f"{name}_rim", [(rim - 0.032, -half + 0.01), (rim, -half - 0.004), (rim, half + 0.004), (rim - 0.032, half - 0.01)], segments=32, axis="X", closed=True), BRITISH_OLIVE_DUSTY, at=at)
    kit.both(lathe(f"{name}_hub", [(0.0, -half), (0.055, -half), (0.055, half * 0.6), (0.068, half * 0.7), (0.068, half + 0.022), (0.045, half + 0.034), (0.03, half + 0.05), (0.0, half + 0.05)], segments=18, axis="X"), BRITISH_OLIVE_DUSTY, at=at)

    inner, outer = 0.045, rim - 0.022
    spoke = meshbuild.loft_rings(f"{name}_spokes", [
        [(-half * 0.55, -0.036, inner), (half * 0.80, -0.030, inner), (half * 0.80, 0.030, inner), (-half * 0.55, 0.036, inner)],
        [(-half * 0.55, -0.026, outer), (half * 0.62, -0.020, outer), (half * 0.62, 0.020, outer), (-half * 0.55, 0.026, outer)],
    ])
    turns = [Matrix.Rotation(math.radians(60 * i + 15 + y * 40), 4, "X") for i in range(6)]
    kit.both(repeat(spoke, turns, f"{name}_spokes"), BRITISH_OLIVE_DUSTY, at=at)


def _sprocket(kit: Kit) -> None:
    """Two toothed rings bolted to the final drive drum."""
    teeth = 13
    outline = []
    for tooth in range(teeth):
        for offset, r in ((-0.36, 0.272), (-0.17, 0.340), (0.17, 0.340), (0.36, 0.272)):
            angle = 2.0 * math.pi * (tooth + offset) / teeth
            outline.append((math.cos(angle) * r, math.sin(angle) * r))
    at = Matrix.Translation((TRACK_X, *SPROCKET))
    for x in (-0.185, 0.185):
        ring = prism("sprocket_ring", outline, -0.014, 0.014)
        kit.both(ring, BRITISH_OLIVE_DUSTY, at=at @ Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), smooth=None)
    kit.both(lathe("sprocket_drum", [(0.0, -0.20), (0.20, -0.20), (0.20, 0.19), (0.165, 0.215), (0.145, 0.205), (0.09, 0.205), (0.075, 0.225), (0.0, 0.225)], segments=28, axis="X"), BRITISH_OLIVE_DUSTY, at=at)
    ring_of = [at @ Matrix.Rotation(2 * math.pi * i / 9, 4, "X") @ seat((0.205, 0.0, 0.118), (1, 0, 0)) for i in range(9)]
    rim_of = [at @ Matrix.Rotation(2 * math.pi * (i + 0.5) / teeth, 4, "X") @ seat((0.199, 0.0, 0.235), (1, 0, 0)) for i in range(teeth)]
    head = lathe("bolt", [(0.018, 0.0), (0.018, 0.014), (0.012, 0.020)], segments=6)
    kit.both(repeat(head, ring_of + rim_of, "sprocket_bolts"), BRITISH_OLIVE_DUSTY, smooth=20.0)


def _bogie(kit: Kit, y: float) -> None:
    """One vertical-volute bogie: bracket, arms, skid and return roller."""
    def side(points):
        return [(y + a, z) for a, z in points]

    paint = BRITISH_OLIVE_DUSTY
    # The bracket that holds the springs, wider at the shoulders.
    kit.both(meshbuild.extrude_profile("bracket", side([(-0.13, 0.50), (0.13, 0.50), (0.185, 0.72), (0.185, 0.885), (-0.185, 0.885), (-0.185, 0.72)]), 0.38, x_center=TRACK_X), paint, bevel=0.012)
    kit.both(meshbuild.extrude_profile("shoulder", side([(-0.27, 0.72), (0.27, 0.72), (0.27, 0.885), (-0.27, 0.885)]), 0.29, x_center=TRACK_X), paint, bevel=0.02, segments=2)
    for offset in (-0.115, 0.0, 0.115):
        kit.both(meshbuild.extrude_profile("rib", side([(offset * 0.82 - 0.016, 0.52), (offset * 0.82 + 0.016, 0.52), (offset * 1.2 + 0.016, 0.87), (offset * 1.2 - 0.016, 0.87)]), 0.03, x_center=TRACK_X + 0.20), paint, bevel=0.005)
    kit.both(meshbuild.extrude_profile("bracket_lip", side([(-0.19, 0.86), (0.19, 0.86), (0.19, 0.89), (-0.19, 0.89)]), 0.44, x_center=TRACK_X), paint, bevel=0.006)
    kit.both(meshbuild.extrude_profile("foot", side([(-0.12, 0.41), (0.12, 0.41), (0.14, 0.50), (-0.14, 0.50)]), 0.36, x_center=TRACK_X), paint, bevel=0.012)
    head = lathe("bolt", [(0.022, 0.0), (0.022, 0.012), (0.012, 0.02)], segments=8)
    seats = [seat((TRACK_X + 0.18, y + o, 0.455), (1, 0, 0)) for o in (-0.05, 0.05)]
    seats += [seat((TRACK_X + 0.19, y + o, 0.545), (1, 0, 0)) for o in (-0.055, 0.055)]
    kit.both(repeat(head, seats, "bogie_bolts"), paint, smooth=20.0)

    # The arms carry the wheel axles, one plate each side of the wheel.
    for direction in (-1.0, 1.0):
        reach = [(0.07, 0.40), (0.07, 0.505), (0.30, 0.435), (0.44, 0.39), (0.455, 0.345), (0.44, 0.305), (0.38, 0.30), (0.25, 0.345)]
        lever = [(0.13, 0.60), (0.135, 0.665), (0.31, 0.545), (0.33, 0.49), (0.27, 0.485)]
        for x in (TRACK_X + 0.150, TRACK_X - 0.150):
            kit.both(meshbuild.extrude_profile("arm", side([(a * direction, z) for a, z in reach]), 0.045, x_center=x), paint, bevel=0.008)
        kit.both(meshbuild.extrude_profile("lever", side([(a * direction, z) for a, z in lever]), 0.24, x_center=TRACK_X), paint, bevel=0.008)

    # Return roller on its trailing arm, and the skid the top run rides over.
    roller_y = y + ROLLER_OFFSET
    kit.both(meshbuild.extrude_profile("roller_arm", side([(0.20, 0.74), (0.20, 0.89), (0.45, 0.925), (0.46, 0.885), (0.42, 0.87)]), 0.05, x_center=TRACK_X + 0.145), paint, bevel=0.008)
    kit.both(lathe("roller", [(0.0, -0.11), (0.115, -0.11), (0.128, -0.095), (0.128, 0.095), (0.115, 0.11), (0.095, 0.11), (0.085, 0.09), (0.045, 0.09), (0.04, 0.17), (0.0, 0.17)], segments=24, axis="X"), paint, at=Matrix.Translation((TRACK_X, roller_y, 0.90)))
    skid = [(-0.32, 0.885), (-0.32, 0.93), (-0.24, 0.985), (-0.05, 1.0), (0.05, 0.985), (0.17, 0.90), (0.17, 0.885), (0.13, 0.885), (0.03, 0.965), (-0.22, 0.965), (-0.285, 0.92), (-0.285, 0.885)]
    kit.both(meshbuild.extrude_profile("skid", side(skid), 0.16, x_center=TRACK_X), paint, bevel=0.004)


def _build_running_gear(kit: Kit) -> None:
    path = running_gear.track_path(
        [
            (*SPROCKET, 0.315),
            (*IDLER, 0.285 + HALF_TRACK),
            (WHEEL_Y[0], WHEEL_Z, WHEEL_RADIUS + HALF_TRACK),
            (WHEEL_Y[-1], WHEEL_Z, WHEEL_RADIUS + HALF_TRACK),
        ],
        rollers=[(y + ROLLER_OFFSET, 0.90 + 0.128 + HALF_TRACK) for y in BOGIE_Y],
    )
    link = running_gear.chevron_link("track", width=SHOE_WIDTH, pitch=TRACK_PITCH)
    # Turned end for end, so the chevrons point down at the front of the tank.
    turned = Matrix.Rotation(math.pi, 4, "Z")
    seats = [at @ turned for at in running_gear.link_seats(path, TRACK_X, TRACK_PITCH)]
    kit.both(repeat(link, seats, "track"), TRACK_STEEL, smooth=30.0)

    for index, y in enumerate(WHEEL_Y):
        _spoked_wheel(kit, f"wheel{index}", y, WHEEL_Z, WHEEL_RADIUS, tyre=0.055, width=0.215)
    _spoked_wheel(kit, "idler", *IDLER, 0.285, tyre=0.0, width=0.20)
    for y in BOGIE_Y:
        _bogie(kit, y)
    _sprocket(kit)

    # The idler's bracket on the hull side.
    kit.both(meshbuild.box("idler_bracket", (0.16, 0.10, 0.40), (0.87, 2.20, 0.77)), BRITISH_OLIVE, bevel=0.01)
    kit.both(meshbuild.cylinder("idler_axle", 0.05, 0.26, center=(0.92, *IDLER), segments=14), BRITISH_OLIVE)


# --- hull -------------------------------------------------------------------


def _build_lower_hull(kit: Kit) -> None:
    nose = meshbuild.arc_points((-2.40, 0.92), 0.39, 270.0, 100.0, 16)
    kit.add(meshbuild.extrude_profile("lower_hull", [(2.52, 1.30), (2.52, 0.80), (2.30, 0.53), *nose], LOWER_HALF_WIDTH * 2), BRITISH_OLIVE, bevel=0.012, smooth=20.0)

    # The transmission cover is three castings bolted together, and the two
    # pairs of flanges between them are plain to see from the front.
    arc = [(-2.40 + math.cos(math.radians(a)) * r, 0.92 + math.sin(math.radians(a)) * r) for r, angles in ((0.385, range(262, 99, -9)), (0.432, range(100, 263, 9))) for a in angles]
    for x in (-0.31, 0.31):
        for offset in (-0.021, 0.021):
            kit.add(meshbuild.extrude_profile("flange", arc, 0.032, x_center=x + offset), BRITISH_OLIVE, smooth=20.0)
        seats = []
        for a in range(108, 262, 14):
            spot = (-2.40 + math.cos(math.radians(a)) * 0.410, 0.92 + math.sin(math.radians(a)) * 0.410)
            seats += [seat((x + s * 0.037, *spot), (s, 0, 0)) for s in (-1.0, 1.0)]
        kit.bolts("flange_bolts", seats, BRITISH_OLIVE, radius=0.017, height=0.022)

    # Final drive housings behind the sprockets.
    for side in (-1.0, 1.0):
        drive = lathe("final_drive", [(0.0, -0.13), (0.235, -0.13), (0.255, -0.10), (0.255, 0.10), (0.22, 0.13), (0.16, 0.15), (0.15, 0.26), (0.0, 0.26)], segments=30, axis="X")
        kit.add(drive, BRITISH_OLIVE, at=Matrix.Translation((side * 0.67, *SPROCKET)) @ Matrix.Scale(side, 4, (1, 0, 0)))
        meshbuild.recalculate_normals(drive)
    # The bolted seam between the cover and the glacis.
    kit.box("nose_flange", (1.56, 0.085, 0.035), (0.0, -2.485, 1.300), BRITISH_OLIVE)
    kit.bolts("nose_bolts", [seat((-0.72 + i * 0.12, -2.49, 1.317)) for i in range(13)], BRITISH_OLIVE, radius=0.022, height=0.02)

    for x in (-0.47, 0.47):
        _shackle(kit, x, -2.76, 0.72)
        _shackle(kit, x * 1.13, 2.50, 0.60)

    # Lower tail: engine access doors, hinges and the towing pintle.
    for side in (-1.0, 1.0):
        kit.box("engine_door", (0.40, 0.03, 0.42), (side * 0.215, 2.53, 0.92), BRITISH_OLIVE, bevel=0.008)
        for z in (0.80, 1.05):
            kit.add(meshbuild.cylinder("door_hinge", 0.022, 0.09, center=(side * 0.42, 2.555, z), axis="Z", segments=10), BRITISH_OLIVE)
        exhaust = [(side * 0.30, 2.40, 1.14), (side * 0.30, 2.56, 1.14), (side * 0.31, 2.68, 1.08)]
        kit.bar("exhaust_pipe", exhaust, 0.055, EXHAUST_RUST, segments=14)
    kit.box("pintle", (0.12, 0.12, 0.10), (0.0, 2.50, 0.66), BRITISH_OLIVE, bevel=0.015)
    kit.add(lathe("pintle_jaw", [(0.035, -0.03), (0.075, -0.03), (0.075, 0.03), (0.035, 0.03)], segments=14, closed=True), BRITISH_OLIVE_DUSTY, at=Matrix.Translation((0.0, 2.60, 0.66)))


def _build_upper_hull(kit: Kit) -> None:
    def section(y_top: float, y_foot: float) -> list[tuple[float, float, float]]:
        w, d = HULL_HALF_WIDTH, DECK_HALF_WIDTH
        # The outer corner of the tail sits a little further aft than its middle.
        outer = y_top + (0.03 if y_top == TAIL_TOP_Y else 0.0)
        return [
            (-w, y_foot, SPONSON_Z), (w, y_foot, SPONSON_Z),
            (w, outer, _side_z(outer)), (d, y_top, _centre_z(y_top)),
            (-d, y_top, _centre_z(y_top)), (-w, outer, _side_z(outer)),
        ]

    stations = [section(GLACIS_TOP[0], GLACIS_FOOT[0])]
    stations += [section(y, y) for y in (-0.60, 0.0, 0.60, 1.60)]
    stations.append(section(TAIL_TOP_Y, TAIL_FOOT_Y))
    kit.add(meshbuild.loft_rings("upper_hull", stations), BRITISH_OLIVE, bevel=0.014, segments=2, smooth=6.0)

    w = HULL_HALF_WIDTH
    for side in (-1.0, 1.0):
        # Weld beads down the glacis edges and along the top of the side.
        x = side * (w - 0.005)
        kit.weld("glacis_weld", [(x, GLACIS_FOOT[0], SPONSON_Z), (x, *GLACIS_TOP)], BRITISH_OLIVE)
        kit.weld("side_weld", [(x, y, _side_z(y)) for y in (GLACIS_TOP[0], -0.60, 1.0, 2.66)], BRITISH_OLIVE)
        kit.weld("tail_weld", [(x, 2.69, 1.49), (x, TAIL_FOOT_Y, SPONSON_Z)], BRITISH_OLIVE)
        # The glacis is several plates, welded.
        kit.weld("plate_weld", [tuple(glacis_seat(side * 0.79, y).translation) for y in (-2.48, -1.55)], BRITISH_OLIVE, radius=0.009)
        # The strip the sandshields bolted to, with its row of holes empty.
        kit.box("skirt_rail", (0.028, 5.10, 0.055), (side * (w + 0.010), 0.17, 1.292), BRITISH_OLIVE, bevel=0.004)
        kit.bolts("rail_bolts", [seat((side * (w + 0.024), -2.30 + i * 0.235, 1.294), (side, 0, 0)) for i in range(22)], BRITISH_OLIVE, radius=0.012, height=0.008)
        # Applique armour over the ammunition stowage, inside its weld.
        x = side * (w + 0.016)
        kit.box("applique", (0.036, 0.69, 0.52), (x, -1.18, 1.575), BRITISH_OLIVE, bevel=0.008)
        corners = [(x + side * 0.004, -1.18 + a * 0.35, 1.575 + b * 0.265) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            kit.weld("applique_weld", [a, b], BRITISH_OLIVE, radius=0.016)
    kit.weld("hood_weld", [tuple(glacis_seat(x, -2.0).translation) for x in (-0.79, 0.79)], BRITISH_OLIVE, radius=0.009)

    _build_mudguards(kit)
    _build_glacis(kit)
    _build_roof(kit)
    _build_engine_deck(kit)
    _build_tail(kit)


def _build_mudguards(kit: Kit) -> None:
    """Short front mudguards, curling down over the sprockets."""
    top = [(-2.42, 1.275), (-2.70, 1.285), (-2.90, 1.262), (-3.06, 1.205), (-3.17, 1.11), (-3.25, 0.99)]
    under = [(y + 0.012, z - 0.012) for y, z in reversed(top)]
    kit.both(meshbuild.extrude_profile("mudguard", [*top, *under], 0.49, x_center=1.075), BRITISH_OLIVE, smooth=40.0)
    kit.both(tube("mudguard_lip", [(0.835, -3.245, 0.99), (1.315, -3.245, 0.99)], 0.011), BRITISH_OLIVE)
    # The inner web that ties it to the hull.
    web = [(-2.42, 1.27), (-2.70, 1.275), (-2.90, 1.25), (-3.02, 1.20), (-2.42, 1.10)]
    kit.both(meshbuild.extrude_profile("mudguard_web", web, 0.012, x_center=0.836), BRITISH_OLIVE)
    kit.both(tube("mudguard_rib", [(0.90, -2.93, 1.262), (1.22, -2.62, 1.292)], 0.012), BRITISH_OLIVE)


def _build_glacis(kit: Kit) -> None:
    # Driver's and co-driver's hoods: cast lumps standing out of the glacis.
    for x in (-0.52, 0.52):
        levels = ((1.50, 0.500, 0.64, 0.10), (1.80, 0.485, 0.63, 0.10), (1.90, 0.455, 0.60, 0.12), (1.945, 0.40, 0.54, 0.14), (1.962, 0.31, 0.45, 0.14))
        rings = [[(x + px * (0.86 if py < 0 else 1.0), -1.63 + py, z) for px, py in rounded_rect(w, l, r, steps=4)] for z, w, l, r in levels]
        kit.add(meshbuild.loft_rings("crew_hood", rings), BRITISH_OLIVE, smooth=60.0)
        kit.box("hood_visor", (0.24, 0.014, 0.055), (x, -1.948, 1.80), BRITISH_OLIVE, bevel=0.004)

        kit.add(lathe("crew_hatch", [(0.262, 0.0), (0.262, 0.022), (0.245, 0.036), (0.10, 0.048), (0.0, 0.050)], segments=32), BRITISH_OLIVE, at=seat((x, -1.545, 1.945)))
        _periscope(kit, seat((x, -1.655, 1.985)))
        kit.box("hatch_hinge", (0.12, 0.05, 0.045), (x, -1.265, 1.965), BRITISH_OLIVE)
        coil = [(x + 0.17 + math.cos(i * 1.1) * 0.017, -1.42 + i * 0.0045, 1.995 + math.sin(i * 1.1) * 0.017) for i in range(36)]
        kit.bar("hatch_spring", coil, 0.005, BRITISH_OLIVE, segments=4)
        _handle(kit, seat((x - 0.12, -1.44, 1.985), turn=60), length=0.11)

    # A Firefly has no bow gunner: his gun port is plated over.
    at = glacis_seat(-0.52, -2.265)
    plug = meshbuild.loft_rings("bow_plug", [
        [(-0.21, -0.12, 0.0), (0.0, -0.17, 0.0), (0.21, -0.12, 0.0), (0.21, 0.13, 0.0), (-0.21, 0.13, 0.0)],
        [(-0.12, -0.05, 0.105), (0.0, -0.07, 0.11), (0.12, -0.05, 0.105), (0.12, 0.10, 0.10), (-0.12, 0.10, 0.10)],
    ])
    kit.add(plug, BRITISH_OLIVE, at=at, bevel=0.008, smooth=20.0)
    edge = [tuple(at @ Vector(p)) for p in ((-0.215, -0.122, 0.0), (0.0, -0.175, 0.0), (0.215, -0.122, 0.0), (0.215, 0.135, 0.0), (-0.215, 0.135, 0.0), (-0.215, -0.122, 0.0))]
    kit.weld("plug_weld", edge, BRITISH_OLIVE, radius=0.012)

    # Spare track links in two racks, as extra armour.
    seats = []
    for x in (-0.03, 0.455):
        seats += [glacis_seat(x, -2.42 + i * 0.128, lift=0.045) for i in range(3)]
        for edge_y in (-2.505, -2.075):
            kit.add(meshbuild.box("link_rack", (0.46, 0.03, 0.045), (0, 0, 0.022)), BRITISH_OLIVE, at=glacis_seat(x, edge_y), bevel=0.005)
    link = running_gear.chevron_link("spare_links", width=SHOE_WIDTH, pitch=TRACK_PITCH, horns=False)
    kit.add(repeat(link, seats, "spare_links"), TRACK_STEEL, smooth=30.0)

    for side in (-1.0, 1.0):
        # Headlamp on its stalk, inside a brush guard.
        lamp = glacis_seat(side * 0.93, -2.33)
        spot = Vector(lamp.translation) + Vector((0, -0.02, 0.135))
        kit.bar("lamp_stalk", [tuple(lamp.translation), tuple(spot)], 0.022, BRITISH_OLIVE, segments=10)
        kit.add(lathe("lamp", [(0.0, 0.075), (0.035, 0.068), (0.062, 0.03), (0.072, -0.02), (0.072, -0.045), (0.062, -0.045)], segments=22, axis="Y"), BRITISH_OLIVE, at=Matrix.Translation(spot))
        kit.add(lathe("lamp_glass", [(0.063, 0.0), (0.05, -0.012), (0.0, -0.018)], segments=22, axis="Y"), GLASS, at=Matrix.Translation(spot + Vector((0, -0.036, 0))))
        for offset in (-0.115, 0.115):
            hoop = [(offset, -0.17, 0.0), (offset, -0.20, 0.13), (offset * 0.8, -0.13, 0.235), (offset * 0.7, 0.02, 0.23), (offset, 0.10, 0.0)]
            kit.bar("lamp_guard", smooth_path(hoop, per=4), 0.012, BRITISH_OLIVE, at=lamp)
        kit.bar("lamp_guard_bar", [(-0.085, -0.10, 0.245), (0.085, -0.10, 0.245)], 0.010, BRITISH_OLIVE, at=lamp)

        # Stowed lamp socket box, with its handle.
        socket = glacis_seat(side * 1.13, -2.20)
        kit.box("socket_box", (0.15, 0.22, 0.05), (0, 0, 0.02), BRITISH_OLIVE, at=socket, bevel=0.01)
        _handle(kit, socket @ Matrix.Translation((0, 0, 0.045)) @ Matrix.Rotation(math.pi / 2, 4, "Z"), length=0.15)

    # Ventilator on the co-driver's side of the glacis, and the siren.
    kit.add(lathe("glacis_vent", [(0.205, -0.10), (0.195, 0.06), (0.17, 0.10), (0.13, 0.115), (0.12, 0.10), (0.0, 0.115)], segments=32), BRITISH_OLIVE, at=seat((-1.02, -1.86, 1.755)))
    siren = Matrix.Translation((1.09, -2.60, 1.365))
    kit.add(lathe("siren", [(0.0, 0.09), (0.04, 0.085), (0.066, 0.05), (0.075, 0.0), (0.075, -0.05), (0.06, -0.085), (0.0, -0.09)], segments=22, axis="Y"), BRITISH_OLIVE, at=siren)
    kit.box("siren_foot", (0.05, 0.08, 0.05), (1.09, -2.60, 1.30), BRITISH_OLIVE)
    # Convoy lamp bracket on the starboard mudguard.
    kit.bar("mirror_arm", [(-1.20, -2.50, 1.285), (-1.20, -2.50, 1.44), (-1.16, -2.47, 1.50)], 0.010, BRITISH_OLIVE)
    kit.add(lathe("side_lamp", [(0.0, 0.03), (0.045, 0.02), (0.052, -0.02), (0.0, -0.028)], segments=16, axis="Y"), BRITISH_OLIVE, at=Matrix.Translation((-1.14, -2.47, 1.51)))


def _build_roof(kit: Kit) -> None:
    """The hull top ahead of and around the turret."""
    for x in (-1.02, 1.03):
        kit.add(lathe("roof_vent", [(0.185, 0.0), (0.18, 0.018), (0.145, 0.03), (0.135, 0.055), (0.11, 0.066), (0.0, 0.070)], segments=32), BRITISH_OLIVE, at=seat((x, -1.28, ROOF_Z)))
        ring = [(x + math.cos(a) * 0.188, -1.28 + math.sin(a) * 0.188, ROOF_Z + 0.002) for a in (2 * math.pi * i / 24 for i in range(25))]
        kit.weld("vent_weld", ring, BRITISH_OLIVE, radius=0.010)

    # The splash rail curving round the front of the turret ring.
    for side in (-1.0, 1.0):
        rail = []
        for degrees in range(-45, 26, 5):
            a = math.radians(degrees)
            x, y = side * math.cos(a) * 1.09, -0.22 + math.sin(a) * 1.09
            rail.append((x, y, deck_z(x, y)))
        rail += [(side * 0.92, 0.50, deck_z(0.92, 0.50)), (side * 0.80, 0.72, deck_z(0.80, 0.72))]
        kit.add(meshbuild.plan_wall("splash_rail", [(x, y, z - 0.02, z + 0.052) for x, y, z in rail], 0.018), BRITISH_OLIVE, smooth=25.0)
    kit.add(meshbuild.cylinder("turret_ring", 0.89, 0.12, center=(0, TURRET_Y, ROOF_Z + 0.02), axis="Z", segments=64), BRITISH_OLIVE)


def _build_engine_deck(kit: Kit) -> None:
    def panel(name, x0, x1, y0, y1, thickness=0.014):
        middle = ((x0 + x1) / 2, (y0 + y1) / 2)
        kit.box(name, (x1 - x0 - 0.012, (y1 - y0) * 1.009 - 0.012, thickness), (0, 0, thickness / 2), BRITISH_OLIVE, at=deck_seat(*middle), bevel=0.004)

    panel("deck_fore_l", 0.475, 0.79, 1.16, 1.53)
    panel("deck_fore_r", -0.79, -0.475, 1.16, 1.53)
    panel("deck_main_l", 0.0, 0.79, 1.53, 2.40)
    panel("deck_main_r", -0.79, 0.0, 1.53, 2.40)
    panel("deck_aft", -0.79, 0.79, 2.40, 2.64)
    kit.bolts("deck_bolts", [deck_seat(x, y, lift=0.014) for y in (1.56, 2.37) for x in (-0.75, -0.45, -0.15, 0.15, 0.45, 0.75)] + [deck_seat(s * x, 1.20, lift=0.014) for s in (-1, 1) for x in (0.52, 0.64, 0.75)], BRITISH_OLIVE, radius=0.014, height=0.010)
    for x in (-0.62, 0.62):
        _handle(kit, deck_seat(x, 2.27, turn=90, lift=0.014), length=0.12)

    # The armoured air intake behind the turret, with louvres to each side.
    intake = meshbuild.extrude_profile("intake_hood", [(0.80, 1.90), (1.02, 1.90), (1.09, 2.005), (1.33, 1.955), (1.46, 1.86), (1.46, 1.80), (0.80, 1.86)], 0.96)
    kit.add(intake, BRITISH_OLIVE, bevel=0.014, segments=2, smooth=25.0)
    kit.bolts("intake_bolts", [seat((x, 1.40, 1.905), (0, 0.6, 0.8)) for x in (-0.42, -0.21, 0.0, 0.21, 0.42)], BRITISH_OLIVE)
    for x in (-0.44, 0.44):
        kit.bar("intake_handle", [(x, 1.12, 1.99), (x, 1.13, 2.03), (x, 1.31, 1.995), (x, 1.32, 1.95)], 0.011, BRITISH_OLIVE)
    slat = meshbuild.box("louvre", (0.155, 0.007, 0.030), (0, 0, 0.012))
    place(slat, Matrix.Rotation(math.radians(-25), 4, "X"))
    kit.add(repeat(slat, [deck_seat(s * 0.555, 0.80 + i * 0.022) for s in (-1, 1) for i in range(16)], "louvres"), BRITISH_OLIVE, smooth=None)
    for side in (-1, 1):
        kit.box("louvre_frame", (0.018, 0.37, 0.034), (side * 0.085, 0, 0.012), BRITISH_OLIVE, at=deck_seat(side * 0.555, 0.965), bevel=0.003)

    # Fuel fillers behind half-round splash guards.
    for x, y in ((-0.96, 0.97), (0.96, 0.97), (0.88, 0.66)):
        at = deck_seat(x, y)
        kit.add(lathe("filler_cap", [(0.105, 0.0), (0.105, 0.025), (0.085, 0.035), (0.0, 0.04)], segments=24), BRITISH_OLIVE, at=at)
        for offset in (-0.085, 0.085):
            kit.box("filler_lug", (0.045, 0.10, 0.03), (offset, 0, 0.045), BRITISH_OLIVE, at=at)
        kit.bar("filler_bar", [(-0.12, 0, 0.055), (0.12, 0, 0.055)], 0.011, BRITISH_OLIVE, at=at)
        if y > 0.9:
            guard = [(math.cos(a) * 0.185, math.sin(a) * 0.185, -0.01, 0.055) for a in (math.radians(d) for d in range(-90, 91, 15))]
            if x < 0:
                guard = [(-px, py, a, b) for px, py, a, b in guard]
            kit.add(meshbuild.plan_wall("filler_guard", guard, 0.022), BRITISH_OLIVE, at=at, smooth=30.0)

    for side in (-1.0, 1.0):
        # Grouser compartment lids and the lifting plates ahead of them.
        lid = deck_seat(side * 1.00, 2.47)
        kit.add(prism("grouser_lid", rounded_rect(0.28, 0.155, 0.07, steps=5), -0.005, 0.018), BRITISH_OLIVE, at=lid, bevel=0.004)
        kit.bolts("lid_bolt", [lid @ Matrix.Translation((0, 0, 0.018))], BRITISH_OLIVE)
        pad = deck_seat(side * 1.05, 2.165)
        kit.box("lift_pad", (0.135, 0.265, 0.035), (0, 0, 0.012), BRITISH_OLIVE, at=pad, bevel=0.012)
        _handle(kit, pad @ Matrix.Translation((0, 0, 0.028)) @ Matrix.Rotation(math.pi / 2, 4, "Z"), length=0.16, height=0.05, radius=0.013)
        # Fire extinguisher.
        bottle = [(0.0, -0.13), (0.035, -0.122), (0.058, -0.09), (0.060, 0.07), (0.045, 0.11), (0.018, 0.13), (0.018, 0.17), (0.0, 0.17)]
        kit.add(lathe("extinguisher", bottle, segments=18, axis="Y"), BRITISH_OLIVE_DUSTY, at=deck_seat(side * 1.225, 2.38, lift=0.065))
        kit.bar("extinguisher_strap", [(-0.062, 0, 0.0), (-0.055, 0, 0.09), (0, 0, 0.128), (0.055, 0, 0.09), (0.062, 0, 0.0)], 0.007, BRITISH_OLIVE, at=deck_seat(side * 1.225, 2.36))

    _build_tools(kit)
    _build_tow_cable(kit)

    # Travel lock for the gun, folded down on the deck.
    at = deck_seat(0.66, 1.98, turn=-15, lift=0.014)
    for x in (-0.10, 0.10):
        kit.bar("lock_leg", [(x * 1.2, 0.17, 0.03), (x, -0.14, 0.04)], 0.014, BRITISH_OLIVE, at=at)
    for y in (-0.13, 0.13):
        kit.bar("lock_brace", [(-0.115, y, 0.035), (0.115, y, 0.035)], 0.013, BRITISH_OLIVE, at=at)
    kit.add(lathe("lock_collar", [(0.075, -0.02), (0.10, -0.02), (0.10, 0.02), (0.075, 0.02)], segments=24, closed=True), BRITISH_OLIVE, at=at @ Matrix.Translation((0, -0.24, 0.03)))

    # Track adjusting wrench across the tail of the deck.
    at = deck_seat(0.0, 2.545, lift=0.036)
    kit.bar("wrench", [(-0.60, 0, 0), (0.34, 0, 0)], 0.016, TRACK_STEEL, at=at, segments=8)
    kit.box("wrench_head", (0.10, 0.075, 0.04), (-0.58, 0.01, 0), TRACK_STEEL, at=at)
    for x in (-0.24, 0.02):
        kit.box("wrench_clip", (0.03, 0.06, 0.05), (x, 0, -0.005), BRITISH_OLIVE, at=at)


def _build_tools(kit: Kit) -> None:
    """Pioneer tools strapped to the starboard sponson, handles aft."""
    # Shovel.
    at = deck_seat(-1.17, 1.52, lift=0.03)
    kit.bar("shovel_haft", [(0, -0.22, 0), (0, 0.33, 0)], 0.015, WOOD, at=at, segments=8)
    kit.bar("shovel_grip", [(0, 0.33, 0), (-0.045, 0.375, 0), (-0.045, 0.43, 0), (0.045, 0.43, 0), (0.045, 0.375, 0), (0, 0.33, 0)], 0.011, WOOD, at=at)
    blade = meshbuild.loft_rings("shovel_blade", [
        [(-0.105, -0.24, 0.018), (0.105, -0.24, 0.018), (0.105, -0.24, 0.026), (-0.105, -0.24, 0.026)],
        [(-0.115, -0.40, -0.004), (0.115, -0.40, -0.004), (0.115, -0.40, 0.004), (-0.115, -0.40, 0.004)],
        [(-0.03, -0.52, 0.004), (0.03, -0.52, 0.004), (0.03, -0.52, 0.010), (-0.03, -0.52, 0.010)],
    ])
    kit.add(blade, GUN_STEEL, at=at)
    # Pick head and its separate haft.
    at = deck_seat(-1.03, 1.58, lift=0.03)
    kit.bar("mattock", smooth_path([(-0.0, -0.22, 0.0), (0.0, -0.06, 0.018), (0.0, 0.06, 0.018), (0.0, 0.27, 0.0)], per=3), 0.019, GUN_STEEL, at=at)
    kit.add(lathe("mattock_eye", [(0.018, -0.03), (0.036, -0.03), (0.036, 0.03), (0.018, 0.03)], segments=12, closed=True), GUN_STEEL, at=at)
    # Axe.
    at = deck_seat(-0.875, 1.60, lift=0.032)
    kit.bar("axe_haft", smooth_path([(-0.02, -0.40, 0), (0.008, -0.20, 0), (0.0, 0.10, 0), (0.0, 0.40, 0)], per=3), 0.016, WOOD, at=at, segments=8)
    head = meshbuild.loft_rings("axe_head", [
        [(-0.05, 0.30, -0.018), (-0.05, 0.38, -0.018), (-0.05, 0.38, 0.018), (-0.05, 0.30, 0.018)],
        [(0.04, 0.30, -0.018), (0.04, 0.38, -0.018), (0.04, 0.38, 0.018), (0.04, 0.30, 0.018)],
        [(0.115, 0.265, -0.003), (0.115, 0.415, -0.003), (0.115, 0.415, 0.003), (0.115, 0.265, 0.003)],
    ])
    kit.add(head, GUN_STEEL, at=at)
    for y in (1.44, 1.72):
        kit.box("tool_strap", (0.44, 0.028, 0.012), (0, 0, 0.052), BRITISH_OLIVE_DUSTY, at=deck_seat(-1.02, y), bevel=0.002)
        for x in (-0.80, -1.24):
            kit.box("tool_buckle", (0.02, 0.04, 0.052), (0, 0, 0.026), BRITISH_OLIVE, at=deck_seat(x, y), bevel=0.003)
    # Crank handle and crowbar along the outer edge.
    for x, y0, y1, r in ((-1.20, -0.25, 0.90, 0.017), (-1.115, -0.05, 0.80, 0.013)):
        bar = [(x, y, deck_z(x, y) + 0.035) for y in (y0, (y0 + y1) / 2, y1)]
        kit.bar("crowbar", bar, r, TRACK_STEEL, segments=8)
    for y in (0.0, 0.28, 0.70):
        kit.box("bar_clip", (0.17, 0.03, 0.055), (0, 0, 0.026), BRITISH_OLIVE, at=deck_seat(-1.16, y), bevel=0.004)

    # Cleaning rods for the 17-pounder, bundled along the port edge.
    for index in range(4):
        x, lift = 1.16 + 0.036 * index, 0.030 + 0.014 * (index % 2)
        kit.bar("cleaning_rod", [(x, y, deck_z(x, y) + lift) for y in (0.45, 1.20, 2.00)], 0.017, WOOD, segments=8)
    for y in (0.50, 1.38, 1.96):
        kit.box("rod_clip", (0.19, 0.05 if y < 1.9 else 0.11, 0.075), (0, 0, 0.030), BRITISH_OLIVE, at=deck_seat(1.214, y), bevel=0.008)


def _build_tow_cable(kit: Kit) -> None:
    """The tow rope, shackled to the nose and run back over the port side."""
    plan = [(0.60, -2.42), (0.70, -2.08), (0.80, -1.82), (0.85, -1.45), (0.87, -1.10), (0.97, -0.88), (1.12, -0.60), (1.17, -0.20), (1.15, 0.28), (1.09, 0.70), (1.10, 1.08), (1.03, 1.45), (0.93, 1.90), (0.87, 2.14)]
    radius = 0.017
    points = [(0.47, -2.84, 0.73), (0.49, -2.86, 0.98), (0.53, -2.72, 1.24), (0.56, -2.56, 1.33)]
    for x, y in plan:
        base = glacis_seat(x, y).translation.z if y < GLACIS_TOP[0] else deck_z(x, y)
        clear = 0.11 if y < -2.0 else (0.055 if y < -1.9 else 0.0)
        points.append((x, y, base + radius + 0.004 + clear))
    path = smooth_path(points, per=8)
    # Three strands wound round one another catch the light as a rope does.
    travelled, strands = 0.0, ([], [], [])
    for index, point in enumerate(path):
        travelled += (point - path[index - 1]).length if index else 0.0
        ahead = path[min(index + 1, len(path) - 1)] - path[max(index - 1, 0)]
        side = ahead.cross(Vector((0, 0, 1))).normalized()
        up = side.cross(ahead).normalized()
        for k, strand in enumerate(strands):
            a = travelled * 26.0 + k * 2.0 * math.pi / 3.0
            strand.append(tuple(point + (side * math.cos(a) + up * math.sin(a)) * 0.009))
    for strand in strands:
        kit.bar("tow_cable", strand, 0.0105, TRACK_STEEL, segments=5)
    eye = lathe("cable_eye", [(0.028, -0.014), (0.056, -0.014), (0.056, 0.014), (0.028, 0.014)], segments=18, closed=True)
    kit.add(eye, TRACK_STEEL, at=deck_seat(0.855, 2.27, lift=0.02) @ Matrix.Scale(1.7, 4, (0, 1, 0)))


def _build_tail(kit: Kit) -> None:
    # The stowage box hung across the tail plate.
    box = [(2.68, 1.70), (2.95, 1.655), (3.035, 1.42), (2.97, 1.275), (2.84, 1.25), (2.80, 1.36)]
    kit.add(meshbuild.extrude_profile("tail_box", box, 1.48), BRITISH_OLIVE, bevel=0.012, segments=2, smooth=20.0)
    lid = [(2.66, 1.703), (2.955, 1.655), (2.968, 1.62), (2.976, 1.623), (2.963, 1.667), (2.66, 1.717)]
    kit.add(meshbuild.extrude_profile("tail_box_lid", lid, 1.51), BRITISH_OLIVE, smooth=20.0)
    for x in (-0.53, 0.53):
        kit.box("box_catch", (0.045, 0.03, 0.10), (x, 2.985, 1.60), BRITISH_OLIVE_DUSTY, bevel=0.005)
        kit.box("box_hinge", (0.10, 0.05, 0.022), (x, 2.70, 1.716), BRITISH_OLIVE, bevel=0.004)
    # First-aid box on the starboard tail plate.
    tail = seat((-1.03, 2.775, 1.385), (0, 0.76, 0.65))
    kit.box("aid_box", (0.26, 0.17, 0.11), (0, 0, 0.055), BRITISH_OLIVE_DUSTY, at=tail, bevel=0.010)
    kit.box("aid_catch", (0.04, 0.03, 0.015), (0, 0.05, 0.115), BRITISH_OLIVE, at=tail, bevel=0.003)
    # Tail lamps under little guards.
    for x in (-1.20, 1.20):
        at = seat((x, 2.755, 1.41), (0, 0.76, 0.65))
        kit.add(lathe("tail_lamp", [(0.032, 0.0), (0.032, 0.05), (0.024, 0.06), (0.0, 0.062)], segments=16), BRITISH_OLIVE_DUSTY, at=at)
        kit.bar("tail_guard", smooth_path([(-0.055, 0, 0), (-0.055, 0, 0.07), (0, 0, 0.09), (0.055, 0, 0.07), (0.055, 0, 0)], per=3), 0.008, BRITISH_OLIVE, at=at)
    # The deflector that turns the exhaust away from the dust.
    slats = [(2.50, 1.255), (2.80, 1.255), (2.86, 1.12), (2.85, 1.115), (2.79, 1.24), (2.50, 1.24)]
    kit.add(meshbuild.extrude_profile("exhaust_hood", slats, 1.30), BRITISH_OLIVE, smooth=20.0)
    for i in range(5):
        kit.box("deflector", (1.24, 0.012, 0.09), (0.0, 2.58 + i * 0.05, 1.19), EXHAUST_RUST, bevel=0.0)

    slope_start, slope_end = (0.60, _centre_z(0.60) + 0.014), (TAIL_TOP_Y, _centre_z(TAIL_TOP_Y) + 0.014)
    circle, star = markings.star_in_circle_on_slope("star", STAR_RADIUS, center=(0.0, 1.96), slope_start=slope_start, slope_end=slope_end, segments=64)
    for mark in (circle, star):
        kit.add(mark, MARKING_WHITE, smooth=None)


# --- turret -----------------------------------------------------------------


def _build_turret(kit: Kit) -> None:
    base, roof = _turret_outlines(96)
    levels = (0.0, 0.12, 0.25, 0.38, 0.50, 0.62, 0.70, 0.78, 0.85, 0.91, 0.955, 0.985, 1.0)
    rings = [[tuple(_turret_point(b, r, t)) for b, r in zip(base, roof)] for t in levels]
    # Domed very slightly over the roof, closed in to the middle.
    for shrink in (0.75, 0.4, 0.1):
        rings.append([(r.x * shrink, r.y * shrink, TURRET_ROOF_Z - 0.012 * shrink**2) for r in roof])
    casting = meshbuild.loft_rings("casting", rings)
    # Sand casting leaves the armour faintly uneven. Three millimetres of it
    # is enough to break up a highlight.
    for vertex in casting.data.vertices:
        height = (vertex.co.z - TURRET_BASE_Z) / (TURRET_ROOF_Z - TURRET_BASE_Z)
        if 0.02 < height < 0.95:
            bump = noise.noise(vertex.co * 5.0) * 0.0035
            outward = Vector((vertex.co.x, vertex.co.y + 0.15, 0.0)).normalized()
            vertex.co += outward * bump
    kit.add(casting, BRITISH_OLIVE_TURRET, smooth=48.0)

    _build_radio_box(kit)
    _build_turret_roof(kit)

    # Pistol port in the port wall: a cast frame round a plug.
    at = turret_seat(0.20, 2.27, 1.0)
    paint = BRITISH_OLIVE_TURRET
    outer, inner = rounded_rect(0.42, 0.40, 0.03), rounded_rect(0.30, 0.28, 0.02)
    count = len(outer)
    levels = [[(x, y, -0.05) for x, y in outer], [(x, y, 0.035) for x, y in outer], [(x, y, 0.055) for x, y in inner], [(x, y, -0.02) for x, y in inner]]
    verts = [p for ring in levels for p in ring]
    faces = [[a * count + i, a * count + (i + 1) % count, (a + 1) % 4 * count + (i + 1) % count, (a + 1) % 4 * count + i] for a in range(4) for i in range(count)]
    kit.add(meshbuild.mesh_from_pydata("port_frame", verts, faces), paint, at=at, smooth=30.0)
    kit.box("port_plug", (0.25, 0.23, 0.10), (0.0, -0.005, -0.012), paint, at=at, bevel=0.012, segments=2)
    for x in (-0.13, 0.13):
        kit.box("port_hinge", (0.08, 0.10, 0.05), (x, 0.17, 0.045), paint, at=at, bevel=0.010)

    # Grab handles on the rear quarters, and camouflage net loops.
    for side in (-1.0, 1.0):
        at = turret_seat(0.52, 2.22, side)
        grab = [(0, -0.07, -0.01), (0.0, -0.07, 0.05), (0.0, 0.0, 0.085), (0.0, 0.07, 0.05), (0, 0.07, -0.01)]
        kit.bar("grab", smooth_path(grab, per=4), 0.014, paint, at=at, segments=8)
        for y, z in ((-0.74, 2.29), (-0.42, 2.29), (-0.12, 2.29), (-0.68, 2.49), (-0.42, 2.49), (-0.12, 2.49)):
            at = turret_seat(y, z, side)
            kit.bar("net_loop", [(-0.026, 0, -0.005), (-0.024, 0, 0.018), (0.024, 0, 0.018), (0.026, 0, -0.005)], 0.0055, paint, at=at, segments=5)
        # Lifting eyes on the shoulders.
        x, y = side * 0.70, -0.62
        kit.bar("lift_eye", smooth_path([(x, y - 0.05, 2.60), (x + side * 0.03, y - 0.035, 2.70), (x + side * 0.03, y + 0.035, 2.70), (x, y + 0.05, 2.60)], per=4), 0.016, paint, segments=8)


def _build_radio_box(kit: Kit) -> None:
    """The armoured radio box on the bustle, which also balances the gun."""
    paint = BRITISH_OLIVE_TURRET
    y0, y1, half, low, high = 0.80, 1.31, 0.48, 2.085, 2.53
    kit.box("radio_box", (half * 2, y1 - y0, high - low), (0, (y0 + y1) / 2, (low + high) / 2), paint, bevel=0.012, segments=2)
    # The rear plate stands proud, welded round its edge.
    kit.box("radio_box_plate", (half * 2 + 0.03, 0.065, high - low + 0.03), (0, y1 - 0.035, (low + high) / 2), paint, bevel=0.010)
    for y in (y0 + 0.045, y1 - 0.072):
        loop = [(-half, y, low), (half, y, low), (half, y, high), (-half, y, high), (-half, y, low)]
        for a, b in zip(loop, loop[1:]):
            kit.weld("radio_box_weld", [a, b], paint, radius=0.012)
    for index in range(3):
        x = -0.29 + index * 0.29
        kit.box("radio_lid", (0.255, 0.26, 0.012), (x, 1.06, high + 0.005), paint, bevel=0.004)
    kit.bolts("radio_bolts", [seat((x, y, high + (0.011 if 0.94 < y < 1.18 else 0.0))) for x, y in ((-0.29, 0.97), (0.0, 0.97), (0.29, 0.97), (-0.36, 1.15), (0.07, 1.15), (0.36, 1.15), (-0.44, 0.86), (0.44, 0.86), (-0.15, 0.86), (0.15, 0.86))], paint, radius=0.013, height=0.012)


def _build_turret_roof(kit: Kit) -> None:
    paint = BRITISH_OLIVE_TURRET
    z = TURRET_ROOF_Z - 0.008

    # Commander's cupola to starboard: a ring round a hatch split fore and aft.
    cx, cy = -0.42, 0.055
    at = seat((cx, cy, z))
    kit.add(lathe("cupola_ring", [(0.365, -0.03), (0.445, -0.03), (0.440, 0.045), (0.425, 0.062), (0.385, 0.070), (0.365, 0.060)], segments=56, closed=True), paint, at=at)
    for side in (-1.0, 1.0):
        half = [(math.cos(a) * 0.358, math.sin(a) * 0.358) for a in (math.radians(d) for d in range(2, 179, 8))]
        leaf = prism("cupola_hatch", [(x * side, y * side) for x, y in half], 0.0, 0.052)
        kit.add(leaf, paint, at=at @ Matrix.Rotation(math.pi / 2, 4, "Z"), bevel=0.008)
        for offset in (-0.13, 0.13):
            kit.box("cupola_hinge", (0.07, 0.09, 0.05), (side * 0.385, offset, 0.065), paint, at=at, bevel=0.008)
        coil = [(side * 0.40 + math.cos(i * 1.2) * 0.018, -0.085 + i * 0.005, 0.082 + math.sin(i * 1.2) * 0.018) for i in range(35)]
        kit.bar("cupola_spring", coil, 0.005, paint, at=at, segments=4)
        _handle(kit, at @ Matrix.Translation((side * 0.07, 0.03, 0.05)) @ Matrix.Rotation(math.pi / 2, 4, "Z"), paint=paint)
    _periscope(kit, at @ Matrix.Translation((-0.20, 0.0, 0.052)), paint=paint)
    # The commander's sighting vane.
    kit.add(lathe("vane_foot", [(0.045, 0.0), (0.045, 0.04), (0.02, 0.05), (0.0, 0.05)], segments=16), paint, at=seat((-0.44, -0.40, z)))
    kit.box("vane", (0.045, 0.012, 0.15), (-0.31, -0.77, z + 0.05), paint, bevel=0.003)

    # Loader's hatch to port, a square lid set askew. Its colour is the
    # marker the mirroring test looks for, so nothing else may use it.
    at = seat((0.445, 0.055, z), turn=24.8)
    kit.box("loader_lid", (0.475, 0.565, 0.040), (0, 0, 0.035), BRITISH_OLIVE_DARK, at=at, bevel=0.010, segments=2)
    frame = [(-0.262, -0.307), (0.262, -0.307), (0.262, 0.307), (-0.262, 0.307)]
    for a, b in zip(frame, frame[1:] + frame[:1]):
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.018)
        size = (abs(a[0] - b[0]) + 0.024, abs(a[1] - b[1]) + 0.024, 0.050)
        kit.box("loader_frame", size, middle, paint, at=at, bevel=0.006)
    kit.bolts("loader_bolts", [at @ Matrix.Translation((x, y, 0.055)) for x in (-0.17, 0.0, 0.17) for y in (-0.21, 0.0, 0.21)], paint, radius=0.012, height=0.009)
    for y in (-0.18, 0.18):
        kit.box("loader_hinge", (0.09, 0.11, 0.05), (0.245, y, 0.052), paint, at=at, bevel=0.010)
    for y in (-0.035, 0.035):
        kit.bar("loader_stop", [(0.10, y, 0.062), (0.24, y, 0.078), (0.33, y, 0.05)], 0.013, paint, at=at)
    kit.box("loader_catch", (0.10, 0.13, 0.05), (0.32, 0.0, 0.03), paint, at=at, bevel=0.010)

    _periscope(kit, seat((0.585, -0.395, z)), paint=paint)
    kit.add(lathe("scope_ring", [(0.110, 0.0), (0.150, 0.0), (0.145, 0.018), (0.112, 0.022)], segments=28, closed=True), paint, at=seat((0.585, -0.395, z)))
    # Gunner's sight under its hood.
    kit.box("gunner_hood", (0.30, 0.15, 0.022), (-0.55, -0.58, z + 0.008), paint, bevel=0.008)
    _periscope(kit, seat((-0.55, -0.58, z + 0.012)), paint=paint)

    kit.add(lathe("ventilator", [(0.165, 0.0), (0.160, 0.030), (0.140, 0.042), (0.130, 0.080), (0.105, 0.095), (0.0, 0.102)], segments=36), paint, at=seat((0.01, -0.48, z)))
    for x, y in ((0.29, -0.60), (0.37, -0.59), (0.46, -0.53)):
        kit.add(lathe("roof_plug", [(0.030, 0.0), (0.030, 0.008), (0.022, 0.013), (0.0, 0.013)], segments=14), paint, at=seat((x, y, z)))
    # Smoke mortar muzzle, and the gun crew's lifting ring.
    kit.add(lathe("mortar", [(0.026, -0.05), (0.048, -0.05), (0.046, 0.050), (0.026, 0.050)], segments=18, closed=True), paint, at=seat((0.72, -0.42, 2.60), (0.35, -0.55, 0.75)))
    kit.bar("front_eye", smooth_path([(0.01, -0.95, 2.52), (0.01, -0.93, 2.63), (0.01, -0.83, 2.69), (0.01, -0.76, 2.66)], per=4), 0.018, paint, segments=8)
    kit.box("spot_bracket", (0.05, 0.24, 0.018), (0.02, 0.60, z - 0.010), paint, bevel=0.003)

    # Two aerials. The masts are thinner than any pixel at playing distance,
    # and are kept short so they do not set the vehicle's height.
    for x, y, r, mast in ((0.40, 0.70, 0.085, 0.10), (-0.21, 0.73, 0.055, 0.10)):
        foot = 2.545
        kit.add(lathe("aerial_foot", [(r * 1.4, 0.0), (r * 1.35, 0.03), (r, 0.045), (r * 0.8, 0.08), (0.032, 0.09), (0.030, 0.13), (0.018, 0.14), (0.0, 0.14)], segments=20), paint, at=seat((x, y, foot)))
        kit.bar("aerial", [(x, y, foot + 0.13), (x, y, foot + 0.14 + mast)], 0.009, TRACK_STEEL)


def _build_gun(kit: Kit) -> None:
    paint = BRITISH_OLIVE_TURRET

    # The rotor shield: a curved plate that rocks with the gun, thickened in
    # the middle where the barrel comes through.
    def crescent(outer: float, inner: float, start: float, end: float) -> list[tuple[float, float]]:
        middle = (-0.95, 2.305)
        return [*meshbuild.arc_points(middle, outer, start, end, 14), *meshbuild.arc_points(middle, inner, end, start, 14)]

    kit.add(meshbuild.extrude_profile("shield", crescent(0.330, 0.245, 118.0, 218.0), 1.00), paint, bevel=0.012, segments=2, smooth=30.0)
    kit.add(meshbuild.extrude_profile("shield_boss", crescent(0.372, 0.30, 122.0, 214.0), 0.30), paint, bevel=0.018, segments=2, smooth=30.0)
    for side in (-1.0, 1.0):
        ramp = meshbuild.loft_rings("shield_ramp", [
            [(side * 0.14, y, z) for y, z in crescent(0.371, 0.30, 122.0, 214.0)],
            [(side * 0.25, y, z) for y, z in crescent(0.331, 0.30, 120.0, 216.0)],
        ])
        kit.add(ramp, paint, smooth=30.0)
    kit.add(meshbuild.cylinder("rotor", 0.27, 0.94, center=(0, -0.90, 2.305), axis="X", segments=40), paint)
    kit.bolts("shield_bolts", [seat((x, -0.95 - 0.334, 2.30), (0, -1, 0)) for x in (-0.42, 0.42)], paint, radius=0.022, height=0.012)

    s = BARREL_SCALE
    gun = Matrix.Translation((0, 0, GUN_Z))
    # The bolted collar and tapered sleeve at the root of the barrel.
    kit.add(lathe("gun_collar", [(0.0, -1.24), (0.155, -1.24), (0.155, -1.335), (0.135, -1.355), (0.118, -1.355), (0.074 * s, -1.50), (0.0, -1.50)], segments=36, axis="Y"), paint, at=gun)
    kit.bolts("collar_bolts", [gun @ seat((math.cos(a) * 0.137, -1.345, math.sin(a) * 0.137), (0, -1, 0)) for a in (math.radians(45 + 90 * i) for i in range(4))], paint, radius=0.024, height=0.022)

    barrel = [(0.0, -1.40), (0.070 * s, -1.40), (0.066 * s, -2.20), (0.058 * s, -3.20), (0.051 * s, -4.30), (0.0, -4.30)]
    kit.add(lathe("barrel", barrel, segments=36, axis="Y"), paint, at=gun)
    # The ball muzzle brake: a threaded collar, then a bulb bored through
    # from side to side, with the bore left open at the front.
    collar = [(0.040 * s, -4.28), (0.066 * s, -4.28), (0.070 * s, -4.295), (0.070 * s, -4.325), (0.064 * s, -4.335), (0.064 * s, -4.44), (0.040 * s, -4.44)]
    kit.add(lathe("brake_collar", collar, segments=32, axis="Y", closed=True), GUN_STEEL, at=gun)
    bulb = [(0.036 * s, -4.42), (0.062 * s, -4.42), (0.080 * s, -4.47), (0.090 * s, -4.53), (0.091 * s, -4.60), (0.084 * s, -4.67), (0.070 * s, MUZZLE_Y + 0.008), (0.060 * s, MUZZLE_Y), (0.040 * s, MUZZLE_Y), (0.036 * s, MUZZLE_Y + 0.01)]
    brake = lathe("muzzle_brake", bulb, segments=40, axis="Y", closed=True)
    for y, radius in ((-4.555, 0.037 * s), (-4.655, 0.020 * s)):
        _bore(brake, y, radius)
    kit.add(brake, GUN_STEEL, at=gun)


def _bore(obj: bpy.types.Object, y: float, radius: float) -> None:
    """Cut a hole through a part from side to side."""
    cutter = meshbuild.cylinder("cutter", radius, 0.6, center=(0, y, 0), segments=20)
    modifier = obj.modifiers.new("bore", "BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.object = cutter
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    mesh = cutter.data
    bpy.data.objects.remove(cutter)
    bpy.data.meshes.remove(mesh)


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Firefly as a hull with a traversing turret.

    The turret is a separate group whose pivot is the turret ring, so the
    engine traverses it by rotating that node about its own Z. Everything
    bolted to the turret travels with it.
    """
    hull = Kit("hull")
    _build_running_gear(hull)
    _build_lower_hull(hull)
    _build_upper_hull(hull)

    turret = Kit("turret")
    _build_turret(turret)
    _build_gun(turret)

    return [
        assembly.Group(assembly.ROOT, hull.parts),
        assembly.Group("turret", turret.parts, pivot=(0.0, TURRET_Y, TURRET_BASE_Z), parent=assembly.ROOT),
    ]
