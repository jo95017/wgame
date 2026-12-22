"""Hawker Typhoon Mk IB with RP-3 rockets, RAF, 1944.

A close-up model, measured from ``reference/Hawker_Typhoon_3-view.svg``. Its
plan and front views were read at 112.2 px/m (rasterised 1637 px wide), and
its side view, drawn tail-down on its wheels, was levelled by 12 degrees
first. Heights are relative to the thrust line at :data:`THRUST_Z`.

What makes it a Typhoon:

* **The chin radiator**, a huge open duct faired into the nose. The body is
  one skin, swept round the union of the fuselage and radiator sections.
* **The cranked wing**: level out to 2.3 m, then rising to the tips while it
  thins from half a metre to almost nothing. Only the front view shows this;
  an earlier version, checked in plan and side view alone, had it flat.
* **The invasion stripes**, painted on the skin face by face.
* **The rockets**, four under each wing on their rails.

The propeller has **no blades**. In flight it is a faint disc at most, and
still blades read as a stopped engine. A translucent disc is ruled out by
ADR-008. The aircraft is modelled in flight with the gear up.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise

import bpy
from mathutils import Matrix, Vector

from ..core import assembly, meshbuild
from ..core.detail import Kit, aerofoil, lathe, prism, repeat, rounded_rect, seat, tube
from ..core.palette import (
    EXHAUST_RUST,
    GLASS,
    GUN_STEEL,
    MARKING_BLACK,
    MARKING_BLUE,
    MARKING_RED,
    MARKING_WHITE,
    PROP_BLADE,
    RAF_DARK_GREEN,
    RAF_MEDIUM_SEA_GREY,
    RAF_OCEAN_GREY,
    TRACK_STEEL,
    Swatch,
)
from ..core.weathering import Stain
from ..registry import VehicleSpec

THRUST_Z = 2.20
SPINNER_TIP_Y = -5.25
NOSE_Y = -4.62
TAIL_Y = 4.48
SEGMENTS = 72                 # round the body: five degrees each

# Elliptical sections: (y, half-width, half-height, z-centre).
FUSELAGE = (
    (NOSE_Y, 0.47, 0.45, 2.155), (-4.40, 0.505, 0.50, 2.14), (-4.00, 0.53, 0.57, 2.12), (-3.00, 0.54, 0.72, 2.035),
    (-2.26, 0.53, 0.76, 2.00), (-0.41, 0.50, 0.725, 2.015), (1.48, 0.37, 0.58, 2.03), (2.68, 0.25, 0.48, 2.04),
    (3.74, 0.12, 0.385, 1.985), (4.10, 0.06, 0.20, 2.00),
)
RADIATOR = (
    (-4.50, 0.575, 0.63, 1.66), (-4.00, 0.62, 0.71, 1.64), (-3.50, 0.62, 0.70, 1.65),
    (-3.00, 0.56, 0.605, 1.745), (-2.50, 0.44, 0.50, 1.78), (-2.30, 0.36, 0.42, 1.80),
)
DUCT_BACK_Y = -4.24           # the radiator matrix, set back inside its mouth
MOUTH = (0.46, 0.265, 1.315)  # half-width, half-height, z-centre

# The wing's edges in plan: (y at the centre line, change per metre outboard).
WING_LEADING = (-3.674, 0.068)
WING_TRAILING = (-0.795, -0.175)
WING_HALF_SPAN = 6.335
WING_ROUND_X = 5.60
# From the front view: (x, z of the mid-section, thickness).
WING_FRONT = ((0.0, 1.570, 0.58), (0.60, 1.565, 0.57), (2.32, 1.530, 0.46), (5.60, 1.870, 0.13), (6.34, 1.925, 0.035))

TAIL_LEADING = (2.30, 0.105)
TAIL_TRAILING = (3.73, -0.13)
TAIL_HALF_SPAN = 2.08
TAIL_ROUND_X = 1.60
TAIL_Z = 2.33

STRIPES = (MARKING_WHITE, MARKING_BLACK, MARKING_WHITE, MARKING_BLACK, MARKING_WHITE)
WING_STRIPE_X, WING_STRIPE_WIDTH = 2.90, 0.32
BODY_STRIPE_Y, BODY_STRIPE_WIDTH = 1.32, 0.26
SPLIT_DEGREES = -20.0         # where upper-surface green meets underside grey

ROUNDEL_X = 5.10
ROUNDEL_RADIUS = 0.44
CANNON_X = (2.56, 3.345)
# The rails sat under the outer wing, beside and outboard of the cannon. The
# three-view leaves them off and no source found gives their spacing, so these
# stations are an estimate.
ROCKET_X = (2.95, 3.50, 4.05, 4.60)
SEAM = 0.0035                 # how proud a panel joint stands


# --- soot and exhaust ---------------------------------------------------------

STAINS = (
    # The Sabre's exhaust, washed back along the fuselage.
    # Lead in the petrol leaves a pale core to the soot.
    Stain((0.60, -3.05, 2.12), (0.48, 0.60, 2.02), 0.36, strength=1.0, colour="#0f0d0b"),
    Stain((0.60, -2.95, 2.12), (0.52, -0.60, 2.05), 0.17, strength=0.75, colour="#8b8171"),
    # Gun smoke over the leading edge, and spent-case smears behind the ports.
    *(Stain((x, -3.40, 1.62), (x, -2.35, 1.74), 0.16, strength=0.6) for x in CANNON_X),
    *(Stain((x, -2.60, 1.45), (x, -1.20, 1.50), 0.14, strength=0.6) for x in CANNON_X),
    # Oil from under the cowling.
    Stain((0.0, -3.30, 1.10), (0.0, 0.60, 1.35), 0.26, strength=0.45, colour="#2a2118"),
)


# --- surfaces ---------------------------------------------------------------


def _along(table: Sequence[tuple[float, ...]], at: float) -> tuple[float, ...]:
    """A smooth curve through a table of sections, read at one station."""
    at = min(max(at, table[0][0]), table[-1][0])
    index = next(i for i in range(len(table) - 1) if at <= table[i + 1][0])
    a, b = table[index], table[index + 1]
    before, after = table[max(index - 1, 0)], table[min(index + 2, len(table) - 1)]
    span = b[0] - a[0]
    t = (at - a[0]) / span
    values = []
    for k in range(1, len(a)):
        slope_a = (b[k] - before[k]) / (b[0] - before[0]) * span
        slope_b = (after[k] - a[k]) / (after[0] - a[0]) * span
        values.append(
            (2 * t**3 - 3 * t**2 + 1) * a[k] + (t**3 - 2 * t**2 + t) * slope_a
            + (3 * t**2 - 2 * t**3) * b[k] + (t**3 - t**2) * slope_b
        )
    return tuple(values)


def _body_point(y: float, degrees: float, *, radiator: bool = True) -> Vector:
    """A point on the skin, by station and angle round from port."""
    half_width, half_height, centre = _along(FUSELAGE, y)
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    reach = 1.0 / math.hypot(c / half_width, s / half_height)
    if radiator and RADIATOR[0][0] <= y < RADIATOR[-1][0]:
        w, h, z = _along(RADIATOR, y)
        # Where the same ray leaves the radiator's own ellipse.
        drop = centre - z
        qa, qb, qc = (c / w) ** 2 + (s / h) ** 2, 2 * drop * s / h**2, (drop / h) ** 2 - 1.0
        root = qb * qb - 4 * qa * qc
        if root > 0.0:
            other = (-qb + math.sqrt(root)) / (2 * qa)
            # Blend the two so they meet in a fillet, which dies away aft.
            fillet = 0.10 * min(1.0, (RADIATOR[-1][0] - y) / 0.8) + 1e-6
            near = max(fillet - abs(reach - other), 0.0)
            reach = max(reach, other) + near * near / (4 * fillet)
    return Vector((c * reach, y, centre + s * reach))


def _body_seat(y: float, degrees: float) -> Matrix:
    """A seat on the skin. Its local X runs aft and local Z outward."""
    here = _body_point(y, degrees)
    aft = (_body_point(y + 0.02, degrees) - _body_point(y - 0.02, degrees)).normalized()
    round_ = _body_point(y, degrees + 1) - _body_point(y, degrees - 1)
    out = aft.cross(round_).normalized()
    if out.dot(here - Vector((0, y, _along(FUSELAGE, y)[2]))) < 0:
        out.negate()
    return Matrix.Translation(here) @ Matrix((aft, out.cross(aft), out)).transposed().to_4x4()


def _chord(x: float, leading, trailing, round_from: float, half_span: float) -> tuple[float, float]:
    """The leading and trailing edge at a span station, tips rounded off."""
    front, back = leading[0] + leading[1] * x, trailing[0] + trailing[1] * x
    if x > round_from:
        reach = min((x - round_from) / (half_span - round_from), 1.0)
        middle = (front + back) / 2
        half = (back - front) / 2 * max(math.sqrt(1.0 - reach * reach), 0.02)
        front, back = middle - half, middle + half
    return front, back


def _front_view(x: float) -> tuple[float, float]:
    """The wing's mid-height and thickness, in the front view's straight runs."""
    for (x0, *a), (x1, *b) in pairwise(WING_FRONT):
        if x <= x1:
            t = (x - x0) / (x1 - x0)
            return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
    return WING_FRONT[-1][1], WING_FRONT[-1][2]


def _wing_edges(x: float) -> tuple[float, float]:
    front, back = _chord(x, WING_LEADING, WING_TRAILING, WING_ROUND_X, WING_HALF_SPAN)
    # The root fillet sweeps the trailing edge aft into the fuselage.
    if x < 0.80:
        back += 1.6 * (0.80 - x) ** 2
    return front, back


def _section_height(fraction: float) -> float:
    table = aerofoil(60)
    for (f0, h0), (f1, h1) in pairwise(table):
        if fraction <= f1:
            return h0 + (h1 - h0) * (fraction - f0) / max(f1 - f0, 1e-9)
    return 0.0


def _wing_point(x: float, y: float, upper: bool) -> Vector:
    """The point on the wing's skin above or below a plan position."""
    span = abs(x)
    front, back = _wing_edges(span)
    middle, thickness = _front_view(span)
    fraction = min(max((y - front) / (back - front), 0.0), 1.0)
    return Vector((x, y, middle + _section_height(fraction) * thickness * (1 if upper else -1)))


