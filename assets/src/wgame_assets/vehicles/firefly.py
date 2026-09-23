"""Sherman Firefly VC, late 1944, British.

The Firefly is a Sherman with a 17-pounder anti-tank gun crammed into it, and
everything distinctive about its silhouette follows from that gun: a barrel
far longer than any other Sherman's, and a large counterweight box bolted to
the back of the turret to balance it.

But a long gun on a generic box is not a Sherman, and the governing rule for
this asset set is that a simple shape still has to be recognisable to someone
who knows the original. For a Sherman that means four things, and the hull is
built around them:

1. **A large sloped glacis.** The front plate is the dominant feature of the
   hull, not a chamfer on a box. It lies back at 35 degrees from horizontal,
   56 from vertical, and covers most of the front of the vehicle.
2. **A sharp cast nose.** The one-piece final drive housing juts forward
   below the glacis to a chisel edge, low and well ahead of the plate. An
   earlier version made it a round drum; the reference drawing has it
   pointed.
3. **Hull flush with the tracks.** A Sherman's sponsons extend out to the
   track's outer face. An earlier version narrowed the hull so the tracks
   would show as dark strips from above, which bought a little legibility at
   the cost of the vehicle's proportions and made it read as a narrow box
   sitting on wide tracks. Accuracy of a distinctive characteristic wins.
4. **A trapezoidal side view.** Sloped glacis forward, flat deck, sloped
   tail. Not a rectangle.

The one place this departs from scale is barrel diameter. A 17-pounder barrel
is about 140 mm across. Over a 7.85 m vehicle drawn 48 pixels wide, that is
0.85 of a pixel: it would alias into a faint intermittent smudge and the
vehicle's single most identifying feature would be lost to the sampler. The
barrel is therefore modelled at roughly 1.9 times true diameter, which is
about 1.6 pixels and survives. Its *length* is left true, because length is
what carries the identification and it costs nothing to keep honest.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, markings, meshbuild, palette, running_gear
from ..core.materials import assign
from ..registry import VehicleSpec

# Dimensions are measured from reference/firefly-fourview.gif: its side and
# plan views at 347.6 px/m, which makes the plan view 2.67 m wide and the
# side view 7.76 m long over the gun. Its front view is drawn at a different
# scale and is not used for measurement.

# --- hull -------------------------------------------------------------------
# The hull is flush with the track outer faces, which is what a Sherman
# actually looks like: 2.62 m over the sponsons against tracks 2.67 m over
# their outer edges. The tracks read as a thin dark line at the very edge of
# the plan view rather than as separate strips either side of a narrow box.

HULL_REAR_Y = 3.04
HULL_WIDTH = 2.62
HULL_FLOOR_Z = 0.52
HULL_ROOF_Z = 2.00
# The hull top is flat over the driver's compartment and then slopes DOWN
# toward the tail, from just behind the turret front. That rearward slope is
# a real and quite visible part of a Sherman's side profile, and the drawing
# has it falling almost half a metre.
DECK_BREAK_Y = -0.60          # where the flat roof gives way to the slope
ENGINE_DECK_END_Y = 2.68
ENGINE_DECK_END_Z = 1.52
REAR_PLATE_TOP_Z = 1.28

# The glacis runs up from the top of the nose casting at a fixed angle, so
# its top is derived rather than set: move the casting or change the angle
# and the plate follows.
GLACIS_BOTTOM = (-2.53, 1.28)
GLACIS_ANGLE_DEGREES = 35.0   # from horizontal; 56 from vertical

# The cast final drive housing, from the glacis foot forward to its chisel
# edge and back underneath. Read point by point off the side view.
NOSE_OUTLINE = (
    (-2.80, 1.28),
    (-3.00, 1.24),
    (-3.18, 1.12),
    (-3.30, 0.95),
    (-3.37, 0.77),            # the chisel edge, well ahead of the plate
    # The underside rises going back, so the sprocket shows beneath it.
    (-2.90, 0.86),
)

# --- running gear -----------------------------------------------------------

TRACK_X = 1.12
TRACK_WIDTH = 0.42
TRACK_TOP_Z = 0.98
TRACK_FRONT_Y = -3.15         # round the sprocket, level with the nose
TRACK_REAR_Y = 2.93           # round the idler, just inside the hull tail
TRACK_END_HEIGHT = 0.78
TRACK_GROUND_INSET = 0.75

WHEEL_RADIUS = 0.25
WHEEL_FACE_X = TRACK_X + TRACK_WIDTH / 2.0
# Three bogies of two wheels, the rear two further forward than the first
# model had them: the rear bogie sat almost half a metre too far aft.
WHEEL_Y = (-2.25, -1.43, -0.69, 0.13, 0.95, 1.75)
BOGIE_Y = (-1.84, -0.28, 1.35)

# --- turret -----------------------------------------------------------------

TURRET_Y = -0.20
TURRET_RADIUS = 0.97
TURRET_TOP_RADIUS = 0.70
TURRET_HEIGHT = 0.65
TURRET_ROOF_Z = HULL_ROOF_Z + TURRET_HEIGHT

# The counterweight bolts straight onto the back of the round turret. An
# earlier version put a separate bustle box between the two, which added a
# third mass behind the turret and turned the Firefly's one distinctive
# feature into a muddle of blocks.
# The front face is buried well inside the turret. The turret's sides slope
# in as they rise, so a box that only just met it at mid-height left a strip
# of deck showing between the two at the top, visible from above.
COUNTERWEIGHT_FRONT_Y = 0.45
COUNTERWEIGHT_REAR_Y = 1.29
COUNTERWEIGHT_Z = 2.32
COUNTERWEIGHT_HEIGHT = 0.46

# --- gun --------------------------------------------------------------------

GUN_Z = 2.32
MANTLET_Y = -1.12
BARREL_BREECH_Y = -1.25
BARREL_MUZZLE_Y = -4.40
BARREL_RADIUS = 0.135         # ~1.9x true scale; see the module docstring
BARREL_MUZZLE_RADIUS = 0.115
MUZZLE_BRAKE_RADIUS = 0.175
MUZZLE_BRAKE_LENGTH = 0.32

# Star radius. The circle around it is 1.42 times this, so the whole
# marking comes out about 1.31 m across, comfortably inside the 15-60 inch
# range the aerial recognition marking was painted at.
STAR_RADIUS = 0.46


def glacis_bottom() -> tuple[float, float]:
    """Where the glacis meets the top of the nose casting."""
    return GLACIS_BOTTOM


def glacis_top() -> tuple[float, float]:
    """Where the glacis reaches the hull roof and the flat deck begins."""
    rise = HULL_ROOF_Z - GLACIS_BOTTOM[1]
    run = rise / math.tan(math.radians(GLACIS_ANGLE_DEGREES))
    return (GLACIS_BOTTOM[0] + run, HULL_ROOF_Z)


def engine_deck_slope() -> tuple[tuple[float, float], tuple[float, float]]:
    """The sloping engine deck, as the two ``(y, z)`` points it runs between.

    Exported because anything placed on the deck has to follow it: a marking
    or a stowage box positioned at a fixed height would float off the back or
    sink into the front.
    """
    return (DECK_BREAK_Y, HULL_ROOF_Z), (ENGINE_DECK_END_Y, ENGINE_DECK_END_Z)


def deck_height(y: float) -> float:
    """Height of the hull top at a station along the vehicle."""
    if y <= DECK_BREAK_Y:
        return HULL_ROOF_Z
    if y >= ENGINE_DECK_END_Y:
        return ENGINE_DECK_END_Z
    travel = (y - DECK_BREAK_Y) / (ENGINE_DECK_END_Y - DECK_BREAK_Y)
    return HULL_ROOF_Z + (ENGINE_DECK_END_Z - HULL_ROOF_Z) * travel


def _hull_profile() -> list[tuple[float, float]]:
    """The hull's side outline.

    Read from the bottom of the glacis: up the sloped front plate, back along
    the flat roof, down the sloping engine deck, down the rear plates, forward
    along the floor, then up round the nose casting's chisel edge to where
    the glacis starts. The floor sits below the track top and is hidden
    behind the tracks in any side view, which is correct and saves modelling
    a separate narrower lower hull that nobody can see.
    """
    return [
        glacis_bottom(),
        glacis_top(),
        (DECK_BREAK_Y, HULL_ROOF_Z),
        (ENGINE_DECK_END_Y, ENGINE_DECK_END_Z),
        (HULL_REAR_Y, ENGINE_DECK_END_Z),
        (HULL_REAR_Y - 0.01, REAR_PLATE_TOP_Z),
        # The lower rear plate slopes in under the tail, above the idler.
        (HULL_REAR_Y - 0.04, 0.86),
        (HULL_REAR_Y - 0.24, HULL_FLOOR_Z),
        (NOSE_OUTLINE[-1][0] + 0.30, HULL_FLOOR_Z),
        *reversed(NOSE_OUTLINE),
    ]


def _build_running_gear() -> list[bpy.types.Object]:
    """Tracks, road wheels and suspension blocks."""
    parts: list[bpy.types.Object] = []

    profile = running_gear.track_profile(
        front_y=TRACK_FRONT_Y,
        rear_y=TRACK_REAR_Y,
        top_z=TRACK_TOP_Z,
        nose_radius=TRACK_END_HEIGHT,
        ground_inset=TRACK_GROUND_INSET,
    )
    for track in running_gear.track_pair("track", profile, width=TRACK_WIDTH, x_center=TRACK_X):
        parts.append(assign(track, palette.TRACK_STEEL))

    for wheel in running_gear.bogie_row(
        "wheel",
        y_positions=WHEEL_Y,
        x_face=WHEEL_FACE_X,
        wheel_radius=WHEEL_RADIUS,
        wheel_width=0.06,
    ):
        parts.append(assign(meshbuild.shade_smooth(wheel), palette.RUBBER))

    # The suspension blocks are painted in the dusty variant, not the base
    # olive. Vehicles are filthy along the bottom edge and clean on top, and
    # reproducing that as a light band low down doubles as value separation:
    # it stops the hull and the tracks merging into one dark mass at distance.
    for housing in running_gear.bogie_housings(
        "bogie",
        y_positions=BOGIE_Y,
        x_center=WHEEL_FACE_X - 0.05,
        size=(0.09, 0.74, 0.46),
        z=0.52,
    ):
        parts.append(assign(housing, palette.BRITISH_OLIVE_DUSTY))

    return parts


def _build_hull() -> list[bpy.types.Object]:
    """Hull, nose casting, glacis hatches and applique armour."""
    parts: list[bpy.types.Object] = []

    hull = meshbuild.extrude_profile("hull", _hull_profile(), HULL_WIDTH)
    meshbuild.bevel(hull, width=0.045, segments=2)
    # Smoothed at a deliberately shallow angle. The nose arc turns about 6
    # degrees per facet and must read as round; the engine deck break turns
    # about 12 and must stay a crisp line, as must every plate joint. Nine
    # degrees separates them.
    meshbuild.shade_smooth(hull, angle=9.0)
    parts.append(assign(hull, palette.BRITISH_OLIVE))

    # Driver and co-driver hatches, lying flush ON the glacis rather than on
    # the deck. They are on the sloped plate on the real vehicle, and putting
    # them there is what makes the glacis read as a surface with things on it
    # rather than as a bare chamfer.
    hatch_profile = meshbuild.slope_plate_profile(
        glacis_bottom(), glacis_top(), position=0.58, half_length=0.30, thickness=0.09
    )
    for index, x in enumerate((-0.58, 0.58)):
        hatch = meshbuild.extrude_profile(
            f"crew_hatch_{index}", hatch_profile, 0.62, x_center=x
        )
        meshbuild.bevel(hatch, width=0.03, segments=2)
        parts.append(assign(hatch, palette.BRITISH_OLIVE))

    # Applique armour over the forward sponson ammunition stowage: a real
    # late-production feature, and a cheap value break on an otherwise blank
    # hull side. The drawing shows one plate on the side it depicts; the
    # rear pair the first model carried is not there, and there is no
    # drawing of the other side to justify keeping them.
    half_width = HULL_WIDTH / 2.0
    for index, side in enumerate((-1.0, 1.0)):
        plate = meshbuild.box(
            f"applique_{index}", (0.05, 0.70, 0.52), (side * half_width, -1.19, 1.58)
        )
        meshbuild.bevel(plate, width=0.02, segments=2)
        parts.append(assign(plate, palette.BRITISH_OLIVE_DUSTY))

    return parts


def _build_turret() -> list[bpy.types.Object]:
    """Cast turret, bustle, the Firefly counterweight, and roof fittings."""
    parts: list[bpy.types.Object] = []

    turret = meshbuild.cylinder(
        "turret",
        TURRET_RADIUS,
        TURRET_HEIGHT,
        center=(0.0, TURRET_Y, HULL_ROOF_Z + TURRET_HEIGHT / 2.0),
        axis="Z",
        segments=20,
        end_radius=TURRET_TOP_RADIUS,
    )
    meshbuild.shade_smooth(turret, angle=50.0)
    parts.append(assign(turret, palette.BRITISH_OLIVE_TURRET))

    # The counterweight. Historically a plain welded box, and the second
    # thing after the barrel that says "Firefly" rather than "Sherman", so it
    # is modelled at full size and left as a single hard-edged block that
    # catches a highlight against the rounded turret ahead of it.
    weight_length = COUNTERWEIGHT_REAR_Y - COUNTERWEIGHT_FRONT_Y
    counterweight = meshbuild.box(
        "counterweight",
        (0.92, weight_length, COUNTERWEIGHT_HEIGHT),
        (0.0, (COUNTERWEIGHT_FRONT_Y + COUNTERWEIGHT_REAR_Y) / 2.0, COUNTERWEIGHT_Z),
    )
    meshbuild.bevel(counterweight, width=0.03, segments=2)
    parts.append(assign(counterweight, palette.BRITISH_OLIVE_TURRET))

    # The commander's cupola is offset to starboard (-X) and the loader's
    # hatch to port (+X), as the plan view shows. That asymmetry is real, and
    # it is also the only feature that lets a test tell a correctly built
    # vehicle from a mirrored one. Both were once on the wrong side, placed
    # under the mistaken belief that +X was starboard.
    cupola = meshbuild.cylinder(
        "cupola", 0.30, 0.16, center=(-0.42, -0.55, TURRET_ROOF_Z + 0.08), axis="Z", segments=14
    )
    meshbuild.shade_smooth(cupola, angle=50.0)
    parts.append(assign(cupola, palette.BRITISH_OLIVE_TURRET))

    hatch = meshbuild.cylinder(
        "loader_hatch", 0.24, 0.07,
        center=(0.40, -0.50, TURRET_ROOF_Z + 0.035), axis="Z", segments=12,
    )
    meshbuild.shade_smooth(hatch, angle=50.0)
    parts.append(assign(hatch, palette.BRITISH_OLIVE_DARK))

    return parts


def _build_gun() -> list[bpy.types.Object]:
    """Mantlet, the 17-pounder barrel, and its muzzle brake."""
    parts: list[bpy.types.Object] = []

    # A wide, low rotor shield rather than a drum: 0.9 m across and about
    # half that tall in the drawing. A round mantlet the full width tall
    # stood up above the turret front.
    mantlet = meshbuild.loft_ellipse(
        "mantlet",
        ((MANTLET_Y - 0.23, 0.45, 0.26, GUN_Z), (MANTLET_Y + 0.23, 0.45, 0.26, GUN_Z)),
        segments=16,
    )
    meshbuild.shade_smooth(mantlet, angle=50.0)
    parts.append(assign(mantlet, palette.BRITISH_OLIVE_TURRET))

    barrel = meshbuild.cylinder(
        "barrel",
        BARREL_RADIUS,
        abs(BARREL_MUZZLE_Y - BARREL_BREECH_Y),
        center=(0.0, (BARREL_BREECH_Y + BARREL_MUZZLE_Y) / 2.0, GUN_Z),
        axis="Y",
        segments=12,
        end_radius=BARREL_MUZZLE_RADIUS,
    )
    meshbuild.shade_smooth(barrel, angle=50.0)
    parts.append(assign(barrel, palette.GUN_STEEL))

    # The muzzle brake is wider than the barrel and so is the part of the gun
    # most likely to survive downscaling. It anchors the far end of the line.
    brake = meshbuild.cylinder(
        "muzzle_brake",
        MUZZLE_BRAKE_RADIUS,
        MUZZLE_BRAKE_LENGTH,
        center=(0.0, BARREL_MUZZLE_Y - MUZZLE_BRAKE_LENGTH / 2.0, GUN_Z),
        axis="Y",
        segments=12,
    )
    meshbuild.shade_smooth(brake, angle=50.0)
    parts.append(assign(brake, palette.GUN_STEEL))

    return parts


def _build_stowage() -> list[bpy.types.Object]:
    """Stowage, exhaust and the recognition star."""
    parts: list[bpy.types.Object] = []
    slope_start, slope_end = engine_deck_slope()

    # No canvas roll on the turret. It was there to pull a second light mark
    # away from the recognition star, but with the separate bustle removed the
    # turret finally reads as one round mass with one block behind it, and a
    # pale lump on the roof undid exactly that. The star is now the only light
    # mark on the vehicle, which is what it should be.
    # Flanking the star on the rear deck rather than sitting just behind the
    # counterweight, where in side view they stacked against it and turned
    # the turret's one clean block back into a pile of boxes.
    # Stowage boxes lie ON the sloping deck rather than being axis-aligned
    # boxes placed at its average height, which left them dug in at the front
    # edge and floating at the back.
    stow_profile = meshbuild.slope_plate_profile(
        slope_start, slope_end, position=0.575, half_length=0.33, thickness=0.26
    )
    # Moved outboard to clear the recognition circle, which is much wider
    # than the bare star was and which the boxes were sitting on top of.
    for index, x in enumerate((-1.04, 1.04)):
        stow = meshbuild.extrude_profile(f"stowage_{index}", stow_profile, 0.44, x_center=x)
        meshbuild.bevel(stow, width=0.03, segments=2)
        parts.append(assign(stow, palette.BRITISH_OLIVE_DUSTY))

    exhaust = meshbuild.box("exhaust", (0.95, 0.20, 0.26), (0.0, HULL_REAR_Y - 0.06, 1.00))
    parts.append(assign(exhaust, palette.EXHAUST_RUST))

    # The star lies on the engine deck, which now slopes, so it is projected
    # onto that slope rather than drawn at one fixed height.
    circle, star = markings.star_in_circle_on_slope(
        "star", STAR_RADIUS, center=(0.0, 2.10), slope_start=slope_start, slope_end=slope_end
    )
    parts.append(assign(circle, palette.MARKING_WHITE))
    parts.append(assign(star, palette.MARKING_WHITE))

    return parts


def build(spec: VehicleSpec) -> list[assembly.Group]:
    """Build the Firefly as a hull with a traversing turret.

    The turret is a separate group, and everything bolted to it travels with
    it: the gun, the mantlet, the cupola, and the counterweight on the back.
    That last one is the whole reason for the split. The counterweight exists
    to balance the 17-pounder, so it is part of the turret and has to swing
    with it; welded to the hull it would be nonsense.

    The pivot is the turret ring, so the engine traverses the turret by
    rotating this node about its own Z with no offset to look up.
    """
    return [
        assembly.Group(
            assembly.ROOT,
            [*_build_running_gear(), *_build_hull(), *_build_stowage()],
        ),
        assembly.Group(
            "turret",
            [*_build_turret(), *_build_gun()],
            pivot=(0.0, TURRET_Y, HULL_ROOF_Z),
            parent=assembly.ROOT,
        ),
    ]
