"""Link-by-link tracks, shared by the tracked vehicles.

A track is a path round the wheels, a seat for each link along it, and one
link repeated at every seat. The path and seats are the same problem for every
vehicle; the links are not, so only the Sherman's chevron link lives here and
each German link is with its vehicle.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import bpy
from mathutils import Matrix, Vector

from . import meshbuild


def _convex_hull(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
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