def _wing_seat(x: float, y: float, upper: bool) -> Matrix:
    step = 0.02
    across = _wing_point(x + step, y, upper) - _wing_point(x - step, y, upper)
    along = _wing_point(x, y + step, upper) - _wing_point(x, y - step, upper)
    normal = across.cross(along)
    return seat(tuple(_wing_point(x, y, upper)), tuple(normal if upper else -normal))


def _wing_line(kit: Kit, points: Sequence[tuple[float, float]], upper: bool, swatch: Swatch, *, radius: float = SEAM) -> None:
    """A joint along the skin through plan points, on both wings."""
    path = []
    for (x0, y0), (x1, y1) in pairwise(points):
        steps = max(2, round(math.hypot(x1 - x0, y1 - y0) / 0.14))
        path += [_wing_point(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps, upper) for i in range(steps)]
    path.append(_wing_point(*points[-1], upper))
    kit.both(tube("wing_seam", path, radius, segments=4), swatch, smooth=60.0)


def _skin(upper: bool, x: float) -> Swatch:
    """The wing's paint at a span station."""
    band = (abs(x) - WING_STRIPE_X) / WING_STRIPE_WIDTH
    if 0.0 <= band < len(STRIPES):
        return STRIPES[int(band)]
    return RAF_DARK_GREEN if upper else RAF_MEDIUM_SEA_GREY


