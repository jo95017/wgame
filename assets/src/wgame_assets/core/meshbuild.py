"""Primitive and compound geometry builders, in one consistent frame.

Every builder in this module works in the **build frame**, which is fixed for
the whole project:

* ``+X`` is the vehicle's right,
* ``-Y`` is the direction it faces,
* ``+Z`` is up, with ``z = 0`` at the ground the wheels or tracks touch.

``-Y`` looks like an odd choice for "forward" until you follow it through the
export. It was measured, not guessed: Blender ``-Y`` maps to glTF ``+Z``, and
``+Z`` is the forward axis in the glTF specification. Building nose-along
``-Y`` therefore produces a file that is correct by the standard, rather than
one that happens to work in whichever engine loaded it first. See
``docs/adr/0002-build-frame-and-axis-convention.md``.

The workhorse here is :func:`extrude_profile` rather than :func:`box`. A tank
hull is a side profile with a width, not a stack of cuboids, and building it
that way gets sloped glacis plates, tapered engine decks and aerofoil sections
almost for free. Boxes are for things that really are boxes.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

import bpy
import bmesh
from mathutils import Vector

# A profile is a closed polygon given as (y, z) pairs in the side-view plane.
Profile = Sequence[tuple[float, float]]
Vec3 = tuple[float, float, float]


# --- low level ---------------------------------------------------------------


def _new_object(name: str, mesh: bpy.types.Mesh) -> bpy.types.Object:
    """Link a mesh into the active collection as a new object."""
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _signed_area(profile: Profile) -> float:
    """Twice the signed area of a 2D polygon; positive when counter-clockwise.

    Used to normalise winding so that generated faces always point outward.
    Without this a profile authored clockwise renders inside-out, which in a
    distant view reads as a vehicle with holes in it rather than as an obvious
    normals bug.
    """
    total = 0.0
    count = len(profile)
    for index in range(count):
        y0, z0 = profile[index]
        y1, z1 = profile[(index + 1) % count]
        total += y0 * z1 - y1 * z0
    return total


def mesh_from_pydata(name: str, verts: Sequence[Vec3], faces: Sequence[Sequence[int]]) -> bpy.types.Object:
    """Build an object from explicit vertices and faces, with normals fixed.

    Raises:
        ValueError: if a face indexes a vertex that does not exist. This is
            the most common mistake when hand-authoring geometry and it is
            far cheaper to catch here than to debug in a render.
    """
    limit = len(verts)
    for face in faces:
        for index in face:
            if not 0 <= index < limit:
                raise ValueError(f"{name}: face index {index} out of range for {limit} vertices")

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], [list(f) for f in faces])
    mesh.validate(verbose=False)
    mesh.update()

    obj = _new_object(name, mesh)
    recalculate_normals(obj)
    return obj


def recalculate_normals(obj: bpy.types.Object) -> None:
    """Make every face point outward.

    Applied after any hand-built mesh. Cheap insurance: a single inverted
    face is invisible in a wireframe and glaring in a render.
    """
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


# --- primitives --------------------------------------------------------------


def extrude_profile(
    name: str,
    profile: Profile,
    width: float,
    *,
    x_center: float = 0.0,
    scale_start: float = 1.0,
    scale_end: float = 1.0,
) -> bpy.types.Object:
    """Extrude a closed side-view profile along ``X`` into a solid prism.

    Args:
        name: object name.
        profile: closed polygon as ``(y, z)`` pairs, in order, not repeating
            the first point at the end.
        width: total extent along ``X``.
        x_center: centre of the extrusion along ``X``.
        scale_start: scale applied to the near (``-X``) cap.
        scale_end: scale applied to the far (``+X``) cap.

    Both caps are scalable, rather than just tapering the far one, so that a
    tapered surface can be built as several abutting segments that still line
    up exactly. That is what makes a striped wing possible: the invasion
    stripes are separate objects with their own materials, and each one has
    to inherit the chord the continuous wing would have had at its station,
    or the wing develops visible steps at every colour change.

    Returns:
        The new object, normals outward.

    Raises:
        ValueError: if the profile has fewer than three points or zero area.
    """
    if len(profile) < 3:
        raise ValueError(f"{name}: a profile needs at least 3 points, got {len(profile)}")

    area = _signed_area(profile)
    if abs(area) < 1e-9:
        raise ValueError(f"{name}: profile has zero area and cannot be extruded")

    # Normalise to counter-clockwise so the winding below is predictable.
    points = list(profile) if area > 0 else list(reversed(profile))
    count = len(points)

    half = width / 2.0
    x_near, x_far = x_center - half, x_center + half

    verts: list[Vec3] = [(x_near, y * scale_start, z * scale_start) for y, z in points]
    verts += [(x_far, y * scale_end, z * scale_end) for y, z in points]

    faces: list[list[int]] = [
        list(range(count - 1, -1, -1)),          # near cap, reversed to face -X
        list(range(count, count * 2)),           # far cap
    ]
    for index in range(count):
        nxt = (index + 1) % count
        faces.append([index, nxt, nxt + count, index + count])

    return mesh_from_pydata(name, verts, faces)


def slope_plate_profile(
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    position: float,
    half_length: float,
    thickness: float,
) -> list[tuple[float, float]]:
    """A profile for a plate lying flat on a sloped surface.

    Hatches, applique armour and access panels sit *on* a glacis rather than
    on a horizontal deck, and a plain box laid at one intersects it at an
    angle and looks like a mistake. This returns the four-point parallelogram
    that lies flush on the line from ``start`` to ``end``, ready for
    :func:`extrude_profile`.

    Args:
        start: ``(y, z)`` at the bottom of the sloped surface.
        end: ``(y, z)`` at the top of it.
        position: where the plate sits along the slope, 0 at ``start`` and
            1 at ``end``.
        half_length: half the plate's extent along the slope.
        thickness: how far it stands proud, measured along the surface normal.

    Raises:
        ValueError: if ``start`` and ``end`` are the same point.
    """
    run = (end[0] - start[0], end[1] - start[1])
    length = math.hypot(run[0], run[1])
    if length < 1e-9:
        raise ValueError("a sloped surface needs two distinct points")

    along = (run[0] / length, run[1] / length)
    # Rotating the direction a quarter turn gives the outward normal, which
    # for a forward-and-upward glacis points forward and up.
    normal = (-along[1], along[0])

    centre = (
        start[0] + along[0] * length * position,
        start[1] + along[1] * length * position,
    )

    def point(along_scale: float, normal_scale: float) -> tuple[float, float]:
        return (
            centre[0] + along[0] * along_scale + normal[0] * normal_scale,
            centre[1] + along[1] * along_scale + normal[1] * normal_scale,
        )

    return [
        point(-half_length, 0.0),
        point(half_length, 0.0),
        point(half_length, thickness),
        point(-half_length, thickness),
    ]


def arc_points(
    center: tuple[float, float],
    radius: float,
    start_degrees: float,
    end_degrees: float,
    segments: int = 12,
) -> list[tuple[float, float]]:
    """Points along a circular arc, for splicing into a profile.

    Lets a rounded feature be part of a hull's own outline instead of a
    separate cylinder pushed through it. A cylinder intersecting a flat plate
    leaves a hard crease where the two surfaces cross; an arc spliced into the
    profile, tangent to the plate, is one continuous surface.

    Angles are measured in the profile's ``(y, z)`` plane, anticlockwise from
    the ``+y`` direction, and the arc runs from ``start_degrees`` to
    ``end_degrees`` inclusive of both ends.

    Raises:
        ValueError: if fewer than two segments are requested.
    """
    if segments < 2:
        raise ValueError(f"an arc needs at least 2 segments, got {segments}")

    span = math.radians(end_degrees - start_degrees)
    start = math.radians(start_degrees)
    return [
        (
            center[0] + math.cos(start + span * step / segments) * radius,
            center[1] + math.sin(start + span * step / segments) * radius,
        )
        for step in range(segments + 1)
    ]


def box(name: str, size: Vec3, center: Vec3 = (0.0, 0.0, 0.0)) -> bpy.types.Object:
    """An axis-aligned cuboid of ``size`` centred on ``center``."""
    sx, sy, sz = (component / 2.0 for component in size)
    cx, cy, cz = center
    verts = [
        (cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz),
        (cx + sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz - sz),
        (cx - sx, cy - sy, cz + sz), (cx + sx, cy - sy, cz + sz),
        (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz),
    ]
    faces = [[0, 1, 2, 3], [7, 6, 5, 4], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]
    return mesh_from_pydata(name, verts, faces)


def cylinder(
    name: str,
    radius: float,
    length: float,
    *,
    center: Vec3 = (0.0, 0.0, 0.0),
    axis: str = "X",
    segments: int = 16,
    end_radius: float | None = None,
) -> bpy.types.Object:
    """A cylinder or truncated cone aligned to a principal axis.

    Args:
        end_radius: radius at the positive end of ``axis``. Defaults to
            ``radius``, giving a plain cylinder. Gun barrels use a slightly
            smaller value so the muzzle tapers, which is what stops a barrel
            reading as a length of pipe.

    Raises:
        ValueError: if ``axis`` is not one of ``"X"``, ``"Y"`` or ``"Z"``.
    """
    axis = axis.upper()
    if axis not in ("X", "Y", "Z"):
        raise ValueError(f"{name}: axis must be X, Y or Z, got {axis!r}")
    if segments < 3:
        raise ValueError(f"{name}: a cylinder needs at least 3 segments, got {segments}")

    far_radius = radius if end_radius is None else end_radius
    half = length / 2.0

    def place(along: float, across_a: float, across_b: float) -> Vec3:
        if axis == "X":
            return (along, across_a, across_b)
        if axis == "Y":
            return (across_a, along, across_b)
        return (across_a, across_b, along)

    verts: list[Vec3] = []
    for end, end_r in ((-half, radius), (half, far_radius)):
        for step in range(segments):
            angle = 2.0 * math.pi * step / segments
            verts.append(place(end, math.cos(angle) * end_r, math.sin(angle) * end_r))

    faces: list[list[int]] = [
        list(range(segments - 1, -1, -1)),
        list(range(segments, segments * 2)),
    ]
    for step in range(segments):
        nxt = (step + 1) % segments
        faces.append([step, nxt, nxt + segments, step + segments])

    obj = mesh_from_pydata(name, verts, faces)
    translate(obj, center)
    return obj


# --- transforms and combination ----------------------------------------------


def translate(obj: bpy.types.Object, offset: Vec3) -> bpy.types.Object:
    """Move an object's vertices, leaving its transform at the identity.

    Everything is baked into vertex data rather than object transforms so
    that the exported glTF is a flat, predictable node per part, and so the
    orientation tests can read positions straight out of the accessors.
    """
    delta = Vector(offset)
    if delta.length_squared == 0.0:
        return obj
    for vertex in obj.data.vertices:
        vertex.co += delta
    obj.data.update()
    return obj


def mirror_x(obj: bpy.types.Object, name: str) -> bpy.types.Object:
    """Return a copy of ``obj`` mirrored across the centre plane.

    Used for wings, wheels and anything else that exists in a left and right
    pair. Mirroring inverts face winding, so normals are recalculated.
    """
    mesh = obj.data.copy()
    copy = _new_object(name, mesh)
    for vertex in copy.data.vertices:
        vertex.co.x = -vertex.co.x
    copy.data.update()
    recalculate_normals(copy)
    copy.data.materials.clear()
    for material in obj.data.materials:
        copy.data.materials.append(material)
    return copy


def join(objects: Iterable[bpy.types.Object], name: str) -> bpy.types.Object:
    """Join several objects into one, preserving each one's material.

    Returns the joined object. Joining is what keeps the exported file to a
    handful of nodes rather than a hundred, which matters more than it sounds
    like it should: a Bevy scene spawns one entity per glTF node.

    Raises:
        ValueError: if given no objects.
    """
    parts = [obj for obj in objects if obj is not None]
    if not parts:
        raise ValueError(f"{name}: nothing to join")

    target = parts[0]
    target.name = name
    if len(parts) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in parts:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = target
        bpy.ops.object.join()
    target.data.name = name
    return target


def bevel(obj: bpy.types.Object, width: float = 0.02, segments: int = 2, angle: float = 40.0) -> bpy.types.Object:
    """Apply a small bevel to an object's hard edges.

    This is disproportionately important for the look. An unbevelled box has
    an infinitely sharp edge that catches no light at all, and a scene full
    of them reads as untextured programmer geometry no matter how good the
    colours are. A two millimetre to two centimetre bevel gives every edge a
    highlight, and that highlight is what survives downscaling to 32 pixels.

    Args:
        angle: only edges sharper than this are bevelled, in degrees, so
            smooth curved surfaces are left alone.
    """
    modifier = obj.modifiers.new(name="bevel", type="BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    modifier.angle_limit = math.radians(angle)
    modifier.harden_normals = False

    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    return obj


def shade_smooth(obj: bpy.types.Object, angle: float = 32.0) -> bpy.types.Object:
    """Smooth-shade an object, keeping edges sharper than ``angle`` crisp.

    The brief asked for assets that do not look low-poly. Smoothing by angle
    is what delivers that, far more than polygon count does: a 12-sided road
    wheel shaded smooth reads as round, while a 32-sided one shaded flat
    reads as faceted. Panel edges stay sharp because they exceed the angle.
    """
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
    return obj


def triangle_count(obj: bpy.types.Object) -> int:
    """Triangles in an object's mesh, counting n-gons as ``n - 2``.

    Used by the budget assertions, so that "approximately 3.5k triangles"
    is a checked fact rather than an intention.
    """
    return sum(max(len(polygon.vertices) - 2, 0) for polygon in obj.data.polygons)


def bounds(obj: bpy.types.Object) -> tuple[Vec3, Vec3]:
    """Axis-aligned ``(min, max)`` of an object's vertices in the build frame."""
    if not obj.data.vertices:
        raise ValueError(f"{obj.name}: mesh has no vertices")
    coords = [vertex.co for vertex in obj.data.vertices]
    low = (min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords))
    high = (max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords))
    return low, high
