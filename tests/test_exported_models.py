"""What the exported ``.glb`` files must be true of before they reach Bevy.

Orientation is the one that earns its keep. A back-to-front or mirrored
vehicle is completely plausible in isolation and only gives itself away when
a column of them drives backwards across a map, by which point it looks like
an engine bug rather than an asset bug. The axis mapping these tests encode
was measured from Blender's exporter rather than assumed, and if a future
Blender changes its defaults, this is where it surfaces.
"""

from __future__ import annotations

import pytest

from wgame_assets import registry
from wgame_assets.core import glb


def test_file_is_a_readable_binary_gltf(document: dict):
    assert document.get("asset", {}).get("version") == "2.0"
    assert document.get("meshes"), "no meshes in the exported file"


def test_all_geometry_is_one_mesh(document: dict, spec: registry.VehicleSpec):
    """One mesh with several primitives, not several meshes.

    Bevy spawns an entity per glTF node. Joining every part into a single
    mesh with one primitive per material keeps a vehicle to one entity, which
    is what makes it cheap to spawn a few hundred of them.
    """
    assert len(document["meshes"]) == 1, (
        f"{spec.key} exported {len(document['meshes'])} meshes; the build joins "
        "all parts into one so the engine spawns a single entity per vehicle"
    )


def test_no_node_carries_a_transform(document: dict):
    """Placement is baked into vertices, which is what makes bounds trustworthy."""
    assert glb.has_identity_transforms(document)


def test_bounding_box_matches_the_published_dimensions(
    document: dict, spec: registry.VehicleSpec
):
    bounds = glb.scene_bounds(document)
    actual = (bounds.width, bounds.height, bounds.length)
    for axis, measured, expected in zip(
        ("width (X)", "height (Y)", "length (Z)"), actual, spec.dimensions
    ):
        assert measured == pytest.approx(expected, rel=spec.tolerance), (
            f"{spec.key} {axis} is {measured:.3f} m against a spec of {expected:.3f} m"
        )


def test_axes_are_not_transposed(document: dict, spec: registry.VehicleSpec):
    """Length runs along Z and height along Y, as the glTF specification requires.

    This catches the specific failure where an axis convention change makes
    every vehicle lie on its side. It is checked separately from the
    dimension test because a transposed vehicle can still be the right size.
    """
    bounds = glb.scene_bounds(document)
    assert bounds.height < bounds.length, (
        f"{spec.key} is taller than it is long; the Y and Z axes look transposed"
    )
    if not spec.airborne:
        assert bounds.height < bounds.width * 3.0, f"{spec.key} is implausibly tall"


def test_ground_vehicles_sit_on_the_origin_plane(
    document: dict, spec: registry.VehicleSpec
):
    """So the engine can drop a vehicle on terrain with no per-asset offset."""
    if spec.airborne:
        pytest.skip("aircraft are modelled in flight and have no ground contact")
    bounds = glb.scene_bounds(document)
    assert bounds.min[1] == pytest.approx(0.0, abs=0.02), (
        f"{spec.key} has its lowest point at y={bounds.min[1]:.3f} rather than 0"
    )


def test_vehicle_is_laterally_symmetric(document: dict, spec: registry.VehicleSpec):
    """A vehicle offset to one side means a part was placed on one side only."""
    bounds = glb.scene_bounds(document)
    centre = (bounds.min[0] + bounds.max[0]) / 2.0
    assert centre == pytest.approx(0.0, abs=0.06), (
        f"{spec.key} is off centre by {centre:.3f} m; something was built on one side"
    )


def test_triangle_count_is_within_budget(document: dict, spec: registry.VehicleSpec):
    triangles = glb.triangle_count(document)
    assert triangles <= spec.triangle_budget, (
        f"{spec.key} uses {triangles} triangles against a budget of {spec.triangle_budget}"
    )


def test_geometry_budget_is_actually_being_used(
    document: dict, spec: registry.VehicleSpec
):
    """A vehicle far under budget is usually one that failed to build fully.

    The brief asked for assets that do not look low-poly. A model that came
    out at a tenth of its budget is much more likely to be missing parts than
    to be efficient, and this catches that without anyone having to look.
    """
    triangles = glb.triangle_count(document)
    assert triangles > spec.triangle_budget * 0.2, (
        f"{spec.key} used only {triangles} of {spec.triangle_budget} triangles, "
        "which usually means parts are missing rather than that it is efficient"
    )


def test_materials_come_from_the_palette(document: dict):
    """Every material is a named palette swatch, never an exporter default."""
    from wgame_assets.core import palette

    known = {swatch.name for swatch in palette.ALL_SWATCHES}
    for name in glb.material_names(document):
        assert name in known, f"{name!r} is not a palette swatch"


def test_materials_are_opaque_and_unlit_by_textures(document: dict):
    """Flat PBR only: no textures, no alpha blending, nothing to configure.

    This is what lets Bevy load the file with no import settings at all. If a
    texture ever creeps in, the engine side needs to grow asset processing to
    match, so it should be a deliberate decision rather than a surprise.
    """
    assert "images" not in document, "a texture was exported; the pipeline is texture-free"
    for material in document.get("materials", []):
        assert material.get("alphaMode", "OPAQUE") == "OPAQUE"
        pbr = material.get("pbrMetallicRoughness", {})
        assert "baseColorTexture" not in pbr
        base = pbr.get("baseColorFactor", [1, 1, 1, 1])
        assert base[3] == pytest.approx(1.0), "a translucent material would need engine setup"


def test_vehicle_is_not_mirrored(document: dict, spec: registry.VehicleSpec):
    """Catch a left-right mirrored model, which every other test passes.

    Mirroring is an isometry. It preserves the bounding box, the triangle
    count, which axis is longest, lateral symmetry, material counts and
    ground contact, so a suite that asks "right size, right way up, within
    budget, centred" is fully green on a mirrored vehicle. The defect then
    surfaces only when a human looks at it, and for something drawn at forty
    pixels it can survive a long way.

    The only defence is to name a feature that genuinely exists on one side
    and assert its sign. Each vehicle nominates one in the registry, as a
    material used by exactly one off-centre part.
    """
    if spec.chirality_material is None:
        pytest.skip(f"{spec.key} has no chirality marker in the registry")

    bounds = glb.bounds_for_material(document, spec.chirality_material)
    assert bounds is not None, (
        f"{spec.key} names {spec.chirality_material!r} as its chirality marker "
        "but no geometry uses that material"
    )

    low, high = bounds.min[0], bounds.max[0]
    if spec.chirality_side == "port":
        assert high < 0.0, (
            f"{spec.key}: the {spec.chirality_material} part spans "
            f"x={low:.3f}..{high:.3f}, which is not entirely to port. "
            "The model looks mirrored."
        )
    else:
        assert low > 0.0, (
            f"{spec.key}: the {spec.chirality_material} part spans "
            f"x={low:.3f}..{high:.3f}, which is not entirely to starboard. "
            "The model looks mirrored."
        )
