"""Render the dream-loop target frame of the Normandy battlefield in Blender.

    cargo run --release --bin export_world -- .dream-loop/world
    blender -b --factory-startup -P tools/render_target.py -- [out.png] [samples]

Environment: TARGET_DEVICE (CPU, default, or GPU), TARGET_THREADS (CPU
threads, default 6), TARGET_SIZE (default 800x450; 1600x900 for finals).

Reads the world exported to `.dream-loop/world`: the scenery as PLY, the
ground textures, and
layout.json for the vehicles, effects and camera. Map coordinates are
Blender coordinates (x east, y north, z up), so nothing is converted.
"""

import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

ROOT = os.getcwd()
WORLD = os.path.join(ROOT, ".dream-loop", "world")
ASSETS = os.path.join(ROOT, "assets", "gltf")
argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
OUT = (
    os.path.abspath(argv[0])
    if argv
    else os.path.join(ROOT, ".dream-loop", "target.png")
)
SAMPLES = int(argv[1]) if len(argv) > 1 else 64

# Safe by default: the GPU is shared with the display, and a Metal render of
# a heavy scene has starved the window server before. CPU, a few threads and
# low priority unless asked otherwise.
DEVICE = os.environ.get("TARGET_DEVICE", "CPU")
THREADS = int(os.environ.get("TARGET_THREADS", "6"))
SIZE = tuple(int(v) for v in os.environ.get("TARGET_SIZE", "800x450").split("x"))
if DEVICE not in ("CPU", "GPU") or not 1 <= THREADS <= os.cpu_count() or len(SIZE) != 2:
    sys.exit(
        f"bad TARGET_DEVICE={DEVICE}, TARGET_THREADS={THREADS} or TARGET_SIZE={SIZE}"
    )
os.nice(10)
WIND = Vector((0.82, 0.5, 0.0)).normalized()  # smoke drifts to the north-east

T0 = time.monotonic()


def log(*what):
    """Progress to stderr, unbuffered: Blender's stdout is block-buffered in a pipe."""
    print(f"[{time.monotonic() - T0:6.1f}s]", *what, file=sys.stderr, flush=True)


with open(os.path.join(WORLD, "layout.json")) as f:
    L = json.load(f)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------------------------------------------------------------- materials
def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def principled(nodes):
    return nodes["Principled BSDF"]


def noise(nodes, scale, detail=4.0, coords=None, links=None):
    n = nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    if coords is not None:
        links.new(coords, n.inputs["Vector"])
    return n


def mix_rgb(nodes, blend, fac=1.0):
    n = nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    n.inputs["Factor"].default_value = fac
    return n


