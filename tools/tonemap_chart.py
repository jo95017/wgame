"""Render the tone-mapping chart through Blender's AgX.

    blender -b --factory-startup -P tools/tonemap_chart.py -- out.png

The chart is `tools/tonemap_chart.json`: a grey ramp from 2^-10 to 2^4 in
half stops, then six colours at seven exposures. The same chart rendered by
`examples/tonemap_chart.rs` calibrates the demo's tone mapping.
Each patch is an emitter of the chart's linear value, seen by an orthographic
camera, so the pixel is exactly AgX(value).
"""

import json
import math
import os
import sys

import bpy

out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
with open(os.path.join(os.getcwd(), "tools", "tonemap_chart.json")) as f:
    C = json.load(f)
cols, cell, P = C["cols"], C["cell"], C["patches"]
rows = math.ceil(len(P) / cols)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
for i, v in enumerate(P):
    m = bpy.data.materials.new(f"p{i}")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*v, 1)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    x, y = i % cols, i // cols
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(x + 0.5, -(y + 0.5), 0))
    bpy.context.active_object.data.materials.append(m)
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = max(cols, rows)
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (cols / 2, -rows / 2, 10)
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.render.threads_mode = "FIXED"
scene.render.threads = 4
scene.cycles.samples = 1
scene.cycles.use_denoising = False
scene.render.resolution_x = cols * cell
scene.render.resolution_y = rows * cell
scene.render.image_settings.color_depth = "16"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0
scene.world = bpy.data.worlds.new("black")
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("wrote", out, file=sys.stderr, flush=True)
