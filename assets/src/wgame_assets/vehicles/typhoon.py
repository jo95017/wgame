"""Hawker Typhoon Mk IB with RP-3 rockets, RAF, 1944.

The Typhoon is the only aircraft in the set and the only asset normally seen
from directly above, which changes what matters. For a tank the important
silhouette is the side; for this it is the **planform**, so the wing carries
the identification: thick, sharply tapered, at true span.

Four features make it a Typhoon rather than a generic fighter, and the model
is built around them.

**The chin radiator.** An enormous duct slung under the nose, deeper than the
fuselage it hangs from. Nothing else of the period looks like it, and it is
the reason the aircraft reads as blunt-nosed from any angle.

**The D-Day invasion stripes.** Five alternating black and white bands across
the outer wings and around the rear fuselage. They are the highest contrast
feature in the whole asset set and exist for exactly our problem: identifying
an aircraft in a fraction of a second. They are real geometry, not decals -
the wing is a run of abutting spanwise segments, each inheriting the chord
the continuous wing would have had at its station.

**A low wing.** The wing joins at the bottom of the fuselage, not halfway up
it. An earlier version had it mid-mounted, which quietly turned the aircraft
into something else.

**The rockets.** Four RP-3 under each wing, reading from above as two rows of
dark dashes, which says ground attack rather than fighter.

The propeller has **no blades**. In flight a propeller is a faint disc at
most, and four static blades read as a stopped engine on an aircraft that is
obviously flying. Only the spinner is modelled. A translucent haze disc would
be closer still, but alpha blending is ruled out for the whole set by
ADR-003, so that is a decision to take deliberately rather than by accident.

The aircraft is modelled in flight with the gear up, so its recorded height
is the measured airborne bounding box rather than the 4.67 m quoted for it
sitting on its tailwheel.
"""

from __future__ import annotations

import math

import bpy

from ..core import assembly, markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

# Dimensions below are measured from the three-view in
# reference/Hawker_Typhoon_3-view.svg, scaled so its plan view is 9.73 m long
# (198 px/m at 4x). The side view shows the aircraft tail-down on its wheels,
# so it was levelled by 12 degrees, until the propeller disc stood vertical,
# before anything was read off it. Heights are given relative to the thrust
# line at FUSELAGE_Z.

FUSELAGE_Z = 2.20            # the thrust line, through the spinner
SPINNER_TIP_Y = -5.25
NOSE_Y = -4.62               # the spinner backplate and the front of the cowling
TAIL_Y = 4.48                # the rudder's trailing edge

# The spinner is a long rounded cone, 0.63 m long and 0.82 m across its base:
# nearly as wide as the cowling behind it, which is much of why the nose reads
# as blunt.
SPINNER_STATIONS = (
    (SPINNER_TIP_Y, 0.02, 0.02, FUSELAGE_Z),
    (-5.10, 0.20, 0.20, FUSELAGE_Z),
    (-4.92, 0.32, 0.32, FUSELAGE_Z),
    (-4.75, 0.39, 0.39, FUSELAGE_Z),
    (NOSE_Y, 0.41, 0.41, FUSELAGE_Z),
)

# The fuselage, as elliptical sections (y, half-width, half-height, z-centre).
#
# Deeper than it is wide: about 1.05 m across in plan against 1.5 m deep
# at the cockpit. It was a chain of circular cylinders, and a circle 1.2 m
# across left the chin radiator hanging underneath it like a separate pod.
# The spine falls steadily from the cockpit to the tail while the belly rises,
# so the rear fuselage is a long, slightly drooping taper.
FUSELAGE_STATIONS = (
    (NOSE_Y, 0.50, 0.45, 2.15),
    (-4.00, 0.53, 0.57, 2.12),
    (-3.00, 0.54, 0.72, 2.035),
    (-2.26, 0.53, 0.76, 2.00),
    (-0.41, 0.50, 0.725, 2.015),
    (1.48, 0.37, 0.58, 2.03),
    (2.68, 0.25, 0.48, 2.04),
    (3.74, 0.12, 0.385, 1.985),
    (4.10, 0.06, 0.20, 2.00),
)

