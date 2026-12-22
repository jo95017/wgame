"""Blender materials built from the palette, cached by name.

A material is a Principled BSDF whose base colour is the vertex colour, which
:mod:`weathering` paints, times one of the tiling maps in :mod:`surface`, with
the matching normal map. Roughness and metallic are single values from the
palette.

The glTF exporter turns exactly this arrangement into ``COLOR_0``, a
``baseColorTexture`` and a ``normalTexture``, and Bevy multiplies them in its
``StandardMaterial``, so the game needs no shader of its own (ADR-008).
"""

from __future__ import annotations

import bpy

from . import surface
from .palette import Swatch


def material_for(swatch: Swatch) -> bpy.types.Material:
    """Return the Blender material for a swatch, creating it once.

    Materials are cached by swatch name in ``bpy.data``, so that a hull and a
    turret sharing ``british_olive`` share one material and therefore one
    glTF primitive group, rather than producing near-duplicate materials that
    differ only by a floating point rounding error.
    """
    existing = bpy.data.materials.get(swatch.name)
    if existing is not None:
        return existing

    material = bpy.data.materials.new(swatch.name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        raise RuntimeError(
            f"{swatch.name}: new material has no Principled BSDF node; "
            "the Blender default surface node set has changed"
        )

    nodes, links = material.node_tree.nodes, material.node_tree.links
    painted = nodes.new("ShaderNodeVertexColor").outputs["Color"]
    kind = surface.kind_of(swatch.name)
    if kind is not None:
        colour = nodes.new("ShaderNodeTexImage")
        colour.image = surface.image(kind, "colour")
        multiply = nodes.new("ShaderNodeMix")
        multiply.data_type, multiply.blend_type = "RGBA", "MULTIPLY"
        multiply.inputs[0].default_value = 1.0
        links.new(colour.outputs["Color"], multiply.inputs[6])
        links.new(painted, multiply.inputs[7])
        painted = multiply.outputs[2]
        relief = nodes.new("ShaderNodeTexImage")
        relief.image = surface.image(kind, "normal")
        bump = nodes.new("ShaderNodeNormalMap")
        links.new(relief.outputs["Color"], bump.inputs["Color"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(painted, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = swatch.roughness
    bsdf.inputs["Metallic"].default_value = swatch.metallic
    # Painted and canvas surfaces have no meaningful specular tint; leaving
    # the default 0.5 IOR level makes matte paint read slightly plasticky
    # under a strong sun, which is exactly the "toy" look to avoid.
    bsdf.inputs["Specular IOR Level"].default_value = 0.25 if swatch.metallic < 0.5 else 0.5

    # Viewport colour, so interactive inspection of a built scene is not grey.
    material.diffuse_color = swatch.base_color()
    return material


def assign(obj: bpy.types.Object, swatch: Swatch) -> bpy.types.Object:
    """Give an object a single material, replacing any it already had."""
    obj.data.materials.clear()
    obj.data.materials.append(material_for(swatch))
    return obj


def paint(objects: dict[bpy.types.Object, Swatch]) -> list[bpy.types.Object]:
    """Assign a swatch to each of several objects.

    A convenience for vehicle builders, which otherwise end up with a long
    run of near-identical ``assign`` calls that obscure the shape of the
    build. Returns the objects in insertion order, ready to be joined.
    """
    for obj, swatch in objects.items():
        assign(obj, swatch)
    return list(objects.keys())