# --- body -------------------------------------------------------------------


def _build_body(kit: Kit) -> None:
    stripe_ys = [BODY_STRIPE_Y + BODY_STRIPE_WIDTH * i for i in range(len(STRIPES) + 1)]
    angles = [360.0 * i / SEGMENTS for i in range(SEGMENTS)]
    ahead = [NOSE_Y, -4.55, -4.45, -4.35, DUCT_BACK_Y]
    aft = [DUCT_BACK_Y + 0.001, -4.1, -3.9, -3.7, -3.5, -3.3, -3.1, -2.9, -2.75, -2.6, -2.45, -2.31, -2.1, -1.8, -1.4, -1.0, -0.6, -0.2, 0.2, 0.6, 1.0, *stripe_ys, 2.9, 3.2, 3.5, 3.74, 3.95, 4.10]
    rings = [[tuple(_body_point(y, a, radiator=False)) for a in angles] for y in ahead]
    rings += [[tuple(_body_point(y, a)) for a in angles] for y in aft]
    skin = meshbuild.loft_rings("body", rings)

    def paint(centre: Vector, normal: Vector) -> Swatch:
        if normal.y < -0.9 and centre.y < -4.0:
            return MARKING_BLACK
        band = (centre.y - BODY_STRIPE_Y) / BODY_STRIPE_WIDTH
        if 0.0 <= band < len(STRIPES):
            return STRIPES[int(band)]
        _, _, middle = _along(FUSELAGE, centre.y)
        angle = math.degrees(math.atan2(centre.z - middle, abs(centre.x)))
        return RAF_DARK_GREEN if angle > SPLIT_DEGREES else RAF_MEDIUM_SEA_GREY

    kit.paint_by(skin, paint, smooth=40.0)

    _build_radiator(kit)
    _build_spinner(kit)
    _build_exhausts(kit)
    _build_canopy(kit)

    # Cowling and fuselage joints, following the skin.
    for y in (-4.50, -2.75, -1.95, -0.05):
        start = 0 if y > -2.3 else -15
        line = [_body_point(y, a) for a in range(start, 181 - start, 5)]
        kit.bar("frame_joint", line, SEAM, RAF_DARK_GREEN, segments=4)
    for side in (-1.0, 1.0):
        for degrees, y0, y1 in ((58, NOSE_Y + 0.02, -2.75), (22, NOSE_Y + 0.02, -1.95), (45, -0.05, 1.30), (10, -0.05, 1.30)):
            count = max(3, round((y1 - y0) / 0.15))
            line = [_body_point(y0 + (y1 - y0) * i / count, degrees if side > 0 else 180 - degrees) for i in range(count + 1)]
            kit.bar("body_seam", line, SEAM, RAF_DARK_GREEN, segments=4)
        # Cowling fasteners.
        spots = [_body_seat(y, degrees if side > 0 else 180 - degrees) for degrees in (52, 28) for y in (-4.42, -4.05, -3.68, -3.31, -2.94)]
        stud = lathe("stud", [(0.014, 0.0), (0.012, 0.005), (0.0, 0.006)], segments=10)
        kit.add(repeat(stud, spots, "cowl_studs"), RAF_DARK_GREEN, smooth=None)

    # The row of fishplates riveted round the joint where the tail breaks:
    # the Typhoon's best-known repair.
    plate = prism("fishplate", rounded_rect(0.17, 0.055, 0.025, steps=3), -0.004, 0.007)
    kit.add(repeat(plate, [_body_seat(2.24, a) for a in range(-80, 261, 20)], "fishplates"), MARKING_BLACK, smooth=30.0)

    # Whip aerial, and the recognition lamp behind it.
    at = _body_point(0.62, 90)
    kit.bar("aerial", [tuple(at), (0.0, at.y + 0.10, at.z + 0.46)], 0.009, MARKING_BLACK)
    kit.add(lathe("dorsal_lamp", [(0.045, 0.0), (0.040, 0.014), (0.0, 0.026)], segments=18), GLASS, at=_body_seat(0.30, 90))
    # Retractable step and the access panel beside it, to starboard.
    hatch = prism("radio_hatch", rounded_rect(0.42, 0.30, 0.03), -0.004, 0.005)
    kit.add(hatch, RAF_DARK_GREEN, at=_body_seat(0.42, 24))


