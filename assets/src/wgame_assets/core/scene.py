"""Scene setup: a clean slate, consistent units, and one agreed light rig.

Two things live here that every render depends on.

:func:`reset` guarantees a build starts from an empty scene. Blender is a
persistent application even in background mode, so a process that builds five
vehicles in sequence will happily leave the fourth one sitting in the fifth
one's render unless the scene is cleared explicitly.

:func:`apply_light_rig` defines "Normandy, high summer, late morning", which
is the lighting baked into every sprite and preview. It is defined once, here,
because the sprites are rendered offline and the glTF models are lit live by
the engine: if those two light rigs drift apart, the same vehicle looks like
two different vehicles depending on which representation the game happens to
be drawing. The values are recorded in ``docs/fdr/0001-vehicle-assets.md`` so
the Bevy side can match them.
"""

from __future__ import annotations

import math

import bpy

from .palette import hex_to_linear_rgba

# The agreed sun. Elevation is high enough to read as midday and light the
# horizontal surfaces the game camera mostly sees, but off-vertical enough
# that vertical faces still catch a gradient. Azimuth puts it over the
# viewer's right shoulder for the default sprite heading, which is the
# convention that makes a set of sprites look like one coherent scene.
SUN_ELEVATION_DEGREES = 52.0
SUN_AZIMUTH_DEGREES = 135.0
SUN_STRENGTH = 4.0
SUN_COLOR = "#fff2dd"     # slightly warm, not the orange of a sunset
SUN_ANGLE_DEGREES = 1.5   # a soft edge to contact shadows, not a knife edge

# Sky fill. Vertical surfaces facing away from the sun would otherwise go to
# black, taking the silhouette's near edge with them.
SKY_COLOR = "#8fb4d8"
SKY_STRENGTH = 0.32


def reset() -> bpy.types.Scene:
    """Clear the file to an empty scene with metric units and return it."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"
    scene.unit_settings.scale_length = 1.0
    return scene


def apply_light_rig(scene: bpy.types.Scene | None = None) -> bpy.types.Object:
    """Add the standard sun and sky to the scene and return the sun object."""
    scene = scene or bpy.context.scene

    world = scene.world or bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background is None:
        raise RuntimeError("world has no Background node; cannot set the sky fill")
    background.inputs["Color"].default_value = hex_to_linear_rgba(SKY_COLOR)
    background.inputs["Strength"].default_value = SKY_STRENGTH

    lamp = bpy.data.lights.new("sun", type="SUN")
    lamp.energy = SUN_STRENGTH
    lamp.color = hex_to_linear_rgba(SUN_COLOR)[:3]
    lamp.angle = math.radians(SUN_ANGLE_DEGREES)

    sun = bpy.data.objects.new("sun", lamp)
    bpy.context.collection.objects.link(sun)

    # A SUN lamp points down its local -Z. Rotating by elevation about X tips
    # it off vertical; rotating about Z then swings it round the compass.
    # The encyclo card on this notes that getting the sign wrong reads as
    # "the lighting is a bit flat" rather than as an obvious bug, so the
    # elevation is measured down from the zenith and applied that way.
    sun.rotation_euler = (
        math.radians(90.0 - SUN_ELEVATION_DEGREES),
        0.0,
        math.radians(SUN_AZIMUTH_DEGREES),
    )
    return sun


def configure_cycles(scene: bpy.types.Scene, samples: int = 128) -> str:
    """Set Cycles as the renderer, preferring the GPU. Returns the device used.

    Falls back to CPU rather than failing: a slow render is a far better
    outcome than a build that cannot run on a machine without a supported
    GPU. The chosen device is returned so the caller can report it, because
    a silent fallback to CPU is the difference between a five minute build
    and an hour-long one and the operator should know which they are getting.
    """
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True

    addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        scene.cycles.device = "CPU"
        return "CPU (cycles addon preferences unavailable)"

    preferences = addon.preferences
    try:
        preferences.compute_device_type = "METAL"
    except TypeError:
        scene.cycles.device = "CPU"
        return "CPU (no METAL compute device)"

    # The device list is populated lazily and the refresh call has been
    # renamed across versions, so probe for it rather than assuming.
    for method in ("refresh_devices", "get_devices"):
        refresh = getattr(preferences, method, None)
        if callable(refresh):
            try:
                refresh()
            except Exception:  # noqa: BLE001 - a failed probe must not stop the build
                continue
            break

    enabled = 0
    for device in getattr(preferences, "devices", []):
        device.use = True
        enabled += 1

    if enabled == 0:
        scene.cycles.device = "CPU"
        return "CPU (METAL selected but no devices enumerated)"

    scene.cycles.device = "GPU"
    return f"GPU/METAL ({enabled} device(s))"


def configure_eevee(scene: bpy.types.Scene) -> str:
    """Set EEVEE as the renderer, for fast preview passes."""
    scene.render.engine = "BLENDER_EEVEE"
    return "EEVEE"


def configure_output(
    scene: bpy.types.Scene,
    width: int,
    height: int,
    *,
    transparent: bool = False,
) -> None:
    """Set resolution and film, and pick a colour transform.

    Filmic and AgX roll off the highlights, which is right for a photographic
    look and wrong here: these renders are downscaled into sprites that need
    to keep the saturation the palette was tuned for. ``Standard`` is used so
    that what the palette specifies is what comes out the other end.
    """
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
