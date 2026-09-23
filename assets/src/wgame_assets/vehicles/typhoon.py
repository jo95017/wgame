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

import bpy

from ..core import assembly, markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

FUSELAGE_Z = 2.20
SPINNER_TIP_Y = -5.25
NOSE_Y = -4.95
TAIL_Y = 4.48

# Low wing: the wing sits at the bottom of the fuselage, whose centreline is
# at FUSELAGE_Z with a radius of about 0.60 at the wing root.
WING_Z = 1.72
WING_Y = -1.30               # where the root mid-chord ends up
WING_HALF_SPAN = 6.335
WING_ROOT_CHORD = 2.90
WING_TIP_SCALE = 0.42

# Where the leading edge sits in the aerofoil's own coordinates, as a
# fraction of root chord. This one number sets the whole planform.
#
# extrude_profile scales a section about its origin, so wherever the origin
# falls is the pivot the wing tapers around. With the section centred, both
# edges sweep equally and the wing comes out as a symmetrical dart, which is
# what an earlier version did and is not what a Typhoon looks like. Putting
# the origin just ahead of the leading edge keeps that edge nearly straight
# with a slight sweep, and throws almost all of the taper onto the trailing
# edge, which is the real planform.
WING_LEADING_EDGE = -0.12

# The striped section of the wing, in metres from the centre line.
STRIPE_INNER_X = 2.90
STRIPE_BAND_WIDTH = 0.32
STRIPE_BANDS = ("white", "black", "white", "black", "white")

# Roundels sit OUTBOARD of the identification stripes, which is where they
# were actually carried once the stripes were applied.
ROUNDEL_X = 5.10
ROUNDEL_RADIUS = 0.44

ROCKET_STATIONS_X = (1.55, 2.30, 3.05, 3.80)
ROCKET_Z = 1.32


# Section ordinates as (fraction of chord from the leading edge, height).
# Upper surface front to back, then lower surface back to front.
_SECTION = (
    (0.00, 0.02), (0.06, 0.14), (0.16, 0.20), (0.30, 0.22), (0.50, 0.19),
    (0.72, 0.12), (0.88, 0.06), (1.00, 0.00),
    (0.80, -0.08), (0.56, -0.15), (0.32, -0.17), (0.14, -0.13), (0.04, -0.06),
)


def _chord_centre_offset() -> float:
    """Where the mid-chord sits in the section's own coordinates."""
    return (WING_LEADING_EDGE + 0.5) * WING_ROOT_CHORD


def _aerofoil() -> list[tuple[float, float]]:
    """A cambered section, as ``(y, z)`` with the chord running along ``Y``.

    Deliberately thick. The Typhoon\'s wing really was, and more practically a
    wing with depth catches a highlight along its leading edge from a high
    sun, which is what separates it from the ground underneath.
    """
    return [
        ((WING_LEADING_EDGE + fraction) * WING_ROOT_CHORD, height)
        for fraction, height in _SECTION
    ]


def _chord_scale(x: float) -> float:
    """Chord scale at a spanwise station, linear from root to tip."""
    return 1.0 + (WING_TIP_SCALE - 1.0) * (x / WING_HALF_SPAN)


def _wing_segment(name: str, inner_x: float, outer_x: float) -> bpy.types.Object:
    """One spanwise slice of the starboard wing, at the correct local chord."""
    segment = meshbuild.extrude_profile(
        name,
        _aerofoil(),
        outer_x - inner_x,
        x_center=(inner_x + outer_x) / 2.0,
        scale_start=_chord_scale(inner_x),
        scale_end=_chord_scale(outer_x),
    )
    meshbuild.translate(segment, (0.0, WING_Y - _chord_centre_offset(), WING_Z))
    return segment


