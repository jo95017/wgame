"""Bedford QLD 3-ton 4x4 general service lorry, British, 1944.

A close-up model, measured from ``reference/bedfordfourview.jpg`` at
81.0 px/m. What makes it a QL:

* **Forward control**: a short, tall cab with the driver over the engine,
  its sides tapering in toward a snub radiator cowl.
* **Curved front mudguards standing clear of the cab**, wide of its sides.
* **The gap behind the cab**, holding the spare wheel, a locker and a tank.
* **A square canvas tilt** on hoops, roped down to a wooden body.
* **The observation hatch** on the cab roof, over the passenger to port. It
  is the one one-sided feature big enough to see, so it doubles as the
  mirror check.

The drawing shows one headlamp, to starboard, as blackout rules left it.
Earlier models had two, and mudguards cut into the side of a square cab.

No recognition star: soft-skins carried theirs on their sides, too small to
read here, and the aerial star on a cab roof was never right for this vehicle.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector

from ..core import assembly, meshbuild
from ..core.detail import Kit, lathe, prism, repeat, rounded_rect, seat, smooth_path
from ..core.palette import (
    BRITISH_OLIVE,
    BRITISH_OLIVE_DARK,
    BRITISH_OLIVE_DUSTY,
    BRITISH_TILT_GREEN,
    EXHAUST_RUST,
    GLASS,
    MARKING_BLACK,
    MARKING_WHITE,
    RUBBER,
    TRACK_STEEL,
    WOOD,
)
from ..core.wheels import road_wheel
from ..registry import VehicleSpec

# --- running gear -----------------------------------------------------------

WHEEL_RADIUS = 0.505
WHEEL_WIDTH = 0.265
WHEEL_X = 0.890
FRONT_AXLE_Y, REAR_AXLE_Y = -1.996, 1.636
RAIL_X = 0.420
RAIL_Z = (0.760, 0.965)

# --- cab --------------------------------------------------------------------

# The cab's plan at a series of heights: (z, front y, rear y, half-width at
# the front, half-width at the rear). It leans back above the scuttle and
# rounds over into the roof.
CAB = (
    (1.200, -2.610, -1.390, 0.690, 0.870),
    (1.900, -2.572, -1.390, 0.700, 0.875),
    (2.450, -2.440, -1.392, 0.722, 0.875),
    (2.530, -2.400, -1.410, 0.705, 0.850),
    (2.585, -2.320, -1.460, 0.640, 0.780),
    (2.618, -2.200, -1.540, 0.500, 0.620),
    (2.632, -2.000, -1.660, 0.250, 0.320),
)
# The radiator cowl ahead of it: (z, front y, half-width of the flat front,
# half-width where it meets the scuttle).
COWL = (
    (0.860, -2.660, 0.400, 0.540),
    (0.930, -2.800, 0.420, 0.560),
    (1.060, -2.868, 0.435, 0.585),
    (1.220, -2.856, 0.440, 0.610),
    (1.690, -2.800, 0.430, 0.665),
    (1.795, -2.750, 0.400, 0.675),
    (1.860, -2.620, 0.360, 0.685),
)
GUARD_CENTRE = (-1.930, 0.640)
GUARD_RADIUS = 0.685
GUARD_X = (0.680, 1.095)
HATCH = (0.365, -1.857)
HATCH_RADIUS = 0.330

# --- body and tilt ----------------------------------------------------------

BODY_HALF = 1.105
BODY_Y = (-0.912, 2.895)
BODY_Z = (1.075, 1.862)
POSTS_Y = (-0.885, 0.110, 1.110, 2.287, 2.867)
HOOPS_Y = (-0.900, 1.110, 2.880)
TILT_HALF = 1.128
TILT_TOP = 2.985
TILT_FOOT = 1.710


# --- shared shapes ----------------------------------------------------------


def _cab_half(y: float, level: int = 1) -> float:
    """Half the cab's width at ``y``, on one of the levels in :data:`CAB`."""
    _, front, rear, narrow, wide = CAB[level]
    return narrow + (wide - narrow) * (y - front) / (rear - front)


def _cab_side(side: float, y: float, z: float) -> Matrix:
    """A seat on the cab's side: local X runs aft to port, local Y up."""
    _, front, rear, narrow, wide = CAB[1]
    along = Vector((side * (wide - narrow), rear - front, 0)).normalized() * side
    up = Vector((0, 0, 1))
    normal = along.cross(up)
    spot = (side * _cab_half(y), y, z)
    return Matrix.Translation(spot) @ Matrix((along, up, normal)).transposed().to_4x4()


def _screen(x: float, z: float) -> Matrix:
    """A seat on the windscreen's plane: local Y runs up it."""
    (z0, y0, *_), (z1, y1, *_) = CAB[1], CAB[2]
    slope = (y1 - y0) / (z1 - z0)
    return seat((x, y0 + (z - z0) * slope, z), (0, -1, slope))