def _build_radiator(kit: Kit) -> None:
    """The mouth of the duct: a rounded lip, and the matrix set back inside."""
    mouth_w, mouth_h, mouth_z = MOUTH
    angles = [2 * math.pi * i / 64 for i in range(64)]

    def oval(y: float, w: float, h: float, z: float) -> list[tuple[float, float, float]]:
        return [(math.cos(a) * w, y, z + math.sin(a) * h) for a in angles]

    w0, h0, z0 = _along(RADIATOR, DUCT_BACK_Y)
    w1, h1, z1 = _along(RADIATOR, -4.44)
    rings = [
        oval(DUCT_BACK_Y + 0.03, w0 + 0.002, h0 + 0.002, z0), oval(-4.34, *_along(RADIATOR, -4.34)), oval(-4.44, w1, h1, z1),
        oval(-4.485, w1 * 0.975, h1 * 0.975, z1), oval(-4.505, w1 * 0.94, h1 * 0.93, z1 + 0.005),
        oval(-4.505, mouth_w + 0.030, mouth_h + 0.024, mouth_z), oval(-4.490, mouth_w + 0.008, mouth_h + 0.007, mouth_z),
        oval(-4.46, mouth_w, mouth_h, mouth_z), oval(DUCT_BACK_Y, mouth_w * 1.02, mouth_h * 1.02, mouth_z),
    ]
    count = len(angles)
    verts = [p for ring in rings for p in ring]
    faces = [[r * count + i, r * count + (i + 1) % count, (r + 1) * count + (i + 1) % count, (r + 1) * count + i] for r in range(len(rings) - 1) for i in range(count)]
    lip = meshbuild.mesh_from_pydata("radiator_lip", verts, faces)
    # An open shell has no inside for the normals to be worked out from.
    outward = next(f for f in lip.data.polygons if abs(f.center.y + 4.39) < 0.06 and f.center.z < 1.1)
    if outward.normal.z > 0:
        lip.data.flip_normals()
    kit.add(lip, RAF_MEDIUM_SEA_GREY, smooth=50.0)

    # The oil cooler and carburettor intake make concentric rings in the
    # middle of the radiator matrix.
    at = Matrix.Translation((0, DUCT_BACK_Y - 0.004, mouth_z - 0.02))
    for outer, inner, depth in ((0.205, 0.188, 0.07), (0.115, 0.100, 0.11)):
        kit.add(lathe("cooler_ring", [(inner, 0.0), (outer, 0.0), (outer, -depth), (inner, -depth)], segments=40, axis="Y", closed=True), RAF_OCEAN_GREY, at=at)
    slats = meshbuild.box("slat", (0.008, 0.03, mouth_h * 2), (0, 0, 0))
    seats = []
    for i in range(-9, 10):
        x = i * 0.048
        if abs(x) > 0.215:
            height = math.sqrt(max(0.0, 1 - (x / mouth_w) ** 2))
            seats.append(Matrix.Translation((x, DUCT_BACK_Y - 0.02, mouth_z)) @ Matrix.Diagonal((1, 1, height * 0.98, 1)))
    kit.add(repeat(slats, seats, "radiator_slats"), TRACK_STEEL, smooth=None)
    for x in (-0.255, 0.255):
        kit.box("duct_strut", (0.012, 0.07, mouth_h * 1.62), (x, DUCT_BACK_Y - 0.035, mouth_z), RAF_OCEAN_GREY, bevel=0.004)
    kit.box("duct_strut", (0.030, 0.16, 0.16), (0, DUCT_BACK_Y - 0.08, mouth_z + 0.175), RAF_OCEAN_GREY, bevel=0.006)

    # The shutter at the back of the duct.
    for x in (-0.20, 0.0, 0.20):
        line = [_body_point(y, math.degrees(math.atan2(-1.0, x * 1.4))) for y in (-3.05, -2.90, -2.75, -2.60)]
        kit.bar("shutter_seam", line, SEAM, RAF_MEDIUM_SEA_GREY, segments=4)


def _build_spinner(kit: Kit) -> None:
    profile = [(0.0, SPINNER_TIP_Y), (0.055, -5.235), (0.115, -5.19), (0.20, -5.09), (0.275, -4.97), (0.335, -4.86), (0.378, -4.76), (0.402, -4.68), (0.408, -4.645), (0.0, -4.645)]
    # Turned about the thrust line, with a dark gap before the cowling.
    kit.add(lathe("spinner", profile, segments=56, axis="Y"), PROP_BLADE, at=Matrix.Translation((0, 0, THRUST_Z)), smooth=50.0)
    kit.add(lathe("spinner_gap", [(0.0, -4.66), (0.385, -4.66), (0.385, -4.60), (0.0, -4.60)], segments=48, axis="Y"), MARKING_BLACK, at=Matrix.Translation((0, 0, THRUST_Z - 0.02)))


