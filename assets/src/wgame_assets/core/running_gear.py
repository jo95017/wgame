"""Tracks, bogies and road wheels, shared by the Sherman and the Panzer IV.

Both tanks need the same thing structurally even though the details differ,
so the shape of a track run is described by parameters here rather than
written out twice.

One decision is worth explaining, because the geometry looks wrong next to a
photograph. A real track run is a loop with daylight through it above and
below the road wheels. Here it is a **solid** side profile with the wheels
applied to its outer face. At the display size this project targets, the gaps
in a real track run are well under a pixel, so modelling them buys nothing
and costs both triangles and a great deal of fiddly geometry. Putting the
bogies proud of the outer face instead reproduces what the eye actually picks
up from a three-quarter view, which is a row of round shadows along the side.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import bpy
from mathutils import Matrix, Vector

from . import meshbuild
from .meshbuild import Profile


def track_profile(
    *,
    front_y: float,
    rear_y: float,
    top_z: float,
    nose_radius: float = 0.40,
    ground_inset: float = 0.30,
) -> Profile:
    """The side outline of a track run, with its bottom run on ``z = 0``.

    Args:
        front_y: forward-most extent. Negative, since the build frame faces
            ``-Y``.
        rear_y: rearward-most extent.
        top_z: height of the top run.
        nose_radius: how high up the idler and sprocket the sloped front and
            rear faces begin. Larger values give the rounded, rolled-up look
            of a Sherman; smaller ones the blunter Panzer IV nose.
        ground_inset: how far in from the extremes the flat ground contact
            patch starts.

    Returns:
        A closed ``(y, z)`` profile ready for :func:`meshbuild.extrude_profile`.
    """
    if front_y >= rear_y:
        raise ValueError(f"front_y ({front_y}) must be less than rear_y ({rear_y})")

    shoulder = nose_radius * 0.55
    return [
        (front_y, nose_radius),
        (front_y + shoulder, top_z * 0.86),
        (front_y + shoulder * 2.4, top_z),
        (rear_y - shoulder * 2.4, top_z),
        (rear_y - shoulder, top_z * 0.84),
        (rear_y, nose_radius * 0.92),
        (rear_y - ground_inset * 0.45, ground_inset * 0.42),
        (rear_y - ground_inset, 0.0),
        (front_y + ground_inset, 0.0),
        (front_y + ground_inset * 0.45, ground_inset * 0.42),
    ]


def rounded_track_profile(
    *,
    front_y: float,
    rear_y: float,
    top_z: float,
    front_radius: float,
    rear_radius: float,
    ground_front_y: float,
    ground_rear_y: float,
    segments: int = 16,
) -> Profile:
    """The side outline of a track run wrapped round a sprocket and an idler.

    A tank's track is squared off by its sloped runs; a half-track's is not.
    Its ends wrap round a large sprocket and idler clear of the ground, so the
    run reads as round-ended. The outline is the convex hull of those two
    wheels and the flat ground contact patch between ``ground_front_y`` and
    ``ground_rear_y``, both wheels touching the top run at ``top_z``.

    Raises:
        ValueError: if the ends are out of order, a radius will not fit under
            the top run, or the ground patch is not inside the run.
    """
    if front_y >= rear_y:
        raise ValueError(f"front_y ({front_y}) must be less than rear_y ({rear_y})")
    for radius in (front_radius, rear_radius):
        if not 0.0 < radius <= top_z / 2.0:
            raise ValueError(f"radius {radius} must be positive and at most half of top_z ({top_z})")
    if not front_y < ground_front_y < ground_rear_y < rear_y:
        raise ValueError("the ground patch must lie inside the run, front to rear")

    points: list[tuple[float, float]] = [(ground_front_y, 0.0), (ground_rear_y, 0.0)]
    for centre_y, radius in ((front_y + front_radius, front_radius), (rear_y - rear_radius, rear_radius)):
        centre_z = top_z - radius
        for step in range(segments):
            angle = 2.0 * math.pi * step / segments
            points.append((centre_y + radius * math.cos(angle), centre_z + radius * math.sin(angle)))
    return _convex_hull(points)


def _convex_hull(points: Sequence[tuple[float, float]]) -> Profile:
    """The convex hull of 2D points, anticlockwise, by Andrew's monotone chain."""
    ordered = sorted(set(points))

    def cross(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def half(sequence) -> list[tuple[float, float]]:
        chain: list[tuple[float, float]] = []
        for point in sequence:
            while len(chain) >= 2 and cross(chain[-2], chain[-1], point) <= 1e-12:
                chain.pop()
            chain.append(point)
        return chain

    lower, upper = half(ordered), half(reversed(ordered))
    return lower[:-1] + upper[:-1]


def track_pair(
    name: str,
    profile: Profile,
    *,
    width: float,
    x_center: float,
) -> list[bpy.types.Object]:
    """The left and right track runs, mirrored about the centre line.

    ``+X`` is the vehicle's left in the build frame, so the run built at
    ``+x_center`` is the left one.
    """
    left = meshbuild.extrude_profile(f"{name}_l", profile, width, x_center=x_center)
    right = meshbuild.extrude_profile(f"{name}_r", profile, width, x_center=-x_center)
    return [left, right]


def bogie_row(
    name: str,
    *,
    y_positions: Sequence[float],
    x_face: float,
    wheel_radius: float,
    wheel_width: float = 0.07,
    z: float | None = None,
    segments: int = 12,
) -> list[bpy.types.Object]:
    """A row of road wheels on both outer track faces.

    Args:
        y_positions: wheel centres along the vehicle's length.
        x_face: the outer face of the track. Wheels straddle it so they read
            as proud of the track rather than buried in it.
        z: wheel centre height. Defaults to ``wheel_radius``, putting the
            wheels on the ground.
        segments: sides per wheel. Twelve is plenty once the wheels are
            smooth shaded; the brief's "not low-poly" requirement is met by
            shading, not by subdivision.
    """
    height = wheel_radius if z is None else z
    wheels: list[bpy.types.Object] = []
    for index, y in enumerate(y_positions):
        for side, sign in (("l", 1.0), ("r", -1.0)):
            wheels.append(
                meshbuild.cylinder(
                    f"{name}_{side}{index}",
                    wheel_radius,
                    wheel_width,
                    center=(sign * x_face, y, height),
                    axis="X",
                    segments=segments,
                )
            )
    return wheels


def bogie_housings(
    name: str,
    *,
    y_positions: Sequence[float],
    x_center: float,
    size: tuple[float, float, float],
    z: float,
) -> list[bpy.types.Object]:
    """Suspension housings between the wheels, as simple blocks.

    These do very little at distance and a lot at the top of the supported
    zoom range, where a bare track run otherwise reads as a moulded rubber
    band.
    """
    blocks: list[bpy.types.Object] = []
    for index, y in enumerate(y_positions):
        for side, sign in (("l", 1.0), ("r", -1.0)):
            blocks.append(
                meshbuild.box(f"{name}_{side}{index}", size, (sign * x_center, y, z))
            )
    return blocks


# --- link by link ------------------------------------------------------------


def track_path(
    wheels: Sequence[tuple[float, float, float]],
    *,
    rollers: Sequence[tuple[float, float]] = (),
    sag: float = 0.015,
) -> list[tuple[float, float]]:
    """The closed centre line of a track, as ``(y, z)`` points.

    Args:
        wheels: ``(y, z, radius)`` circles the track wraps: sprocket, idler,
            first and last road wheels. Radii include half the track.
        rollers: ``(y, z)`` of the track centre line above each return
            roller, front to rear. The top run hangs between them.
        sag: how far the top run droops between supports.

    Raises:
        ValueError: with fewer than two wheels.
    """
    if len(wheels) < 2:
        raise ValueError("a track needs at least two wheels to wrap")
    circles = [
        (y + r * math.cos(a), z + r * math.sin(a))
        for y, z, r in wheels
        for a in (2.0 * math.pi * step / 48 for step in range(48))
    ]
    hull = _convex_hull(circles)
    if not rollers:
        return hull

    # The hull's one long high edge is the top run. Replace it with a line
    # through the rollers that droops between them.
    count = len(hull)
    edge = max(
        range(count),
        key=lambda i: hull[i][0] - hull[(i + 1) % count][0] if hull[i][1] > 0.6 else -1.0,
    )
    rear, front = hull[edge], hull[(edge + 1) % count]
    supports = [rear, *sorted(rollers, reverse=True), front]
    top: list[tuple[float, float]] = []
    for (y0, z0), (y1, z1) in zip(supports, supports[1:]):
        for step in range(8):
            t = step / 8
            top.append((y0 + (y1 - y0) * t, z0 + (z1 - z0) * t - sag * math.sin(math.pi * t)))
    ordered = [hull[(edge + 1 + i) % count] for i in range(count)]
    return [*ordered[:-1], *top]


def link_seats(path: Sequence[tuple[float, float]], x: float, pitch: float) -> list[Matrix]:
    """A placement for every link round a closed track path.

    Each link has local X across the track, local Y along it and local Z
    outward, away from the wheels. The pitch is stretched slightly so a whole
    number of links closes the loop.

    Raises:
        ValueError: if the pitch is not positive or the loop is too short.
    """
    if pitch <= 0.0:
        raise ValueError(f"track pitch must be positive, got {pitch}")
    points = [Vector((0.0, y, z)) for y, z in path]
    points.append(points[0])
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + (b - a).length)
    total = lengths[-1]
    count = round(total / pitch)
    if count < 3:
        raise ValueError("the track path is too short for its pitch")

    def at(distance: float) -> Vector:
        distance %= total
        for index in range(len(points) - 1):
            if distance <= lengths[index + 1]:
                span = lengths[index + 1] - lengths[index]
                if span < 1e-9:
                    continue
                return points[index].lerp(points[index + 1], (distance - lengths[index]) / span)
        return points[0].copy()

    seats = []
    for index in range(count):
        # Chord from pin to pin, so neighbouring links meet at their pins.
        start, end = at(total * index / count), at(total * (index + 1) / count)
        along = (end - start).normalized()
        across = Vector((1.0, 0.0, 0.0))
        # The path runs anticlockwise in (y, z), so outward is to its right.
        outward = across.cross(along) * -1.0
        basis = Matrix((-across, along, outward)).transposed().to_4x4()
        middle = (start + end) / 2.0
        seats.append(Matrix.Translation((x, middle.y, middle.z)) @ basis)
    return seats