def vertex_colour_material(
    name, rough, noise_scale, noise_amount, bump, subsurface=0.0, instance_tint=None
):
    """Vertex colour, broken up by a little noise, with a noise bump.

    `instance_tint` names a colour attribute on the instancer to multiply
    the vertex colour by, for geometry drawn as tinted instances.
    """
    m, nodes, links = node_mat(name)
    bsdf = principled(nodes)
    vc = nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    colour = vc.outputs["Color"]
    if instance_tint is not None:
        tint = nodes.new("ShaderNodeAttribute")
        tint.attribute_type = "INSTANCER"
        tint.attribute_name = instance_tint
        tinted = mix_rgb(nodes, "MULTIPLY")
        links.new(colour, tinted.inputs["A"])
        links.new(tint.outputs["Color"], tinted.inputs["B"])
        colour = tinted.outputs["Result"]
    tc = nodes.new("ShaderNodeTexCoord")
    nz = noise(nodes, noise_scale, 6.0, tc.outputs["Object"], links)
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 1.0 - noise_amount
    ramp.inputs["To Max"].default_value = 1.0 + noise_amount
    links.new(nz.outputs["Fac"], ramp.inputs["Value"])
    mul = mix_rgb(nodes, "MULTIPLY")
    links.new(colour, mul.inputs["A"])
    links.new(ramp.outputs["Result"], mul.inputs["B"])
    links.new(mul.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    if bump > 0:
        bn = nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump
        nz2 = noise(nodes, noise_scale * 3.1, 8.0, tc.outputs["Object"], links)
        links.new(nz2.outputs["Fac"], bn.inputs["Height"])
        links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    if subsurface > 0:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
        bsdf.inputs["Subsurface Radius"].default_value = (0.2, 0.3, 0.05)
    return m


def terrain_material():
    m, nodes, links = node_mat("terrain")
    bsdf = principled(nodes)
    uv = nodes.new("ShaderNodeUVMap")
    alb = nodes.new("ShaderNodeTexImage")
    alb.image = bpy.data.images.load(os.path.join(WORLD, L["textures"]["albedo"]))
    alb.interpolation = "Cubic"
    rough = nodes.new("ShaderNodeTexImage")
    rough.image = bpy.data.images.load(os.path.join(WORLD, L["textures"]["rough"]))
    rough.image.colorspace_settings.name = "Non-Color"
    for t in (alb, rough):
        links.new(uv.outputs["UV"], t.inputs["Vector"])
    links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    # Grass and clods too fine for the texture, as bump only.
    tc = nodes.new("ShaderNodeTexCoord")
    nz = noise(nodes, 3.0, 10.0, tc.outputs["Object"], links)
    bn = nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.25
    links.new(nz.outputs["Fac"], bn.inputs["Height"])
    links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def water_material():
    m, nodes, links = node_mat("water")
    bsdf = principled(nodes)
    bsdf.inputs["Base Color"].default_value = (0.022, 0.026, 0.021, 1)
    bsdf.inputs["Roughness"].default_value = 0.06
    tc = nodes.new("ShaderNodeTexCoord")
    nz = noise(nodes, 0.6, 3.0, tc.outputs["Object"], links)
    bn = nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.08
    links.new(nz.outputs["Fac"], bn.inputs["Height"])
    links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def emission_material(name, colour, strength):
    m, nodes, links = node_mat(name)
    for n in list(nodes):
        if n.type == "BSDF_PRINCIPLED":
            nodes.remove(n)
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*colour, 1)
    em.inputs["Strength"].default_value = strength
    links.new(em.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
    return m


def burnt_material():
    m, nodes, links = node_mat("burnt")
    bsdf = principled(nodes)
    tc = nodes.new("ShaderNodeTexCoord")
    nz = noise(nodes, 1.3, 6.0, tc.outputs["Object"], links)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.018, 0.016, 0.014, 1)
    ramp.color_ramp.elements[1].color = (0.09, 0.05, 0.03, 1)  # rust
    links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    return m


def smoke_material(name, colour, density, emission=None):
    """A puff: noisy density inside a unit sphere, falling off to its edge."""
    m, nodes, links = node_mat(name)
    for n in list(nodes):
        if n.type == "BSDF_PRINCIPLED":
            nodes.remove(n)
    vol = nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*colour, 1)
    tc = nodes.new("ShaderNodeTexCoord")
    grad = nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    links.new(tc.outputs["Object"], grad.inputs["Vector"])
    nz = noise(nodes, 2.2, 6.0, tc.outputs["Object"], links)
    nz.inputs["Roughness"].default_value = 0.6
    shape = nodes.new("ShaderNodeMath")
    shape.operation = "MULTIPLY"
    soft = nodes.new("ShaderNodeMapRange")
    soft.inputs["From Min"].default_value = 0.42
    soft.inputs["From Max"].default_value = 0.7
    links.new(nz.outputs["Fac"], soft.inputs["Value"])
    edge = nodes.new("ShaderNodeMath")
    edge.operation = "POWER"
    edge.inputs[1].default_value = 0.7
    links.new(grad.outputs["Fac"], edge.inputs[0])
    links.new(edge.outputs["Value"], shape.inputs[0])
    links.new(soft.outputs["Result"], shape.inputs[1])
    dens = nodes.new("ShaderNodeMath")
    dens.operation = "MULTIPLY"
    dens.inputs[1].default_value = density
    links.new(shape.outputs["Value"], dens.inputs[0])
    links.new(dens.outputs["Value"], vol.inputs["Density"])
    if emission is not None:
        colour_e, strength = emission
        vol.inputs["Emission Color"].default_value = (*colour_e, 1)
        em = nodes.new("ShaderNodeMath")
        em.operation = "MULTIPLY"
        em.inputs[1].default_value = strength
        links.new(shape.outputs["Value"], em.inputs[0])
        links.new(em.outputs["Value"], vol.inputs["Emission Strength"])
    links.new(vol.outputs["Volume"], nodes["Material Output"].inputs["Volume"])
    return m


