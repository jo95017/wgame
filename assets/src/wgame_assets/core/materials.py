"""Blender materials built from the palette, cached by name.

Materials are deliberately plain: a Principled BSDF with a flat base colour,
a roughness and a metallic value, and nothing else. No textures, no UV maps,
no vertex colours, no node graphs.

That is a design decision rather than a shortcut, and it follows from the
target. The glTF exporter reads exactly these three sockets and turns them
into a ``pbrMetallicRoughness`` block, which Bevy loads into a
``StandardMaterial`` with no import settings, no asset processing and no
custom shader. Anything cleverer would have to be reproduced on the engine
side to look the same, and at 24-48 pixels it would not survive the
downscale anyway.

Detail therefore comes from *geometry and material breaks* rather than from
surface texture, because a silhouette change and a colour change are the two
things that still read when a vehicle is forty pixels wide.
"""

from __future__ import annotations

import bpy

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

    bsdf.inputs["Base Color"].default_value = swatch.base_color()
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
