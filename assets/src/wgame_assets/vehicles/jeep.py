"""Willys MB Jeep, British and Commonwealth service, 1944.

A close-up model, measured from ``reference/jeep-willys-1942.gif`` at 299
px/m. Its datums in the build frame: side view ``y = (px - 1203) / 299``,
``z = (503 - py) / 299``; plan view the same ``y`` with ``x = (py - 846) /
299``. The plan is drawn about 4 cm off its own centre line, which the
figures here correct for.

The Jeep is kept at true scale. It is supposed to look small beside a tank.

The windscreen is **folded flat on the bonnet**, a common field
configuration chosen in review, where the drawing shows it raised. It is a
frame with **no glass**: opaque glass would be wrong, and translucent glass
is ruled out by ADR-008, which keeps every material opaque.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector

from ..core import assembly, markings, meshbuild
from ..core.detail import Kit, lathe, prism, rounded_rect, seat, smooth_path, tube
from ..core.palette import (
    BRITISH_OLIVE,
    BRITISH_OLIVE_DARK,
    BRITISH_OLIVE_DUSTY,
    GLASS,
    GUN_STEEL,
    MARKING_BLACK,
    MARKING_RED,
    MARKING_WHITE,
    TRACK_STEEL,
    WOOD,
)
from ..core.wheels import road_wheel
from ..registry import VehicleSpec

WHEEL_RADIUS = 0.365
WHEEL_WIDTH = 0.175
WHEEL_X = 0.61
WHEEL_Y = (-1.11, 0.91)       # an 80 inch wheelbase
RIM_RADIUS = 0.215

SILL_Z = 0.50
FLOOR_Z = 0.535
FRAME_X = 0.34

NOSE_Y = -1.38
BONNET_REAR_Y = -0.58
COWL_Y = -0.33
BONNET_Z = 1.065
WING_Z = 0.87
WING_X = 0.705

TAIL_Y = 1.44
RIM_Z = 1.055                 # the top of the body sides
SKIN = 0.016
ARCH = (0.885, 0.50, 0.415)   # rear wheel arch: y, z, radius
HOUSE_X = 0.465               # inner face of the rear wheel boxes
HOUSE_Z = 0.935

STEERING_CENTER = (0.385, -0.01, 1.20)
STEERING_NORMAL = (0.0, 0.68, 0.73)


def _half_width(y: float) -> float:
    """Half the body's width: it widens from the cowl, then runs straight."""
    if y <= 0.0:
        return 0.655 + (y - COWL_Y) / -COWL_Y * 0.085
    return 0.740 + min(y / 1.2, 1.0) * 0.030


def _facing(y: float, forward: bool) -> Matrix:
    """A seat on an upright cross-wise face: local X across, local Y up."""
    if forward:
        return seat((0.0, y, 0.0), (0.0, -1.0, 0.0))
    return seat((0.0, y, 0.0), (0.0, 1.0, 0.0), turn=180.0)