def _frame(kit: Kit, name: str, outline: list[tuple[float, float]], at: Matrix, radius: float, swatch) -> None:
    """A bead run round a closed outline: a window or hatch surround."""
    kit.bar(name, [(x, y, 0.0) for x, y in [*outline, outline[0]]], radius, swatch, at=at)


# --- running gear -----------------------------------------------------------


def _build_chassis(kit: Kit) -> None:
    dusty = BRITISH_OLIVE_DUSTY
    for y in (FRONT_AXLE_Y, REAR_AXLE_Y):
        road_wheel(kit, "wheel", Matrix.Translation((WHEEL_X, y, WHEEL_RADIUS)), radius=WHEEL_RADIUS, width=WHEEL_WIDTH, rim=0.285, paint=BRITISH_OLIVE, lugs=36, studs=8, dish=0.050, mirror=True)
        # Banjo axle with the differential offset to starboard.
        kit.add(lathe("axle", [(0.0, -0.76), (0.058, -0.76), (0.058, -0.36), (0.085, -0.30), (0.085, 0.16), (0.058, 0.26), (0.058, 0.76), (0.0, 0.76)], segments=20, axis="X"), dusty, at=Matrix.Translation((0, y, WHEEL_RADIUS)))
        kit.add(lathe("differential", [(0.0, -0.13), (0.110, -0.12), (0.175, -0.055), (0.185, -0.010), (0.185, 0.010), (0.175, 0.055), (0.110, 0.12), (0.0, 0.13)], segments=30, axis="X"), dusty, at=Matrix.Translation((-0.12, y, WHEEL_RADIUS)))
        turns = [Matrix.Rotation(2 * math.pi * i / 12, 4, "X") for i in range(12)]
        kit.add(repeat(meshbuild.box("bolt", (0.034, 0.018, 0.014), (0, 0, 0.187)), turns, "differential_bolts"), dusty, at=Matrix.Translation((-0.12, y, WHEEL_RADIUS)), smooth=None)
        kit.both(lathe("brake_drum", [(0.0, -0.09), (0.215, -0.09), (0.225, -0.075), (0.225, 0.0), (0.0, 0.0)], segments=32, axis="X"), dusty, at=Matrix.Translation((WHEEL_X - 0.075, y, WHEEL_RADIUS)))
        # Semi-elliptic springs, curving up to shackles on the frame.
        for leaf in range(7):
            reach = 0.62 - leaf * 0.075
            points = [(y + reach * t, WHEEL_RADIUS + 0.150 - leaf * 0.013 + 0.110 * (reach * t / 0.62) ** 2) for t in (i / 5 - 1 for i in range(11))]
            strip = [*points, *[(py, pz - 0.011) for py, pz in reversed(points)]]
            kit.both(meshbuild.extrude_profile("leaf", strip, 0.064, x_center=0.500), dusty)
        for end in (-0.62, 0.62):
            kit.both(meshbuild.box("shackle", (0.080, 0.060, 0.130), (0.500, y + end, WHEEL_RADIUS + 0.305)), dusty, bevel=0.012)
        for dy in (-0.05, 0.05):
            kit.both(meshbuild.rod("u_bolt", (0.500, y + dy, WHEEL_RADIUS - 0.075), (0.500, y + dy, WHEEL_RADIUS + 0.175), 0.048, segments=8), dusty)

    # Channel-section side rails and cross-members.
    low, high = RAIL_Z
    kit.both(meshbuild.box("rail_web", (0.010, 5.42, high - low), (RAIL_X + 0.035, 0.050, (low + high) / 2)), dusty)
    for z in (low, high):
        kit.both(meshbuild.box("rail_flange", (0.075, 5.42, 0.010), (RAIL_X, 0.050, z)), dusty)
    for y in (-2.55, -1.35, -0.35, 0.65, 1.05, 2.15, 2.74):
        kit.box("cross_member", (RAIL_X * 2, 0.070, 0.130), (0, y, (low + high) / 2), dusty, bevel=0.006)
    # Transfer box amidships and its two propeller shafts.
    kit.box("transfer_box", (0.34, 0.26, 0.31), (-0.08, -0.190, 0.660), dusty, bevel=0.030, segments=2)
    kit.add(repeat(meshbuild.box("fin", (0.36, 0.010, 0.300), (0, 0, 0)), [Matrix.Translation((-0.08, -0.29 + i * 0.033, 0.655)) for i in range(7)], "transfer_fins"), dusty, smooth=None)
    for start, end in (((-0.12, -0.33, 0.640), (-0.12, FRONT_AXLE_Y + 0.16, 0.530)), ((-0.12, -0.05, 0.640), (-0.12, REAR_AXLE_Y - 0.16, 0.530))):
        kit.add(meshbuild.rod("propshaft", start, end, 0.036, segments=14), dusty)
        for end_point in (start, end):
            kit.add(lathe("joint", [(0.0, -0.045), (0.050, -0.045), (0.060, 0.0), (0.050, 0.045), (0.0, 0.045)], segments=14, axis="Y"), dusty, at=Matrix.Translation(end_point))
    # The engine's underside, silencer and tail pipe.
    kit.box("sump", (0.40, 0.95, 0.26), (0.02, -1.980, 0.800), dusty, bevel=0.030, segments=2)
    kit.add(lathe("silencer", [(0.0, -0.30), (0.075, -0.29), (0.088, -0.26), (0.088, 0.26), (0.075, 0.29), (0.0, 0.30)], segments=22, axis="Y"), EXHAUST_RUST, at=Matrix.Translation((-0.660, 0.420, 0.700)))
    kit.bar("tail_pipe", [(-0.66, 0.70, 0.70), (-0.66, 0.95, 0.72), (-0.80, 1.06, 0.72), (-1.02, 1.08, 0.70)], 0.028, EXHAUST_RUST, segments=12)
    # Rear pintle and its spring housing.
    kit.box("pintle_plate", (0.26, 0.030, 0.180), (0, 2.785, 0.840), dusty, bevel=0.008)
    kit.bar("pintle", smooth_path([(0, 2.80, 0.84), (0, 2.88, 0.84), (0, 2.935, 0.82), (0, 2.935, 0.77), (0, 2.885, 0.765)], 3), 0.022, TRACK_STEEL, segments=10)
    # Front towing eyes on the ends of the frame.
    for x in (-RAIL_X, RAIL_X):
        kit.add(lathe("tow_eye", [(0.032, -0.018), (0.062, -0.018), (0.062, 0.018), (0.032, 0.018)], segments=20, axis="X", closed=True), TRACK_STEEL, at=Matrix.Translation((x, -2.720, 0.780)))
    kit.box("front_beam", (1.30, 0.060, 0.120), (0, -2.640, 0.840), dusty, bevel=0.010)