def chevron_link(name: str, *, width: float, pitch: float, horns: bool = True) -> bpy.types.Object:
    """One link of the Sherman's steel chevron track (T54E1 pattern).

    A flat shoe with a raised chevron bar, two pins, and an end connector
    with a guide horn at each side. Centred on the pin line.
    """
    half = width / 2.0
    parts = [meshbuild.box("shoe", (width, pitch * 0.80, 0.046), (0.0, 0.0, -0.004))]

    crest, depth = pitch * 0.30, pitch * 0.22
    chevron = [
        (-half, crest), (-half * 0.55, crest * 0.75), (0.0, -crest), (half * 0.55, crest * 0.75), (half, crest),
        (half, crest - depth), (half * 0.45, crest * 0.75 - depth), (0.0, -crest - depth),
        (-half * 0.45, crest * 0.75 - depth), (-half, crest - depth),
    ]
    top = [(x, y, 0.055) for x, y in chevron]
    foot = [(x, y, 0.015) for x, y in chevron]
    quads = [[0, 1, 8, 9], [1, 2, 7, 8], [2, 3, 6, 7], [3, 4, 5, 6]]
    sides = [[i, (i + 1) % 10, (i + 1) % 10 + 10, i + 10] for i in range(10)]
    parts.append(meshbuild.mesh_from_pydata("chevron", [*top, *foot], [*quads, *sides]))

    for end in (-0.5, 0.5):
        parts.append(meshbuild.cylinder("pin", 0.015, width + 0.05, center=(0.0, end * pitch * 0.72, -0.004), segments=6))
    for side in (-1.0, 1.0):
        x = side * (half + 0.022)
        parts.append(meshbuild.box("connector", (0.036, pitch * 0.62, 0.05), (x, pitch / 2.0, -0.004)))
        if horns:
            parts.append(meshbuild.loft_rings("horn", [
                [(x - 0.018, pitch / 2.0 - 0.042, -0.025), (x + 0.018, pitch / 2.0 - 0.042, -0.025),
                 (x + 0.018, pitch / 2.0 + 0.042, -0.025), (x - 0.018, pitch / 2.0 + 0.042, -0.025)],
                [(x - 0.010, pitch / 2.0 - 0.022, -0.105), (x + 0.010, pitch / 2.0 - 0.022, -0.105),
                 (x + 0.010, pitch / 2.0 + 0.022, -0.105), (x - 0.010, pitch / 2.0 + 0.022, -0.105)],
            ]))
    return meshbuild.join(parts, name)
