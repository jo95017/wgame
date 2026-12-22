"""National recognition markings, built as flat geometry rather than textures.

Allied stars, Balkenkreuze and RAF roundels existed because a gunner had to
identify a vehicle in a second from a long way away. That is exactly our
problem, so the markings are not decoration here: they are the single most
efficient piece of readability in the asset set, and they are sized
accordingly.

They are **deliberately oversized**, by roughly a quarter over the historical
proportion. A correctly scaled star on a Sherman's engine deck is about half
a metre across, which at the target display size is three or four pixels and
mostly disappears into the deck colour. Enlarging it costs nothing at
distance, is barely noticeable close up, and is the difference between
"a dark rectangle" and "one of ours".

Everything here is a flat triangle fan laid on a horizontal surface, lifted
clear of it by :data:`DECAL_LIFT`. That restricts markings to the top
surfaces, which is not a limitation worth fixing: the game camera looks down,
so the top surfaces are the ones that get seen.
"""

from __future__ import annotations

import math
import random

from . import meshbuild

# How far a marking floats above the surface it sits on. Large enough to beat
# depth buffer precision at the ranges this game draws at, small enough that
# the marking never reads as a separate object hovering over the hull.
DECAL_LIFT = 0.012

# A regular five-pointed star has this ratio between its inner and outer
# radius. Deriving it rather than hardcoding 0.38 keeps the star a real
# pentagram instead of a starfish.
_STAR_INNER_RATIO = math.cos(math.radians(72.0)) / math.cos(math.radians(36.0))


def flat_shape(
    name: str,
    outline: list[tuple[float, float]],
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
) -> "meshbuild.bpy.types.Object":
    """Build a horizontal polygon from an ordered ``(x, y)`` outline.

    The polygon is built as a triangle fan from its centroid rather than as a
    single n-gon. Concave outlines like a star or a cross are exactly the case
    where n-gon triangulation is least predictable, and a fan is both cheaper
    to reason about and guaranteed correct for the star-shaped outlines used
    here, all of which are visible from their centroid.

    Raises:
        ValueError: if the outline has fewer than three points.
    """
    if len(outline) < 3:
        raise ValueError(f"{name}: an outline needs at least 3 points, got {len(outline)}")

    cx, cy = center
    verts = [(cx, cy, z)] + [(cx + x, cy + y, z) for x, y in outline]
    faces = [[0, i + 1, ((i + 1) % len(outline)) + 1] for i in range(len(outline))]
    return meshbuild.mesh_from_pydata(name, verts, faces)


def _sloped_projector(
    slope_start: tuple[float, float],
    slope_end: tuple[float, float],
    lift: float,
):
    """Return a function mapping ``(x, y)`` onto a surface sloping along ``Y``.

    Shared by every sloped marking so they all sit on exactly the same plane
    and at exactly the same height above it.

    Raises:
        ValueError: if the slope has no extent along ``Y``.
    """
    run_y = slope_end[0] - slope_start[0]
    run_z = slope_end[1] - slope_start[1]
    if abs(run_y) < 1e-9:
        raise ValueError("the slope must have some extent along Y")

    gradient = run_z / run_y
    length = math.hypot(run_y, run_z)
    normal = (-run_z / length, run_y / length)

    def project(x: float, y: float) -> tuple[float, float, float]:
        z = slope_start[1] + (y - slope_start[0]) * gradient
        return (x, y + normal[0] * lift, z + normal[1] * lift)

    return project


def ring_on_slope(
    name: str,
    outer_radius: float,
    inner_radius: float,
    *,
    center: tuple[float, float],
    slope_start: tuple[float, float],
    slope_end: tuple[float, float],
    segments: int = 24,
    lift: float = DECAL_LIFT,
) -> "meshbuild.bpy.types.Object":
    """An annulus lying on a surface that slopes along ``Y``.

    Built as a quad strip between two circles rather than as a filled disc.
    That distinction is the whole point of the marking: the Allied
    recognition symbol is a white star inside a white *ring*, with the
    vehicle's own colour showing between the two. Filling the circle instead
    produces a plain white disc and swallows the star completely.

    Raises:
        ValueError: if the radii are not a sensible pair.
    """
    if not 0.0 < inner_radius < outer_radius:
        raise ValueError(
            f"{name}: need 0 < inner ({inner_radius}) < outer ({outer_radius})"
        )

    project = _sloped_projector(slope_start, slope_end, lift)
    cx, cy = center

    verts: list[tuple[float, float, float]] = []
    for radius in (outer_radius, inner_radius):
        for index in range(segments):
            angle = 2.0 * math.pi * index / segments
            verts.append(
                project(cx + math.cos(angle) * radius, cy + math.sin(angle) * radius)
            )

    faces = [
        [index, (index + 1) % segments,
         (index + 1) % segments + segments, index + segments]
        for index in range(segments)
    ]
    return meshbuild.mesh_from_pydata(name, verts, faces)