# --- cab --------------------------------------------------------------------


def _build_cab(kit: Kit) -> None:
    paint = BRITISH_OLIVE

    def ring(level) -> list[tuple[float, float, float]]:
        z, front, rear, narrow, wide = level
        depth = rear - front
        # A rounded rear corner; the front one is a sharp pillar.
        port = [(narrow, front, z), (narrow + (wide - narrow) * 0.90, front + depth * 0.90, z), (wide * 0.985, rear - depth * 0.040, z), (wide * 0.940, rear - depth * 0.006, z), (wide * 0.860, rear, z)]
        return [*port, *[(-x, y, h) for x, y, h in reversed(port)]]

    kit.add(meshbuild.loft_rings("cab", [ring(level) for level in CAB]), paint, smooth=38.0)

    def cowl_ring(level) -> list[tuple[float, float, float]]:
        z, front, flat, wide = level
        port = [(flat * 0.80, front, z), (flat, front + 0.022, z), (flat + (wide - flat) * 0.30, front + 0.075, z), (wide, -2.590, z), (wide, -2.480, z)]
        return [*port, *[(-x, y, h) for x, y, h in reversed(port)]]

    kit.add(meshbuild.loft_rings("cowl", [cowl_ring(level) for level in COWL]), paint, smooth=38.0)
    # Splash panels closing the sides below the doors, between cab and guard.
    kit.box("cab_floor", (1.36, 1.22, 0.36), (0, -2.010, 1.060), paint, bevel=0.010)

    _build_grille(kit)
    _build_glazing(kit)
    _build_doors(kit)

    # The observation hatch. Only this is in the dark olive, so the mirroring
    # test can find it.
    at = Matrix.Translation((*HATCH, 0))
    r = HATCH_RADIUS
    collar = [(r - 0.045, 2.590), (r - 0.012, 2.590), (r - 0.012, 2.690), (r + 0.006, 2.696), (r + 0.006, 2.710), (r - 0.045, 2.710)]
    kit.add(lathe("hatch_ring", collar, segments=52, closed=True), BRITISH_OLIVE_DARK, at=at)
    kit.add(lathe("hatch_cover", [(r - 0.044, 2.680), (r - 0.044, 2.692), (0.12, 2.706), (0.0, 2.708)], segments=52), BRITISH_OLIVE_DARK, at=at)
    kit.bolts("hatch_bolts", [seat((HATCH[0] + math.cos(a) * (r - 0.020), HATCH[1] + math.sin(a) * (r - 0.020), 2.710)) for a in (2 * math.pi * i / 16 for i in range(16))], BRITISH_OLIVE_DARK, radius=0.010, height=0.007)


