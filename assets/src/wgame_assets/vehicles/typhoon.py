"""Hawker Typhoon Mk IB with RP-3 rockets, RAF, 1944.

The Typhoon is the only aircraft in the set and it is the only asset normally
seen from directly above, which changes what matters. For a tank the
important silhouette is the side; for this, it is the **planform**. So the
wing gets the effort: a thick, sharply tapered wing with rounded tips, laid
out at true span, because the outline of the wing from above is the entire
identification.

Three features carry it.

**The D-Day invasion stripes.** These are the highest contrast thing in the
whole asset set, five alternating black and white bands across the outer
wings and around the rear fuselage. They existed precisely so that a nervous
gunner could identify an aircraft in a fraction of a second, which is the
same job they do here. They are modelled as real geometry: the wing is built
as a run of abutting spanwise segments, each inheriting the chord the
continuous wing would have had at its station, so the stripes are part of the
wing rather than sitting on it.

**The chin radiator.** The Typhoon's enormous under-nose intake gives it a
deep, blunt nose unlike any other fighter of the period, and it survives as a
dark mass under the front of the aircraft at small sizes.

**The rockets.** Four RP-3s under each wing, which read from above as two
neat rows of dark dashes and immediately say ground attack rather than
fighter.

The aircraft is modelled **in flight with the gear up**. That makes its
bounding box height a function of where the propeller happens to have stopped
rather than a published figure, which is why its registry entry carries a
looser tolerance than the ground vehicles and why the recorded height is the
measured airborne box rather than the 4.67 m quoted for it sitting on its
tailwheel.
"""

from __future__ import annotations

import math

import bpy

from ..core import markings, meshbuild, palette
from ..core.materials import assign
from ..registry import VehicleSpec

FUSELAGE_Z = 2.20
FUSELAGE_RADIUS = 0.58

SPINNER_TIP_Y = -5.25
NOSE_Y = -4.95
TAIL_Y = 4.48

WING_Z = 2.05
WING_Y = -1.30               # centre of the root chord
WING_HALF_SPAN = 6.335
WING_ROOT_CHORD = 2.90
WING_TIP_SCALE = 0.42

# The striped section of the wing, in metres from the centre line.
STRIPE_INNER_X = 2.90
STRIPE_BAND_WIDTH = 0.32
STRIPE_BANDS = ("white", "black", "white", "black", "white")

PROP_RADIUS = 2.13
PROP_BLADES = 4
PROP_HUB_Y = -5.05
# Blades offset 45 degrees so none sits vertical. With four blades this is
# possible, and it keeps the model's bounding box from being dominated by a
# single blade standing straight up.
PROP_PHASE_DEGREES = 45.0

ROCKET_STATIONS_X = (1.55, 2.30, 3.05, 3.80)
ROCKET_Z = 1.66


