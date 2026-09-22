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


def star(
    name: str,
    radius: float,
    z: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
    points: int = 5,
    rotation: float = 0.0,
) -> "meshbuild.bpy.types.Object":
    """The Allied white star, flat on a horizontal surface.

    Args:
        radius: outer radius, point to centre.
        z: height of the surface it lies on; the lift is added here.
        rotation: extra rotation in degrees. Zero puts one point toward the
            vehicle's nose, which is how they were actually painted.
    """
    inner = radius * _STAR_INNER_RATIO
    outline: list[tuple[float, float]] = []
    for index in range(points * 2):
        # Start at -90 degrees so the first point aims along -Y, the nose.
        angle = math.radians(rotation - 90.0) + math.pi * index / points
        r = radius if index % 2 == 0 else inner
        outline.append((math.cos(angle) * r, math.sin(angle) * r))
    return flat_shape(name, outline, z + DECAL_LIFT, center=center)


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
