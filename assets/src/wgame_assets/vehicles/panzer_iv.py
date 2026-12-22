"""Panzer IV Ausf. H, autumn 1943 production, German.

A close-up model, measured from the middle variant of
``reference/PzIV-012-H-Variantes.jpg`` (CC BY 4.0, by MasterJVN, Wikimedia
Commons) at 175.4 px/m. That drawing shows only the rails the hull skirts
hang from; the skirts' own outline is from the DEF.MODEL painting guide.

What makes it a Panzer IV:

* **Flat plates and straight edges**, against the Sherman's castings.
* **The superstructure overhangs the tracks**, 2.4 m wide over the fighting
  compartment and tapering in to the 1.86 m lower hull at the nose. Earlier
  models had it as narrow as the lower hull all the way along, a misreading
  of a much coarser drawing.
* **Eight small road wheels** a side, in pairs, under four return rollers.
* **The Schuerzen**: thin plates hung from a rail along the hull, and a
  second set wrapped round the turret.

**The camouflage is deliberately weak** (FDR-001, decision 5): a faithful
ambush scheme breaks a 32 pixel tank into fragments, so the patches are few
and close in value to the base colour.

The turret really sits 7 cm to port. It is centred here, because the engine
and the export tests expect a turret to turn about the centre line.

Everything is written in the drawing's own heights, where the ground is at
:data:`GROUND_Z`, and lifted to zero at the end.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from itertools import pairwise

import bpy
from mathutils import Matrix, Vector

from ..core import assembly, markings, meshbuild, running_gear
from ..core.detail import Kit, lathe, prism, repeat, rounded_rect, seat, tube
from ..core.palette import (
    EXHAUST_RUST,
    GERMAN_CAMO_BROWN,
    GERMAN_CAMO_GREEN,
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
from ..registry import VehicleSpec

GROUND_Z = -0.030             # the bottom of the track, as drawn

# --- running gear -----------------------------------------------------------

TRACK_X = 1.225
TRACK_WIDTH = 0.38
TRACK_PITCH = 0.120
HALF_TRACK = 0.025
SPROCKET = (-2.46, 0.70)
IDLER = (2.40, 0.565)
WHEEL_Y = (-1.88, -1.36, -0.86, -0.35, 0.15, 0.665, 1.165, 1.68)
WHEEL_Z = 0.260
WHEEL_RADIUS = 0.235
ROLLERS = ((-1.485, 0.90), (-0.56, 0.90), (0.415, 0.90), (1.40, 0.855))
BOGIE_Y = (-1.62, -0.605, 0.41, 1.42)

# --- hull -------------------------------------------------------------------

LOWER_HALF = 0.93
SUPER_HALF = 1.21
GUARD_Z = 1.235
GUARD_INNER, GUARD_OUTER = 0.915, 1.435
NOSE = (-2.79, 1.00)
GLACIS_TOP = (-1.86, 1.24)
ROOF = ((-1.85, 1.585), (-1.20, 1.655), (0.90, 1.660))
DECK = ((0.90, 1.655), (2.28, 1.605))
DRIVER_FOOT_Y, DRIVER_TOP_Y = -1.89, -1.85

# --- skirts -----------------------------------------------------------------

SKIRT_X = 1.615
# Bottom and top of the skirt line, by station along the hull.
SKIRT_LINE = ((-2.42, 0.96, 1.26), (-2.30, 0.78, 1.50), (-1.73, 0.52, 1.61), (-1.02, 0.52, 1.67), (1.23, 0.52, 1.67), (1.90, 0.52, 1.56), (2.46, 0.80, 1.47))
SKIRT_JOINTS = (-2.30, -1.73, -0.95, -0.02, 0.91, 1.75, 2.46)
RAIL = ((-2.41, 1.485), (-1.88, 1.560), (1.98, 1.560), (2.51, 1.480))

# Camouflage on the skirts: (sheet, distance along it, height, radius, colour).
SKIRT_CAMO = ((1, 0.50, 1.08, 0.36, GERMAN_CAMO_GREEN), (2, 0.50, 1.06, 0.40, GERMAN_CAMO_BROWN), (3, 0.50, 1.12, 0.40, GERMAN_CAMO_GREEN), (4, 0.50, 1.04, 0.38, GERMAN_CAMO_BROWN))

# --- turret -----------------------------------------------------------------

TURRET_Y = 0.08
TURRET_BASE_Z = 1.68
GUN_Z = 1.965
BARREL_SCALE = 1.20           # diameter only; its length is true
CUPOLA_Y = 0.58
# Plan path of the turret skirt's port half, nose to tail: (x, y, top z).
TURRET_SKIRT = ((0.655, -1.000, 1.96), (0.790, -0.985, 2.04), (1.020, -0.905, 2.140), (1.150, -0.200, 2.195), (1.220, 0.145, 2.215), (1.155, 0.500, 2.215), (1.030, 0.880, 2.215), (0.820, 1.400, 2.215), (0.520, 1.690, 2.215), (0.270, 1.795, 2.215), (0.0, 1.815, 2.215))
TURRET_SKIRT_Z = 1.72


# --- surfaces ---------------------------------------------------------------


def _line(table: Sequence[tuple[float, ...]], at: float) -> tuple[float, ...]:
    """Straight-line interpolation in a table keyed by its first column."""
    at = min(max(at, table[0][0]), table[-1][0])
    for (a0, *a), (b0, *b) in pairwise(table):
        if at <= b0:
            t = (at - a0) / (b0 - a0)
            return tuple(p + (q - p) * t for p, q in zip(a, b))
    raise AssertionError("unreachable: the station was clamped to the table")


def _roof(x: float, y: float, turn: float = 0.0, lift: float = 0.0) -> Matrix:
    """A seat on the superstructure roof or the engine deck."""
    table = ROOF if y <= 0.90 else DECK
    height = _line(table, y)[0]
    slope = (_line(table, y + 0.01)[0] - _line(table, y - 0.01)[0]) / 0.02
    return seat((x, y, height), (0.0, -slope, 1.0), turn) @ Matrix.Translation((0, 0, lift))


def _glacis(x: float, y: float, turn: float = 0.0, lift: float = 0.0) -> Matrix:
    """A seat on the shallow plate over the transmission."""
    slope = (GLACIS_TOP[1] - NOSE[1]) / (GLACIS_TOP[0] - NOSE[0])
    return seat((x, y, NOSE[1] + (y - NOSE[0]) * slope), (0.0, -slope, 1.0), turn) @ Matrix.Translation((0, 0, lift))


def _side_x(y: float) -> float:
    """Half the superstructure's width: it tapers in toward the nose."""
    return _line(((DRIVER_TOP_Y, LOWER_HALF), (-0.79, SUPER_HALF), (0.90, SUPER_HALF)), y)[0]


