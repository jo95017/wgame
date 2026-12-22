"""Treaded tyres and pressed-steel wheels, shared by the wheeled vehicles.

Everything here is built about the origin with its axle along ``X`` and its
outer face toward ``+X``, as a mesh a :class:`~.detail.Kit` can place.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix

from . import meshbuild
from .detail import Kit, lathe, repeat
from .palette import RUBBER, Swatch


def tyre(name: str, radius: float, width: float, rim: float, *, lugs: int, lug_depth: float = 0.014) -> bpy.types.Object:
    """A military bar-tread tyre: a round carcass with two staggered lug rows.

    ``radius`` is over the lugs, so the vehicle still stands on it.

    Raises:
        ValueError: if the rim, tread and width leave no room for a sidewall.
    """
    crown = radius - lug_depth
    if not 0.0 < rim < crown - 0.02 or width <= 0.0 or lugs < 3:
        raise ValueError(f"{name}: a tyre needs 0 < rim < tread radius, a width and 3 or more lugs")
    half = width / 2.0
    wall = crown - rim
    side = [(rim, 0.70), (rim + wall * 0.22, 0.90), (rim + wall * 0.55, 1.0), (rim + wall * 0.82, 0.93), (crown - 0.004, 0.76)]
    profile = [(r, -half * x) for r, x in side] + [(crown, 0.0)] + [(r, half * x) for r, x in reversed(side)]
    carcass = lathe(f"{name}_carcass", profile, segments=48, axis="X", closed=True)

    pitch = 2.0 * math.pi * crown / lugs
    bars = []
    for sign, shift in ((1.0, 0.0), (-1.0, 0.5)):
        foot, top = pitch * 0.33, pitch * 0.26
        # Each bar runs from near the centre line over the shoulder.
        bar = meshbuild.loft_rings("lug", [
            [(sign * half * 0.10, -foot, crown - 0.012), (sign * half * 0.10, foot, crown - 0.012),
             (sign * half * 0.10, top, radius), (sign * half * 0.10, -top, radius)],
            [(sign * half * 0.78, -foot, crown - 0.016), (sign * half * 0.78, foot, crown - 0.016),
             (sign * half * 0.76, top, radius - 0.003), (sign * half * 0.76, -top, radius - 0.003)],
            [(sign * half * 0.94, -foot, crown - wall * 0.24), (sign * half * 0.94, foot, crown - wall * 0.24),
             (sign * half * 1.01, top, crown - wall * 0.20), (sign * half * 1.01, -top, crown - wall * 0.20)],
        ])
        turns = [Matrix.Rotation(2.0 * math.pi * (i + shift) / lugs, 4, "X") for i in range(lugs)]
        bars.append(repeat(bar, turns, "lugs"))
    return meshbuild.join([carcass, *bars], name)


def road_wheel(
    kit: Kit,
    name: str,
    at: Matrix,
    *,
    radius: float,
    width: float,
    rim: float,
    paint: Swatch,
    lugs: int = 40,
    studs: int = 5,
    dish: float = 0.03,
    mirror: bool = False,
) -> None:
    """A tyre on a dished steel disc with rim bolts, wheel nuts and a hub.

    ``dish`` is how far the disc sits inboard of the rim's outer edge. With
    ``mirror`` the wheel is also placed on the other side of the vehicle.
    """
    keep = kit.both if mirror else kit.add
    half = width / 2.0
    keep(tyre(f"{name}_tyre", radius, width, rim, lugs=lugs), RUBBER, at=at, smooth=40.0)

    face = half * 0.70
    well = face - dish
    disc = [
        (0.0, -half * 0.3), (rim * 0.80, -half * 0.3), (rim, -half * 0.72), (rim + 0.016, -half * 0.74),
        (rim + 0.016, -half * 0.66), (rim + 0.002, -half * 0.60), (rim + 0.002, face - 0.02),
        (rim + 0.018, face), (rim + 0.018, face + 0.010), (rim - 0.010, face + 0.010), (rim - 0.022, face - 0.008),
        (rim * 0.84, well), (rim * 0.70, well + 0.010), (rim * 0.52, well + 0.012), (rim * 0.45, well - 0.004),
        (rim * 0.24, well - 0.004), (rim * 0.22, well + 0.030), (rim * 0.16, well + 0.042), (0.0, well + 0.044),
    ]
    keep(lathe(f"{name}_disc", disc, segments=40, axis="X"), paint, at=at, smooth=32.0)

    def ring(count: int, distance: float, along: float) -> list[Matrix]:
        # Bolt heads point along +X, which is local Z turned about Y.
        return [
            Matrix.Rotation(2.0 * math.pi * i / count, 4, "X")
            @ Matrix.Translation((along, 0.0, distance))
            @ Matrix.Rotation(math.pi / 2.0, 4, "Y")
            for i in range(count)
        ]

    r = max(0.009, rim * 0.045)
    nut = lathe("nut", [(r, 0.0), (r, r), (r * 0.6, r * 1.6), (0.0, r * 1.6)], segments=6)
    keep(repeat(nut, ring(studs, rim * 0.34, well - 0.005), f"{name}_nuts"), paint, at=at, smooth=None)
    clamp = meshbuild.box("clamp", (0.022, 0.030, 0.012), (0.0, 0.0, 0.004))
    keep(repeat(clamp, ring(8, rim * 0.90, well + 0.008), f"{name}_clamps"), paint, at=at, smooth=None)