def _cut(obj: bpy.types.Object, cutters: list[bpy.types.Object]) -> None:
    """Cut a set of shapes out of a part."""
    cutter = meshbuild.join(cutters, "cutter")
    modifier = obj.modifiers.new("cut", "BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.object = cutter
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    mesh = cutter.data
    bpy.data.objects.remove(cutter)
    bpy.data.meshes.remove(mesh)


# --- chassis ----------------------------------------------------------------


def _build_chassis(kit: Kit) -> None:
    for index, y in enumerate(WHEEL_Y):
        road_wheel(kit, f"wheel{index}", Matrix.Translation((WHEEL_X, y, WHEEL_RADIUS)), radius=WHEEL_RADIUS, width=WHEEL_WIDTH, rim=RIM_RADIUS, paint=BRITISH_OLIVE, lugs=42, mirror=True)
        # Axle, brake drum, and the differential offset to starboard.
        kit.add(meshbuild.cylinder("axle", 0.036, 1.06, center=(0, y, WHEEL_RADIUS), segments=14), BRITISH_OLIVE_DUSTY)
        kit.both(lathe("drum", [(0.0, -0.05), (0.13, -0.05), (0.13, 0.03), (0.0, 0.03)], segments=24, axis="X"), BRITISH_OLIVE_DUSTY, at=Matrix.Translation((WHEEL_X - 0.10, y, WHEEL_RADIUS)))
        case = [(0.0, -0.13), (0.055, -0.125), (0.105, -0.07), (0.115, 0.0), (0.105, 0.06), (0.05, 0.13), (0.0, 0.14)]
        kit.add(lathe("differential", case, segments=20, axis="Y"), BRITISH_OLIVE_DUSTY, at=Matrix.Translation((-0.13, y, WHEEL_RADIUS)))
        # Leaf springs: a stack of arcs, each leaf shorter than the last.
        for leaf in range(5):
            reach = 0.44 - leaf * 0.075
            line = [(y + t * reach, WHEEL_RADIUS + 0.052 - leaf * 0.009 + 0.055 * (t * reach / 0.44) ** 2) for t in (-1, -0.6, -0.2, 0.2, 0.6, 1)]
            strip = [*line, *[(a, b - 0.008) for a, b in reversed(line)]]
            kit.both(meshbuild.extrude_profile("leaf", strip, 0.045, x_center=FRAME_X + 0.05), TRACK_STEEL, smooth=40.0)
        for end in (-0.44, 0.44):
            kit.both(meshbuild.cylinder("spring_eye", 0.022, 0.07, center=(FRAME_X + 0.05, y + end, WHEEL_RADIUS + 0.105), segments=12), BRITISH_OLIVE_DUSTY)
        kit.both(tube("damper", [(FRAME_X + 0.02, y + 0.12, 0.34), (FRAME_X + 0.02, y + 0.20, 0.50)], 0.022, segments=10), BRITISH_OLIVE_DUSTY)

    kit.both(meshbuild.box("frame", (0.05, 3.04, 0.095), (FRAME_X, 0.0, 0.452)), BRITISH_OLIVE, bevel=0.006)
    for y in (-0.52, 0.46, 1.20):
        kit.box("cross_member", (FRAME_X * 2, 0.07, 0.06), (0, y, 0.44), BRITISH_OLIVE)
    kit.box("engine", (0.46, 0.62, 0.42), (0, -0.98, 0.66), MARKING_BLACK, bevel=0.02)
    kit.box("sump", (0.26, 0.50, 0.10), (0.04, -0.95, 0.40), BRITISH_OLIVE_DUSTY, bevel=0.02)
    kit.box("transfer_case", (0.32, 0.36, 0.14), (-0.02, -0.02, 0.44), BRITISH_OLIVE_DUSTY, bevel=0.03, segments=2)
    kit.bar("front_shaft", [(-0.13, -1.0, 0.37), (-0.12, -0.18, 0.42)], 0.024, BRITISH_OLIVE_DUSTY, segments=10)
    kit.bar("rear_shaft", [(-0.12, 0.14, 0.42), (-0.13, 0.80, 0.37)], 0.024, BRITISH_OLIVE_DUSTY, segments=10)
    kit.add(lathe("silencer", [(0.0, -0.22), (0.05, -0.215), (0.058, -0.19), (0.058, 0.19), (0.05, 0.215), (0.0, 0.22)], segments=16, axis="Y"), TRACK_STEEL, at=Matrix.Translation((-0.45, 0.10, 0.42)))
    kit.bar("tail_pipe", [(-0.45, 0.30, 0.42), (-0.50, 0.46, 0.43), (-0.68, 0.50, 0.43)], 0.018, TRACK_STEEL, segments=8)

    # Front bumper, swept very slightly, on its dumb irons.
    bumper = [[(x, -1.665 + abs(x) * 0.03, 0.445), (x, -1.632 + abs(x) * 0.03, 0.445), (x, -1.632 + abs(x) * 0.03, 0.565), (x, -1.665 + abs(x) * 0.03, 0.565)] for x in (-0.605, 0.0, 0.605)]
    kit.add(meshbuild.loft_rings("bumper", bumper), BRITISH_OLIVE, bevel=0.007, segments=2)
    kit.both(meshbuild.box("bumper_gusset", (0.12, 0.20, 0.014), (FRAME_X, -1.54, 0.572)), BRITISH_OLIVE)
    kit.bolts("bumper_bolts", [seat((x, -1.656, z), (0, -1, 0)) for x in (-0.36, -0.32, 0.32, 0.36) for z in (0.475, 0.535)], BRITISH_OLIVE, radius=0.010, height=0.008)
    for side in (-1.0, 1.0):
        hook = [(side * FRAME_X, -1.60, 0.585), (side * FRAME_X, -1.62, 0.63), (side * FRAME_X, -1.57, 0.65), (side * FRAME_X, -1.53, 0.62)]
        kit.bar("tow_hook", smooth_path(hook, per=3), 0.012, BRITISH_OLIVE)


# --- front ------------------------------------------------------------------


def _build_grille(kit: Kit) -> None:
    half = [(0.385, 0.565), (0.385, 0.755), (0.440, 0.845), (0.482, 0.90), (0.484, 0.965), (0.468, 1.010), (0.425, 1.036)]
    outline = [*half, (0.0, 1.052), *[(-x, z) for x, z in reversed(half)]]
    plate = prism("grille", outline, 0.0, 0.022)
    cutters = []
    for index in range(9):
        slot = [(x + (index - 4) * 0.0655, z + 0.79) for x, z in rounded_rect(0.040, 0.395, 0.0199, steps=5)]
        cutters.append(prism("slot", slot, -0.05, 0.08))
    for x in (-0.385, 0.385):
        lamp = [(x + math.cos(a) * 0.078, 0.915 + math.sin(a) * 0.078) for a in (2 * math.pi * i / 28 for i in range(28))]
        cutters.append(prism("lamp_hole", lamp, -0.05, 0.08))
    _cut(plate, cutters)
    face = _facing(NOSE_Y, True)
    kit.add(plate, BRITISH_OLIVE, at=face, smooth=25.0)
    kit.box("radiator", (0.62, 0.05, 0.42), (0, NOSE_Y + 0.045, 0.79), MARKING_BLACK, bevel=0.0)

    for x in (-0.385, 0.385):
        at = face @ Matrix.Translation((x, 0.915, 0.0))
        kit.add(lathe("lamp_bowl", [(0.066, 0.004), (0.077, 0.004), (0.077, -0.09), (0.05, -0.12), (0.0, -0.12), (0.0, -0.11), (0.05, -0.10), (0.066, -0.02)], segments=28), BRITISH_OLIVE, at=at)
        kit.add(lathe("lamp_glass", [(0.067, -0.006), (0.045, 0.006), (0.0, 0.010)], segments=28), GLASS, at=at)
        # Blackout marker lamps below.
        at = face @ Matrix.Translation((x * 0.875, 0.778, 0.022))
        kit.add(lathe("marker_lamp", [(0.032, 0.0), (0.034, 0.02), (0.026, 0.036), (0.0, 0.042)], segments=18), BRITISH_OLIVE, at=at)
        kit.box("marker_slot", (0.044, 0.010, 0.006), (0, -0.004, 0.038), GLASS, at=at, bevel=0.0)


def _build_front(kit: Kit) -> None:
    # Bonnet: lightly crowned, widening aft, its sides turned down.
    def section(y: float, half: float) -> list[tuple[float, float, float]]:
        side = [(half, 0.905), (half, 1.020), (half - 0.012, 1.042), (half - 0.040, 1.054), (half * 0.5, BONNET_Z - 0.002)]
        return [(x, y, z) for x, z in [*side, (0.0, BONNET_Z), *[(-x, z) for x, z in reversed(side)]]]

    bonnet = meshbuild.loft_rings("bonnet", [section(NOSE_Y + 0.022, 0.487), section(-0.98, 0.527), section(BONNET_REAR_Y - 0.004, 0.562)])
    kit.add(bonnet, BRITISH_OLIVE, bevel=0.004, smooth=30.0)
    # The strip under the bonnet's edge, down to the wing.
    kit.both(meshbuild.loft_rings("bonnet_shelf", [
        [(0.30, y, 0.60), (x, y, 0.60), (x, y, 0.906), (0.30, y, 0.906)] for y, x in ((NOSE_Y + 0.03, 0.470), (BONNET_REAR_Y, 0.545))
    ]), BRITISH_OLIVE)

    def cowl(y: float, half: float) -> list[tuple[float, float, float]]:
        side = [(half, SILL_Z), (half, 1.010), (half - 0.014, 1.040), (half - 0.045, 1.056)]
        return [(x, y, z) for x, z in [*side, (0.0, BONNET_Z), *[(-x, z) for x, z in reversed(side)]]]

    kit.add(meshbuild.loft_rings("scuttle", [cowl(BONNET_REAR_Y, 0.565), cowl(COWL_Y, 0.655)]), BRITISH_OLIVE, bevel=0.005, smooth=30.0)

    # Flat wings: a level top with a rounded front corner, then a slope down
    # to the sill, all with a turned-down outer edge.
    corner = [(WING_X - 0.13 + math.sin(a) * 0.13, NOSE_Y + 0.11 - math.cos(a) * 0.13) for a in (math.pi / 2 * i / 6 for i in range(7))]
    top = [(0.46, NOSE_Y - 0.02), *corner, (WING_X, -0.725), (0.46, -0.725)]
    kit.both(prism("wing", top, WING_Z - 0.012, WING_Z), BRITISH_OLIVE, bevel=0.003)
    kit.both(meshbuild.extrude_profile("wing_slope", [(-0.735, WING_Z), (-0.725, WING_Z), (-0.525, SILL_Z), (-0.545, SILL_Z), (-0.745, WING_Z - 0.012)], WING_X - 0.50, x_center=(WING_X + 0.50) / 2), BRITISH_OLIVE)
    lip = [(x, y, 0.752, WING_Z - 0.004) for x, y in [(0.47, NOSE_Y - 0.02), *corner, (WING_X, -0.765)]]
    kit.both(meshbuild.plan_wall("wing_lip", lip, 0.010), BRITISH_OLIVE, smooth=30.0)
    kit.both(meshbuild.extrude_profile("wing_cheek", [(-0.77, 0.752), (-0.77, WING_Z), (-0.725, WING_Z), (-0.525, SILL_Z), (-0.68, SILL_Z)], 0.010, x_center=WING_X), BRITISH_OLIVE)

    _build_grille(kit)

    for side in (-1.0, 1.0):
        # Bonnet catches, hinge, and the blocks the windscreen would rest on.
        kit.bar("bonnet_catch", [(side * 0.505, -1.22, 0.885), (side * 0.525, -1.22, 0.93), (side * 0.520, -1.22, 0.985)], 0.010, BRITISH_OLIVE_DUSTY)
        kit.box("catch_base", (0.02, 0.05, 0.03), (side * 0.510, -1.22, 0.985), BRITISH_OLIVE_DUSTY, bevel=0.003)
        kit.box("screen_block", (0.055, 0.13, 0.028), (side * 0.35, -1.27, 1.072), WOOD, bevel=0.005)
        for y in (-1.295, -1.245):
            kit.bolts("block_screws", [seat((side * 0.35, y, 1.086))], BRITISH_OLIVE_DUSTY, radius=0.007, height=0.004)
    kit.bar("bonnet_hinge", [(-0.54, BONNET_REAR_Y, 1.058), (0.0, BONNET_REAR_Y, 1.068), (0.54, BONNET_REAR_Y, 1.058)], 0.007, BRITISH_OLIVE)

    circle, star = markings.star_in_circle_on_slope("star", 0.205, center=(0.0, -1.02), slope_start=(NOSE_Y, BONNET_Z), slope_end=(COWL_Y, BONNET_Z), segments=64, rotation=180.0)
    for mark in (circle, star):
        kit.add(mark, MARKING_WHITE, smooth=None)

    _build_windscreen(kit)


def _build_windscreen(kit: Kit) -> None:
    """The screen folded forward on the bonnet: a frame with no panes."""
    hinge_y, z, half = -0.345, BONNET_Z + 0.030, 0.635
    front_y = hinge_y - 0.60
    paint = BRITISH_OLIVE
    for x in (-half + 0.018, half - 0.018):
        kit.box("screen_post", (0.036, 0.60, 0.030), (x, hinge_y - 0.30, z), paint, bevel=0.006)
    kit.box("screen_top", (half * 2, 0.036, 0.030), (0, front_y + 0.018, z), paint, bevel=0.006)
    # Below the glass the screen is sheet steel, which folded lies aft.
    kit.box("screen_panel", (half * 2 - 0.06, 0.165, 0.010), (0, hinge_y - 0.0825, z), paint, bevel=0.002)
    # The glazing frame inside it, in two halves.
    y0, y1 = front_y + 0.040, hinge_y - 0.168
    for y in (y0 + 0.011, y1 - 0.011):
        kit.box("pane_rail", (half * 2 - 0.075, 0.022, 0.018), (0, y, z + 0.006), paint, bevel=0.004)
    for x in (-half + 0.048, 0.0, half - 0.048):
        kit.box("pane_bar", (0.034 if x == 0.0 else 0.022, y1 - y0, 0.018), (x, (y0 + y1) / 2, z + 0.006), paint, bevel=0.004)
    for x in (-0.29, 0.29):
        # Wipers, with the little motor knob above each.
        kit.bar("wiper", [(x, y0 + 0.005, z + 0.022), (x + 0.10, y1 - 0.08, z + 0.020)], 0.005, MARKING_BLACK)
        kit.add(lathe("wiper_knob", [(0.018, 0.0), (0.018, 0.016), (0.0, 0.020)], segments=12), paint, at=seat((x, y0 - 0.02, z + 0.014)))
        kit.box("screen_latch", (0.035, 0.05, 0.030), (x * 1.3, hinge_y + 0.005, z - 0.01), paint, bevel=0.005)
    for side in (-1.0, 1.0):
        # The hinge arms at the cowl sides.
        arm = [(side * 0.652, hinge_y, z), (side * 0.672, hinge_y - 0.02, 1.03), (side * 0.668, hinge_y - 0.08, 0.955), (side * 0.628, hinge_y - 0.14, 0.925)]
        kit.bar("screen_arm", smooth_path(arm, per=4), 0.015, paint, segments=8)
        kit.box("arm_bracket", (0.022, 0.055, 0.055), (side * 0.620, hinge_y - 0.15, 0.922), paint, bevel=0.005)
    # Driver's mirror, on its arm.
    kit.bar("mirror_arm", [(0.665, -0.34, 0.90), (0.72, -0.35, 1.05), (0.775, -0.34, 1.18)], 0.008, paint)
    kit.add(lathe("mirror", [(0.0, -0.014), (0.045, -0.012), (0.066, 0.0), (0.066, 0.006), (0.0, 0.006)], segments=24, axis="Y"), paint, at=Matrix.Translation((0.775, -0.335, 1.19)))
    kit.add(lathe("mirror_glass", [(0.060, 0.0), (0.0, 0.002)], segments=24, axis="Y"), GLASS, at=Matrix.Translation((0.775, -0.328, 1.19)))


# --- body -------------------------------------------------------------------


def _skewed(obj: bpy.types.Object) -> bpy.types.Object:
    """Set a side panel built flat at x = 0 out to the body's width."""
    for vertex in obj.data.vertices:
        vertex.co.x += _half_width(vertex.co.y) - SKIN / 2
    obj.data.update()
    return obj


def _build_body(kit: Kit) -> None:
    # The scooped, doorless side: the one shape everybody knows a Jeep by.
    scoop = [(COWL_Y, 1.045), (-0.300, 0.985), (-0.290, 0.900), (-0.268, 0.835), (-0.225, 0.780), (-0.160, 0.752), (-0.08, 0.745), (0.0, 0.745)]
    front = [*scoop, (0.0, SILL_Z), (COWL_Y, SILL_Z)]
    rise = [(0.0, 0.745), (0.095, 0.746), (0.160, 0.764), (0.205, 0.800), (0.245, 0.850), (0.290, 0.915), (0.345, 0.972), (0.410, 1.015), (0.480, 1.040), (0.560, 1.050)]
    corner_y = TAIL_Y - 0.115
    ay, az, ar = ARCH
    arch = [(ay + math.cos(a) * ar, az + math.sin(a) * ar) for a in (math.radians(12 + 168 * i / 20) for i in range(21))]
    rear = [*rise, (corner_y, RIM_Z), (corner_y, 0.586), *arch, (0.0, SILL_Z)]
    for name, profile in (("side_front", front), ("side_rear", rear)):
        kit.both(_skewed(meshbuild.extrude_profile(name, profile, SKIN)), BRITISH_OLIVE, smooth=25.0)
    # A rolled edge round the opening, the rim and the arch.
    edge = [*scoop[:-1], *rise, (corner_y, RIM_Z)]
    kit.both(tube("side_rim", [(_half_width(y) - 0.006, y, z) for y, z in edge], 0.012), BRITISH_OLIVE, smooth=60.0)
    kit.both(tube("arch_rim", [(_half_width(y) + 0.001, y, z) for y, z in arch], 0.008), BRITISH_OLIVE, smooth=60.0)

    # The tail and its rounded corners, one sheet bent round.
    half = _half_width(corner_y) - SKIN / 2
    r = 0.115
    bend = [(half - r + math.cos(a) * r, corner_y + math.sin(a) * r) for a in (math.pi / 2 * i / 8 for i in range(9))]
    path = [*bend, *[(-x, y) for x, y in reversed(bend)]]
    kit.add(meshbuild.plan_wall("tail", [(x, y, 0.500 if abs(x) < 0.6 else 0.585, RIM_Z) for x, y in path], SKIN), BRITISH_OLIVE, smooth=30.0)
    kit.bar("tail_rim", [(x, y, RIM_Z) for x, y in path], 0.012, BRITISH_OLIVE)

    # Floor and the boxes round the rear wheels, open underneath.
    # The front floor follows the sides out, just inside their skin.
    port = [(_half_width(y) - SKIN * 0.6, y) for y in (COWL_Y, 0.0, 0.50)]
    kit.add(prism("floor_front", [*port, *[(-x, y) for x, y in reversed(port)]], FLOOR_Z - 0.01, FLOOR_Z + 0.01), BRITISH_OLIVE_DUSTY)
    kit.box("floor_rear", (HOUSE_X * 2, 0.92, 0.02), (0, 0.97, FLOOR_Z), BRITISH_OLIVE_DUSTY, bevel=0.0)
    for index in range(5):
        kit.box("floor_rib", (0.022, 0.60, 0.010), (-0.32 + index * 0.16, 0.80, FLOOR_Z + 0.014), BRITISH_OLIVE_DUSTY, bevel=0.003)
    outer = 0.757
    kit.both(meshbuild.box("house_side", (0.014, 0.95, HOUSE_Z - SILL_Z), (HOUSE_X, 0.945, (HOUSE_Z + SILL_Z) / 2)), BRITISH_OLIVE, bevel=0.004)
    kit.both(meshbuild.box("house_top", (outer - HOUSE_X, 0.95, 0.014), ((outer + HOUSE_X) / 2, 0.945, HOUSE_Z)), BRITISH_OLIVE, bevel=0.004)
    kit.both(meshbuild.box("house_front", (0.735 - HOUSE_X, 0.014, HOUSE_Z - SILL_Z), ((0.735 + HOUSE_X) / 2, 0.477, (HOUSE_Z + SILL_Z) / 2)), BRITISH_OLIVE, bevel=0.004)
    # Tool locker lids let into their tops.
    kit.both(prism("locker_lid", [(x + 0.605, y + 1.185) for x, y in rounded_rect(0.235, 0.27, 0.025)], HOUSE_Z, HOUSE_Z + 0.018), BRITISH_OLIVE, bevel=0.004)
    kit.both(lathe("locker_lock", [(0.014, 0.0), (0.014, 0.008), (0.0, 0.010)], segments=12), BRITISH_OLIVE_DUSTY, at=seat((0.515, 1.185, HOUSE_Z + 0.018)))

    _build_dash(kit)
    _build_seats(kit)
    _build_controls(kit)


def _build_dash(kit: Kit) -> None:
    face = _facing(COWL_Y, False)
    panel = [(x, z + 0.925) for x, z in rounded_rect(1.22, 0.20, 0.03)]
    kit.add(prism("dash", panel, 0.0, 0.016), BRITISH_OLIVE, at=face, bevel=0.004)
    # Local X is reversed on a face looking aft, so the dials suit a driver to port.
    for x, z, r in ((-0.27, 0.955, 0.042), (-0.15, 0.985, 0.026), (-0.15, 0.905, 0.026), (-0.38, 0.985, 0.026), (-0.38, 0.905, 0.026)):
        at = face @ Matrix.Translation((x, z, 0.016))
        kit.add(lathe("dial_rim", [(r * 0.82, 0.0), (r, 0.0), (r, 0.008), (r * 0.82, 0.010)], segments=20, closed=True), BRITISH_OLIVE, at=at)
        kit.add(lathe("dial", [(r * 0.84, 0.004), (0.0, 0.004)], segments=20), MARKING_BLACK, at=at)
        kit.box("needle", (0.003, r * 0.9, 0.002), (r * 0.18, r * 0.18, 0.006), MARKING_WHITE, at=at, bevel=0.0)
    for x in (-0.05, 0.0, 0.05):
        kit.add(lathe("switch", [(0.009, 0.0), (0.009, 0.018), (0.014, 0.024), (0.0, 0.032)], segments=10), MARKING_BLACK, at=face @ Matrix.Translation((x, 0.89, 0.016)))
    kit.box("glovebox", (0.36, 0.13, 0.010), (0.36, 0.935, 0.020), BRITISH_OLIVE, at=face, bevel=0.004)
    kit.bar("grab_rail", smooth_path([(0.20, 0.862, 0.016), (0.20, 0.855, 0.05), (0.36, 0.855, 0.06), (0.52, 0.855, 0.05), (0.52, 0.862, 0.016)], per=3), 0.009, BRITISH_OLIVE, at=face)
    # The toe board sloping up to the bulkhead.
    kit.add(meshbuild.extrude_profile("toe_board", [(COWL_Y, FLOOR_Z), (-0.12, FLOOR_Z), (COWL_Y, 0.70)], 1.26), BRITISH_OLIVE_DUSTY)


def _build_seats(kit: Kit) -> None:
    for x in (-0.41, 0.385):
        half = 0.215
        # A bent-tube frame, with pads of canvas over it.
        frame = []
        for side, order in ((-1.0, 1), (1.0, -1)):
            leg = [(x + side * half, 0.02, FLOOR_Z), (x + side * half, 0.015, 0.690), (x + side * half, 0.06, 0.715), (x + side * half, 0.42, 0.705), (x + side * half, 0.475, 0.770), (x + side * half, 0.545, 1.150)]
            frame += leg[::order] if order == 1 else [(x - half + 0.03, 0.555, 1.185), (x + half - 0.03, 0.555, 1.185), *leg[::order]]
        kit.bar("seat_frame", frame, 0.014, BRITISH_OLIVE, segments=8)
        kit.bar("seat_leg", [(x - half, 0.41, 0.70), (x - half, 0.44, FLOOR_Z), (x + half, 0.44, FLOOR_Z), (x + half, 0.41, 0.70)], 0.013, BRITISH_OLIVE, segments=8)
        pad = prism("seat_pad", [(px + x, py + 0.225) for px, py in rounded_rect(0.395, 0.40, 0.045)], 0.695, 0.785, taper=0.96)
        kit.add(pad, BRITISH_OLIVE_DUSTY, bevel=0.022, segments=3, smooth=50.0)
        back = prism("seat_back", rounded_rect(0.385, 0.27, 0.05), -0.03, 0.035, taper=0.94)
        kit.add(back, BRITISH_OLIVE_DUSTY, at=seat((x, 0.498, 1.015), (0.0, -0.98, 0.18)), bevel=0.016, segments=3, smooth=50.0)
    kit.box("fuel_tank", (0.42, 0.40, 0.13), (0.385, 0.235, 0.62), BRITISH_OLIVE, bevel=0.015)

    # Rear bench, its frame folding against the tail.
    bench = prism("bench_pad", [(px, py + 1.165) for px, py in rounded_rect(0.84, 0.34, 0.05)], 0.735, 0.815, taper=0.98)
    kit.add(bench, BRITISH_OLIVE_DUSTY, bevel=0.022, segments=3, smooth=50.0)
    back = prism("bench_back", rounded_rect(0.80, 0.25, 0.05), -0.028, 0.030, taper=0.97)
    kit.add(back, BRITISH_OLIVE_DUSTY, at=seat((0, 1.372, 1.065), (0.0, -0.99, 0.12)), bevel=0.014, segments=3, smooth=50.0)
    hoop = [(-0.43, 1.00, 0.725), (-0.43, 1.33, 0.735), (-0.43, 1.385, 0.80), (-0.43, 1.405, 1.20), (-0.39, 1.41, 1.235), (0.39, 1.41, 1.235), (0.43, 1.405, 1.20), (0.43, 1.385, 0.80), (0.43, 1.33, 0.735), (0.43, 1.00, 0.725)]
    kit.bar("bench_frame", hoop, 0.014, BRITISH_OLIVE, segments=8)
    for x in (-0.40, 0.40):
        kit.bar("bench_leg", [(x, 1.02, 0.73), (x, 1.02, FLOOR_Z)], 0.012, BRITISH_OLIVE, segments=8)


def _build_controls(kit: Kit) -> None:
    # Gearbox cover and its three levers, and the gun pedestal's floor plate.
    kit.box("gearbox_cover", (0.28, 0.48, 0.055), (0.0, -0.08, FLOOR_Z + 0.03), BRITISH_OLIVE, bevel=0.014, segments=2)
    kit.bolts("cover_screws", [seat((x, y, FLOOR_Z + 0.057)) for x in (-0.12, 0.12) for y in (-0.26, -0.08, 0.13)], BRITISH_OLIVE_DUSTY, radius=0.008, height=0.005)
    for lever in ([(0.02, -0.21, 0.57), (0.02, -0.20, 0.90), (0.02, -0.12, 1.03)], [(-0.05, -0.14, 0.57), (-0.05, -0.10, 0.905)], [(-0.10, -0.16, 0.57), (-0.10, -0.135, 0.905)]):
        kit.bar("lever", smooth_path(lever, per=4) if len(lever) > 2 else lever, 0.008, BRITISH_OLIVE_DUSTY, segments=8)
        kit.add(lathe("knob", [(0.0, -0.022), (0.014, -0.016), (0.020, 0.0), (0.014, 0.016), (0.0, 0.021)], segments=12), MARKING_BLACK, at=Matrix.Translation(lever[-1]))
    kit.add(lathe("pedestal_plate", [(0.125, 0.0), (0.125, 0.012), (0.05, 0.016), (0.05, 0.030), (0.040, 0.030), (0.040, 0.018), (0.0, 0.018)], segments=28), BRITISH_OLIVE, at=seat((-0.02, 0.62, FLOOR_Z + 0.012)))
    for x in (0.26, 0.36, 0.48):
        kit.bar("pedal_arm", [(x, -0.30, 0.60), (x, -0.215, 0.70)], 0.008, BRITISH_OLIVE_DUSTY)
        kit.box("pedal", (0.055, 0.016, 0.070), (x, -0.210, 0.705), BRITISH_OLIVE_DUSTY, bevel=0.004)

    # Steering wheel: a thin rim, three spokes and a horn button.
    at = seat(STEERING_CENTER, STEERING_NORMAL)
    loop = [(math.cos(a) * 0.21, math.sin(a) * 0.21, 0.0) for a in (2 * math.pi * i / 40 for i in range(40))]
    kit.add(lathe("steering_rim", [(0.21 + math.cos(a) * 0.013, math.sin(a) * 0.013) for a in (2 * math.pi * i / 8 for i in range(8))], segments=len(loop), closed=True), MARKING_BLACK, at=at, smooth=60.0)
    for degrees in (90, 210, 330):
        a = math.radians(degrees)
        across = (-math.sin(a) * 0.009, math.cos(a) * 0.009)
        for sign in (-1.0, 1.0):
            kit.bar("steering_spoke", [(sign * across[0], sign * across[1], -0.012), (math.cos(a) * 0.205 + sign * across[0], math.sin(a) * 0.205 + sign * across[1], 0.0)], 0.0045, TRACK_STEEL, at=at)
    kit.add(lathe("steering_hub", [(0.0, -0.035), (0.030, -0.030), (0.036, 0.0), (0.024, 0.014), (0.0, 0.018)], segments=18), MARKING_BLACK, at=at)
    # The only part in the dark olive, so that the mirroring test can find it.
    axis = Vector(STEERING_NORMAL).normalized()
    foot = Vector(STEERING_CENTER) - axis * 0.62
    kit.bar("steering_column", [tuple(Vector(STEERING_CENTER) - axis * 0.03), tuple(foot)], 0.019, BRITISH_OLIVE_DARK, segments=12)


# --- outside ----------------------------------------------------------------


def _build_fittings(kit: Kit) -> None:
    for side in (-1.0, 1.0):
        # Hand grips on the side, and hooped round the rear corners.
        x = side * 0.758
        kit.bar("side_grip", smooth_path([(x, 0.32, 0.86), (x + side * 0.035, 0.335, 0.86), (x + side * 0.035, 0.45, 0.86), (x + side * 0.035, 0.565, 0.86), (x, 0.58, 0.86)], per=3), 0.010, BRITISH_OLIVE, segments=8)
        for y in (0.32, 0.58):
            kit.box("grip_plate", (0.010, 0.045, 0.045), (side * 0.756, y, 0.86), BRITISH_OLIVE, bevel=0.003)
        hoop = [(side * 0.768, 1.29, 0.87), (side * 0.825, 1.33, 0.87), (side * 0.850, 1.375, 0.87), (side * 0.715, 1.505, 0.87), (side * 0.690, 1.49, 0.87), (side * 0.675, 1.44, 0.87)]
        kit.bar("corner_grip", hoop, 0.011, BRITISH_OLIVE, segments=8)
        # Side reflectors.
        at = seat((side * 0.769, 1.325, 0.735), (side, 0, 0))
        kit.add(lathe("reflector_rim", [(0.040, 0.0), (0.058, 0.0), (0.056, 0.012), (0.040, 0.014)], segments=24, closed=True), BRITISH_OLIVE, at=at)
        kit.add(lathe("reflector", [(0.042, 0.004), (0.0, 0.008)], segments=24), MARKING_RED, at=at)
        # Tail: reflector, lamp and bumperette.
        at = seat((side * 0.605, TAIL_Y + 0.004, 0.655), (0, 1, 0))
        kit.add(lathe("tail_reflector_rim", [(0.040, 0.0), (0.056, 0.0), (0.054, 0.012), (0.040, 0.014)], segments=24, closed=True), BRITISH_OLIVE, at=at)
        kit.add(lathe("tail_reflector", [(0.042, 0.004), (0.0, 0.008)], segments=24), MARKING_RED, at=at)
        at = seat((side * 0.480, TAIL_Y + 0.004, 0.650), (0, 1, 0))
        kit.add(lathe("tail_lamp", [(0.050, 0.0), (0.050, 0.040), (0.042, 0.052), (0.0, 0.056)], segments=22), BRITISH_OLIVE, at=at)
        kit.box("tail_lamp_slot", (0.055, 0.012, 0.004), (0, 0, 0.056), MARKING_RED, at=at, bevel=0.0)
        kit.box("bumperette", (0.265, 0.045, 0.125), (side * 0.415, 1.545, 0.535), BRITISH_OLIVE, bevel=0.010, segments=2)
        kit.box("bumperette_stay", (0.05, 0.12, 0.08), (side * FRAME_X, 1.485, 0.51), BRITISH_OLIVE)
    kit.box("rear_member", (1.12, 0.05, 0.085), (0, 1.465, 0.515), BRITISH_OLIVE, bevel=0.006)
    # Towing pintle between them.
    kit.box("pintle_plate", (0.17, 0.02, 0.13), (0, 1.50, 0.545), BRITISH_OLIVE)
    kit.bolts("pintle_bolts", [seat((x, 1.51, z), (0, 1, 0)) for x in (-0.065, 0.065) for z in (0.50, 0.59)], BRITISH_OLIVE, radius=0.011)
    kit.bar("pintle", smooth_path([(0, 1.50, 0.545), (0, 1.57, 0.545), (0, 1.615, 0.565), (0, 1.60, 0.61), (0, 1.555, 0.615)], per=4), 0.017, BRITISH_OLIVE, segments=8)

    # Folded hood bows, sleeping along the sides and round the tail.
    for index, z in enumerate((1.090, 1.125)):
        inset = index * 0.004
        bend = [(0.672 + math.cos(a) * (0.115 - inset), 1.345 + math.sin(a) * (0.115 - inset)) for a in (math.pi / 2 * i / 6 for i in range(7))]
        start = [(0.785 - inset, 0.55 + index * 0.06), (0.787 - inset, 1.10)]
        plan = [*start, *bend]
        kit.bar("hood_bow", [(x, y, z) for x, y in [*plan, *[(-x, y) for x, y in reversed(plan)]]], 0.013, BRITISH_OLIVE, segments=8)
    for side in (-1.0, 1.0):
        kit.box("bow_socket", (0.028, 0.030, 0.155), (side * 0.776, 0.548, 1.055), BRITISH_OLIVE, bevel=0.005)
        kit.box("bow_joint", (0.018, 0.065, 0.045), (side * 0.784, 0.625, 1.125), BRITISH_OLIVE, bevel=0.006)
        kit.box("bow_cradle", (0.024, 0.045, 0.080), (side * 0.780, 1.09, 1.050), BRITISH_OLIVE, bevel=0.004)

    _build_spare(kit)
    _build_jerrycan(kit)
    _build_tools(kit)


def _build_spare(kit: Kit) -> None:
    # The wheel is modelled facing +X; here it faces aft.
    at = Matrix.Translation((-0.27, 1.558, 1.025)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    road_wheel(kit, "spare", at, radius=WHEEL_RADIUS, width=WHEEL_WIDTH, rim=RIM_RADIUS, paint=BRITISH_OLIVE, lugs=42)
    kit.box("spare_bracket", (0.24, 0.07, 0.24), (-0.27, 1.470, 0.99), BRITISH_OLIVE, bevel=0.010)


def _build_jerrycan(kit: Kit) -> None:
    x, y, low, high = 0.335, 1.545, 0.785, 1.225
    paint = BRITISH_OLIVE_DUSTY
    body = [(px + x, py + y) for px, py in rounded_rect(0.345, 0.155, 0.035, steps=4)]
    kit.add(prism("can", body, low, high), paint, bevel=0.018, segments=3, smooth=45.0)
    # The pressed X on each broad face.
    for face_y, direction in ((y + 0.078, 1.0), (y - 0.078, -1.0)):
        for slope in (-1.0, 1.0):
            kit.bar("can_rib", [(x - 0.115, face_y, 1.0 - slope * 0.145), (x + 0.115, face_y, 1.0 + slope * 0.145)], 0.009, paint)
    kit.add(tube("can_seam", [(x - 0.1735, y, low + 0.03), (x - 0.1735, y, high - 0.03)], 0.006), paint)
    # Three handles, so that two men can carry it, and the cam-lock spout.
    for offset in (-0.045, 0.0, 0.045):
        kit.bar("can_handle", smooth_path([(x - 0.115, y + offset, high - 0.01), (x - 0.105, y + offset, high + 0.038), (x, y + offset, high + 0.042), (x + 0.045, y + offset, high - 0.005)], per=3), 0.008, paint)
    kit.add(lathe("can_spout", [(0.030, -0.02), (0.030, 0.030), (0.036, 0.034), (0.036, 0.050), (0.0, 0.054)], segments=18), paint, at=seat((x + 0.115, y, high), (0.45, 0, 0.9)))
    # Its tray, and the strap that holds it in.
    kit.box("can_tray", (0.385, 0.185, 0.014), (x, y, low - 0.008), BRITISH_OLIVE, bevel=0.003)
    kit.box("can_lip", (0.385, 0.010, 0.060), (x, y + 0.090, low + 0.020), BRITISH_OLIVE, bevel=0.002)
    for side in (-1.0, 1.0):
        kit.box("can_cheek", (0.010, 0.185, 0.110), (x + side * 0.189, y, low + 0.045), BRITISH_OLIVE, bevel=0.002)
    kit.box("can_strap", (0.036, 0.008, 0.420), (x, y + 0.092, 1.005), BRITISH_OLIVE, bevel=0.0)
    kit.box("strap_buckle", (0.058, 0.014, 0.050), (x, y + 0.096, 1.110), TRACK_STEEL, bevel=0.004)
    kit.box("strap_top", (0.036, 0.180, 0.008), (x, y, high + 0.050), BRITISH_OLIVE, bevel=0.0)


def _build_tools(kit: Kit) -> None:
    """Shovel and axe strapped below the driver's opening, on the port side."""
    x = 0.775
    kit.bar("shovel_haft", [(x, -0.33, 0.688), (x, 0.0, 0.688), (x, 0.24, 0.688)], 0.016, WOOD, segments=8)
    grip = [(x, 0.24, 0.688), (x, 0.29, 0.730), (x, 0.36, 0.738), (x, 0.36, 0.638), (x, 0.29, 0.646), (x, 0.24, 0.688)]
    kit.bar("shovel_grip", grip, 0.011, WOOD, segments=8)
    blade = prism("shovel_blade", [(-0.30, 0.785), (-0.40, 0.780), (-0.485, 0.745), (-0.515, 0.688), (-0.485, 0.630), (-0.40, 0.595), (-0.30, 0.590)], -0.004, 0.004)
    # Outline is (y, z); stand it on the body side.
    stand = Matrix(((0, 0, 1, x - 0.006), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    kit.add(blade, GUN_STEEL, at=stand)
    kit.bar("axe_haft", smooth_path([(x, -0.36, 0.565), (x, -0.15, 0.555), (x, 0.10, 0.572), (x, 0.36, 0.545)], per=4), 0.015, WOOD, segments=8)
    head = meshbuild.loft_rings("axe_head", [
        [(x - 0.018, 0.33, 0.52), (x + 0.018, 0.33, 0.52), (x + 0.018, 0.41, 0.52), (x - 0.018, 0.41, 0.52)],
        [(x - 0.018, 0.335, 0.585), (x + 0.018, 0.335, 0.585), (x + 0.018, 0.405, 0.585), (x - 0.018, 0.405, 0.585)],
        [(x - 0.003, 0.305, 0.665), (x + 0.003, 0.305, 0.665), (x + 0.003, 0.435, 0.665), (x - 0.003, 0.435, 0.665)],
    ])
    kit.add(head, GUN_STEEL)
    for y, z, height in ((-0.20, 0.625, 0.17), (0.14, 0.630, 0.17)):
        kit.box("tool_strap", (0.008, 0.028, height), (x + 0.019, y, z), BRITISH_OLIVE_DUSTY, bevel=0.0)
        for end in (-1.0, 1.0):
            kit.box("strap_foot", (0.050, 0.030, 0.012), (x - 0.004, y, z + end * height / 2), BRITISH_OLIVE_DUSTY, bevel=0.002)


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Jeep as one rigid body: nothing on it moves independently."""
    kit = Kit("jeep")
    _build_chassis(kit)
    _build_front(kit)
    _build_body(kit)
    _build_fittings(kit)
    return assembly.single(kit.parts)