def _build_grille(kit: Kit) -> None:
    paint = BRITISH_OLIVE
    # The radiator's face leans with the cowl.
    (z0, y0, *_), (z1, y1, *_) = COWL[3], COWL[4]
    slope = (y1 - y0) / (z1 - z0)
    at = seat((0, y0 + (1.405 - z0) * slope, 1.405), (0, -1, slope))
    kit.add(prism("radiator", rounded_rect(0.735, 0.740, 0.040), -0.02, 0.008), MARKING_BLACK, at=at)
    bar = meshbuild.box("bar", (0.005, 0.725, 0.010), (0, 0, 0.011))
    kit.add(repeat(bar, [Matrix.Translation((-0.345 + i * 0.030, 0, 0)) for i in range(24)], "grille_bars"), BRITISH_OLIVE, at=at, smooth=None)
    for up in (-0.18, 0.0, 0.18):
        kit.box("grille_cross", (0.725, 0.007, 0.010), (0, up, 0.010), BRITISH_OLIVE, at=at, bevel=0.0)
    _frame(kit, "grille_surround", rounded_rect(0.765, 0.770, 0.055), at @ Matrix.Translation((0, 0, 0.010)), 0.016, paint)
    _frame(kit, "cowl_bead", rounded_rect(0.870, 0.900, 0.110), at @ Matrix.Translation((0, 0.02, -0.004)), 0.009, paint)
    kit.add(lathe("filler_cap", [(0.052, 0.0), (0.052, 0.030), (0.040, 0.042), (0.0, 0.045)], segments=22), paint, at=seat((0, -2.690, 1.825), (0, -0.45, 1)))
    # The brush bar looped across the front.
    loop = [(0.485, -2.700, 1.225), (0.470, -2.780, 1.285), (0.450, -2.955, 1.420), (0.410, -2.975, 1.435)]
    kit.bar("brush_bar", [*loop, *[(-x, y, z) for x, y, z in reversed(loop)]], 0.021, paint, segments=12)
    # Pass light to port, and the bridge plate to starboard.
    kit.add(lathe("pass_lamp", [(0.0, 0.070), (0.040, 0.062), (0.070, 0.020), (0.078, -0.020), (0.070, -0.028)], segments=26, axis="Y"), paint, at=Matrix.Translation((0.550, -2.810, 1.510)))
    kit.add(lathe("pass_glass", [(0.071, -0.024), (0.045, -0.034), (0.0, -0.038)], segments=26, axis="Y"), GLASS, at=Matrix.Translation((0.550, -2.810, 1.510)))
    kit.bar("pass_stalk", [(0.550, -2.790, 1.440), (0.545, -2.770, 1.290)], 0.013, paint, segments=8)
    kit.add(prism("name_plate", rounded_rect(0.100, 0.130, 0.015), 0.0, 0.008), paint, at=seat((-0.570, -2.742, 1.470), (-0.55, -0.83, 0.06)), bevel=0.002)
    for x in (-0.50, 0.50):
        kit.bolts("valance_bolts", [seat((x + dx, -2.775, 0.985), (0, -1, 0)) for dx in (-0.04, 0.04)], paint, radius=0.016, height=0.030)
    # Tray below the radiator.
    kit.box("tray", (0.330, 0.140, 0.130), (0, -2.660, 0.770), BRITISH_OLIVE_DUSTY, bevel=0.012)


def _build_glazing(kit: Kit) -> None:
    paint = BRITISH_OLIVE
    for side in (-1.0, 1.0):
        pane = _screen(side * 0.345, 2.175)
        outline = rounded_rect(0.600, 0.440, 0.025)
        kit.add(prism("windscreen", outline, -0.004, 0.005), GLASS, at=pane)
        _frame(kit, "screen_frame", outline, pane @ Matrix.Translation((0, 0, 0.007)), 0.013, paint)
        for x in (-0.17, 0.17):
            kit.box("screen_hinge", (0.075, 0.030, 0.022), (x, 0.236, 0.012), paint, at=pane, bevel=0.005)
        # Wipers hang from the head of the screen.
        kit.bar("wiper_arm", [(0.04, 0.262, 0.022), (-0.055, 0.110, 0.026)], 0.006, TRACK_STEEL, at=pane)
        kit.bar("wiper_blade", [(0.015, 0.215, 0.020), (-0.145, -0.035, 0.020)], 0.006, RUBBER, at=pane)

        window = _cab_side(side, -2.030, 2.170)
        # Local X runs aft on one side and forward on the other.
        aft = side
        outline = [(aft * x, y) for x, y in ((-0.392, -0.170), (-0.345, 0.175), (-0.300, 0.215), (0.375, 0.215), (0.408, 0.182), (0.408, -0.185), (0.375, -0.218), (-0.360, -0.218))]
        if side > 0:
            outline.reverse()
        kit.add(prism("door_glass", outline, -0.020, 0.005), GLASS, at=window)
        _frame(kit, "door_frame", outline, window @ Matrix.Translation((0, 0, 0.007)), 0.012, paint)
        kit.box("quarter_bar", (0.022, 0.425, 0.016), (-aft * 0.185, 0, 0.008), paint, at=window, bevel=0.004)
        # Mirror arm out to the guard's width.
        root = _cab_side(side, -2.500, 2.100).translation
        tip = Vector((side * 0.960, -2.560, 2.060))
        kit.bar("mirror_arm", [tuple(root), tuple(tip)], 0.008, TRACK_STEEL)
        kit.add(prism("mirror", rounded_rect(0.120, 0.250, 0.030), -0.012, 0.012), paint, at=seat(tuple(tip), (side * 0.15, 1, 0)), bevel=0.004)
    # Small window in the cab's back.
    back = seat((0.0, -1.390, 2.180), (0, 1, 0))
    kit.add(prism("rear_window", rounded_rect(0.560, 0.200, 0.040), -0.01, 0.005), GLASS, at=back)
    _frame(kit, "rear_window_frame", rounded_rect(0.560, 0.200, 0.040), back @ Matrix.Translation((0, 0, 0.005)), 0.010, paint)