def shape_on_slope(
    name: str,
    outline: list[tuple[float, float]],
    *,
    center: tuple[float, float],
    slope_start: tuple[float, float],
    slope_end: tuple[float, float],
    lift: float = DECAL_LIFT,
) -> "meshbuild.bpy.types.Object":
    """Lay a polygon on a surface that slopes along ``Y``.

    :func:`flat_shape` only works on horizontal planes, which was fine while
    every deck was flat. A Sherman's engine deck slopes down toward the tail,
    and a horizontal marking laid on it either floats off the back or sinks
    into the front.

    Each outline point takes its height from its own ``y``, interpolated
    along the slope, and the polygon is lifted along the surface normal
    rather than straight up, so it stands the same distance proud everywhere.

    The result is very slightly foreshortened along ``Y``, because it is
    projected onto the slope rather than drawn in the slope's own plane.
    That is under two percent at the angles involved, and it is also what a
    stencil sprayed on a sloping plate looks like from above.

    Args:
        slope_start: ``(y, z)`` at the forward, higher end of the surface.
        slope_end: ``(y, z)`` at the rearward, lower end.

    Raises:
        ValueError: if the slope has no extent along ``Y``, or the outline
            has fewer than three points.
    """
    if len(outline) < 3:
        raise ValueError(f"{name}: an outline needs at least 3 points, got {len(outline)}")

    run_y = slope_end[0] - slope_start[0]
    run_z = slope_end[1] - slope_start[1]
    if abs(run_y) < 1e-9:
        raise ValueError(f"{name}: the slope must have some extent along Y")

    project = _sloped_projector(slope_start, slope_end, lift)
    cx, cy = center
    verts = [project(cx + ox, cy + oy) for ox, oy in [(0.0, 0.0)] + list(outline)]
    faces = [[0, i + 1, ((i + 1) % len(outline)) + 1] for i in range(len(outline))]
    return meshbuild.mesh_from_pydata(name, verts, faces)


def star_outline(
    radius: float, *, points: int = 5, rotation: float = 0.0
) -> list[tuple[float, float]]:
    """The outline of a regular star, centred on the origin.

    Args:
        radius: outer radius, point to centre.
        rotation: extra rotation in degrees. Zero puts one point toward the
            vehicle's nose. That is not a universal rule: the Jeep reference
            has its bonnet star the other way, point toward the windscreen,
            so that it stands upright seen from the front. Check each
            vehicle's drawing.
    """
    inner = radius * _STAR_INNER_RATIO
    outline: list[tuple[float, float]] = []
    for index in range(points * 2):
        # Start at -90 degrees so the first point aims along -Y, the nose.
        angle = math.radians(rotation - 90.0) + math.pi * index / points
        distance = radius if index % 2 == 0 else inner
        outline.append((math.cos(angle) * distance, math.sin(angle) * distance))
    return outline


def star(
    name: str,
    radius: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
    points: int = 5,
    rotation: float = 0.0,
) -> "meshbuild.bpy.types.Object":
    """The Allied white star, flat on a horizontal surface."""
    return flat_shape(
        name,
        star_outline(radius, points=points, rotation=rotation),
        z + DECAL_LIFT,
        center=center,
    )


def circle_outline(radius: float, *, segments: int = 24) -> list[tuple[float, float]]:
    """The outline of a circle, centred on the origin."""
    return [
        (
            math.cos(2.0 * math.pi * index / segments) * radius,
            math.sin(2.0 * math.pi * index / segments) * radius,
        )
        for index in range(segments)
    ]


def star_in_circle_on_slope(
    name: str,
    radius: float,
    *,
    center: tuple[float, float],
    slope_start: tuple[float, float],
    slope_end: tuple[float, float],
    ring_outer_ratio: float = 1.45,
    ring_inner_ratio: float = 1.08,
    segments: int = 24,
    rotation: float = 0.0,
) -> tuple["meshbuild.bpy.types.Object", "meshbuild.bpy.types.Object"]:
    """The 1943 Allied aerial recognition marking: a star inside a circle.

    Returns ``(circle, star)``, the circle first so the caller can paint it
    and have the star sit on top of it.

    This is a *different marking* from the plain ground star, and the
    distinction matters. The small 8-12 inch ground star went on a vehicle's
    sides and, on British tanks, rarely anywhere but the rear of the turret.
    The marking carried on large horizontal surfaces from 1943 was this one:
    a white star within a white circle, 15 to 60 inches, painted there to be
    read from the air.

    That is the one worth having here, because it is the only British vehicle
    marking large enough to survive being drawn at 32 pixels. Census numbers,
    Arm of Service squares and formation signs are all hopeless at that size.

    The ring is deliberately thicker than scale, for the same reason the gun
    barrel is: at true proportions it would be well under a pixel wide and
    would simply alias away, taking the marking's identity with it. Thickened
    it reads at the top of the zoom range and costs nothing at the bottom,
    where the star alone still does the work.

    Args:
        radius: the star's outer radius. The ring is sized from it.
        ring_outer_ratio: outer edge of the ring, as a multiple of ``radius``.
        ring_inner_ratio: inner edge, which must clear the star's points.
        rotation: the star's rotation in degrees; see :func:`star_outline`.
    """
    circle = ring_on_slope(
        f"{name}_circle",
        radius * ring_outer_ratio,
        radius * ring_inner_ratio,
        center=center,
        slope_start=slope_start,
        slope_end=slope_end,
        segments=segments,
    )
    star = shape_on_slope(
        f"{name}_star",
        star_outline(radius, rotation=rotation),
        center=center,
        slope_start=slope_start,
        slope_end=slope_end,
        lift=DECAL_LIFT * 2.0,
    )
    return circle, star