# The chin radiator, in the same form. Wider than it is deep at the mouth,
# 1.24 m across, and 1.27 m below the thrust line at its lowest. Behind the
# mouth its lower line runs level for a metre, then rises and fairs into the
# belly by y = -2.50. It used to be a round cylinder ending in a flat disc,
# which is what made it look bolted on.
#
# Its upper half is hidden, running well up inside the fuselage. Two ovals
# that merely touch leave a waist where each narrows toward the other, and
# that waist is what makes a radiator look slung underneath rather than part
# of the nose. Overlapping them deeply gives the continuous egg-shaped nose
# section of the front view: narrower round the spinner, widest at the lip.
RADIATOR_STATIONS = (
    (-4.47, 0.58, 0.64, 1.66),
    (-4.00, 0.62, 0.71, 1.64),
    (-3.50, 0.62, 0.70, 1.65),
    (-3.00, 0.56, 0.605, 1.745),
    (-2.50, 0.44, 0.50, 1.78),
)

# The dark intake face, 0.92 m wide and 0.53 m deep, standing just proud of
# the radiator's mouth.
INTAKE_STATIONS = (
    (-4.50, 0.46, 0.265, 1.315),
    (-4.44, 0.46, 0.265, 1.315),
)

# A low, faired canopy, 1.83 m long and 0.87 m above the thrust line at its
# peak. Its lower half is buried in the spine; the sections sit low enough
# that the canopy's sides meet the fuselage rather than standing off it.
CANOPY_STATIONS = (
    (-2.29, 0.26, 0.08, 2.64),
    (-1.95, 0.31, 0.30, 2.70),
    (-1.50, 0.33, 0.37, 2.70),
    (-0.95, 0.30, 0.28, 2.70),
    (-0.46, 0.14, 0.06, 2.64),
)

# Low wing: the root's lower surface sits level with the belly, 0.95 m below
# the thrust line, not halfway up the fuselage.
WING_Z = 1.42
WING_HALF_SPAN = 6.335

# The planform, as straight leading and trailing edges fitted to the plan
# view: (y at the centre line, change in y per metre outboard). The leading
# edge sweeps back gently and the trailing edge comes forward steeply, so the
# taper is almost all on the trailing edge. The root leading edge is just
# behind the spinner, with the cockpit over the rear half of the wing. The
# first model had the whole wing 0.85 m further aft.
WING_LEADING_EDGE = (-3.674, 0.068)
WING_TRAILING_EDGE = (-0.795, -0.175)

# Where the tip starts to round off. Outboard of here the chord closes
# elliptically about the mid-chord, which is the Typhoon's rounded tip.
WING_ROUND_FROM_X = 5.60

# The striped section of the wing, in metres from the centre line.
STRIPE_INNER_X = 2.90
STRIPE_BAND_WIDTH = 0.32
STRIPE_BANDS = ("white", "black", "white", "black", "white")

# Roundels sit OUTBOARD of the identification stripes, which is where they
# were actually carried once the stripes were applied.
ROUNDEL_X = 5.10
ROUNDEL_RADIUS = 0.44

ROCKET_STATIONS_X = (1.55, 2.30, 3.05, 3.80)
ROCKET_Z = 1.02

# The tailplane, in the same form. Also moved forward, by about 0.8 m: its
# leading edge starts well ahead of the fin.
TAILPLANE_Z = 2.30
TAILPLANE_HALF_SPAN = 2.08
TAILPLANE_LEADING_EDGE = (2.30, 0.105)
TAILPLANE_TRAILING_EDGE = (3.73, -0.13)
TAILPLANE_ROUND_FROM_X = 1.60


# Section ordinates as (fraction of chord from the leading edge, height), for
# the wing at a 2.90 m chord. Upper surface front to back, then lower surface
# back to front.
_SECTION = (
    (0.00, 0.02), (0.06, 0.14), (0.16, 0.20), (0.30, 0.22), (0.50, 0.19),
    (0.72, 0.12), (0.88, 0.06), (1.00, 0.00),
    (0.80, -0.08), (0.56, -0.15), (0.32, -0.17), (0.14, -0.13), (0.04, -0.06),
)
_SECTION_CHORD = 2.90

_TAIL_SECTION = (
    (0.00, 0.03), (0.16, 0.11), (0.42, 0.12), (0.70, 0.07), (1.00, 0.00),
    (0.72, -0.07), (0.40, -0.10), (0.14, -0.07),
)
_TAIL_SECTION_CHORD = 1.26

# Upper surfaces are Dark Green and lower surfaces Medium Sea Grey, as in the
# reference scheme for No. 247 Squadron, summer 1944. A material covers a
# whole object, so each surface is built as two halves meeting on a split
# line: the chord for a wing or tailplane, and for the fuselage a line a
# little below its centre, where the scheme's demarcation runs.
UPPER, LOWER = "upper", "lower"
FUSELAGE_SPLIT_DEGREES = -20.0