# ---------------------------------------------------------------- scenery
log("scenery")


def import_ply(name, material):
    bpy.ops.wm.ply_import(filepath=os.path.join(WORLD, name + ".ply"))
    obj = bpy.context.selected_objects[0]
    obj.name = name
    obj.data.materials.append(material)
    return obj


def instance_foliage(material):
    """Place the crown prototypes at every foliage instance.

    The prototypes live in an excluded collection; a point per instance
    carries its rotation, scale, tint and prototype index, and a geometry
    nodes modifier puts a copy of the right prototype on each point. Cycles
    keeps one copy of each prototype's geometry however many are placed.
    """
    F = L["foliage"]
    protos = bpy.data.collections.new("foliage prototypes")
    scene.collection.children.link(protos)
    for name in F["protos"]:
        proto = import_ply(name.removesuffix(".ply"), material)
        for c in proto.users_collection:
            c.objects.unlink(proto)
        protos.objects.link(proto)
    bpy.context.view_layer.layer_collection.children[protos.name].exclude = True

    record = np.dtype(
        [
            ("pos", "<f4", 3),
            ("scale", "<f4", 3),
            ("yaw", "<f4"),
            ("tint", "<f4", 3),
            ("variant", "<u4"),
        ]
    )
    assert record.itemsize == F["stride"], (
        f"foliage record is {F['stride']} bytes, expected {record.itemsize}"
    )
    inst = np.fromfile(os.path.join(WORLD, F["instances"]), dtype=record)
    assert len(inst) == F["count"], (
        f"{F['instances']} holds {len(inst)} instances, layout says {F['count']}"
    )

    mesh = bpy.data.meshes.new("foliage points")
    mesh.vertices.add(len(inst))
    mesh.vertices.foreach_set("co", inst["pos"].ravel())
    rot = np.zeros((len(inst), 3), dtype=np.float32)
    rot[:, 2] = inst["yaw"]
    for name, kind, values in (
        ("rot", "FLOAT_VECTOR", rot),
        ("scale", "FLOAT_VECTOR", inst["scale"]),
        ("variant", "INT", inst["variant"].astype(np.int32)),
    ):
        mesh.attributes.new(name, kind, "POINT").data.foreach_set(
            "vector" if kind == "FLOAT_VECTOR" else "value", values.ravel()
        )
    tint = np.concatenate(
        [inst["tint"], np.ones((len(inst), 1), dtype=np.float32)], axis=1
    )
    mesh.attributes.new("tint", "FLOAT_COLOR", "POINT").data.foreach_set(
        "color", tint.ravel()
    )

    tree = bpy.data.node_groups.new("foliage instancer", "GeometryNodeTree")
    tree.interface.new_socket(
        "Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"
    )
    tree.interface.new_socket(
        "Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
    )
    n, ln = tree.nodes, tree.links
    group_in = n.new("NodeGroupInput")
    group_out = n.new("NodeGroupOutput")
    coll = n.new("GeometryNodeCollectionInfo")
    coll.inputs["Collection"].default_value = protos
    coll.inputs["Separate Children"].default_value = True
    coll.inputs["Reset Children"].default_value = True
    on_points = n.new("GeometryNodeInstanceOnPoints")
    on_points.inputs["Pick Instance"].default_value = True

    def named(attr, data_type):
        a = n.new("GeometryNodeInputNamedAttribute")
        a.data_type = data_type
        a.inputs["Name"].default_value = attr
        return a.outputs["Attribute"]

    ln.new(group_in.outputs["Geometry"], on_points.inputs["Points"])
    ln.new(coll.outputs["Instances"], on_points.inputs["Instance"])
    ln.new(named("variant", "INT"), on_points.inputs["Instance Index"])
    ln.new(named("rot", "FLOAT_VECTOR"), on_points.inputs["Rotation"])
    ln.new(named("scale", "FLOAT_VECTOR"), on_points.inputs["Scale"])
    ln.new(on_points.outputs["Instances"], group_out.inputs["Geometry"])

    obj = bpy.data.objects.new("foliage", mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("instance crowns", "NODES").node_group = tree
    return obj


import_ply("terrain", terrain_material())
instance_foliage(
    vertex_colour_material(
        "foliage", 0.8, 1.6, 0.18, 0.6, subsurface=0.05, instance_tint="tint"
    )
)
import_ply("trunks", vertex_colour_material("bark", 0.9, 4.0, 0.2, 0.4))
import_ply("masonry", vertex_colour_material("stone", 0.82, 2.4, 0.12, 0.3))
import_ply("water", water_material())


# ---------------------------------------------------------------- vehicles
log("vehicles")
templates = {}


def template(stem):
    if stem not in templates:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ASSETS, stem + ".glb"))
        objs = [o for o in bpy.data.objects if o not in before]
        for o in objs:
            o.hide_render = True
            o.hide_viewport = True
        templates[stem] = objs
    return templates[stem]