def star_on_slope(
    name: str,
    radius: float,
    *,
    center: tuple[float, float],
    slope_start: tuple[float, float],
    slope_end: tuple[float, float],
    points: int = 5,
    rotation: float = 0.0,
) -> "meshbuild.bpy.types.Object":
    """The Allied white star, laid on a deck that slopes along ``Y``."""
    return shape_on_slope(
        name,
        star_outline(radius, points=points, rotation=rotation),
        center=center,
        slope_start=slope_start,
        slope_end=slope_end,
    )


def cross_outline(arm_length: float, arm_width: float) -> list[tuple[float, float]]:
    """The twelve point outline of a Greek cross, centred on the origin."""
    long, short = arm_length, arm_width / 2.0
    return [
        (-short, -long), (short, -long), (short, -short), (long, -short),
        (long, short), (short, short), (short, long), (-short, long),
        (-short, short), (-long, short), (-long, -short), (-short, -short),
    ]


def balkenkreuz(
    name: str,
    size: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
) -> tuple["meshbuild.bpy.types.Object", "meshbuild.bpy.types.Object"]:
    """The German cross, as a black cross with a white one inset on top.

    Returns ``(black, white)`` so the caller can paint them from the palette.

    The real marking is a black cross with white outlining. Reproducing that
    literally gives a mark whose outline is a few centimetres wide and which
    therefore vanishes entirely at distance, leaving a dark cross on dark
    armour. Inverting the emphasis, so the larger shape is black and the
    smaller inset is white, keeps the same read close up and leaves a light
    mark on a light vehicle far away, which is what actually identifies it.
    """
    black = flat_shape(f"{name}_black", cross_outline(size, size * 0.62), z + DECAL_LIFT, center=center)
    white = flat_shape(
        f"{name}_white",
        cross_outline(size * 0.66, size * 0.40),
        z + DECAL_LIFT * 2.0,
        center=center,
    )
    return black, white


def disc(
    name: str,
    radius: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
    segments: int = 20,
) -> "meshbuild.bpy.types.Object":
    """A flat horizontal disc, used for roundel rings and hatch plates."""
    outline = [
        (
            math.cos(2.0 * math.pi * i / segments) * radius,
            math.sin(2.0 * math.pi * i / segments) * radius,
        )
        for i in range(segments)
    ]
    return flat_shape(name, outline, z, center=center)


def camo_patch(
    name: str,
    radius: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
    seed: int = 0,
    points: int = 9,
) -> "meshbuild.bpy.types.Object":
    """An irregular blob, for sprayed camouflage on a horizontal surface.

    A regular polygon is useless here. Sprayed camouflage has no straight
    edges and no symmetry, and a hexagon laid on an engine deck does not read
    as paint at all: it reads as a modelling mistake, which is worse than
    having no camouflage. Jittering both the radius and the angular spacing
    of each vertex is enough to destroy the regularity that gives it away.

    The jitter is driven by an explicitly seeded generator rather than the
    global one, so a given patch is identical on every build. Assets that
    change silently between runs are impossible to review.

    Args:
        seed: selects which blob you get. Different values on different
            patches stop the same outline repeating across one vehicle.
    """
    rng = random.Random(seed)
    outline: list[tuple[float, float]] = []
    for index in range(points):
        base_angle = 2.0 * math.pi * index / points
        angle = base_angle + rng.uniform(-0.38, 0.38) * (2.0 * math.pi / points)
        distance = radius * rng.uniform(0.58, 1.0)
        outline.append((math.cos(angle) * distance, math.sin(angle) * distance))
    # Cut the corners three times over: a spray gun leaves no points.
    for _ in range(3):
        outline = [
            (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for a, b in zip(outline, [*outline[1:], outline[0]])
            for t in (0.25, 0.75)
        ]
    return flat_shape(name, outline, z, center=center)


def roundel(
    name: str,
    radius: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
) -> tuple["meshbuild.bpy.types.Object", "meshbuild.bpy.types.Object", "meshbuild.bpy.types.Object"]:
    """The RAF roundel as three stacked discs.

    Returns ``(blue, white, red)``, outermost first, each lifted slightly
    above the last so they never z-fight.

    The 1944 Type C1 roundel has a thin yellow outer ring which is omitted:
    at this display size it would be a sub-pixel band whose only effect would
    be to muddy the blue edge.
    """
    blue = disc(f"{name}_blue", radius, z + DECAL_LIFT, center=center)
    white = disc(f"{name}_white", radius * 0.68, z + DECAL_LIFT * 2.0, center=center)
    red = disc(f"{name}_red", radius * 0.34, z + DECAL_LIFT * 3.0, center=center)
    return blue, white, red
