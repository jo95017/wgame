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

from collections.abc import Sequence

import bpy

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