def place_vehicle(
    stem, loc, heading, normal=(0, 0, 1), material=None, pitch=0.0, bank=0.0
):
    """Instance a vehicle. Vehicles face Blender -Y (ADR-002), so a heading
    theta (anticlockwise from east) is a yaw of theta + 90 degrees."""
    root = bpy.data.objects.new(stem, None)
    scene.collection.objects.link(root)
    up = Vector(normal).normalized()
    yaw = Matrix.Rotation(heading + math.pi / 2, 4, "Z")
    tilt = Vector((0, 0, 1)).rotation_difference(up).to_matrix().to_4x4()
    local = Matrix.Rotation(bank, 4, "Y") @ Matrix.Rotation(pitch, 4, "X")
    root.matrix_world = Matrix.Translation(Vector(loc)) @ tilt @ yaw @ local
    copies = {}
    for o in template(stem):
        c = o.copy()
        c.hide_render = False
        c.hide_viewport = False
        scene.collection.objects.link(c)
        copies[o] = c
    for o, c in copies.items():
        c.parent = copies.get(o.parent, root)
        c.matrix_parent_inverse = Matrix.Identity(4)
        if material is not None:
            for slot in c.material_slots:
                slot.link = "OBJECT"
                slot.material = material
    return root


burnt = burnt_material()
deps = L["deployments"]
for d in deps:
    mat = burnt if d["condition"] in ("Burning", "Wreck") else None
    loc = (d["pos"][0], d["pos"][1], d["ground"])
    place_vehicle(d["vehicle"], loc, d["heading"], d["normal"], mat)

ty = L["typhoon"]
place_vehicle(
    "typhoon", ty["pos"], ty["heading"], bank=math.radians(8), pitch=math.radians(-6)
)


# ---------------------------------------------------------------- effects
log("effects")


def puff(loc, radius, material, stretch=1.0):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0, location=loc)
    o = bpy.context.active_object
    o.scale = (radius, radius, radius * stretch)
    k = int(abs(loc[0] * 13.7 + loc[1] * 7.3 + loc[2] * 3.1)) % 997
    o.rotation_euler = Euler((k % 7, k % 5, k % 3))
    o.data.materials.append(material)
    return o