def _build_exhausts(kit: Kit) -> None:
    """Six fishtailed stubs each side of the Sabre."""
    for side in (-1.0, 1.0):
        level = 3.0
        angle = level if side > 0 else 180 - level
        plate = [_body_point(y, angle + d) + Vector((side * 0.006, 0, 0)) for y, d in ((-4.24, 4), (-3.62, 4), (-3.02, 4), (-3.02, -4), (-3.62, -4), (-4.24, -4))]
        backing = meshbuild.mesh_from_pydata("exhaust_plate", plate, [[0, 1, 4, 5], [1, 2, 3, 4]])
        if backing.data.polygons[0].normal.x * side < 0:
            backing.data.flip_normals()
        kit.add(backing, MARKING_BLACK, smooth=None)
        for index in range(6):
            y = -4.10 + index * 0.196
            root = _body_point(y, angle)
            rings = []
            for out, aft, tall, wide in ((-0.05, -0.03, 0.050, 0.062), (0.045, 0.0, 0.050, 0.060), (0.095, 0.055, 0.056, 0.044), (0.115, 0.135, 0.060, 0.030)):
                centre = root + Vector((side * out, aft, 0))
                turn = min(max(out, 0.0) / 0.115, 1.0) * math.radians(65)
                # The section swings from facing outward to facing aft.
                wide_axis = Vector((-side * math.sin(turn), math.cos(turn), 0))
                rings.append([tuple(centre + wide_axis * math.cos(a) * wide + Vector((0, 0, math.sin(a) * tall))) for a in (2 * math.pi * i / 14 for i in range(14))])
            kit.add(meshbuild.loft_rings("exhaust", rings), EXHAUST_RUST, smooth=50.0)
            tip = rings[-1]
            middle = sum((Vector(p) for p in tip), Vector()) / len(tip)
            dark = [tuple(middle + (Vector(p) - middle) * 0.78 + Vector((side * 0.001, 0.003, 0))) for p in tip]
            bore = meshbuild.mesh_from_pydata("exhaust_bore", dark, [list(range(len(dark)))])
            if bore.data.polygons[0].normal.y < 0:
                bore.data.flip_normals()
            kit.add(bore, MARKING_BLACK, smooth=None)


def _build_canopy(kit: Kit) -> None:
    """A three-pane windscreen and the one-piece sliding hood."""
    # Windscreen: a flat armoured pane between two angled ones.
    low, high = -2.32, -1.88
    nose = [(0.155, low, 2.705), (0.340, high, 2.66), (0.300, high, 2.905), (0.175, high, 3.045)]
    verts = [*nose, *[(-x, y, z) for x, y, z in nose]]
    faces = [[0, 4, 7, 3], [0, 3, 2, 1], [4, 5, 6, 7], [1, 2, 3, 7, 6, 5], [0, 1, 5, 4]]
    kit.add(meshbuild.mesh_from_pydata("windscreen", verts, faces), GLASS, smooth=None)
    for a, b in ((nose[0], nose[3]), (nose[3], nose[2]), (nose[2], nose[1]), (nose[0], nose[1])):
        kit.both(_bar(a, b, 0.016), RAF_DARK_GREEN, smooth=60.0)
    kit.bar("screen_top", [(-0.175, high, 3.045), (0.175, high, 3.045)], 0.016, RAF_DARK_GREEN)
    kit.bar("screen_foot", [(-0.155, low, 2.705), (0.155, low, 2.705)], 0.018, RAF_DARK_GREEN)

    hood = (
        (high, 0.330, 0.385, 2.665), (-1.60, 0.345, 0.405, 2.665), (-1.30, 0.335, 0.385, 2.66), (-0.95, 0.285, 0.310, 2.65),
        (-0.68, 0.205, 0.205, 2.64), (-0.46, 0.060, 0.085, 2.64),
    )
    ys = [high + (hood[-1][0] - high) * i / 22 for i in range(23)]
    stations = [(y, *_along(hood, y)) for y in ys]
    kit.add(meshbuild.loft_ellipse("hood", stations, segments=48), GLASS, smooth=60.0)
    # Its front arch, and the frame along its sill.
    arch = [(math.cos(a) * 0.336, high + 0.012, 2.665 + math.sin(a) * 0.391) for a in (math.pi * i / 24 for i in range(25))]
    kit.bar("hood_arch", arch, 0.018, RAF_DARK_GREEN)
    sill = []
    for y in ys[:-1]:
        w, h, z = _along(hood, y)
        # Where the hood meets the spine.
        for step in range(60):
            a = math.pi / 2 * step / 60
            x, top = math.cos(a) * w, z + math.sin(a) * h
            fw, fh, fz = _along(FUSELAGE, y)
            if x >= fw or top > fz + fh * math.sqrt(1 - (x / fw) ** 2):
                sill.append((x, y, top + 0.004))
                break
    kit.both(_path(sill, 0.017), RAF_DARK_GREEN, smooth=60.0)
    # The rail the hood slides back along.
    kit.bar("hood_rail", [tuple(_body_point(y, 90) + Vector((0, 0, 0.004))) for y in (-0.42, -0.2, 0.05, 0.28)], 0.010, RAF_DARK_GREEN)


def _bar(a: Sequence[float], b: Sequence[float], radius: float) -> bpy.types.Object:
    return meshbuild.rod("frame", tuple(a), tuple(b), radius, segments=8)