def _build_doors(kit: Kit) -> None:
    paint = BRITISH_OLIVE
    for side in (-1.0, 1.0):
        at = _cab_side(side, -2.030, 1.905)
        aft = side
        # The door stands a few millimetres proud, with a beaded waistline.
        edge = [(aft * x, y) for x, y in ((-0.485, -0.525), (0.465, -0.525), (0.465, 0.545), (-0.350, 0.545), (-0.465, -0.010))]
        _frame(kit, "door_seam", edge, at, 0.007, paint)
        for up in (-0.020, -0.075):
            kit.bar("waist_bead", [(aft * -0.470, up, 0.0), (aft * 0.575, up, 0.0)], 0.008, paint, at=at)
        for up in (-0.40, 0.02):
            kit.add(meshbuild.cylinder("door_hinge", 0.014, 0.110, center=(aft * -0.492, up, 0.008), axis="Y", segments=10), paint, at=at)
        kit.bar("door_handle", [(aft * 0.420, -0.048, 0.004), (aft * 0.420, -0.048, 0.034), (aft * 0.310, -0.048, 0.034)], 0.010, TRACK_STEEL, at=at, segments=8)
        kit.bar("grab_handle", [(aft * 0.560, -0.265, 0.0), (aft * 0.560, -0.255, 0.040), (aft * 0.560, -0.115, 0.040), (aft * 0.560, -0.105, 0.0)], 0.010, paint, at=at, segments=8)
        kit.bar("gutter", [(side * (_cab_half(y, 2) + 0.004), y, 2.462) for y in (-2.42, -2.0, -1.50)], 0.011, paint)


def _build_guards(kit: Kit) -> None:
    paint = BRITISH_OLIVE
    inner, outer = GUARD_X
    middle, width = (inner + outer) / 2, outer - inner
    arc = meshbuild.arc_points(GUARD_CENTRE, GUARD_RADIUS, 6.0, 140.0, segments=22)
    front = arc[-1][0]
    top = [*arc, (front, 0.845)]
    under = [(front + 0.012, 0.845), *reversed(meshbuild.arc_points(GUARD_CENTRE, GUARD_RADIUS - 0.012, 6.0, 140.0, segments=22))]
    kit.both(meshbuild.extrude_profile("mudguard", [*top, *under], width, x_center=middle), paint, smooth=30.0)
    # Its turned-down outer edge, and the panel closing it to the chassis.
    lip = [*arc, *meshbuild.arc_points(GUARD_CENTRE, GUARD_RADIUS - 0.045, 140.0, 6.0, segments=22)]
    kit.both(meshbuild.extrude_profile("guard_lip", lip, 0.012, x_center=outer - 0.006), paint, smooth=30.0)
    kit.both(meshbuild.extrude_profile("guard_inner", [*arc, (front, 0.880), (-1.29, 0.880)], 0.012, x_center=inner), paint, smooth=30.0)
    kit.bar("guard_bead_front", [(-outer, front, 0.850), (-inner, front, 0.850)], 0.010, paint)
    kit.bar("guard_bead_front", [(inner, front, 0.850), (outer, front, 0.850)], 0.010, paint)
    for side in (-1.0, 1.0):
        # Ribbed step on the crown of the guard.
        step = GUARD_CENTRE[1] + GUARD_RADIUS
        kit.add(prism("step", rounded_rect(0.155, 0.520, 0.025), 0.0, 0.026), paint, at=Matrix.Translation((side * 0.985, -1.880, step)), bevel=0.005)
        for dx in (-0.045, 0.0, 0.045):
            kit.box("step_rib", (0.014, 0.450, 0.008), (side * 0.985 + dx, -1.880, step + 0.029), paint, bevel=0.003)
        # Sidelight on the front face, with a dim painted lens.
        at = seat((side * 0.990, front, 1.170), (0, -1, 0))
        kit.add(lathe("sidelight", [(0.044, 0.0), (0.044, 0.050), (0.034, 0.066), (0.0, 0.068)], segments=22), paint, at=at)
        kit.add(lathe("sidelight_lens", [(0.024, 0.066), (0.0, 0.072)], segments=16), GLASS, at=at)
        kit.bar("guard_stay", [(side * 0.60, -2.52, 0.96), (side * 0.86, front + 0.02, 1.06)], 0.018, paint, segments=8)
        kit.box("guard_tail", (0.40, 0.012, 0.18), (side * 0.888, -1.252, 0.640), RUBBER, bevel=0.0)
    # The single headlamp.
    lamp = Matrix.Translation((-0.940, front - 0.075, 0.970))
    kit.add(lathe("headlamp", [(0.0, 0.080), (0.055, 0.070), (0.095, 0.030), (0.112, -0.030), (0.114, -0.048), (0.102, -0.054)], segments=34, axis="Y"), paint, at=lamp)
    kit.add(lathe("headlamp_glass", [(0.104, -0.048), (0.070, -0.066), (0.0, -0.074)], segments=34, axis="Y"), GLASS, at=lamp)