black_smoke = smoke_material("oil smoke", (0.035, 0.033, 0.03), 0.35)
fire = smoke_material("fire", (0.2, 0.1, 0.05), 0.4, emission=((1.0, 0.36, 0.08), 90.0))


def column(base, material, height, r0, r1, puffs, seed):
    """A rising, spreading smoke column bent over by the wind."""
    rnd = (seed * 2654435761) % 1000 / 1000.0
    for k in range(puffs):
        t = k / max(puffs - 1, 1)
        h = height * t
        drift = WIND * (h * h / height) * 0.9
        wob = (
            Vector((math.sin(k * 1.7 + rnd * 6), math.cos(k * 1.3 + rnd * 4), 0))
            * (r0 + (r1 - r0) * t)
            * 0.3
        )
        r = r0 + (r1 - r0) * t
        puff(
            Vector(base) + Vector((0, 0, h + r0)) + drift + wob,
            r,
            material,
            stretch=0.85,
        )


# One pillar of black smoke, from the vehicle brewing up. Every smoke puff
# is a noisy volume, and they are expensive, so this is the only column.
for i, d in enumerate(deps):
    if d["condition"] != "Burning":
        continue
    base = (d["pos"][0], d["pos"][1], d["ground"] + 2.0)
    puff(Vector(base) + Vector((0, 0, 1)), 2.6, fire, 1.2)
    column(base, black_smoke, 110, 3.5, 22, 18, i * 13 + 5)
    for k in range(10):  # flying debris sparks
        a = k * 0.63
        v = Vector((math.cos(a), math.sin(a), 1.2 + 0.2 * (k % 3))).normalized()
        p = Vector(base) + v * (8 + 3 * (k % 4))
        bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=3.0, location=p)
        spark = bpy.context.active_object
        spark.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
        spark.data.materials.append(
            emission_material(f"spark{k}", (1.0, 0.6, 0.2), 60.0)
        )

# Tracers and muzzle flashes.
tracer = emission_material("tracer", (1.0, 0.55, 0.16), 120.0)
trail = emission_material("tracer trail", (1.0, 0.5, 0.2), 6.0)
flash = emission_material("muzzle flash", (1.0, 0.75, 0.35), 200.0)
for s in L["shots"]:
    a, b = deps[s["from"]], deps[s["to"]]
    pa = Vector((a["pos"][0], a["pos"][1], a["ground"] + 2.2))
    pb = Vector((b["pos"][0], b["pos"][1], b["ground"] + 1.6))
    head = pa.lerp(pb, s["progress"])
    direction = (pb - pa).normalized()
    if s["progress"] < 1.0:
        tail_len = min(28.0, (head - pa).length)
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.22, depth=4.0, location=head - direction * 2.0
        )
        o = bpy.context.active_object
        o.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(tracer)
        bpy.ops.mesh.primitive_cone_add(
            radius1=0.02,
            radius2=0.12,
            depth=tail_len,
            location=head - direction * (tail_len / 2 + 4.0),
        )
        o = bpy.context.active_object
        o.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(trail)
    if s["progress"] < 0.6:
        muzzle = pa + direction * 5.5
        bpy.ops.mesh.primitive_cone_add(
            radius1=0.9, radius2=0.0, depth=3.0, location=muzzle + direction * 1.4
        )
        o = bpy.context.active_object
        o.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(flash)

# Rockets streaking from the Typhoon.
flame = emission_material("rocket motor", (1.0, 0.7, 0.35), 300.0)
for r in ty["rockets"]:
    a, b = Vector(r["from"]), Vector(r["to"])
    head = a.lerp(b, r["progress"])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.35, location=head)
    bpy.context.active_object.data.materials.append(flame)