def _path(points: Sequence[Sequence[float]], radius: float) -> bpy.types.Object:
    return tube("frame", points, radius, segments=8)


# --- flying surfaces --------------------------------------------------------


def _loft_surface(name: str, xs: Sequence[float], edges, heights, count: int) -> bpy.types.Object:
    """A port surface: an aerofoil section at every span station in ``xs``."""
    section = aerofoil(count)
    rings = []
    for x in xs:
        front, back = edges(x)
        middle, thickness = heights(x)
        ring = [(x, front + (back - front) * f, middle + h * thickness) for f, h in section]
        ring += [(x, front + (back - front) * f, middle - h * thickness) for f, h in reversed(section[1:-1])]
        rings.append(ring)
    return meshbuild.loft_rings(name, rings)


def _mirrored(kit: Kit, build, paint, smooth: float) -> None:
    """Build a port surface and its starboard twin, each painted by face."""
    port = build()
    twin = meshbuild.mirror_x(port, f"{port.name}_r")
    for obj in (port, twin):
        kit.paint_by(obj, paint, smooth=smooth)


def _build_wing(kit: Kit) -> None:
    stripes = [WING_STRIPE_X + WING_STRIPE_WIDTH * i for i in range(len(STRIPES) + 1)]
    tip = [WING_ROUND_X + (WING_HALF_SPAN - WING_ROUND_X) * math.sin(math.pi / 2 * i / 14) for i in range(15)]
    xs = [0.0, 0.45, 0.55, 0.65, 0.80, 1.2, 1.7, 2.32, 2.6, *stripes, 4.05, 4.40, 4.9, 5.3, *tip]

    def paint(centre: Vector, normal: Vector) -> Swatch:
        span = abs(centre.x)
        front, back = _wing_edges(span)
        ahead = (centre.y - front) / (back - front)
        if ahead < 0.045 and 4.05 < span < 4.40:
            return GLASS          # the landing lamp's window in the leading edge
        return _skin(centre.z > _front_view(span)[0], centre.x)

    _mirrored(kit, lambda: _loft_surface("wing", sorted(set(xs)), _wing_edges, _front_view, 22), paint, 38.0)

    green, grey = RAF_DARK_GREEN, RAF_MEDIUM_SEA_GREY
    # Control surfaces: a dark gap at the hinge and at each end.
    trailing = lambda x: _wing_edges(x)[1] - 0.004  # noqa: E731
    aileron = [(3.71, trailing(3.71)), (3.71, -1.98), (5.92, -2.21), (5.92, trailing(5.92))]
    for upper in (True, False):
        _wing_line(kit, aileron, upper, MARKING_BLACK, radius=0.007)
    _wing_line(kit, [(0.56, -1.40), (3.71, -1.98)], False, MARKING_BLACK, radius=0.007)
    # Skin joints on top: the crank, the gun bay, and the outer panels.
    for line in (
        [(2.37, -3.46), (2.37, trailing(2.37))],
        [(4.01 + 0.52, -3.32), (4.01 + 0.52, -2.09)],
        [(5.70, -3.20), (5.70, -2.20)],
        [(1.12, -3.52), (1.12, trailing(1.12))],
        [(0.60, -3.20), (2.37, -3.16)],
        [(4.53, -2.62), (5.70, -2.62)],
    ):
        _wing_line(kit, line, True, green)
    # Undercarriage doors and joints underneath.
    door = [(2.30, -3.02), (1.55, -3.08), (0.80, -3.00), (0.62, -2.62), (0.62, -2.10), (1.25, -2.08), (1.50, -2.45), (2.30, -2.66), (2.30, -3.02)]
    _wing_line(kit, door, False, grey, radius=0.006)
    _wing_line(kit, [(2.37, -3.42), (2.37, -1.80)], False, grey)
    _wing_line(kit, [(5.70, -3.20), (5.70, -2.25)], False, grey)

    # Oval access covers over the gun bays, among the wingtips and below.
    for x, y, w, l, upper in ((5.05, -1.98 - 0.42, 0.17, 0.12, False), (4.75, -2.62, 0.16, 0.12, False), (2.10, -2.72, 0.18, 0.18, True)):
        for side in (-1.0, 1.0):
            cover = prism("wing_cover", rounded_rect(w, l, min(w, l) / 2.01, steps=5), -0.004, 0.005)
            kit.add(cover, _skin(upper, x), at=_wing_seat(side * x, y, upper))
    # Cartridge chutes under each gun.
    for x in CANNON_X:
        for side in (-1.0, 1.0):
            for y, length in ((-2.66, 0.24), (-2.42, 0.10)):
                slot = meshbuild.box("chute", (0.075, length, 0.010), (0, 0, 0.0))
                kit.add(slot, MARKING_BLACK, at=_wing_seat(side * x, y, False), smooth=None)

    for side in (-1.0, 1.0):
        lamp = Vector((side * 6.12, _wing_edges(6.12)[0] + 0.03, _front_view(6.12)[0]))
        kit.add(lathe("wingtip_lamp", [(0.0, -0.05), (0.018, -0.03), (0.024, 0.0), (0.018, 0.05), (0.0, 0.08)], segments=14, axis="Y"), GLASS, at=Matrix.Translation(lamp))
        kit.box("trim_tab", (0.34, 0.09, 0.010), (side * 4.78, trailing(4.78) + 0.015, _front_view(4.78)[0]), RAF_DARK_GREEN, bevel=0.002)

    _build_roundels(kit)
    _build_cannon(kit)
    _build_rockets(kit)


