"""What the exported ``.glb`` files must be true of before they reach Bevy.

Orientation is the one that earns its keep. A back-to-front or mirrored
vehicle is completely plausible in isolation and only gives itself away when
a column of them drives backwards across a map, by which point it looks like
an engine bug rather than an asset bug. The axis mapping these tests encode
was measured from Blender's exporter rather than assumed, and if a future
Blender changes its defaults, this is where it surfaces.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from wgame_assets import registry
from wgame_assets.core import glb


def test_file_is_a_readable_binary_gltf(document: dict):
    assert document.get("asset", {}).get("version") == "2.0"
    assert document.get("meshes"), "no meshes in the exported file"


def test_exports_exactly_the_declared_groups(document: dict, spec: registry.VehicleSpec):
    """One mesh and one node per rigid group, and no strays.

    Bevy spawns an entity per glTF node, and a wargame may want hundreds of
    vehicles on screen, so the node count is kept to the few that genuinely
    move: a hull, and a turret where one traverses. Every part within a group
    is joined into a single mesh with one primitive per material.

    This also catches the opposite mistake. If a group stopped being joined,
    a vehicle would quietly arrive as thirty nodes and thirty entities.
    """
    expected = {f"{spec.key}_{group}" for group in spec.groups}
    assert set(glb.node_names(document)) == expected, (
        f"{spec.key} exported nodes {sorted(glb.node_names(document))}, "
        f"expected {sorted(expected)}"
    )
    assert len(document["meshes"]) == len(spec.groups)


def test_moving_groups_hang_beneath_the_hull(document: dict, spec: registry.VehicleSpec):
    """Every group but the hull must be a child of something.

    A turret exported as a sibling of the hull rather than a child would sit
    in the right place at rest and then stay behind the moment the vehicle
    drove anywhere.
    """
    nodes = document["nodes"]
    children = {index for node in nodes for index in node.get("children", [])}
    roots = [index for index in range(len(nodes)) if index not in children]

    assert len(roots) == 1, f"{spec.key} has {len(roots)} root nodes, expected 1"
    assert nodes[roots[0]].get("name") == f"{spec.key}_hull"
    assert len(children) == len(nodes) - 1


def test_turret_pivot_is_on_the_centreline(document: dict, spec: registry.VehicleSpec):
    """A turret must traverse about the vehicle's centreline.

    The pivot is baked into the node's translation so the engine can rotate
    the turret with no offset to look up. If it drifts off centre the turret
    swings in a circle around a point beside itself, which looks like the
    model is broken rather than like a bug in the export.
    """
    if "turret" not in spec.groups:
        pytest.skip(f"{spec.key} has no turret")

    node = next(
        node for node in document["nodes"] if node.get("name") == f"{spec.key}_turret"
    )
    lateral, height, _ = node["translation"]
    assert abs(lateral) < 0.01, (
        f"{spec.key}'s turret pivots {lateral:.3f} m off the centreline"
    )
    assert height > 0.5, (
        f"{spec.key}'s turret pivot is {height:.3f} m up, which is below the hull"
    )


def test_no_node_is_rotated_or_scaled(document: dict):
    """Translations are allowed; rotations and scales are not.

    A node legitimately carries a translation, because a turret's node sits
    at its turret ring. A rotation would break the translation-only walk that
    every measurement depends on, and a scale would let a vehicle of the
    wrong size pass its dimension checks.
    """
    assert glb.has_identity_rotations_and_scales(document)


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


def test_materials_are_opaque_and_share_the_texture_files(document: dict, gltf_dir: Path):
    """Paint, metal, cloth and wood have grain, from image files the vehicles share (ADR-008).

    An embedded image would mean a copy of the same texture in every vehicle,
    and a missing one a warning in the log and a white vehicle in the game.
    """
    for image in document["images"]:
        assert "bufferView" not in image, "a texture was embedded in the vehicle"
        assert (gltf_dir / image["uri"]).is_file(), f"{image['uri']} is missing"

    for material in document["materials"]:
        name = material["name"]
        assert material.get("alphaMode", "OPAQUE") == "OPAQUE"
        if name in ("glass", "rubber"):
            continue        # smooth on purpose
        assert "baseColorTexture" in material["pbrMetallicRoughness"], f"{name} has no grain"
        assert "normalTexture" in material, f"{name} has no relief"


def test_paint_is_carried_by_the_vertices(document: dict):
    """Vertex colour is the whole colour, so nothing else may tint it.

    A second colour set is how Blender's exporter signals that it wrote the
    wrong one first.
    """
    for material in document["materials"]:
        factor = material["pbrMetallicRoughness"].get("baseColorFactor", [1, 1, 1, 1])
        assert factor == pytest.approx([1.0, 1.0, 1.0, 1.0])
    for mesh in document["meshes"]:
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            assert {"COLOR_0", "TEXCOORD_0", "NORMAL"} <= attributes.keys()
            assert "COLOR_1" not in attributes


def test_rewriting_the_json_chunk_keeps_the_geometry(
    tmp_path: Path, gltf_dir: Path, spec: registry.VehicleSpec
):
    source = gltf_dir / f"{spec.key}.glb"
    copy = tmp_path / source.name
    copy.write_bytes(source.read_bytes())

    changed = glb.read_json_chunk(copy) | {"extras": {"note": "é, so not one byte a letter"}}
    glb.write_json_chunk(copy, changed)

    assert glb.read_json_chunk(copy) == changed
    binary = changed["buffers"][0]["byteLength"]
    assert copy.read_bytes()[-binary:] == source.read_bytes()[-binary:]


def test_rewriting_refuses_a_file_that_is_not_a_model(tmp_path: Path):
    path = tmp_path / "not.glb"
    path.write_bytes(b"plainly not a binary glTF file")
    with pytest.raises(glb.GlbError):
        glb.write_json_chunk(path, {})
    assert path.read_bytes().startswith(b"plainly")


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

    # glTF +X is the vehicle's LEFT: the specification defines "-X as right".
    # This test had the two sides swapped until ADR-007, and so passed on a
    # Firefly whose turret roof was mirrored.
    low, high = bounds.min[0], bounds.max[0]
    if spec.chirality_side == "port":
        assert low > 0.0, (
            f"{spec.key}: the {spec.chirality_material} part spans "
            f"x={low:.3f}..{high:.3f}, which is not entirely to port. "
            "The model looks mirrored."
        )
    else:
        assert high < 0.0, (
            f"{spec.key}: the {spec.chirality_material} part spans "
            f"x={low:.3f}..{high:.3f}, which is not entirely to starboard. "
            "The model looks mirrored."
        )