# ---------------------------------------------------------------- light, sky, haze
log("light and sky")
world = bpy.data.worlds.new("overcast")
scene.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
bg = wn["Background"]
sky_grad = wn.new("ShaderNodeTexGradient")
tc = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ")
wl.new(tc.outputs["Generated"], sep.inputs["Vector"])
ramp = wn.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.45
ramp.color_ramp.elements[0].color = (0.30, 0.31, 0.31, 1)
ramp.color_ramp.elements[1].position = 1.0
ramp.color_ramp.elements[1].color = (0.36, 0.39, 0.42, 1)
wl.new(sep.outputs["Z"], ramp.inputs["Fac"])
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.6

# Haze in a box over the map, not in the world: a world volume is infinite,
# so it absorbs the sun and sky over an unbounded path and blacks the frame.
# Constant density keeps it cheap; the top sits below the camera.
HAZE_TOP = 250.0
haze_mat, hn, hl = node_mat("haze")
for n in list(hn):
    if n.type == "BSDF_PRINCIPLED":
        hn.remove(n)
haze = hn.new("ShaderNodeVolumePrincipled")
haze.inputs["Color"].default_value = (0.62, 0.66, 0.70, 1)
haze.inputs["Density"].default_value = 0.0011
haze.inputs["Anisotropy"].default_value = 0.3
hl.new(haze.outputs["Volume"], hn["Material Output"].inputs["Volume"])
ground_low = -50.0
bpy.ops.mesh.primitive_cube_add(location=(0, 0, (HAZE_TOP + ground_low) / 2))
haze_box = bpy.context.active_object
haze_box.name = "haze"
haze_box.scale = (L["half"], L["half"], (HAZE_TOP - ground_low) / 2)
haze_box.data.materials.append(haze_mat)

sun_data = bpy.data.lights.new("sun", "SUN")
sun_data.energy = 1.4
sun_data.angle = math.radians(18)
sun_data.color = (1.0, 0.95, 0.86)
sun = bpy.data.objects.new("sun", sun_data)
scene.collection.objects.link(sun)
# From the south-west, low: late autumn afternoon behind thin cloud.
sun.rotation_euler = Euler((math.radians(90 - 26), 0, math.radians(-45)))


# ---------------------------------------------------------------- camera
c = L["camera"]
focus = Vector((c["focus"][0], c["focus"][1], c["focus_h"]))
fwd = Vector(
    (
        math.cos(c["yaw"]) * math.cos(c["pitch"]),
        math.sin(c["yaw"]) * math.cos(c["pitch"]),
        -math.sin(c["pitch"]),
    )
)
cam_data = bpy.data.cameras.new("camera")
cam_data.sensor_fit = "VERTICAL"
cam_data.angle_y = c["fov_y"]
cam_data.clip_start = 1.0
cam_data.clip_end = 5000.0
cam = bpy.data.objects.new("camera", cam_data)
scene.collection.objects.link(cam)
cam.location = focus - fwd * c["distance"]
cam.rotation_euler = fwd.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

# ---------------------------------------------------------------- render
scene.render.engine = "CYCLES"
if DEVICE == "GPU":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "METAL"
    devices = [d.name for d in prefs.devices if d.use]
else:
    # A fixed thread count leaves cores for the rest of the machine.
    scene.render.threads_mode = "FIXED"
    scene.render.threads = THREADS
    devices = [f"CPU x{THREADS}"]
scene.cycles.device = DEVICE
scene.cycles.use_auto_tile = True
scene.cycles.tile_size = 512
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.volume_bounces = 1
# Ray-march the volumes. Blender 5's unbiased default builds an acceleration
# structure per heterogeneous volume; over the ~350 overlapping smoke puffs
# that took minutes and gigabytes before the first sample (4 s and 1.4 GB
# ray-marched, at 160x90).
scene.cycles.volume_biased = True
scene.cycles.max_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = SIZE
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = 0.0
scene.render.filepath = OUT
log("rendering", OUT, f"at {SIZE[0]}x{SIZE[1]} with", SAMPLES, "samples on", devices)
bpy.ops.render.render(write_still=True)
log("wrote", OUT)