# --- between cab and body ---------------------------------------------------


def _build_gap(kit: Kit) -> None:
    paint, dusty = BRITISH_OLIVE, BRITISH_OLIVE_DUSTY
    # Spare wheel, upright with its axle fore and aft, in a carrier.
    at = Matrix.Translation((-0.470, -1.125, 1.555)) @ Matrix.Rotation(-math.pi / 2, 4, "Z")
    road_wheel(kit, "spare", at, radius=WHEEL_RADIUS, width=0.235, rim=0.285, paint=paint, lugs=36, studs=8, dish=0.050)
    for y in (-1.262, -0.985):
        kit.box("carrier_side", (1.02, 0.016, 0.110), (-0.470, y, 1.070), paint, bevel=0.004)
        for x in (-0.985, 0.045):
            kit.box("carrier_post", (0.050, 0.016, 0.52), (x, y, 1.260), paint, bevel=0.004)
    kit.box("carrier_floor", (1.06, 0.29, 0.030), (-0.470, -1.124, 1.015), paint, bevel=0.004)
    # Stowage locker in the middle, then the fuel tank to port.
    kit.box("locker", (0.660, 0.330, 0.420), (0.430, -1.125, 1.260), paint, bevel=0.012, segments=2)
    kit.box("locker_lid", (0.680, 0.350, 0.026), (0.430, -1.125, 1.478), paint, bevel=0.006)
    for x in (0.25, 0.61):
        kit.box("locker_hasp", (0.045, 0.014, 0.085), (x, -1.297, 1.425), TRACK_STEEL, bevel=0.003)
    kit.box("tank", (0.300, 0.330, 0.390), (0.945, -1.125, 1.335), dusty, bevel=0.030, segments=2)
    for y in (-1.215, -1.125, -1.035):
        kit.box("tank_rib", (0.012, 0.020, 0.330), (1.096, y, 1.330), dusty, bevel=0.005)
    kit.add(lathe("tank_filler", [(0.085, 0.0), (0.085, 0.075), (0.098, 0.080), (0.098, 0.115), (0.080, 0.128), (0.0, 0.130)], segments=28), dusty, at=seat((0.930, -1.125, 1.525)))
    kit.box("gap_beam", (2.10, 0.250, 0.060), (0, -1.125, 0.985), dusty, bevel=0.008)


# --- body -------------------------------------------------------------------