def _strap(kit: Kit, name: str, a: Sequence[float], b: Sequence[float], width: float, thickness: float, swatch) -> None:
    """A flat bar from one point to another, lying level across its width."""
    start, end = Vector(a), Vector(b)
    along = (end - start).normalized()
    across = Vector((0, 0, 1)).cross(along).normalized() * width / 2
    up = along.cross(across).normalized() * thickness / 2
    rings = [[tuple(p + across * i + up * j) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for p in (start, end)]
    kit.add(meshbuild.loft_rings(name, rings), swatch, smooth=None)


# --- running gear -----------------------------------------------------------


def _link(name: str) -> bpy.types.Object:
    """One link of the 40 cm Kgs 61/400/120 track: an open cast frame.

    Two cross bars joined by webs, with holes between them for mud to fall
    through, a single guide horn in the middle and a pin along one edge.
    """
    half, p = TRACK_WIDTH / 2.0, TRACK_PITCH
    parts = [
        meshbuild.box("bar_a", (half * 2, 0.030, 0.040), (0, p * 0.30, 0.0)),
        meshbuild.box("bar_b", (half * 1.86, 0.026, 0.036), (0, -p * 0.32, 0.0)),
        # The bar that bites the ground.
        meshbuild.box("cleat", (half * 1.94, 0.014, 0.018), (0, p * 0.30, 0.026)),
        meshbuild.cylinder("pin", 0.011, half * 2 + 0.036, center=(0, p * 0.5, 0.0), segments=6),
    ]
    for x, width in ((-half * 0.90, 0.034), (-half * 0.36, 0.036), (half * 0.36, 0.036), (half * 0.90, 0.034)):
        parts.append(meshbuild.box("web", (width, p * 0.55, 0.026), (x, 0, 0.0)))
    parts.append(meshbuild.box("middle", (0.075, p * 0.55, 0.020), (0, 0, -0.004)))
    parts.append(meshbuild.loft_rings("horn", [
        [(-0.032, -0.036, -0.012), (0.032, -0.036, -0.012), (0.032, 0.036, -0.012), (-0.032, 0.036, -0.012)],
        [(-0.022, -0.028, -0.070), (0.022, -0.028, -0.070), (0.022, 0.026, -0.070), (-0.022, 0.026, -0.070)],
        [(-0.012, -0.012, -0.098), (0.012, -0.012, -0.098), (0.012, 0.012, -0.098), (-0.012, 0.012, -0.098)],
    ]))
    return meshbuild.join(parts, name)


def _wheel_mesh(kit: Kit, at: Matrix, *, both: bool, name: str = "wheel") -> None:
    """One rubber-tyred wheel, its ribbed face toward +X."""
    keep = kit.both if both else kit.add
    keep(lathe(f"{name}_tyre", [(0.166, -0.036), (0.224, -0.036), (WHEEL_RADIUS, -0.026), (WHEEL_RADIUS, 0.026), (0.224, 0.036), (0.166, 0.036)], segments=36, axis="X", closed=True), RUBBER, at=at)
    face = [(0.0, -0.030), (0.150, -0.030), (0.168, -0.040), (0.168, 0.040), (0.150, 0.040), (0.144, 0.010), (0.095, 0.004), (0.090, 0.034), (0.060, 0.040), (0.056, 0.056), (0.030, 0.066), (0.0, 0.066)]
    keep(lathe(f"{name}_disc", face, segments=32, axis="X"), GERMAN_RUNNING_GEAR, at=at)
    rib = meshbuild.loft_rings("rib", [
        [(0.0, -0.013, 0.085), (0.030, -0.009, 0.085), (0.030, 0.009, 0.085), (0.0, 0.013, 0.085)],
        [(0.0, -0.009, 0.150), (0.020, -0.006, 0.150), (0.020, 0.006, 0.150), (0.0, 0.009, 0.150)],
    ])
    keep(repeat(rib, [Matrix.Rotation(math.pi / 4 * i, 4, "X") for i in range(8)], f"{name}_ribs"), GERMAN_RUNNING_GEAR, at=at, smooth=None)
    bolt = lathe("bolt", [(0.0075, 0.0), (0.0075, 0.008), (0.0, 0.010)], segments=6)
    spots = [Matrix.Rotation(math.pi / 4 * (i + 0.5), 4, "X") @ Matrix.Translation((0.036, 0, 0.075)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(8)]
    keep(repeat(bolt, spots, f"{name}_bolts"), GERMAN_RUNNING_GEAR, at=at, smooth=None)


def _build_running_gear(kit: Kit) -> None:
    paint = GERMAN_RUNNING_GEAR
    path = running_gear.track_path(
        [(*SPROCKET, 0.382), (*IDLER, 0.340 + HALF_TRACK), (WHEEL_Y[0], WHEEL_Z, WHEEL_RADIUS + HALF_TRACK), (WHEEL_Y[-1], WHEEL_Z, WHEEL_RADIUS + HALF_TRACK)],
        rollers=[(y, z + 0.140 + HALF_TRACK) for y, z in ROLLERS],
        sag=0.030,
    )
    kit.both(repeat(_link("track"), running_gear.link_seats(path, TRACK_X, TRACK_PITCH), "track"), TRACK_STEEL, smooth=30.0)

    # Wheels run in pairs, with the guide horns passing between them.
    for y in WHEEL_Y:
        for x, flip in ((TRACK_X + 0.080, 1.0), (TRACK_X - 0.080, -1.0)):
            at = Matrix.Translation((x, y, WHEEL_Z))
            if flip > 0:
                _wheel_mesh(kit, at, both=True)
            else:
                # Only the outline of the inner one is ever seen.
                kit.both(lathe("inner_wheel", [(0.0, -0.036), (0.224, -0.036), (WHEEL_RADIUS, -0.026), (WHEEL_RADIUS, 0.026), (0.224, 0.036), (0.0, 0.036)], segments=30, axis="X"), RUBBER, at=at)

    for y, z in ROLLERS:
        at = Matrix.Translation((TRACK_X, y, z))
        for x in (-0.070, 0.070):
            kit.both(lathe("roller_tyre", [(0.072, -0.040), (0.133, -0.040), (0.140, -0.032), (0.140, 0.032), (0.133, 0.040), (0.072, 0.040)], segments=28, axis="X", closed=True), RUBBER, at=at @ Matrix.Translation((x, 0, 0)))
        kit.both(lathe("roller_hub", [(0.0, -0.30), (0.045, -0.30), (0.045, -0.10), (0.074, -0.10), (0.074, 0.105), (0.045, 0.112), (0.040, 0.128), (0.0, 0.132)], segments=20, axis="X"), paint, at=at)

    for y in BOGIE_Y:
        # Bogie bracket bolted to the hull, and its quarter-elliptic springs.
        plate = [(y - 0.14, 0.36), (y - 0.14, 0.575), (y - 0.105, 0.610), (y + 0.105, 0.610), (y + 0.14, 0.575), (y + 0.14, 0.36)]
        kit.both(meshbuild.extrude_profile("bogie_plate", plate, 0.05, x_center=0.955), paint, bevel=0.008)
        kit.both(lathe("bogie_pivot", [(0.0, -0.10), (0.105, -0.10), (0.105, 0.045), (0.080, 0.060), (0.0, 0.060)], segments=26, axis="X"), paint, at=Matrix.Translation((1.03, y, 0.40)))
        spots = [seat((0.980, y + dy, z), (1, 0, 0)) for dy, z in ((-0.118, 0.45), (-0.118, 0.51), (-0.075, 0.585), (0.0, 0.590), (0.075, 0.585), (0.118, 0.51), (0.118, 0.45))]
        kit.both(repeat(lathe("bolt", [(0.013, 0.0), (0.013, 0.010), (0.0, 0.013)], segments=6), spots, "bogie_bolts"), paint, smooth=None)
        for leaf in range(6):
            reach = 0.27 - leaf * 0.036
            kit.both(meshbuild.box("leaf", (0.07, reach * 2, 0.013), (1.015, y, 0.235 - leaf * 0.017)), paint)
        for side in (-1.0, 1.0):
            arm = [(y + side * 0.03, 0.30), (y + side * 0.03, 0.42), (y + side * 0.26, 0.300), (y + side * 0.285, 0.26), (y + side * 0.26, 0.225)]
            kit.both(meshbuild.extrude_profile("arm", arm, 0.055, x_center=1.055), paint, bevel=0.008)
    for y in (-1.85, -0.83, 0.19, 1.20, 1.69):
        stop = [(y - 0.075, 0.50), (y - 0.045, 0.625), (y + 0.045, 0.625), (y + 0.075, 0.50)]
        kit.both(meshbuild.extrude_profile("bump_stop", stop, 0.13, x_center=0.99), paint, bevel=0.008)

    _build_sprocket(kit)
    _build_idler(kit)


def _build_sprocket(kit: Kit) -> None:
    paint = GERMAN_RUNNING_GEAR
    at = Matrix.Translation((TRACK_X, *SPROCKET))
    teeth, outline = 20, []
    for tooth in range(teeth):
        for offset, r in ((-0.34, 0.352), (-0.14, 0.402), (0.14, 0.402), (0.34, 0.352)):
            a = 2 * math.pi * (tooth + offset) / teeth
            outline.append((math.cos(a) * r, math.sin(a) * r))
    count = len(outline)
    for x in (-0.115, 0.115):
        # A toothed ring with an open middle.
        inner = [(math.cos(2 * math.pi * i / count) * 0.300, math.sin(2 * math.pi * i / count) * 0.300) for i in range(count)]
        # Start the inner circle level with the first tooth's flank.
        shift = 2 * math.pi * (-0.34) / teeth
        inner = [(px * math.cos(shift) - py * math.sin(shift), px * math.sin(shift) + py * math.cos(shift)) for px, py in inner]
        rings = [[(px, py, z) for px, py in loop] for loop, z in ((outline, -0.013), (outline, 0.013), (inner, 0.013), (inner, -0.013))]
        verts = [p for ring in rings for p in ring]
        faces = [[r * count + i, r * count + (i + 1) % count, (r + 1) % 4 * count + (i + 1) % count, (r + 1) % 4 * count + i] for r in range(4) for i in range(count)]
        ring = meshbuild.mesh_from_pydata("sprocket_ring", verts, faces)
        kit.both(ring, paint, at=at @ Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), smooth=20.0)
    # Eight pairs of webs running out from a bolted hub.
    web = meshbuild.loft_rings("web", [
        [(0.075, -0.034, 0.12), (0.135, -0.034, 0.12), (0.135, 0.034, 0.12), (0.075, 0.034, 0.12)],
        [(0.095, -0.026, 0.31), (0.125, -0.026, 0.31), (0.125, 0.026, 0.31), (0.095, 0.026, 0.31)],
    ])
    turns = [Matrix.Rotation(math.pi / 4 * i, 4, "X") for i in range(8)]
    kit.both(repeat(web, turns, "sprocket_webs"), paint, at=at, bevel=0.006)
    inner_web = meshbuild.box("inner_web", (0.02, 0.05, 0.20), (-0.112, 0, 0.21))
    kit.both(repeat(inner_web, turns, "sprocket_inner"), paint, at=at)
    kit.both(lathe("sprocket_hub", [(0.0, -0.26), (0.13, -0.26), (0.13, 0.06), (0.155, 0.075), (0.155, 0.142), (0.140, 0.155), (0.075, 0.158), (0.065, 0.172), (0.0, 0.176)], segments=32, axis="X"), paint, at=at)
    bolt = lathe("bolt", [(0.012, 0.0), (0.012, 0.012), (0.0, 0.015)], segments=6)
    spots = [Matrix.Rotation(math.pi / 4 * i + s * 0.21, 4, "X") @ Matrix.Translation((0.152, 0, 0.130)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(8) for s in (-1, 1)]
    kit.both(repeat(bolt, spots, "sprocket_bolts"), paint, at=at, smooth=None)
    # Final drive casing on the hull side.
    kit.both(lathe("final_drive", [(0.0, -0.06), (0.47, -0.06), (0.47, 0.0), (0.44, 0.028), (0.26, 0.045), (0.24, 0.075), (0.0, 0.075)], segments=44, axis="X"), GERMAN_DUNKELGELB, at=Matrix.Translation((0.955, -2.34, 0.74)))
    spots = [seat((0.962, -2.34 + math.cos(a) * 0.452, 0.74 + math.sin(a) * 0.452), (1, 0, 0)) for a in (2 * math.pi * i / 22 for i in range(22))]
    kit.both(repeat(lathe("bolt", [(0.012, 0.0), (0.012, 0.022), (0.0, 0.026)], segments=6), spots, "drive_bolts"), GERMAN_DUNKELGELB, smooth=None)


def _build_idler(kit: Kit) -> None:
    """The welded tubular idler."""
    paint = GERMAN_RUNNING_GEAR
    at = Matrix.Translation((TRACK_X, *IDLER))
    for x in (-0.075, 0.075):
        loop = [(0.312 + math.cos(a) * 0.028, x + math.sin(a) * 0.022) for a in (2 * math.pi * i / 10 for i in range(10))]
        kit.both(lathe("idler_rim", loop, segments=48, axis="X", closed=True), paint, at=at, smooth=60.0)
        spokes = [[(x * 0.7, math.cos(a + s) * 0.06, math.sin(a + s) * 0.06), (x, math.cos(a + s * 0.42) * 0.305, math.sin(a + s * 0.42) * 0.305)] for a in (2 * math.pi * i / 7 for i in range(7)) for s in (-0.22, 0.22)]
        for start, end in spokes:
            kit.both(meshbuild.rod("idler_spoke", start, end, 0.013, segments=6), paint, at=at, smooth=60.0)
    kit.both(lathe("idler_hub", [(0.0, -0.27), (0.075, -0.27), (0.075, -0.10), (0.100, -0.10), (0.100, 0.095), (0.080, 0.108), (0.045, 0.110), (0.040, 0.125), (0.0, 0.128)], segments=24, axis="X"), paint, at=at)
    bolt = lathe("bolt", [(0.010, 0.0), (0.010, 0.010), (0.0, 0.012)], segments=6)
    spots = [Matrix.Rotation(math.pi / 4 * i, 4, "X") @ Matrix.Translation((0.103, 0, 0.082)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(8)]
    kit.both(repeat(bolt, spots, "idler_bolts"), paint, at=at, smooth=None)
    kit.both(meshbuild.extrude_profile("idler_bracket", [(1.92, 0.42), (2.10, 0.79), (2.44, 0.79), (2.44, 0.42)], 0.06, x_center=0.955), GERMAN_DUNKELGELB, bevel=0.010)


# --- hull -------------------------------------------------------------------


def _build_hull(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    tub = [GLACIS_TOP, NOSE, (-2.66, 0.57), (-2.35, 0.42), (2.32, 0.42), (2.44, 0.50), (2.44, 1.24)]
    kit.add(meshbuild.extrude_profile("tub", tub, LOWER_HALF * 2), paint, bevel=0.010, smooth=20.0)

    # The superstructure, wide amidships and drawn in at the driver's plate.
    def section(y: float, half: float, foot: float | None = None) -> list[tuple[float, float, float]]:
        top, low = _line(ROOF, y)[0], 1.235
        foot = y if foot is None else foot
        port = [(half, foot, low), (half, y, top - 0.030), (half - 0.045, y, top)]
        return [*port, *[(-x, b, z) for x, b, z in reversed(port)]]

    fighting = [section(DRIVER_TOP_Y, LOWER_HALF, DRIVER_FOOT_Y), section(-1.20, _side_x(-1.20)), section(-0.79, SUPER_HALF), section(0.90, SUPER_HALF)]
    kit.add(meshbuild.loft_rings("superstructure", fighting), paint, bevel=0.008, smooth=12.0)

    # Behind it the engine compartment's sides are kinked, not upright.
    def engine(y: float, wide: float, tail: Sequence[float]) -> list[tuple[float, float, float]]:
        top = _line(DECK, y)[0]
        port = [(1.05, y + tail[0], 1.235), (wide, y + tail[1], 1.475), (1.115, y + tail[2], top)]
        return [*port, *[(-x, b, z) for x, b, z in reversed(port)]]

    kit.add(meshbuild.loft_rings("engine_bay", [engine(0.88, 1.20, (0, 0, 0)), engine(2.20, 1.20, (0, 0, 0)), engine(2.28, 1.10, (0.10, 0.05, 0))]), paint, bevel=0.008, smooth=12.0)

    for side in (-1.0, 1.0):
        # Weld seams, and the flange with its bolts along the sponson roof.
        kit.weld("driver_weld", [(side * (LOWER_HALF - 0.004), DRIVER_FOOT_Y, 1.25), (side * (LOWER_HALF - 0.004), DRIVER_TOP_Y, 1.56)], paint, radius=0.009)
        kit.bolts("roof_bolts", [_roof(side * (_side_x(y) - 0.075), y) for y in (-1.70, -1.45, -1.20, -0.95, -0.70, -0.20, 0.05, 0.30, 0.55)], paint, radius=0.012, height=0.008)
        # The engine intake panels in the side, below the kink.
        for y0, y1 in ((0.98, 1.22), (1.24, 1.59), (1.61, 1.92), (1.94, 2.20)):
            at = seat((side * 1.127, (y0 + y1) / 2, 1.355), (side * 0.24, 0, -0.15))
            kit.box("intake_panel", (y1 - y0 - 0.02, 0.21, 0.012), (0, 0, 0.0), paint, at=at, bevel=0.004)

    _build_guards(kit)
    _build_front(kit)
    _build_hull_roof(kit)
    _build_deck(kit)
    _build_tail(kit)
    _build_skirts(kit)
    _build_stowage(kit)


def _build_guards(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB_DUSTY
    middle, width = (GUARD_INNER + GUARD_OUTER) / 2, GUARD_OUTER - GUARD_INNER
    kit.both(meshbuild.box("guard", (width, 4.90, 0.014), (middle, -0.01, GUARD_Z - 0.007)), paint)
    kit.both(meshbuild.box("guard_lip", (0.012, 4.90, 0.070), (GUARD_OUTER - 0.006, -0.01, GUARD_Z - 0.035)), paint)
    front = [(-2.46, GUARD_Z), (-2.80, 1.155), (-2.98, 0.885), (-2.968, 0.880), (-2.79, 1.143), (-2.46, GUARD_Z - 0.014)]
    kit.both(meshbuild.extrude_profile("front_flap", front, width, x_center=middle), paint, smooth=20.0)
    cheek = [(-2.46, GUARD_Z - 0.01), (-2.80, 1.150), (-2.98, 0.885), (-2.90, 0.90), (-2.76, 1.10), (-2.46, 1.165)]
    kit.both(meshbuild.extrude_profile("flap_cheek", cheek, 0.010, x_center=GUARD_OUTER - 0.005), paint)
    kit.both(meshbuild.extrude_profile("rear_flap", [(2.44, GUARD_Z), (2.96, 0.945), (2.955, 0.932), (2.44, GUARD_Z - 0.014)], width, x_center=middle), paint)
    kit.both(meshbuild.extrude_profile("rear_cheek", [(2.44, GUARD_Z - 0.01), (2.95, 0.940), (2.89, 0.930), (2.44, 1.16)], 0.010, x_center=GUARD_OUTER - 0.005), paint)
    for x in (1.02, 1.33):
        for y, z in ((-2.80, 1.158), (2.46, 1.235)):
            kit.both(meshbuild.cylinder("flap_hinge", 0.015, 0.11, center=(x, y, z), segments=10), paint)
    # Spring that holds the rear flap up.
    coil = [(1.405 + math.cos(i * 0.9) * 0.014, 2.26 + i * 0.0036, 1.262 - i * 0.0002 + math.sin(i * 0.9) * 0.014) for i in range(80)]
    kit.both(tube("flap_spring", coil, 0.004, segments=4), TRACK_STEEL, smooth=60.0)
    # Raised ribs across the guard, standing in for its non-slip tread.
    rib = meshbuild.box("tread", (width - 0.04, 0.008, 0.005), (middle, 0, GUARD_Z + 0.002))
    kit.both(repeat(rib, [Matrix.Translation((0, -2.38 + i * 0.060, 0)) for i in range(80)], "guard_tread"), paint, smooth=None)


def _build_front(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    # Two brake access hatches, each with its little cooling cowl.
    for x in (-0.655, 0.675):
        at = _glacis(x, -2.375)
        kit.add(prism("brake_hatch", rounded_rect(0.29, 0.52, 0.05), -0.004, 0.018), paint, at=at, bevel=0.004)
        cowl = [[(math.cos(a) * 0.066 * s, 0.02 + math.sin(a) * 0.082 * s, h) for a in (2 * math.pi * i / 18 for i in range(18))] for s, h in ((1.0, 0.012), (0.98, 0.050), (0.80, 0.076), (0.45, 0.088))]
        kit.add(meshbuild.loft_rings("brake_cowl", cowl), paint, at=at, smooth=50.0)
        kit.box("brake_hinge", (0.165, 0.135, 0.022), (0, -0.275, 0.014), paint, at=at, bevel=0.006)
        kit.bolts("hinge_bolts", [at @ Matrix.Translation((px, py, 0.025)) for px in (-0.055, 0.0, 0.055) for py in (-0.315, -0.235)], paint, radius=0.010, height=0.008)
    # Transmission hatch, bolted all round.
    at = _glacis(-0.06, -2.345)
    kit.add(prism("gearbox_hatch", rounded_rect(0.56, 0.62, 0.03), -0.004, 0.012), paint, at=at, bevel=0.003)
    edge = [(px, py) for px in (-0.31, 0.31) for py in (-0.26, -0.09, 0.09, 0.26)] + [(px, py) for px in (-0.2, 0.0, 0.2) for py in (-0.335, 0.335)]
    kit.bolts("gearbox_bolts", [at @ Matrix.Translation((px, py, 0.0)) for px, py in edge], paint, radius=0.012, height=0.010)

    # Spare track: one run over the hatch and a longer one across the nose.
    aside = Matrix.Rotation(math.pi / 2, 4, "Z")
    upper = [_glacis(-0.41 + i * TRACK_PITCH * 0.92, -2.27, lift=0.045) @ aside for i in range(8)]
    kit.add(repeat(_link("spare"), upper, "spare_upper"), EXHAUST_RUST, smooth=30.0)
    lean = seat((0.0, -2.765, 0.86), (0.0, -0.957, -0.289))
    lower = [lean @ Matrix.Translation((-0.60 + i * TRACK_PITCH, 0.0, 0.045)) @ aside for i in range(11)]
    kit.add(repeat(_link("spare"), lower, "spare_lower"), EXHAUST_RUST, smooth=30.0)
    kit.box("spare_bar", (1.42, 0.050, 0.014), (0, -0.02, 0.080), paint, at=lean, bevel=0.003)
    # Towing brackets on the nose plate.
    for x in (-0.72, 0.74):
        kit.box("tow_plate", (0.23, 0.19, 0.022), (x, 0.0, 0.010), paint, at=lean, bevel=0.006)
        for px in (-0.045, 0.045):
            lug = prism("tow_lug", [(-0.055, 0.0), (0.055, 0.0), (0.040, 0.075), (0.0, 0.105), (-0.040, 0.075)], -0.013, 0.013)
            stand = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
            kit.add(lug, paint, at=lean @ Matrix.Translation((x + px, 0, 0.018)) @ stand, bevel=0.004)
        kit.add(meshbuild.cylinder("tow_pin", 0.015, 0.16, center=(x, 0, 0.080), segments=10), TRACK_STEEL, at=lean)
        kit.bolts("tow_bolts", [lean @ Matrix.Translation((x + px, py, 0.021)) for px in (-0.09, 0.09) for py in (-0.07, 0.0, 0.07)], paint, radius=0.011, height=0.009)

    # The driver's plate: ball-mounted machine gun to starboard, visor to port.
    face = seat((0.0, DRIVER_FOOT_Y, 1.24), (0.0, -0.993, 0.117))
    ball = face @ Matrix.Translation((-0.585, 0.165, 0.0))
    kit.add(lathe("ball_mount", [(0.168, 0.0), (0.160, 0.050), (0.135, 0.085), (0.098, 0.105), (0.090, 0.090), (0.0, 0.090)], segments=36), paint, at=ball)
    kit.add(lathe("ball", [(0.088, 0.070), (0.080, 0.110), (0.055, 0.135), (0.0, 0.146)], segments=28), paint, at=ball)
    kit.add(lathe("machine_gun", [(0.022, 0.12), (0.022, 0.33), (0.016, 0.335), (0.016, 0.36), (0.0, 0.36)], segments=14), GUN_STEEL, at=ball)
    kit.box("ball_sight", (0.022, 0.030, 0.012), (-0.045, 0.02, 0.128), MARKING_BLACK, at=ball, bevel=0.0)
    visor = face @ Matrix.Translation((0.385, 0.155, 0.0))
    hood = [(0.0, -0.045), (0.050, -0.045), (0.072, -0.010), (0.072, 0.055), (0.035, 0.105), (0.0, 0.105)]
    across = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    kit.add(meshbuild.extrude_profile("visor_hood", hood, 0.45), paint, at=visor @ across, bevel=0.010)
    kit.box("visor_block", (0.37, 0.085, 0.045), (0, -0.090, 0.022), paint, at=visor, bevel=0.008)
    kit.box("visor_slit", (0.24, 0.010, 0.004), (0, -0.045, 0.045), MARKING_BLACK, at=visor, bevel=0.0)
    for x in (-0.255, 0.255):
        kit.box("visor_arm", (0.030, 0.11, 0.055), (x, 0.010, 0.026), paint, at=visor, bevel=0.008)

    # Bosch headlamp on the port guard. Its glass is the only glass on the
    # tank, so that the mirroring test can find it.
    lamp = Vector((1.055, -2.27, 1.42))
    kit.bar("lamp_stalk", [(lamp.x, lamp.y, GUARD_Z), (lamp.x, lamp.y, 1.36)], 0.016, paint, segments=10)
    kit.box("lamp_foot", (0.09, 0.09, 0.012), (lamp.x, lamp.y, GUARD_Z + 0.006), paint, bevel=0.003)
    kit.add(lathe("lamp", [(0.0, 0.085), (0.030, 0.080), (0.058, 0.050), (0.074, 0.0), (0.078, -0.045), (0.070, -0.050)], segments=26, axis="Y"), paint, at=Matrix.Translation(lamp))
    kit.add(lathe("lamp_glass", [(0.072, -0.044), (0.050, -0.056), (0.0, -0.062)], segments=26, axis="Y"), GLASS, at=Matrix.Translation(lamp))


def _build_hull_roof(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    for x, y in ((-0.655, -1.30), (0.600, -1.375)):
        at = _roof(x, y)
        kit.add(prism("crew_hatch", rounded_rect(0.51, 0.435, 0.035), 0.0, 0.022), paint, at=at, bevel=0.005)
        # The splash strip round three sides of it.
        for size, spot in (((0.60, 0.018, 0.032), (0, -0.275, 0.014)), ((0.018, 0.51, 0.032), (-0.291, -0.02, 0.014)), ((0.018, 0.51, 0.032), (0.291, -0.02, 0.014))):
            kit.box("hatch_strip", size, spot, paint, at=at, bevel=0.003)
        for px in (-0.145, 0.145):
            kit.box("hatch_strap", (0.036, 0.135, 0.012), (px, -0.150, 0.028), paint, at=at, bevel=0.003)
            kit.add(meshbuild.cylinder("hatch_hinge", 0.016, 0.105, center=(px, -0.240, 0.026), segments=10), paint, at=at)
        kit.add(prism("signal_flap", [(-0.035, -0.045), (0.050, 0.0), (-0.035, 0.045)], 0.020, 0.032), paint, at=at @ Matrix.Translation((0.15 if x < 0 else -0.15, 0.09, 0.0)), bevel=0.004)
    kit.bolts("roof_screws", [_roof(x, y) for x, y in ((-0.66, -1.63), (-0.49, -1.64), (-0.17, -1.64), (0.05, -1.60), (0.88, -1.68), (0.92, -1.62))], paint, radius=0.011, height=0.006)
    kit.add(lathe("turret_race", [(0.0, -0.02), (0.86, -0.02), (0.86, 0.035), (0.0, 0.035)], segments=64), paint, at=seat((0, TURRET_Y, 1.655)))


def _build_deck(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB

    def panel(name: str, x0: float, x1: float, y0: float, y1: float) -> None:
        kit.box(name, (x1 - x0 - 0.012, y1 - y0 - 0.012, 0.016), (0, 0, 0.005), paint, at=_roof((x0 + x1) / 2, (y0 + y1) / 2), bevel=0.003)

    panel("deck_starboard", -0.92, -0.28, 0.98, 2.23)
    panel("deck_middle", -0.28, 0.06, 1.20, 2.23)
    panel("deck_port", 0.06, 0.90, 1.22, 2.23)
    kit.bolts("deck_bolts", [_roof(x, 2.255) for x in (-0.86 + 0.108 * i for i in range(17))], paint, radius=0.011, height=0.008)
    kit.bolts("deck_side_bolts", [_roof(0.935, 1.05 + 0.13 * i) for i in range(10)], paint, radius=0.011, height=0.008)

    # Louvred air outlets, one each side, staggered fore and aft.
    for x, y, width, length in ((-0.64, 1.485, 0.37, 0.67), (0.535, 1.725, 0.37, 0.79)):
        at = _roof(x, y, lift=0.012)
        kit.add(prism("vent_well", rounded_rect(width, length, 0.03), 0.0, 0.006), MARKING_BLACK, at=at)
        count = round(length / 0.066)
        slat = meshbuild.box("slat", (width - 0.02, 0.046, 0.009), (0, 0, 0))
        tilt = Matrix.Rotation(math.radians(22), 4, "X")
        seats = [at @ Matrix.Translation((0, -length / 2 + (i + 0.5) * length / count, 0.018)) @ tilt for i in range(count)]
        kit.add(repeat(slat, seats, "vent_slats"), paint, smooth=None)
        for px in (-width / 2, 0.0, width / 2):
            kit.box("vent_rib", (0.016, length, 0.030), (px, 0, 0.014), paint, at=at, bevel=0.003)
    # Hatch hinges and lifting handles.
    for x, y, turn in ((-0.92, 1.27, 0), (-0.92, 1.67, 0), (-0.92, 2.08, 0), (0.06, 2.12, 0)):
        at = _roof(x, y, turn=turn, lift=0.013)
        kit.box("deck_hinge", (0.105, 0.060, 0.022), (0, 0, 0.008), paint, at=at, bevel=0.006)
        kit.add(meshbuild.cylinder("hinge_pin", 0.013, 0.12, center=(0, 0, 0.022), segments=10, axis="Y"), paint, at=at)
    for x, y in ((-0.31, 2.16), (-0.21, 2.16), (0.87, 2.16), (0.865, 1.32)):
        at = _roof(x, y, turn=90, lift=0.012)
        kit.bar("deck_handle", [(-0.045, 0, 0), (-0.040, 0, 0.026), (0.040, 0, 0.026), (0.045, 0, 0)], 0.007, paint, at=at)
    kit.add(lathe("water_cap", [(0.080, 0.0), (0.080, 0.018), (0.068, 0.026), (0.0, 0.028)], segments=26), paint, at=_roof(0.70, 1.10))


def _build_tail(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    rear = 2.44
    # The main silencer, a rusted drum across the plate, and its tail pipe.
    drum = [(0.0, -0.555), (0.075, -0.550), (0.125, -0.520), (0.150, -0.480), (0.150, 0.480), (0.125, 0.520), (0.075, 0.550), (0.0, 0.555)]
    at = Matrix.Translation((-0.24, 2.60, 1.115))
    kit.add(lathe("silencer", drum, segments=30, axis="X"), EXHAUST_RUST, at=at)
    for x in (-0.46, 0.22):
        kit.add(lathe("silencer_band", [(0.150, -0.022), (0.156, -0.022), (0.156, 0.022), (0.150, 0.022)], segments=30, axis="X", closed=True), paint, at=at @ Matrix.Translation((x, 0, 0)))
        kit.box("silencer_stay", (0.044, 0.16, 0.10), (-0.24 + x, rear + 0.05, 0.955), paint, bevel=0.006)
    pipe = [(-0.10, 2.62, 1.22), (-0.115, 2.63, 1.30), (-0.165, 2.66, 1.36)]
    kit.bar("tail_pipe", pipe, 0.042, EXHAUST_RUST, segments=16)
    kit.add(lathe("tail_bore", [(0.036, 0.0), (0.0, 0.001)], segments=16), MARKING_BLACK, at=seat((-0.1665, 2.6608, 1.362), (-0.55, 0.33, 0.66)))
    # The turret generator's own small silencer.
    kit.add(prism("small_silencer", [(x + 0.515, y + rear + 0.075) for x, y in rounded_rect(0.285, 0.145, 0.03)], 0.915, 1.185), EXHAUST_RUST, bevel=0.012)
    for x in (0.44, 0.585):
        kit.box("small_band", (0.036, 0.160, 0.290), (x, rear + 0.077, 1.05), paint, bevel=0.004)
    kit.box("smoke_box", (0.105, 0.09, 0.14), (0.77, rear + 0.045, 1.02), paint, bevel=0.010)

    # Bolted flanges, covers and couplings on the lower plate.
    for z in (0.535, 0.835):
        for side in (-1.0, 1.0):
            kit.box("tail_flange", (0.27, 0.022, 0.062), (side * 0.795, rear + 0.010, z), paint, bevel=0.004)
            kit.bolts("tail_bolts", [seat((side * x, rear + 0.021, z), (0, 1, 0)) for x in (0.70, 0.76, 0.83, 0.895)], paint, radius=0.012, height=0.011)
    kit.box("tail_rail", (0.72, 0.030, 0.100), (0.01, rear + 0.014, 0.555), paint, bevel=0.006)
    kit.bolts("rail_bolts", [seat((x, rear + 0.029, 0.560), (0, 1, 0)) for x in (-0.31, -0.23, -0.15, -0.07, 0.07, 0.17, 0.25, 0.33)], paint, radius=0.011)
    stand = seat((0, rear, 0), (0, 1, 0), turn=180.0)
    kit.add(prism("starter_cover", [(x + 0.16, z + 0.72) for x, z in rounded_rect(0.35, 0.17, 0.03)], 0.0, 0.016), paint, at=stand, bevel=0.004)
    kit.add(lathe("starter_boss", [(0.052, 0.0), (0.052, 0.030), (0.0, 0.034)], segments=22), paint, at=stand @ Matrix.Translation((0.16, 0.72, 0.012)))
    kit.add(prism("drain_cover", [(x - 0.305, z + 0.715) for x, z in rounded_rect(0.14, 0.15, 0.03)], 0.0, 0.016), paint, at=stand, bevel=0.004)
    kit.box("tow_bar", (0.055, 0.11, 0.30), (0.0, rear + 0.055, 0.62), paint, bevel=0.010)
    for side in (-1.0, 1.0):
        x = side * 0.655
        kit.box("tow_block", (0.13, 0.09, 0.13), (x, rear + 0.045, 0.69), paint, bevel=0.012)
        for dx in (-0.045, 0.045):
            kit.add(prism("tow_ear", [(rear + 0.05, 0.62), (rear + 0.17, 0.655), (rear + 0.19, 0.69), (rear + 0.17, 0.725), (rear + 0.05, 0.76)], -0.011, 0.011), paint, at=Matrix(((0, 0, 1, x + dx), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))), bevel=0.004)
        kit.add(meshbuild.cylinder("tow_pin", 0.016, 0.15, center=(x, rear + 0.145, 0.69), segments=10), TRACK_STEEL)
        # Guard brackets and the lifting hooks above.
        kit.box("guard_plate", (0.07, 0.020, 0.155), (side * 0.875, rear + 0.010, 1.09), paint, bevel=0.004)
        kit.bolts("guard_bolts", [seat((side * dx, rear + 0.020, z), (0, 1, 0)) for dx in (0.858, 0.892) for z in (1.04, 1.14)], paint, radius=0.010)
        hook = [(side * 0.42, 2.345, 1.44), (side * 0.42, 2.385, 1.47), (side * 0.42, 2.385, 1.55), (side * 0.42, 2.325, 1.56)]
        kit.bar("lift_hook", hook, 0.012, paint, segments=8)
    # Convoy distance lamp.
    lamp = seat((-0.50, 2.34, 1.38), (0, 0.97, 0.24))
    kit.add(lathe("convoy_lamp", [(0.085, 0.0), (0.090, 0.018), (0.080, 0.045), (0.0, 0.055)], segments=28), paint, at=lamp)
    kit.box("convoy_arm", (0.10, 0.10, 0.018), (0.10, 0.0, 0.008), paint, at=lamp, bevel=0.005)


# --- skirts -----------------------------------------------------------------


def _build_skirts(kit: Kit) -> None:
    plate, frame = GERMAN_DUNKELGELB_DUSTY, GERMAN_DUNKELGELB
    # Thin sheets that got knocked about: each hangs a few millimetres out of
    # line with its neighbour. Seeded, so every build is the same.
    rng = random.Random(1943)
    for side in (-1.0, 1.0):
        for index, (start, end) in enumerate(pairwise(SKIRT_JOINTS)):
            step = 0.007 * (index % 2)
            stations = [start - 0.012] + [y for y, *_ in SKIRT_LINE if start < y < end] + [end + 0.012]
            lean = [rng.uniform(-0.007, 0.007), rng.uniform(-0.007, 0.007)]
            path = []
            for y in stations:
                bottom, top = _line(SKIRT_LINE, y)
                out = lean[0] + (lean[1] - lean[0]) * (y - start) / (end - start)
                path.append((side * (SKIRT_X + step + out), y, bottom, top))
            kit.add(meshbuild.plan_wall("skirt", path, 0.007), plate, smooth=25.0)
            for sheet, along, height, radius, colour in SKIRT_CAMO:
                if sheet == index:
                    x = SKIRT_X + step + lean[0] + (lean[1] - lean[0]) * along + 0.004
                    normal = (side, -(lean[1] - lean[0]) / (end - start), 0.0)
                    seed = index * 10 + (side > 0)
                    patch = markings.camo_patch("skirt_camo", radius, markings.DECAL_LIFT, seed=seed)
                    spot = Matrix.Translation((side * x, start + (end - start) * along, height))
                    up = Vector((0.0, 0.30, 1.0)).normalized()
                    out = Vector(normal).normalized()
                    # Sprayed in slanting bands, taller than they are wide.
                    lie = Matrix((up.cross(out), up, out)).transposed().to_4x4() @ Matrix.Diagonal((0.72, 1.30, 1.0, 1.0))
                    kit.add(patch, colour, at=spot @ lie, smooth=None)
            # Hooks that drop over the rail, two to a sheet.
            if end - start > 0.5:
                for y in (start + 0.16, end - 0.16):
                    top = _line(SKIRT_LINE, y)[1]
                    rail = _line(RAIL, y)[0]
                    x = side * (SKIRT_X + step)
                    kit.box("skirt_hook", (0.010, 0.050, top - rail + 0.05), (x - side * 0.010, y, (top + rail) / 2), frame, bevel=0.002)
                    kit.bolts("hook_rivets", [seat((x + side * 0.004, y, rail + dz), (side, 0, 0)) for dz in (0.0, 0.045)], plate, radius=0.010, height=0.006)
        # The front sheet turns in toward the guard.
        nose = [(side * 1.500, -2.63, 0.98, 1.18), (side * SKIRT_X, -2.292, 0.775, 1.50)]
        kit.add(meshbuild.plan_wall("skirt_nose", nose, 0.007), plate)
        # Rail, its brackets off the roof, and the lower stand-offs.
        for (y0, z0), (y1, z1) in pairwise(RAIL):
            rail = meshbuild.loft_rings("skirt_rail", [[(side * 1.572, y, z - 0.022), (side * 1.602, y, z - 0.022), (side * 1.602, y, z + 0.018), (side * 1.572, y, z + 0.018)] for y, z in ((y0, z0), (y1, z1))])
            kit.add(rail, frame, smooth=None)
        for y in (-1.64, -0.55, 0.77, 1.925):
            inner = (_side_x(y) - 0.10) if y < 0.90 else 1.06
            root = _roof(side * inner, y).translation
            _strap(kit, "rail_bracket", root + Vector((0, 0, 0.006)), (side * 1.595, y, 1.585), 0.052, 0.010, frame)
            _strap(kit, "rail_strut", (side * (_side_x(y) if y < 0.9 else 1.19), y, 1.30), (side * 1.575, y, 1.55), 0.030, 0.010, frame)
            kit.bolts("bracket_bolt", [seat(tuple(root + Vector((side * 0.03, 0, 0.011))))], frame, radius=0.013, height=0.010)
        for y in (-2.0, -1.0, 0.03, 1.05, 2.01):
            _strap(kit, "standoff", (side * 1.42, y, 1.205), (side * 1.602, y, 1.190), 0.040, 0.008, frame)
            kit.box("standoff_lip", (0.008, 0.040, 0.050), (side * 1.604, y, 1.205), frame, bevel=0.0)


# --- stowage ----------------------------------------------------------------


def _build_stowage(kit: Kit) -> None:
    paint, dusty = GERMAN_DUNKELGELB, GERMAN_DUNKELGELB_DUSTY
    # Spare road wheels in their open bin on the port guard.
    for y in (-0.27, 0.215):
        _wheel_mesh(kit, Matrix.Translation((1.375, y, 1.475)), both=False, name="spare_wheel")
        kit.add(lathe("spare_back", [(0.0, -0.036), (0.226, -0.036), (WHEEL_RADIUS, -0.026), (WHEEL_RADIUS, 0.026), (0.226, 0.036), (0.0, 0.036)], segments=30, axis="X"), RUBBER, at=Matrix.Translation((1.285, y, 1.475)))
    for x in (1.235, 1.425):
        kit.box("wheel_bin", (0.010, 1.03, 0.140), (x, -0.028, GUARD_Z + 0.07), paint, bevel=0.002)
    for y in (-0.543, 0.487):
        kit.box("wheel_bin_end", (0.20, 0.010, 0.140), (1.33, y, GUARD_Z + 0.07), paint, bevel=0.002)
    for y in (-0.27, 0.215):
        kit.bar("wheel_bar", [(1.23, y, 1.475), (1.47, y, 1.475)], 0.012, TRACK_STEEL, segments=8)

    # Starboard: tool chest, with the jack ahead of it.
    chest = (-1.352, 0.175)
    kit.box("chest", (0.205, 0.70, 0.29), (chest[0], chest[1], GUARD_Z + 0.150), paint, bevel=0.010, segments=2)
    kit.box("chest_lid", (0.222, 0.72, 0.030), (chest[0], chest[1], GUARD_Z + 0.300), paint, bevel=0.008)
    for y in (-0.05, 0.40):
        kit.box("chest_strap", (0.228, 0.036, 0.315), (chest[0], y, GUARD_Z + 0.160), dusty, bevel=0.003)
        kit.box("chest_catch", (0.012, 0.050, 0.055), (chest[0] - 0.116, y, GUARD_Z + 0.235), TRACK_STEEL, bevel=0.003)
    x, z = -1.315, GUARD_Z + 0.075
    kit.box("jack_body", (0.085, 0.24, 0.10), (x, -1.02, z), dusty, bevel=0.015)
    kit.bar("jack_screw", [(x, -0.90, z), (x, -0.70, z)], 0.026, dusty, segments=12)
    kit.box("jack_head", (0.075, 0.075, 0.080), (x, -0.665, z), TRACK_STEEL, bevel=0.010)
    kit.bar("jack_rack", [(x, -1.13, z), (x, -1.36, z)], 0.024, TRACK_STEEL, segments=12)
    kit.box("jack_foot", (0.13, 0.030, 0.13), (x, -1.375, z), TRACK_STEEL, bevel=0.005)
    for y in (-1.25, -0.80):
        kit.box("jack_clamp", (0.13, 0.030, 0.13), (x, y, z - 0.012), paint, bevel=0.006)
    # Sledgehammer, starting crank and a long pry bar.
    z = GUARD_Z + 0.045
    kit.bar("hammer_haft", [(-1.185, -2.38, z), (-1.185, -1.78, z)], 0.021, WOOD, segments=8)
    kit.add(prism("hammer_head", rounded_rect(0.20, 0.095, 0.015), -0.045, 0.045), TRACK_STEEL, at=Matrix.Translation((-1.255, -2.43, z + 0.012)), bevel=0.012)
    kit.bar("crank", [(-1.055, -2.08, z), (-1.055, -1.72, z), (-1.060, -1.71, z), (-1.300, -1.71, z), (-1.305, -1.70, z), (-1.305, -1.43, z)], 0.016, TRACK_STEEL, segments=8)
    kit.bar("pry_bar", [(-1.340, 1.30, z), (-1.340, 2.22, z)], 0.017, TRACK_STEEL, segments=8)
    kit.add(lathe("wrench_ring", [(0.030, -0.014), (0.055, -0.014), (0.055, 0.014), (0.030, 0.014)], segments=20, closed=True), TRACK_STEEL, at=Matrix.Translation((-1.340, 1.250, z)))
    # Port: gun-cleaning rods, crowbar, extinguisher and shackles.
    for index in range(3):
        rod = 1.165 + index * 0.036
        kit.bar("cleaning_rod", [(rod, 1.02, 1.500 + (index % 2) * 0.02), (rod, 2.06, 1.480 + (index % 2) * 0.02)], 0.016, WOOD, segments=8)
    for y in (1.10, 1.36, 2.02):
        kit.box("rod_clip", (0.135, 0.032, 0.075), (1.200, y, 1.490), paint, bevel=0.006)
    kit.bar("crowbar", [(1.365, 0.93, z), (1.365, 2.12, z)], 0.015, TRACK_STEEL, segments=8)
    bottle = [(0.0, -0.17), (0.040, -0.165), (0.058, -0.14), (0.060, 0.13), (0.045, 0.165), (0.020, 0.18), (0.018, 0.23), (0.0, 0.23)]
    kit.add(lathe("extinguisher", bottle, segments=20, axis="Y"), dusty, at=Matrix.Translation((1.170, -2.02, GUARD_Z + 0.070)))
    for y in (-2.12, -1.94):
        kit.add(lathe("extinguisher_band", [(0.060, -0.016), (0.066, -0.016), (0.066, 0.016), (0.060, 0.016)], segments=20, axis="Y", closed=True), TRACK_STEEL, at=Matrix.Translation((1.170, y, GUARD_Z + 0.070)))
    for y, turn in ((-2.31, 20), (-2.12, 200)):
        loop = [(math.cos(a) * 0.062, math.sin(a) * 0.075, 0.0) for a in (math.radians(d) for d in range(-60, 241, 25))]
        kit.bar("shackle", loop, 0.017, TRACK_STEEL, at=Matrix.Translation((1.335, y, GUARD_Z + 0.022)) @ Matrix.Rotation(math.radians(turn), 4, "Z"), segments=8)
    # Aerial base in its folding trough.
    kit.box("aerial_box", (0.125, 0.125, 0.10), (1.165, 2.22, 1.535), paint, bevel=0.010)
    kit.add(lathe("aerial_foot", [(0.046, 0.0), (0.040, 0.030), (0.022, 0.045), (0.022, 0.080), (0.010, 0.095), (0.0, 0.095)], segments=18), RUBBER, at=seat((1.165, 2.22, 1.585)))
    kit.bar("aerial", [(1.165, 2.22, 1.67), (1.165, 2.22, 2.25)], 0.006, TRACK_STEEL)
    # Track links stowed on edge against the superstructure side.
    stack = [Matrix.Translation((1.195 + 0.0, -1.24 + i * 0.115, 1.50)) @ Matrix.Rotation(math.pi / 2, 4, "Y") for i in range(3)]
    links = repeat(_link("spare"), [m @ Matrix.Diagonal((0.72, 1, 1, 1)) for m in stack], "side_links")
    kit.add(links, EXHAUST_RUST, smooth=30.0)
    kit.box("link_shelf", (0.12, 0.38, 0.012), (1.195, -1.125, 1.352), paint, bevel=0.002)


# --- turret -----------------------------------------------------------------


def _build_turret(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    base = [(0.790, -0.905), (0.990, 0.080), (0.800, 0.800), (0.500, 0.970)]
    roof = [(0.690, -0.800, 2.195), (0.690, 0.020, 2.285), (0.530, 0.790, 2.285), (0.420, 0.930, 2.285)]
    verts = [(x, y, TURRET_BASE_Z) for x, y in base] + [(-x, y, TURRET_BASE_Z) for x, y in base] + roof + [(-x, y, z) for x, y, z in roof]
    b, bs, r, rs = 0, 4, 8, 12
    faces = [[b + 3, b + 2, b + 1, b, bs, bs + 1, bs + 2, bs + 3], [r, r + 1, rs + 1, rs], [r + 1, r + 2, r + 3, rs + 3, rs + 2, rs + 1], [b, r, rs, bs], [b + 3, bs + 3, rs + 3, r + 3]]
    for low, high in ((b, r), (bs, rs)):
        faces += [[low + i, low + i + 1, high + i + 1, high + i] for i in range(3)]
    kit.add(meshbuild.mesh_from_pydata("turret", verts, faces), paint, bevel=0.010, segments=2, smooth=14.0)
    kit.add(lathe("turret_foot", [(0.0, 0.0), (0.84, 0.0), (0.84, 0.035), (0.0, 0.035)], segments=60), paint, at=Matrix.Translation((0, TURRET_Y, TURRET_BASE_Z - 0.012)))

    _build_turret_sides(kit)
    _build_turret_roof(kit)
    _build_cupola(kit)
    _build_gun(kit)
    _build_turret_skirt(kit)

    # The stowage bin behind, round-backed, with a sloping lid.
    back = [(0.555, 0.93), (0.555, 1.50), (0.500, 1.590), (0.400, 1.675), (0.260, 1.735), (0.120, 1.762), (0.0, 1.768)]
    plan = [*back, *[(-x, y) for x, y in reversed(back[:-1])]]
    rings = [[(x, y, 1.745) for x, y in plan], [(x, y, 2.262 - (y - 0.93) * 0.052) for x, y in plan]]
    kit.add(meshbuild.loft_rings("stowage_bin", rings), GERMAN_DUNKELGELB_DUSTY, bevel=0.008, smooth=28.0)
    lid = [[(x * 1.022, y + (0.012 if y > 1.4 else 0.0), 2.262 - (y - 0.93) * 0.052 + lift) for x, y in plan] for lift in (-0.022, 0.010)]
    kit.add(meshbuild.loft_rings("bin_lid", lid), GERMAN_DUNKELGELB_DUSTY, bevel=0.003, smooth=28.0)
    for x in (-0.40, 0.0, 0.40):
        kit.box("bin_hinge", (0.075, 0.110, 0.016), (x, 1.28, 2.258), GERMAN_DUNKELGELB_DUSTY, bevel=0.004)
    kit.bar("bin_seam", [(-0.55, 1.285, 2.254), (0.55, 1.285, 2.254)], 0.006, GERMAN_DUNKELGELB_DUSTY)


def _build_turret_sides(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    for side in (-1.0, 1.0):
        # Two-leaf escape hatch in the after side face.
        a, b = Vector((side * 0.990, 0.080, TURRET_BASE_Z)), Vector((side * 0.800, 0.800, TURRET_BASE_Z))
        c = Vector((side * 0.690, 0.020, 2.285))
        along = (b - a).normalized()
        normal = along.cross(c - a).normalized()
        if normal.x * side < 0:
            normal.negate()
        up = normal.cross(along)
        if up.z < 0:
            up.negate()
        middle = (a + b) / 2 + up * 0.33 * 1.0
        frame = Matrix.Translation(middle) @ Matrix((up.cross(normal), up, normal)).transposed().to_4x4()
        for offset in (-0.150, 0.150):
            kit.add(prism("side_hatch", [(x + offset, y) for x, y in rounded_rect(0.290, 0.440, 0.04)], -0.005, 0.030), paint, at=frame, bevel=0.006)
        for offset in (-0.310, 0.310):
            for y in (-0.13, 0.13):
                kit.add(meshbuild.cylinder("side_hinge", 0.017, 0.095, center=(offset, y, 0.030), axis="Y", segments=10), paint, at=frame)
        kit.box("side_port", (0.130, 0.075, 0.030), (-0.150, 0.06, 0.042), paint, at=frame, bevel=0.008)
        kit.box("side_slit", (0.085, 0.010, 0.004), (-0.150, 0.06, 0.058), MARKING_BLACK, at=frame, bevel=0.0)
        kit.add(lathe("pistol_port", [(0.034, 0.0), (0.034, 0.026), (0.018, 0.036), (0.0, 0.036)], segments=18), paint, at=frame @ Matrix.Translation((0.150, 0.06, 0.028)))
        kit.bar("hatch_grip", [(0.10, -0.10, 0.028), (0.10, -0.10, 0.055), (0.20, -0.10, 0.055), (0.20, -0.10, 0.028)], 0.008, paint, at=frame)


def _build_turret_roof(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB

    def top(x: float, y: float) -> Matrix:
        if y >= 0.02:
            return seat((x, y, 2.285))
        slope = (2.285 - 2.195) / 0.82
        return seat((x, y, 2.285 + (y - 0.02) * slope), (0, -slope, 1))

    kit.add(markings.camo_patch("roof_camo", 0.30, markings.DECAL_LIFT, seed=51), GERMAN_CAMO_BROWN, at=top(0.26, -0.38), smooth=None)

    # Fume extractor cover, screws, and the loader's signal port.
    kit.add(lathe("fan_cover", [(0.133, 0.0), (0.133, 0.012), (0.122, 0.020), (0.0, 0.022)], segments=32), paint, at=top(-0.31, -0.255))
    kit.bolts("fan_bolts", [top(-0.31 + math.cos(a) * 0.105, -0.255 + math.sin(a) * 0.105) @ Matrix.Translation((0, 0, 0.018)) for a in (math.pi / 3 * i for i in range(6))], paint, radius=0.009, height=0.007)
    kit.bolts("roof_screws", [top(x, y) for x, y in ((-0.63, -0.08), (-0.63, -0.01), (0.0, -0.08), (0.0, -0.01), (0.31, -0.08), (0.31, -0.01), (0.62, -0.08), (0.62, -0.01), (0.53, -0.73), (0.53, -0.66), (0.62, -0.73), (0.62, -0.66))], paint, radius=0.010, height=0.007)
    for side in (-1.0, 1.0):
        kit.add(prism("lift_eye", [(-0.045, 0.0), (0.045, 0.0), (0.020, 0.055), (-0.020, 0.055)], -0.010, 0.010), paint, at=top(side * 0.72, -0.70) @ Matrix.Rotation(math.pi / 2, 4, "X"), bevel=0.004)
        # The flat ties that carry the turret skirt.
        for (x0, y0), (x1, y1, z1) in (((0.55, -0.50), (1.045, -0.645, 2.195)), ((0.625, -0.03), (1.125, -0.215, 2.210)), ((0.50, 0.74), (1.030, 0.905, 2.225))):
            root = top(side * x0, y0).translation + Vector((0, 0, 0.007))
            _strap(kit, "skirt_tie", root, (side * x1, y1, z1), 0.050, 0.009, paint)
            kit.bolts("tie_bolts", [seat(tuple(root + Vector((side * d, 0, 0.005)))) for d in (0.02, 0.06)], paint, radius=0.010, height=0.008)


def _build_cupola(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    at = Matrix.Translation((0, CUPOLA_Y, 0))
    kit.add(lathe("cupola_base", [(0.0, 2.28), (0.478, 2.28), (0.478, 2.335), (0.465, 2.348), (0.0, 2.348)], segments=60), paint, at=at)
    body = [(0.290, 2.34), (0.408, 2.34), (0.432, 2.435), (0.436, 2.442), (0.426, 2.505), (0.392, 2.540), (0.384, 2.545), (0.384, 2.600), (0.372, 2.608), (0.290, 2.608)]
    kit.add(lathe("cupola", body, segments=60, closed=True), paint, at=at, smooth=25.0)
    # Five vision blocks behind sliding armoured shutters.
    for index in range(5):
        turn = Matrix.Rotation(2 * math.pi * index / 5 - math.pi / 2, 4, "Z")
        shutter = meshbuild.loft_rings("vision_block", [
            [(0.405, -0.120, 2.365), (0.448, -0.105, 2.372), (0.448, 0.105, 2.372), (0.405, 0.120, 2.365)],
            [(0.420, -0.120, 2.440), (0.462, -0.105, 2.440), (0.462, 0.105, 2.440), (0.420, 0.120, 2.440)],
            [(0.405, -0.115, 2.512), (0.440, -0.100, 2.505), (0.440, 0.100, 2.505), (0.405, 0.115, 2.512)],
        ])
        kit.add(shutter, paint, at=at @ turn, bevel=0.006)
        kit.box("vision_slit", (0.010, 0.150, 0.014), (0.460, 0, 2.442), MARKING_BLACK, at=at @ turn, bevel=0.0)
    # One-piece lid on its hinge, with the machine-gun rail round the rim.
    kit.add(lathe("cupola_lid", [(0.284, 2.585), (0.284, 2.612), (0.270, 2.622), (0.12, 2.630), (0.0, 2.632)], segments=48), paint, at=at)
    kit.box("lid_hinge", (0.085, 0.105, 0.035), (0.300, 0.0, 2.622), paint, at=at, bevel=0.008)
    kit.bar("lid_grip", [(-0.10, -0.06, 2.625), (-0.10, -0.055, 2.655), (-0.10, 0.055, 2.655), (-0.10, 0.06, 2.625)], 0.009, paint, at=at, segments=8)
    kit.bolts("cupola_bolts", [at @ Matrix.Translation((math.cos(a) * 0.330, math.sin(a) * 0.330, 2.607)) for a in (2 * math.pi * (i + 0.5) / 10 for i in range(10))], paint, radius=0.010, height=0.007)
    kit.box("sight_vane", (0.012, 0.012, 0.075), (0.0, -0.44, 2.375), paint, at=at, bevel=0.0)


def _build_gun(kit: Kit) -> None:
    paint = GERMAN_DUNKELGELB
    # The mantlet: a flat shield leaning back with the turret front. It runs
    # further to starboard, to cover the coaxial machine gun.
    lean = seat((0, -0.905, 1.735), (0, -0.980, 0.198))
    kit.add(prism("shield", [(x - 0.055, y + 0.215) for x, y in rounded_rect(0.785, 0.430, 0.015)], 0.0, 0.105), paint, at=lean, bevel=0.014, segments=2)
    for x in (-0.470, 0.365):
        cheek = [(-0.045, 0.06), (0.045, 0.02), (0.045, 0.41), (-0.045, 0.37)] if x < 0 else [(-0.045, 0.02), (0.045, 0.06), (0.045, 0.37), (-0.045, 0.41)]
        kit.add(prism("shield_cheek", [(x + px, py) for px, py in cheek], 0.0, 0.070), paint, at=lean, bevel=0.010)
    gun = Matrix.Translation((0, 0, GUN_Z))

    # The recoil housing: slab-sided, chamfered, bolted on through a flange.
    def octagon(half: float, tall: float, y: float) -> list[tuple[float, float, float]]:
        cut = 0.085
        return [(half, y, -tall + cut), (half, y, tall - cut), (half - cut, y, tall), (-half + cut, y, tall), (-half, y, tall - cut), (-half, y, -tall + cut), (-half + cut, y, -tall), (half - cut, y, -tall)]

    kit.add(meshbuild.loft_rings("housing", [octagon(0.205, 0.128, -1.385), octagon(0.232, 0.138, -1.22), octagon(0.245, 0.142, -0.90)]), paint, at=gun, bevel=0.012, segments=2, smooth=30.0)
    kit.add(meshbuild.loft_rings("housing_flange", [octagon(0.226, 0.146, -1.418), octagon(0.226, 0.146, -1.375)]), paint, at=gun, bevel=0.006)
    kit.bolts("housing_bolts", [gun @ seat((x, -1.418, z), (0, -1, 0)) for x in (-0.175, 0.175) for z in (-0.085, 0.085)], paint, radius=0.020, height=0.016)

    s = BARREL_SCALE
    sleeve = [(0.0, -1.38), (0.115, -1.38), (0.115, -1.905), (0.108, -1.965), (0.090, -1.972), (0.0, -1.972)]
    kit.add(lathe("sleeve", sleeve, segments=36, axis="Y"), paint, at=gun)
    barrel = [(0.0, -1.95), (0.0625 * s, -1.95), (0.0610 * s, -2.875), (0.0580 * s, -2.880), (0.0560 * s, -3.640), (0.0, -3.640)]
    kit.add(lathe("barrel", barrel, segments=32, axis="Y"), paint, at=gun)

    # Double-baffle muzzle brake: two flared collars with open sides between.
    collar = [(0.040, -3.62), (0.064 * s, -3.62), (0.064 * s, -3.72), (0.070 * s, -3.77), (0.108, -3.855), (0.116, -3.865), (0.116, -3.900), (0.104, -3.908), (0.040, -3.908)]
    kit.add(lathe("brake_rear", collar, segments=32, axis="Y", closed=True), GUN_STEEL, at=gun)
    front = [(0.042, -3.990), (0.104, -3.990), (0.116, -4.002), (0.116, -4.035), (0.100, -4.058), (0.060, -4.060), (0.042, -4.050)]
    kit.add(lathe("brake_front", front, segments=32, axis="Y", closed=True), GUN_STEEL, at=gun)
    for sign in (-1.0, 1.0):
        web = [(math.cos(a) * r, math.sin(a) * r * sign) for r, angles in ((0.104, range(48, 133, 12)), (0.056, range(132, 47, -12))) for a in (math.radians(d) for d in angles)]
        rings = [[(x, y, z) for x, z in web] for y in (-3.998, -3.90)]
        kit.add(meshbuild.loft_rings("brake_web", rings), GUN_STEEL, at=gun, smooth=30.0)

    # Coaxial machine gun, the gunner's sight, and the loader's vision port.
    kit.add(lathe("coaxial", [(0.0, 0.10), (0.040, 0.10), (0.036, 0.13), (0.018, 0.14), (0.018, 0.185), (0.0, 0.185)], segments=20), GUN_STEEL, at=lean @ Matrix.Translation((-0.335, 0.225, 0.0)))
    kit.add(lathe("sight_port", [(0.026, 0.0), (0.026, 0.012), (0.0, 0.013)], segments=16), MARKING_BLACK, at=lean @ Matrix.Translation((0.445, 0.250, 0.0)))
    for x in (-0.575, 0.575):
        port = lean @ Matrix.Translation((x, 0.265, 0.0))
        kit.add(prism("vision_port", [(-0.080, -0.055), (-0.045, -0.085), (0.045, -0.085), (0.080, -0.055), (0.080, 0.055), (0.045, 0.085), (-0.045, 0.085), (-0.080, 0.055)], -0.01, 0.052, taper=0.72), paint, at=port, bevel=0.006)


def _build_turret_skirt(kit: Kit) -> None:
    plate = GERMAN_DUNKELGELB_DUSTY
    frame = GERMAN_DUNKELGELB
    for side in (-1.0, 1.0):
        # Front run, the doors over the side hatches, and the rear curve.
        runs = (TURRET_SKIRT[:5], TURRET_SKIRT[4:7], TURRET_SKIRT[6:])
        for index, run in enumerate(runs):
            proud = 1.006 if index == 1 else 1.0
            path = [(side * x * proud, y, TURRET_SKIRT_Z if x > 0.7 or y > 0 else TURRET_SKIRT_Z + 0.02, top) for x, y, top in run]
            kit.add(meshbuild.plan_wall("turret_skirt", path, 0.007), plate, smooth=30.0)
        # Strap over the gap where the two door leaves meet.
        x, y, _ = TURRET_SKIRT[5]
        kit.box("door_strip", (0.010, 0.045, 0.485), (side * (x + 0.012), y, 1.967), plate, bevel=0.002)
        for jx, jy, _ in (TURRET_SKIRT[4], TURRET_SKIRT[6]):
            for z in (1.82, 2.12):
                kit.box("door_hinge", (0.014, 0.135, 0.030), (side * (jx + 0.010), jy, z), frame, bevel=0.003)
                kit.add(meshbuild.cylinder("hinge_pin", 0.009, 0.050, center=(side * (jx + 0.018), jy, z), axis="Z", segments=8), frame)
        # The cross, on the flat of the front run.
        (x0, y0, _), (x1, y1, _) = TURRET_SKIRT[2], TURRET_SKIRT[3]
        spot = (side * ((x0 + x1) / 2 + 0.004), (y0 + y1) / 2 + 0.05, 1.955)
        normal = (side * (y1 - y0), -(x1 - x0), 0.0)
        for mark, colour in zip(markings.balkenkreuz("cross", 0.17, 0.0), (MARKING_BLACK, MARKING_WHITE)):
            kit.add(mark, colour, at=seat(spot, normal), smooth=None)
        kit.bolts("skirt_rivets", [seat((side * (px + 0.004), py, z), (side, -0.15, 0)) for px, py in ((1.035, -0.83), (1.137, -0.27)) for z in (1.80, 1.96, 2.10)], plate, radius=0.010, height=0.006)


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Panzer IV as a hull with a traversing turret."""
    hull = Kit("hull")
    _build_running_gear(hull)
    _build_hull(hull)
    turret = Kit("turret")
    _build_turret(turret)
    # From the drawing's heights to the ground plane.
    for part in (*hull.parts, *turret.parts):
        meshbuild.translate(part, (0.0, 0.0, -GROUND_Z))
    return [
        assembly.Group(assembly.ROOT, hull.parts),
        assembly.Group("turret", turret.parts, pivot=(0.0, TURRET_Y, TURRET_BASE_Z - GROUND_Z), parent=assembly.ROOT),
    ]