def _split_section(section) -> dict[str, list[tuple[float, float]]]:
    """A section's upper and lower halves, each closed along the chord.

    Sections run from the leading edge over the top to the trailing edge at
    (1.0, 0.0), then back underneath.
    """
    trailing = next(index for index, (fraction, _) in enumerate(section) if fraction == 1.0)
    return {
        UPPER: list(section[: trailing + 1]),
        LOWER: [*section[trailing:], section[0]],
    }


def _unit_section(section, chord: float) -> list[tuple[float, float]]:
    """A section rescaled to a 1 m chord, centred on its mid-chord.

    Lofting a unit section with a station's scale set to its chord in metres
    makes the thickness follow the chord, and centring it on the mid-chord
    makes the rounded tips close symmetrically rather than toward one edge.
    """
    return [(fraction - 0.5, height / chord) for fraction, height in section]


def _planform_station(
    x: float,
    leading: tuple[float, float],
    trailing: tuple[float, float],
    round_from: float,
    half_span: float,
    z: float,
) -> tuple[float, float, float, float]:
    """The loft station for a tapered surface with an elliptical tip, at ``x``."""
    le = leading[0] + leading[1] * x
    te = trailing[0] + trailing[1] * x
    chord = te - le
    if x > round_from:
        reach = (x - round_from) / (half_span - round_from)
        chord *= math.sqrt(max(1.0 - reach * reach, 0.0))
    # The very tip closes to a sliver, not to nothing, so it stays a solid.
    return (x, max(chord, 0.04), (le + te) / 2.0, z)


def _surface_stations(
    inner_x: float,
    outer_x: float,
    leading: tuple[float, float],
    trailing: tuple[float, float],
    round_from: float,
    half_span: float,
    z: float,
) -> list[tuple[float, float, float, float]]:
    """Stations spanning one slice of a surface.

    The straight-tapered part needs only its two ends. Anywhere across the
    rounded tip gets a station every few centimetres so the curve reads.
    """
    xs = [inner_x, outer_x]
    if outer_x > round_from:
        start = max(inner_x, round_from)
        steps = 6
        xs += [start + (outer_x - start) * math.sin(math.pi / 2 * i / steps) for i in range(1, steps)]
        xs.append(start)
    xs = sorted({round(x, 5) for x in xs})
    return [_planform_station(x, leading, trailing, round_from, half_span, z) for x in xs]


def _wing_segment(name: str, inner_x: float, outer_x: float, half: str) -> bpy.types.Object:
    """The upper or lower half of one spanwise slice of the port (+X) wing."""
    return meshbuild.loft_profile(
        name,
        _unit_section(_split_section(_SECTION)[half], _SECTION_CHORD),
        _surface_stations(
            inner_x, outer_x, WING_LEADING_EDGE, WING_TRAILING_EDGE,
            WING_ROUND_FROM_X, WING_HALF_SPAN, WING_Z,
        ),
    )


def _leading_edge_y(x: float) -> float:
    """The wing's leading edge at spanwise station ``x``, inboard of the tip."""
    return WING_LEADING_EDGE[0] + WING_LEADING_EDGE[1] * abs(x)


def _fuselage() -> list[bpy.types.Object]:
    """Fuselage, canopy and spinner.

    The fuselage is one loft from the cowling to the rudder hinge, running
    inside the fin and rudder from there to TAIL_Y. An earlier version stopped
    the tail cone at 3.60 m while the fin ran back to 4.40 m, so the whole
    tail was detached and floating behind the aeroplane.
    """
    parts: list[bpy.types.Object] = []

    split = FUSELAGE_SPLIT_DEGREES
    for half, arc, segments, swatch in (
        (UPPER, (split, 180.0 - split), 14, palette.RAF_DARK_GREEN),
        (LOWER, (180.0 - split, 360.0 + split), 8, palette.RAF_MEDIUM_SEA_GREY),
    ):
        body = meshbuild.loft_ellipse(f"fuselage_{half}", FUSELAGE_STATIONS, segments=segments, arc=arc)
        meshbuild.shade_smooth(body, angle=50.0)
        parts.append(assign(body, swatch))

    # Pointing forward into the airflow. It was once built the other way
    # round, with its base facing forward and the point buried in the cowling.
    spinner = meshbuild.loft_ellipse("spinner", SPINNER_STATIONS, segments=16)
    meshbuild.shade_smooth(spinner, angle=55.0)
    parts.append(assign(spinner, palette.PROP_BLADE))

    canopy = meshbuild.loft_ellipse("canopy", CANOPY_STATIONS, segments=18)
    meshbuild.shade_smooth(canopy, angle=55.0)
    parts.append(assign(canopy, palette.GLASS))

    return parts