def _fuselage() -> list[bpy.types.Object]:
    """Cowling, mid fuselage, tapering tail cone, canopy and spinner.

    The tail cone runs all the way to TAIL_Y. An earlier version stopped it
    at 3.60 m while the fin ran back to 4.40 m and sat at z = 2.52 against a
    fuselage top of 2.45 m, so the whole tail was detached and floating
    behind the aeroplane.
    """
    parts: list[bpy.types.Object] = []

    cowling = meshbuild.cylinder(
        "cowling", 0.62, 1.35, center=(0.0, NOSE_Y + 0.675, FUSELAGE_Z), axis="Y", segments=20
    )
    meshbuild.shade_smooth(cowling, angle=50.0)
    parts.append(assign(cowling, palette.RAF_DARK_GREEN))

    mid = meshbuild.cylinder(
        "fuselage_mid", 0.60, 3.00, center=(0.0, -2.10, FUSELAGE_Z), axis="Y", segments=20
    )
    meshbuild.shade_smooth(mid, angle=50.0)
    parts.append(assign(mid, palette.RAF_DARK_GREEN))

    aft_length = TAIL_Y - (-0.60)
    aft = meshbuild.cylinder(
        "fuselage_aft",
        0.60,
        aft_length,
        center=(0.0, -0.60 + aft_length / 2.0, FUSELAGE_Z),
        axis="Y",
        segments=20,
        end_radius=0.15,
    )
    meshbuild.shade_smooth(aft, angle=50.0)
    parts.append(assign(aft, palette.RAF_DARK_GREEN))

    spinner = meshbuild.cylinder(
        "spinner", 0.30, 0.34,
        center=(0.0, SPINNER_TIP_Y + 0.17, FUSELAGE_Z), axis="Y", segments=16,
        end_radius=0.03,
    )
    meshbuild.shade_smooth(spinner, angle=55.0)
    parts.append(assign(spinner, palette.PROP_BLADE))

    # A rounded canopy, tapering into the spine behind the pilot. Previously
    # a bevelled box, which is the single most obviously wrong thing you can
    # put on top of a fighter.
    canopy = meshbuild.cylinder(
        "canopy", 0.34, 1.80, center=(0.0, -1.75, 2.76), axis="Y", segments=18,
        end_radius=0.18,
    )
    meshbuild.shade_smooth(canopy, angle=55.0)
    parts.append(assign(canopy, palette.GLASS))

    return parts


def _radiator() -> list[bpy.types.Object]:
    """The chin radiator: a deep rounded duct under the nose."""
    parts: list[bpy.types.Object] = []

    duct = meshbuild.cylinder(
        "radiator", 0.54, 1.32, center=(0.0, -4.30, 1.56), axis="Y", segments=18
    )
    meshbuild.shade_smooth(duct, angle=50.0)
    parts.append(assign(duct, palette.RAF_DARK_GREEN))

    intake = meshbuild.cylinder(
        "radiator_intake", 0.42, 0.10,
        center=(0.0, -4.93, 1.56), axis="Y", segments=16,
    )
    meshbuild.shade_smooth(intake, angle=50.0)
    parts.append(assign(intake, palette.MARKING_BLACK))

    return parts


def _wings() -> list[bpy.types.Object]:
    """The wings, built as spanwise segments so the stripes are structural."""
    parts: list[bpy.types.Object] = []

    stripe_outer_x = STRIPE_INNER_X + STRIPE_BAND_WIDTH * len(STRIPE_BANDS)
    segments: list[tuple[str, float, float, object]] = [
        ("wing_inner", 0.0, STRIPE_INNER_X, palette.RAF_DARK_GREEN),
    ]
    for index, band in enumerate(STRIPE_BANDS):
        inner = STRIPE_INNER_X + STRIPE_BAND_WIDTH * index
        swatch = palette.MARKING_WHITE if band == "white" else palette.MARKING_BLACK
        segments.append((f"wing_stripe_{index}", inner, inner + STRIPE_BAND_WIDTH, swatch))
    segments.append(("wing_outer", stripe_outer_x, WING_HALF_SPAN, palette.RAF_DARK_GREEN))

    for name, inner_x, outer_x, swatch in segments:
        starboard = _wing_segment(f"{name}_r", inner_x, outer_x)
        meshbuild.shade_smooth(starboard, angle=42.0)
        parts.append(assign(starboard, swatch))

        port = meshbuild.mirror_x(starboard, f"{name}_l")
        parts.append(assign(port, swatch))

    return parts