def _build_body(kit: Kit) -> None:
    paint, dusty = BRITISH_OLIVE, BRITISH_OLIVE_DUSTY
    (y0, y1), (z0, z1) = BODY_Y, BODY_Z
    middle, length = (y0 + y1) / 2, y1 - y0
    kit.box("bed", (BODY_HALF * 2 - 0.03, length, 0.055), (0, middle, z0 + 0.010), WOOD, bevel=0.0)
    for y in (-0.70, 0.0, 0.70, 1.35, 2.05, 2.72):
        kit.box("bearer", (BODY_HALF * 2 - 0.10, 0.075, 0.100), (0, y, z0 - 0.060), dusty, bevel=0.006)
    # Three planks a side with a thin gap between, on steel posts.
    count, height = 3, (z1 - z0) / 3
    for index in range(count):
        z = z0 + height * (index + 0.5)
        kit.both(meshbuild.box("side_plank", (0.032, length, height - 0.006), (BODY_HALF - 0.022, middle, z)), paint, bevel=0.004)
        kit.box("head_plank", (BODY_HALF * 2 - 0.05, 0.032, height - 0.006), (0, y0 + 0.018, z), paint, bevel=0.004)
    kit.both(meshbuild.box("top_rail", (0.052, length + 0.01, 0.030), (BODY_HALF - 0.018, middle, z1 + 0.008)), paint, bevel=0.005)
    kit.both(meshbuild.box("foot_rail", (0.050, length + 0.01, 0.045), (BODY_HALF - 0.014, middle, z0 - 0.012)), paint, bevel=0.006)
    for y in POSTS_Y:
        kit.both(meshbuild.box("post", (0.018, 0.062, z1 - z0 + 0.10), (BODY_HALF, y, (z0 + z1) / 2 - 0.045)), paint, bevel=0.005)
        for side in (-1.0, 1.0):
            kit.bolts("post_bolts", [seat((side * (BODY_HALF + 0.009), y, z0 - 0.04 + i * 0.118), (side, 0, 0)) for i in range(7)], paint, radius=0.012, height=0.008)
    # Raised wheel boxes over the rear axle.
    kit.both(meshbuild.box("wheel_box", (0.012, 1.120, 0.030), (BODY_HALF + 0.004, 1.698, 1.262)), paint, bevel=0.004)
    kit.both(meshbuild.box("wheel_panel", (0.014, 1.120, 0.290), (BODY_HALF - 0.004, 1.698, 1.110)), paint, bevel=0.004)
    # Rope cleats.
    cleat = meshbuild.cylinder("cleat", 0.010, 0.070, axis="Z", segments=8)
    spots = [Matrix.Translation((BODY_HALF + 0.022, y, z)) for z in (1.535, 1.190) for y in (-0.72, -0.385, -0.055, 0.255, 0.615, 0.950, 1.360, 1.720, 2.075, 2.455, 2.800) if not (z < 1.3 and 1.15 < y < 2.25)]
    kit.both(repeat(cleat, spots, "cleats"), TRACK_STEEL)

    # Tailboard, planked, with strap posts and diagonal braces.
    for index in range(3):
        kit.box("tail_plank", (1.900, 0.032, 0.210), (0, y1 + 0.022, 1.190 + index * 0.216), paint, bevel=0.004)
    kit.box("tail_top", (1.960, 0.050, 0.034), (0, y1 + 0.022, 1.745), paint, bevel=0.005)
    back = seat((0, y1 + 0.040, 0), (0, 1, 0), turn=180.0)
    for x in (-0.930, 0.0, 0.930):
        kit.box("tail_strap", (0.062, 0.700, 0.014), (x, 1.400, 0.004), paint, at=back, bevel=0.004)
        kit.bolts("tail_bolts", [back @ Matrix.Translation((x, 1.110 + i * 0.115, 0.011)) for i in range(6)], paint, radius=0.012, height=0.008)
        kit.add(meshbuild.cylinder("tail_hinge", 0.026, 0.120, center=(x, y1 + 0.040, 1.060), segments=14), paint)
    for side in (-1.0, 1.0):
        a, b = Vector((side * 0.865, y1 + 0.050, 1.715)), Vector((side * 0.075, y1 + 0.050, 1.105))
        kit.add(meshbuild.rod("tail_brace", tuple(a), tuple(b), 0.017, segments=6), paint)
        # Corner posts, chains and mudflaps.
        kit.box("corner_post", (0.140, 0.060, 0.860), (side * (BODY_HALF - 0.072), y1, 1.460), paint, bevel=0.006)
        kit.bar("tail_chain", [(side * 1.060, y1 + 0.036, 1.780), (side * 0.985, y1 + 0.052, 1.640), (side * 0.950, y1 + 0.055, 1.700)], 0.008, TRACK_STEEL)
        kit.box("mudflap", (0.380, 0.012, 0.330), (side * WHEEL_X, 2.330, 0.780), RUBBER, bevel=0.0)
        kit.box("rear_guard", (0.360, 1.120, 0.014), (side * WHEEL_X, 1.698, 1.030), dusty, bevel=0.0)
        for y in (1.030, 2.330):
            kit.bar("body_stay", [(side * 1.050, y - 0.09, 1.050), (side * 1.000, y, 0.660)], 0.012, dusty)
        # Lockers slung below the bed on both sides.
        kit.box("under_locker", (0.440, 0.540, 0.390), (side * 0.875, -0.605, 0.860), paint, bevel=0.010, segments=2)
        for y in (-0.835, -0.375):
            kit.box("under_hinge", (0.014, 0.060, 0.040), (side * 1.098, y, 1.030), paint, bevel=0.004)
        kit.box("under_catch", (0.018, 0.055, 0.026), (side * 1.098, -0.605, 0.690), TRACK_STEEL, bevel=0.004)
    # Can rack, port side only.
    for index in range(3):
        kit.box("water_can", (0.330, 0.165, 0.330), (0.900, 0.235 + index * 0.186, 0.880), dusty, bevel=0.022, segments=2)
    for z in (0.715, 0.900):
        kit.bar("can_rail", [(0.730, 0.140, z), (1.080, 0.140, z), (1.080, 0.705, z), (0.730, 0.705, z)], 0.013, paint)
    kit.box("number_plate", (0.300, 0.010, 0.095), (0.760, y1 + 0.004, 1.005), MARKING_BLACK, bevel=0.0)
    kit.add(lathe("axle_mark", [(0.095, 0.0), (0.095, 0.004), (0.0, 0.004)], segments=30), MARKING_WHITE, at=seat((-0.12, REAR_AXLE_Y + 0.186, WHEEL_RADIUS), (0, 1, 0)))


# --- tilt -------------------------------------------------------------------