def _radiator() -> list[bpy.types.Object]:
    """The chin radiator: a deep rounded duct under the nose, faired into the belly."""
    parts: list[bpy.types.Object] = []

    # Underside grey: all of the duct that shows hangs below the fuselage.
    duct = meshbuild.loft_ellipse("radiator", RADIATOR_STATIONS, segments=18)
    meshbuild.shade_smooth(duct, angle=50.0)
    parts.append(assign(duct, palette.RAF_MEDIUM_SEA_GREY))

    intake = meshbuild.loft_ellipse("radiator_intake", INTAKE_STATIONS, segments=16)
    meshbuild.shade_smooth(intake, angle=50.0)
    parts.append(assign(intake, palette.MARKING_BLACK))

    return parts


def _wings() -> list[bpy.types.Object]:
    """The wings, built as spanwise segments so the stripes are structural."""
    parts: list[bpy.types.Object] = []

    stripe_outer_x = STRIPE_INNER_X + STRIPE_BAND_WIDTH * len(STRIPE_BANDS)
    camouflage = {UPPER: palette.RAF_DARK_GREEN, LOWER: palette.RAF_MEDIUM_SEA_GREY}
    segments: list[tuple[str, float, float, dict]] = [
        ("wing_inner", 0.0, STRIPE_INNER_X, camouflage),
    ]
    for index, band in enumerate(STRIPE_BANDS):
        inner = STRIPE_INNER_X + STRIPE_BAND_WIDTH * index
        swatch = palette.MARKING_WHITE if band == "white" else palette.MARKING_BLACK
        segments.append((f"wing_stripe_{index}", inner, inner + STRIPE_BAND_WIDTH, {UPPER: swatch, LOWER: swatch}))
    segments.append(("wing_outer", stripe_outer_x, WING_HALF_SPAN, camouflage))

    for name, inner_x, outer_x, swatches in segments:
        for half in (UPPER, LOWER):
            port = _wing_segment(f"{name}_{half}_l", inner_x, outer_x, half)
            meshbuild.shade_smooth(port, angle=42.0)
            parts.append(assign(port, swatches[half]))

            starboard = meshbuild.mirror_x(port, f"{name}_{half}_r")
            parts.append(assign(starboard, swatches[half]))

    return parts


def _tail() -> list[bpy.types.Object]:
    """Fin, rudder and tailplanes.

    The second tailplane is mirrored from the first rather than built with
    negated stations. An earlier version built each side directly with a
    scaled extrusion, whose far cap is outboard on one side and inboard on
    the other, and produced a visibly reversed tailplane.
    """
    parts: list[bpy.types.Object] = []

    # Fin and rudder together, from the three-view. The rudder hangs below the
    # tail cone, and its foot is part of the Typhoon's tail silhouette.
    fin_profile = [
        (2.80, 2.45),
        (3.20, 3.24),
        (3.50, 3.52),
        (3.80, 3.64),
        (4.05, 3.62),
        (4.30, 3.47),
        (4.44, 3.10),
        (TAIL_Y, 2.50),
        (4.42, 1.90),
        (4.25, 1.60),
        (3.90, 1.55),
        (3.60, 1.68),
        (3.20, 2.20),
    ]
    fin = meshbuild.extrude_profile("fin", fin_profile, 0.16)
    meshbuild.shade_smooth(fin, angle=42.0)
    parts.append(assign(fin, palette.RAF_DARK_GREEN))

    for half, swatch in ((UPPER, palette.RAF_DARK_GREEN), (LOWER, palette.RAF_MEDIUM_SEA_GREY)):
        port = meshbuild.loft_profile(
            f"tailplane_{half}_l",
            _unit_section(_split_section(_TAIL_SECTION)[half], _TAIL_SECTION_CHORD),
            _surface_stations(
                0.0, TAILPLANE_HALF_SPAN, TAILPLANE_LEADING_EDGE, TAILPLANE_TRAILING_EDGE,
                TAILPLANE_ROUND_FROM_X, TAILPLANE_HALF_SPAN, TAILPLANE_Z,
            ),
        )
        meshbuild.shade_smooth(port, angle=42.0)
        parts.append(assign(port, swatch))

        starboard = meshbuild.mirror_x(port, f"tailplane_{half}_r")
        parts.append(assign(starboard, swatch))

    return parts