def _tail() -> list[bpy.types.Object]:
    """Fin and tailplanes, both with curved leading edges.

    The tailplanes are mirrored rather than built at a negated ``x_center``.
    That is not a style preference: ``scale_end`` always applies at the +X
    cap of an extrusion, which is the OUTBOARD end to starboard and the
    INBOARD end to port, so building the port surface directly tapered it
    toward the fuselage and produced a visibly reversed tailplane.
    """
    parts: list[bpy.types.Object] = []

    fin_profile = [
        (3.00, 2.30),
        (3.42, 2.92),
        (3.78, 3.34),
        (4.10, 3.56),
        (4.32, 3.62),
        (4.44, 3.44),
        (4.46, 2.30),
    ]
    fin = meshbuild.extrude_profile("fin", fin_profile, 0.16)
    meshbuild.shade_smooth(fin, angle=42.0)
    parts.append(assign(fin, palette.RAF_DARK_GREEN))

    # Leading edge just ahead of the origin, for the same reason as the wing.
    tail_chord = [
        (-0.16 + fraction * 1.26, height)
        for fraction, height in (
            (0.00, 0.03), (0.16, 0.11), (0.42, 0.12), (0.70, 0.07), (1.00, 0.00),
            (0.72, -0.07), (0.40, -0.10), (0.14, -0.07),
        )
    ]
    starboard = meshbuild.extrude_profile(
        "tailplane_r", tail_chord, 2.10, x_center=1.05, scale_end=0.58
    )
    meshbuild.translate(starboard, (0.0, 3.72 - 0.47, 2.22))
    meshbuild.shade_smooth(starboard, angle=42.0)
    parts.append(assign(starboard, palette.RAF_DARK_GREEN))

    port = meshbuild.mirror_x(starboard, "tailplane_l")
    parts.append(assign(port, palette.RAF_DARK_GREEN))

    return parts


def _fuselage_stripes() -> list[bpy.types.Object]:
    """Identification bands around the rear fuselage."""
    parts: list[bpy.types.Object] = []
    for index, band in enumerate(STRIPE_BANDS):
        y = 1.32 + index * 0.26
        ring = meshbuild.cylinder(
            f"fuselage_stripe_{index}", 0.47, 0.26,
            center=(0.0, y, FUSELAGE_Z), axis="Y", segments=20,
        )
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
        for side, sign in (("r", 1.0), ("l", -1.0)):
            # Shortened and moved forward: with the taper now pivoting on the
            # leading edge, the wing's trailing edge sweeps a long way forward
            # outboard, and the old 1.30 m rail at y = -1.30 stuck out behind
            # it at the outer stations as a row of small tabs.
            rail = meshbuild.box(
                f"rocket_rail_{side}{index}", (0.07, 1.06, 0.26), (sign * x, -1.48, ROCKET_Z + 0.26)
            )
            parts.append(assign(rail, palette.RAF_DARK_GREEN))

            body = meshbuild.cylinder(
                f"rocket_body_{side}{index}", 0.077, 1.42,
                center=(sign * x, -1.22, ROCKET_Z), axis="Y", segments=10,
            )
            meshbuild.shade_smooth(body, angle=50.0)
            parts.append(assign(body, palette.RAF_OCEAN_GREY))

            warhead = meshbuild.cylinder(
                f"rocket_head_{side}{index}", 0.108, 0.46,
                center=(sign * x, -2.16, ROCKET_Z), axis="Y", segments=10,
                end_radius=0.086,
            )
            meshbuild.shade_smooth(warhead, angle=50.0)
            parts.append(assign(warhead, palette.MARKING_BLACK))
    return parts


def _roundels() -> list[bpy.types.Object]:
    """RAF roundels on the wing upper surfaces, outboard of the stripes."""
    parts: list[bpy.types.Object] = []
    for side, sign in (("r", 1.0), ("l", -1.0)):
        x = sign * ROUNDEL_X
        scale = _chord_scale(abs(x))
        surface_z = WING_Z + 0.22 * scale
        # The mid-chord walks aft toward the tip now that the taper pivots on
        # the leading edge, so the roundel has to follow it rather than sit at
        # a fixed station.
        chord_centre_y = WING_Y - _chord_centre_offset() + _chord_centre_offset() * scale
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