def _build_roundels(kit: Kit) -> None:
    """RAF type B-style roundels, laid onto the curve of the wing."""
    x0 = ROUNDEL_X
    front, back = _wing_edges(x0)
    y0 = (front + back) / 2
    for side in (-1.0, 1.0):
        for outer, inner, swatch in ((1.0, 0.66, MARKING_BLUE), (0.66, 0.36, MARKING_WHITE), (0.36, 0.0, MARKING_RED)):
            radii = [inner + (outer - inner) * i / 3 for i in range(4)]
            verts, faces, count = [], [], 48
            for r in radii:
                for i in range(count):
                    a = 2 * math.pi * i / count
                    x, y = side * (x0 + math.cos(a) * r * ROUNDEL_RADIUS), y0 + math.sin(a) * r * ROUNDEL_RADIUS
                    point = _wing_point(x, y, True)
                    verts.append((x, y, point.z + 0.007))
            for ring in range(3):
                for i in range(count):
                    face = [ring * count + i, ring * count + (i + 1) % count, (ring + 1) * count + (i + 1) % count, (ring + 1) * count + i]
                    faces.append(face)
            disc = meshbuild.mesh_from_pydata("roundel", verts, faces)
            if sum(f.normal.z for f in disc.data.polygons) < 0:
                disc.data.flip_normals()
            kit.add(disc, swatch, smooth=40.0)


def _build_cannon(kit: Kit) -> None:
    """Four 20 mm Hispanos in their long fairings."""
    for x in CANNON_X:
        root = _wing_edges(x)[0]
        z = _front_view(x)[0]
        fairing = [(0.0, root + 0.22), (0.098, root + 0.16), (0.092, root - 0.02), (0.078, root - 0.38), (0.070, root - 0.385), (0.060, root - 0.62), (0.046, root - 0.92), (0.034, root - 0.925), (0.034, root - 1.02), (0.020, root - 1.02), (0.020, root - 0.95), (0.0, root - 0.95)]
        for side in (-1.0, 1.0):
            at = Matrix.Translation((side * x, 0, z))
            kit.add(lathe("cannon", fairing, segments=28, axis="Y"), _skin(True, 0.0), at=at, smooth=35.0)
            kit.add(lathe("muzzle", [(0.021, root - 0.965), (0.036, root - 0.965), (0.036, root - 1.024), (0.021, root - 1.024)], segments=20, axis="Y", closed=True), GUN_STEEL, at=at)
            kit.add(lathe("cannon_collar", [(0.09, root - 0.05), (0.112, root - 0.01), (0.112, root + 0.05), (0.09, root + 0.08)], segments=28, axis="Y", closed=True), _skin(True, 0.0), at=at)


def _build_rockets(kit: Kit) -> None:
    """RP-3s: a 60 lb head on a thin motor tube, with four square fins."""
    for x in ROCKET_X:
        front = _wing_edges(x)[0]
        for side in (-1.0, 1.0):
            under = min(_wing_point(x, front + d, False).z for d in (0.5, 0.9, 1.3))
            rail_z = under - 0.085
            z = rail_z - 0.125
            kit.box("rail", (0.050, 1.86, 0.075), (side * x, front + 0.86, rail_z), RAF_MEDIUM_SEA_GREY, bevel=0.010)
            for y in (0.42, 1.30):
                top = _wing_point(x, front + y, False).z + 0.03
                kit.box("pylon", (0.034, 0.20, top - rail_z), (side * x, front + y, (top + rail_z) / 2), RAF_MEDIUM_SEA_GREY, bevel=0.006)
            at = Matrix.Translation((side * x, front, z))
            head = [(0.0, -0.10), (0.030, -0.085), (0.058, -0.045), (0.076, 0.02), (0.078, 0.10), (0.078, 0.27), (0.062, 0.33), (0.046, 0.36), (0.0, 0.36)]
            kit.add(lathe("warhead", head, segments=22, axis="Y"), MARKING_BLACK, at=at, smooth=45.0)
            motor = [(0.0, 0.35), (0.042, 0.35), (0.042, 1.70), (0.034, 1.72), (0.022, 1.72), (0.0, 1.66)]
            kit.add(lathe("motor", motor, segments=18, axis="Y"), RAF_OCEAN_GREY, at=at)
            fin = meshbuild.box("fin", (0.005, 0.20, 0.105), (0, 1.58, 0.088))
            kit.add(repeat(fin, [Matrix.Rotation(math.radians(45 + 90 * i), 4, "Y") for i in range(4)], "rocket_fins"), RAF_OCEAN_GREY, at=at, smooth=None)
            for y in (0.44, 1.30):
                kit.box("saddle", (0.036, 0.045, 0.085), (side * x, front + y, (rail_z + z) / 2), TRACK_STEEL, bevel=0.004)