def _aerofoil() -> list[tuple[float, float]]:
    """A cambered section, as ``(y, z)`` with the chord running along ``Y``.

    Deliberately thick. The Typhoon's wing really was, and a thin section
    would vanish edge-on; more practically, a wing with some depth catches a
    highlight along its leading edge from a high sun, and that bright line is
    what separates the wing from the ground underneath it.
    """
    half = WING_ROOT_CHORD / 2.0
    return [
        (-half, 0.02),
        (-half * 0.72, 0.20),
        (-half * 0.20, 0.22),
        (half * 0.38, 0.13),
        (half, 0.00),
        (half * 0.28, -0.15),
        (-half * 0.38, -0.18),
        (-half * 0.79, -0.12),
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
    meshbuild.translate(segment, (0.0, WING_Y, WING_Z))
    return segment


def _propeller_blade(name: str, angle_degrees: float) -> bpy.types.Object:
    """One propeller blade, rotated about the thrust axis.

    Built with its rotation baked into the vertices rather than applied as an
    object transform, because every part of every vehicle has to reach the
    exporter at the identity or the bounding box checks stop meaning anything.
    """
    angle = math.radians(angle_degrees)
    cos_a, sin_a = math.cos(angle), math.sin(angle)

    root_r, tip_r = 0.26, PROP_RADIUS
    root_chord, tip_chord = 0.34, 0.18
    thickness = 0.07

    verts: list[tuple[float, float, float]] = []
    for radius, chord in ((root_r, root_chord), (tip_r, tip_chord)):
        for chord_sign, thick_sign in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            # Local frame: x radial, y along the chord, z through the blade.
            local_x = radius
            local_y = chord_sign * chord / 2.0
            local_z = thick_sign * thickness / 2.0
            verts.append(
                (
                    local_x * cos_a - local_z * sin_a,
                    PROP_HUB_Y + local_y,
                    FUSELAGE_Z + local_x * sin_a + local_z * cos_a,
                )
            )

    faces = [
        [0, 1, 2, 3], [7, 6, 5, 4],
        [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0],
    ]
    return meshbuild.mesh_from_pydata(name, verts, faces)


def build(spec: VehicleSpec) -> list[bpy.types.Object]:
    """Build the Typhoon and return its painted parts, ready to be joined."""
    parts: list[bpy.types.Object] = []

    # --- fuselage -----------------------------------------------------------
    cowling = meshbuild.cylinder(
        "cowling", FUSELAGE_RADIUS, 1.35,
        center=(0.0, NOSE_Y + 0.675, FUSELAGE_Z), axis="Y", segments=16,
    )
    meshbuild.shade_smooth(cowling, angle=50.0)
    parts.append(assign(cowling, palette.RAF_DARK_GREEN))

    mid = meshbuild.cylinder(
        "fuselage_mid", FUSELAGE_RADIUS, 3.00,
        center=(0.0, -2.10, FUSELAGE_Z), axis="Y", segments=16,
    )
    meshbuild.shade_smooth(mid, angle=50.0)
    parts.append(assign(mid, palette.RAF_DARK_GREEN))

    aft = meshbuild.cylinder(
        "fuselage_aft", FUSELAGE_RADIUS, 4.20,
        center=(0.0, -0.60 + 2.10, FUSELAGE_Z), axis="Y", segments=16,
        end_radius=0.20,
    )
    meshbuild.shade_smooth(aft, angle=50.0)
    # Dark green, matching the forward fuselage. An earlier version made this
    # section Ocean Grey, which is a real Day Fighter Scheme colour but which
    # as a hard break at a single fuselage station read as two aircraft
    # spliced together rather than as camouflage. The real scheme is a
    # disruptive pattern across the whole upper surface, and half of it
    # applied to one cylinder is worse than none.
    parts.append(assign(aft, palette.RAF_DARK_GREEN))

    spinner = meshbuild.cylinder(
        "spinner", 0.30, 0.34,
        center=(0.0, SPINNER_TIP_Y + 0.17, FUSELAGE_Z), axis="Y", segments=14,
        end_radius=0.02,
    )
    meshbuild.shade_smooth(spinner, angle=50.0)
    parts.append(assign(spinner, palette.MARKING_BLACK))

    # The chin radiator. Oversized relative to the fuselage in a way that
    # looks wrong in a three-view and right in the air, which is the whole
    # character of the aeroplane.
    radiator = meshbuild.box("radiator", (1.16, 1.15, 0.72), (0.0, -4.34, 1.62))
    meshbuild.bevel(radiator, width=0.09, segments=2)
    parts.append(assign(radiator, palette.RAF_DARK_GREEN))

    intake = meshbuild.box("radiator_intake", (0.92, 0.08, 0.50), (0.0, -4.88, 1.62))
    parts.append(assign(intake, palette.MARKING_BLACK))

    canopy = meshbuild.box("canopy", (0.76, 1.55, 0.44), (0.0, -1.85, FUSELAGE_Z + 0.42))
    meshbuild.bevel(canopy, width=0.14, segments=3)
    parts.append(assign(canopy, palette.GLASS))

    # --- wings --------------------------------------------------------------
    # Built as abutting spanwise segments so the invasion stripes are part of
    # the wing structure rather than decals laid over a curved surface.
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

    # --- tail ---------------------------------------------------------------
    fin = meshbuild.extrude_profile(
        "fin",
        [(3.02, 2.52), (3.56, 3.62), (4.24, 3.62), (4.40, 2.52)],
        0.15,
    )
    meshbuild.shade_smooth(fin, angle=42.0)
    parts.append(assign(fin, palette.RAF_DARK_GREEN))

    tail_chord = [(-0.58, 0.05), (-0.20, 0.12), (0.30, 0.08), (0.62, 0.00), (-0.10, -0.09)]
    for side, sign in (("r", 1.0), ("l", -1.0)):
        tailplane = meshbuild.extrude_profile(
            f"tailplane_{side}", tail_chord, 2.05, x_center=sign * 1.075, scale_end=0.62
        )
        meshbuild.translate(tailplane, (0.0, 3.78, 2.62))
        meshbuild.shade_smooth(tailplane, angle=42.0)
        parts.append(assign(tailplane, palette.RAF_DARK_GREEN))

    # --- fuselage invasion stripes -----------------------------------------
    # Bands slightly proud of the tapering rear fuselage. Sized by eye against
    # the local radius rather than computed, because the aft cone's radius at
    # any station is an implementation detail of how it was built.
    for index, band in enumerate(STRIPE_BANDS):
        y = 1.32 + index * 0.26
        ring = meshbuild.cylinder(
            f"fuselage_stripe_{index}", 0.47, 0.26,
            center=(0.0, y, FUSELAGE_Z), axis="Y", segments=16,
        )
        meshbuild.shade_smooth(ring, angle=50.0)
        swatch = palette.MARKING_WHITE if band == "white" else palette.MARKING_BLACK
        parts.append(assign(ring, swatch))

    # --- rockets ------------------------------------------------------------
    # Four RP-3 per wing. The 60 lb warhead is noticeably fatter than the
    # 3-inch motor body behind it, and keeping that step is what makes a row
    # of rockets read as ordnance rather than as plumbing.
    for index, x in enumerate(ROCKET_STATIONS_X):
        for side, sign in (("r", 1.0), ("l", -1.0)):
            rail = meshbuild.box(
                f"rocket_rail_{side}{index}", (0.07, 1.30, 0.22), (sign * x, -1.30, ROCKET_Z + 0.22)
            )
            parts.append(assign(rail, palette.RAF_DARK_GREEN))

            body = meshbuild.cylinder(
                f"rocket_body_{side}{index}", 0.077, 1.42,
                center=(sign * x, -1.22, ROCKET_Z), axis="Y", segments=8,
            )
            meshbuild.shade_smooth(body, angle=50.0)
            parts.append(assign(body, palette.RAF_OCEAN_GREY))

            warhead = meshbuild.cylinder(
                f"rocket_head_{side}{index}", 0.108, 0.46,
                center=(sign * x, -2.16, ROCKET_Z), axis="Y", segments=8,
                end_radius=0.104,
            )
            meshbuild.shade_smooth(warhead, angle=50.0)
            parts.append(assign(warhead, palette.MARKING_BLACK))

    # --- propeller ----------------------------------------------------------
    for index in range(PROP_BLADES):
        angle = PROP_PHASE_DEGREES + 360.0 * index / PROP_BLADES
        blade = _propeller_blade(f"prop_blade_{index}", angle)
        parts.append(assign(blade, palette.PROP_BLADE))

    # --- roundels -----------------------------------------------------------
    for side, sign in (("r", 1.0), ("l", -1.0)):
        roundel_x = sign * 2.05
        surface_z = WING_Z + 0.22 * _chord_scale(abs(roundel_x))
        for name, swatch in zip(
            markings.roundel(f"roundel_{side}", 0.58, surface_z, center=(roundel_x, WING_Y - 0.10)),
            (palette.MARKING_BLUE, palette.MARKING_WHITE, palette.MARKING_RED),
        ):
            parts.append(assign(name, swatch))

    return parts