def _fuselage_stripes() -> list[bpy.types.Object]:
    """Identification bands around the rear fuselage.

    Each band is a short loft taken from the fuselage's own sections at its
    ends and set a fraction proud, so it follows the oval and the taper
    rather than standing off it as a ring.
    """
    parts: list[bpy.types.Object] = []
    proud = 1.02
    for index, band in enumerate(STRIPE_BANDS):
        ends = []
        for y in (1.32 + index * 0.26, 1.58 + index * 0.26):
            _, half_width, half_height, z_centre = meshbuild.interpolate_station(FUSELAGE_STATIONS, y)
            ends.append((y, half_width * proud, half_height * proud, z_centre))
        ring = meshbuild.loft_ellipse(f"fuselage_stripe_{index}", ends, segments=20)
        meshbuild.shade_smooth(ring, angle=50.0)
        swatch = palette.MARKING_WHITE if band == "white" else palette.MARKING_BLACK
        parts.append(assign(ring, swatch))
    return parts


def _rockets() -> list[bpy.types.Object]:
    """Four RP-3 under each wing, on their rails.

    The 60 lb warhead is noticeably fatter than the 3-inch motor body behind
    it, and keeping that step is what makes a row of rockets read as ordnance
    rather than as plumbing.
    """
    parts: list[bpy.types.Object] = []
    for index, x in enumerate(ROCKET_STATIONS_X):
        for side, sign in (("l", 1.0), ("r", -1.0)):
            # Placed from the local leading edge, so the rockets move with the
            # wing. The warhead sits just ahead of the leading edge, and that
            # keeps the motor's tail ahead of the trailing edge even at the
            # outer station, where the chord is shortest.
            le = _leading_edge_y(x)
            rail = meshbuild.box(
                f"rocket_rail_{side}{index}", (0.07, 1.06, 0.26), (sign * x, le + 0.85, ROCKET_Z + 0.26)
            )
            parts.append(assign(rail, palette.RAF_DARK_GREEN))

            body = meshbuild.cylinder(
                f"rocket_body_{side}{index}", 0.077, 1.42,
                center=(sign * x, le + 1.11, ROCKET_Z), axis="Y", segments=10,
            )
            meshbuild.shade_smooth(body, angle=50.0)
            parts.append(assign(body, palette.RAF_OCEAN_GREY))

            warhead = meshbuild.cylinder(
                f"rocket_head_{side}{index}", 0.108, 0.46,
                center=(sign * x, le + 0.17, ROCKET_Z), axis="Y", segments=10,
                end_radius=0.086,
            )
            meshbuild.shade_smooth(warhead, angle=50.0)
            parts.append(assign(warhead, palette.MARKING_BLACK))
    return parts


def _roundels() -> list[bpy.types.Object]:
    """RAF roundels on the wing upper surfaces, outboard of the stripes."""
    parts: list[bpy.types.Object] = []
    for side, sign in (("l", 1.0), ("r", -1.0)):
        x = sign * ROUNDEL_X
        station = _planform_station(
            abs(x), WING_LEADING_EDGE, WING_TRAILING_EDGE,
            WING_ROUND_FROM_X, WING_HALF_SPAN, WING_Z,
        )
        _, chord, chord_centre_y, _ = station
        surface_z = WING_Z + max(height for _, height in _SECTION) / _SECTION_CHORD * chord
        discs = markings.roundel(
            f"roundel_{side}", ROUNDEL_RADIUS, surface_z, center=(x, chord_centre_y)
        )
        for disc, swatch in zip(
            discs, (palette.MARKING_BLUE, palette.MARKING_WHITE, palette.MARKING_RED)
        ):
            parts.append(assign(disc, swatch))
    return parts


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Typhoon as one rigid group.

    Nothing on it moves independently: the propeller has no blades, and
    control surfaces are far below the resolution this game draws at.
    """
    return assembly.single(
        [
            *_fuselage(),
            *_radiator(),
            *_wings(),
            *_tail(),
            *_fuselage_stripes(),
            *_rockets(),
            *_roundels(),
        ]
    )