def _tilt_section(y: float, inset: float) -> list[tuple[float, float, float]]:
    """The canvas's section at ``y``, from the port hem over to starboard.

    The cloth is drawn tight over each hoop and sags between them, and its
    hem lifts at every rope.
    """
    for a, b in zip(HOOPS_Y, HOOPS_Y[1:]):
        if y <= b:
            sag = math.sin(math.pi * min(max((y - a) / (b - a), 0.0), 1.0))
            break
    else:
        sag = 0.0
    half, top = TILT_HALF - inset, TILT_TOP - inset
    hem = TILT_FOOT + 0.022 * abs(math.sin(math.pi * (y - HOOPS_Y[0]) / 0.345))
    port = [
        (half + 0.004, hem),
        (half - 0.006 - 0.008 * sag, 1.880),
        (half - 0.006 - 0.026 * sag, 2.340 - 0.040 * sag),
        (half - 0.008 - 0.016 * sag, 2.780),
        (half - 0.040 - 0.012 * sag, 2.880 - 0.006 * sag),
        (half - 0.110, 2.940 - inset - 0.012 * sag),
        (half - 0.220, 2.958 - inset - 0.020 * sag),
        (half * 0.420, 2.974 - inset - 0.034 * sag),
        (0.0, top - 0.030 * sag),
    ]
    return [(x, y, z) for x, z in port] + [(-x, y, z) for x, z in reversed(port[:-1])]


def _build_tilt(kit: Kit) -> None:
    canvas = BRITISH_TILT_GREEN
    start, end = HOOPS_Y[0] - 0.024, HOOPS_Y[-1] + 0.030
    stations = [start + (end - start) * i / 66 for i in range(67)]
    rings = [[*_tilt_section(y, 0.0), *reversed(_tilt_section(y, 0.016))] for y in stations]
    kit.add(meshbuild.loft_rings("tilt", rings), canvas, smooth=50.0)
    # The front is closed. The back is open, with its curtain rolled up.
    front = [(x, z) for x, _, z in _tilt_section(HOOPS_Y[0], 0.010)]
    kit.add(meshbuild.loft_rings("tilt_front", [[(x, y, z) for x, z in front] for y in (start + 0.002, start + 0.016)]), canvas, smooth=None)
    roll = [(x, end - 0.030, 2.870 - 0.020 * math.cos(math.pi * x / 1.0)) for x in (-1.0 + i * 0.1 for i in range(21))]
    kit.bar("curtain", roll, 0.062, canvas, segments=12)
    for x in (-0.66, 0.0, 0.66):
        kit.add(lathe("curtain_strap", [(0.064, -0.018), (0.069, -0.018), (0.069, 0.018), (0.064, 0.018)], segments=18, axis="X", closed=True), BRITISH_OLIVE_DUSTY, at=Matrix.Translation((x, end - 0.030, 2.870 - 0.020 * math.cos(math.pi * x))))
    # Stitched seams stand slightly proud.
    for index, radius in ((1, 0.005), (2, 0.005)):
        for flip in (1, -1):
            seam = [(p[0] * flip + 0.002 * flip, p[1], p[2]) for p in (_tilt_section(y, 0.0)[index] for y in stations[::3])]
            kit.bar("seam", seam, radius, canvas)
    for y in (start + 0.012, end - 0.012):
        kit.bar("hem_band", [(p[0] * 1.002, p[1], p[2] + 0.002) for p in _tilt_section(y, 0.0)], 0.009, canvas)
    # Ropes run in a zigzag from eyelets in the hem down to the cleats.
    for side in (-1.0, 1.0):
        x = side * (TILT_HALF + 0.012)
        rope = []
        for i in range(12):
            y = HOOPS_Y[0] + 0.03 + i * 0.335
            rope.append((x, y, TILT_FOOT + 0.030))
            if i < 11:
                rope.append((side * (BODY_HALF + 0.026), y + 0.1675, 1.555))
        kit.bar("rope", rope, 0.007, WOOD, segments=5)
        kit.add(repeat(lathe("eyelet", [(0.008, -0.004), (0.020, -0.004), (0.020, 0.006), (0.008, 0.006)], segments=12, closed=True), [seat((x, HOOPS_Y[0] + 0.03 + i * 0.335, TILT_FOOT + 0.032), (side, 0, 0)) for i in range(12)], "eyelets"), TRACK_STEEL)
    # Hoops, seen through the open back.
    for y in (HOOPS_Y[1], HOOPS_Y[2] - 0.030):
        kit.bar("hoop", [(p[0] * 0.985, y, p[2] - 0.022) for p in _tilt_section(HOOPS_Y[1], 0.016)], 0.017, BRITISH_OLIVE_DUSTY, segments=8)


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Bedford as one rigid body: nothing on it moves independently."""
    kit = Kit("hull")
    _build_chassis(kit)
    _build_cab(kit)
    _build_guards(kit)
    _build_gap(kit)
    _build_body(kit)
    _build_tilt(kit)
    return assembly.single(kit.parts)