def _build_tail(kit: Kit) -> None:
    # Tailplane.
    tip = [TAIL_ROUND_X + (TAIL_HALF_SPAN - TAIL_ROUND_X) * math.sin(math.pi / 2 * i / 12) for i in range(13)]

    def edges(x: float) -> tuple[float, float]:
        return _chord(x, TAIL_LEADING, TAIL_TRAILING, TAIL_ROUND_X, TAIL_HALF_SPAN)

    def heights(x: float) -> tuple[float, float]:
        front, back = edges(x)
        return TAIL_Z, max((back - front) * 0.125, 0.018)

    def paint(centre: Vector, normal: Vector) -> Swatch:
        return RAF_DARK_GREEN if centre.z > TAIL_Z else RAF_MEDIUM_SEA_GREY

    _mirrored(kit, lambda: _loft_surface("tailplane", [0.0, 0.4, 0.8, 1.2, *tip], edges, heights, 16), paint, 38.0)

    def tail_point(x: float, y: float, sign: float) -> tuple[float, float, float]:
        front, back = edges(x)
        fraction = min(max((y - front) / (back - front), 0.0), 1.0)
        return (x, y, TAIL_Z + sign * _section_height(fraction) * heights(x)[1])

    for sign, colour in ((1.0, RAF_DARK_GREEN), (-1.0, RAF_MEDIUM_SEA_GREY)):
        gap = [(0.24, 3.66), (0.24, 3.17), (1.59, 3.17), (1.59, 3.20), (1.98, 3.21)]
        path = []
        for (x0, y0), (x1, y1) in pairwise(gap):
            steps = max(1, round(math.hypot(x1 - x0, y1 - y0) / 0.10))
            path += [tail_point(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps, sign) for i in range(steps)]
        path.append(tail_point(*gap[-1], sign))
        kit.both(_path(path, 0.006), MARKING_BLACK, smooth=60.0)
        kit.both(_path([tail_point(1.58, y, sign) for y in (2.50, 2.65, 2.80, 3.00, 3.16)], SEAM), colour, smooth=60.0)

    # Fin and rudder in one skin, an aerofoil at every height.
    front_edge = ((1.545, 3.92), (1.60, 3.72), (1.68, 3.58), (1.95, 3.30), (2.20, 3.05), (2.45, 2.80), (2.80, 2.955), (3.05, 3.08), (3.24, 3.20), (3.40, 3.345), (3.52, 3.50), (3.60, 3.67), (3.645, 3.86))
    back_edge = ((1.545, 3.96), (1.60, 4.25), (1.72, 4.345), (1.90, 4.42), (2.20, 4.468), (2.50, TAIL_Y), (2.80, 4.470), (3.10, 4.440), (3.30, 4.385), (3.47, 4.30), (3.57, 4.18), (3.625, 4.04), (3.645, 3.90))
    zs = sorted({z for z, _ in front_edge} | {z for z, _ in back_edge} | {1.545 + 2.10 * (1 - math.cos(math.pi * i / 36)) / 2 for i in range(37)})
    section = aerofoil(16)

    def fin_edges(z: float) -> tuple[float, float]:
        return _along(front_edge, z)[0], _along(back_edge, z)[0]

    def fin_thickness(z: float) -> float:
        front, back = fin_edges(z)
        return min((back - front) * 0.105, 0.150)

    rings = []
    for z in zs:
        front, back = fin_edges(z)
        t = fin_thickness(z)
        ring = [(h * t, front + (back - front) * f, z) for f, h in section]
        rings.append(ring + [(-h * t, front + (back - front) * f, z) for f, h in reversed(section[1:-1])])
    kit.add(meshbuild.loft_rings("fin", rings), RAF_DARK_GREEN, smooth=40.0)

    def fin_point(y: float, z: float) -> tuple[float, float, float]:
        front, back = fin_edges(z)
        fraction = min(max((y - front) / (back - front), 0.0), 1.0)
        return (_section_height(fraction) * fin_thickness(z), y, z)

    hinge = 3.97
    kit.both(_path([fin_point(hinge, z) for z in (1.62, 1.8, 2.0, 2.3, 2.6, 2.9, 3.2, 3.4, 3.55, 3.62)], 0.006), MARKING_BLACK, smooth=60.0)
    # The rudder's ribs show faintly through its fabric.
    for z in (1.80, 2.00, 2.20, 2.42, 2.64, 2.86, 3.08, 3.28, 3.44):
        back = fin_edges(z)[1] - 0.03
        kit.both(_path([fin_point(hinge + 0.02 + (back - hinge - 0.02) * i / 3, z) for i in range(4)], 0.0045), RAF_DARK_GREEN, smooth=60.0)
    kit.add(lathe("tail_lamp", [(0.0, -0.02), (0.016, 0.0), (0.012, 0.02), (0.0, 0.028)], segments=12, axis="Y"), GLASS, at=Matrix.Translation((0, TAIL_Y, 2.48)))
    # Tailwheel doors, closed.
    kit.bar("tailwheel_seam", [tuple(_body_point(y, 270) + Vector((0, 0, -0.001))) for y in (2.95, 3.15, 3.35, 3.55)], 0.005, RAF_MEDIUM_SEA_GREY, segments=5)


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Typhoon as one rigid group: nothing on it moves alone."""
    kit = Kit("typhoon")
    _build_body(kit)
    _build_wing(kit)
    _build_tail(kit)
    return assembly.single(kit.parts)
