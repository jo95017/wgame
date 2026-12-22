"""Ageing and dirt, painted onto a finished vehicle's vertices (ADR-008).

Each corner of each face gets the colour its surface has after a few months
in Normandy: the palette's paint, faded where it faces the sky, grimy in the
recesses, worn on the edges, dusty on top and muddy low down. The palette
stays the source of every clean colour; this only ages it.

The result is stored as a vertex colour, which glTF and Bevy multiply by the
surface texture with no shader of our own. Large plates have too few vertices
to hold a pattern, so they are cut into smaller triangles first.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

from . import surface
from .palette import ALL_SWATCHES, GERMAN_CAMO_BROWN, GERMAN_CAMO_GREEN, hex_to_linear_rgba

Vec3 = tuple[float, float, float]

COLOUR = "Color"
LONGEST_EDGE = 0.15           # metres; the finest pattern a flat plate can hold
NARROW = 0.055                # faces thinner than this, such as rods,
LONGEST_SLIVER = 0.40         # are only cut once they are this long
REACH = 0.45                  # how far away a surface still shelters another
RAYS = 14


def _linear(value: str) -> np.ndarray:
    return np.array(hex_to_linear_rgba(value)[:3])


DUST = _linear("#a08f6e")
MUD = _linear("#5f513d")
WET_MUD = _linear("#352c21")
GRIME = _linear("#241e17")
BARE = _linear("#77706a")      # primer and steel showing at an edge
RUST = _linear("#6e4128")
SOOT = _linear("#15130f")


@dataclass(frozen=True)
class Stain:
    """Soot, oil or exhaust trailing from ``start`` to ``end``.

    Strongest at the start, fading along its length and across ``radius``.
    With ``mirrored`` it falls on both sides of the vehicle.
    """

    start: Vec3
    end: Vec3
    radius: float
    strength: float = 0.8
    colour: str = "#15130f"
    mirrored: bool = True


# --- preparing the mesh -----------------------------------------------------


def _refine(obj: bpy.types.Object) -> None:
    """Triangulate, then halve the long edges of every wide face."""
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.triangulate(mesh, faces=mesh.faces[:])
    for _ in range(8):
        long = {
            edge
            for face in mesh.faces
            for longest in [max(edge.calc_length() for edge in face.edges)]
            if longest > LONGEST_SLIVER or 2.0 * face.calc_area() > NARROW * longest
            for edge in face.edges
            if edge.calc_length() > LONGEST_EDGE
        }
        if not long:
            break
        bmesh.ops.subdivide_edges(mesh, edges=list(long), cuts=1)
        bmesh.ops.triangulate(mesh, faces=[face for face in mesh.faces if len(face.verts) > 3])
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.data.validate()           # a sliver cut twice can leave a doubled face


def _box_uvs(obj: bpy.types.Object, points: np.ndarray, normals: np.ndarray, corner_vertex: np.ndarray, corner_face: np.ndarray, scale: np.ndarray) -> None:
    """Map each face flat along whichever axis it faces most.

    ``V`` runs up on every upright face, which is what lets rust weep down.
    """
    for layer in list(obj.data.uv_layers):
        obj.data.uv_layers.remove(layer)
    axis = np.abs(normals).argmax(axis=1)[corner_face]
    at = points[corner_vertex]
    u = np.choose(axis, (at[:, 1], at[:, 0], at[:, 1]))
    v = np.choose(axis, (at[:, 2], at[:, 2], at[:, 0]))
    # Shift each side differently, so the two do not match where they meet.
    shift = np.choose(axis, (0.0, 0.37, 0.71)) + (at[:, 0] > 0) * 0.23 * (axis == 0)
    uv = np.column_stack((u / scale + shift, v / scale + shift)).astype(np.float32)
    obj.data.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.ravel())


# --- measuring it -----------------------------------------------------------


def _shelter(tree: BVHTree, points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """How open each vertex is to its surroundings: 0 buried, 1 clear."""
    golden = math.pi * (3.0 - math.sqrt(5.0))
    # Directions spread evenly over a hemisphere, denser towards its pole.
    ring = [(math.sqrt((i + 0.5) / RAYS), i * golden) for i in range(RAYS)]
    fan = [Vector((r * math.cos(a), r * math.sin(a), math.sqrt(1.0 - r * r))) for r, a in ring]
    cast = tree.ray_cast
    opened = np.empty(len(points))
    for index, (point, normal) in enumerate(zip(points, normals)):
        n = Vector(normal)
        turn = Vector((0.0, 0.0, 1.0)).rotation_difference(n)
        origin = Vector(point) + n * 0.004
        total = 0.0
        for ray in fan:
            distance = cast(origin, turn @ ray, REACH)[3]
            total += 1.0 if distance is None else (distance / REACH) ** 0.6
        opened[index] = total / RAYS
    return opened


def _edge_wear(points: np.ndarray, normals: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """How sharply the surface turns away at each vertex, 0 to 1."""
    along = points[edges[:, 1]] - points[edges[:, 0]]
    along /= np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
    bend = np.zeros(len(points))
    count = np.zeros(len(points))
    for end, sign in ((0, 1.0), (1, -1.0)):
        np.add.at(bend, edges[:, end], -sign * np.einsum("ij,ij->i", normals[edges[:, end]], along))
        np.add.at(count, edges[:, end], 1.0)
    return np.clip(bend / np.maximum(count, 1.0) * 3.2, 0.0, 1.0)


def _patches(points: np.ndarray, frequency: float, seed: float, octaves: int = 3) -> np.ndarray:
    """Smooth noise over space, about -1 to 1."""
    return np.array([noise.fractal(Vector((x * frequency + seed, y * frequency, z * frequency)), 0.8, 2.0, octaves) for x, y, z in points])


# --- ageing -----------------------------------------------------------------


def _towards(colour: np.ndarray, target: np.ndarray, amount: np.ndarray) -> np.ndarray:
    return colour + (target - colour) * np.clip(amount, 0.0, 1.0)[:, None]


def _stained(colour: np.ndarray, at: np.ndarray, stains: Sequence[Stain], rough: np.ndarray) -> np.ndarray:
    for stain in stains:
        for side in (1.0, -1.0) if stain.mirrored else (1.0,):
            start = np.array(stain.start) * (side, 1.0, 1.0)
            line = np.array(stain.end) * (side, 1.0, 1.0) - start
            t = np.clip((at - start) @ line / (line @ line), 0.0, 1.0)
            away = np.linalg.norm(at - start - t[:, None] * line, axis=1) / (stain.radius * (0.75 + 0.6 * t))
            amount = np.clip(1.0 - away**2, 0.0, 1.0) * (1.0 - t) ** 0.8 * stain.strength * (1.0 + 0.45 * rough)
            colour = _towards(colour, _linear(stain.colour), amount)
    return colour


def camouflage(points: np.ndarray, base: np.ndarray) -> np.ndarray:
    """Green and brown sprayed over dunkelgelb in soft slanting bands."""
    # Lean and stretch space, so that the noise comes out as bands.
    leaned = points @ np.array([[1.0, 0.0, 0.0], [0.0, 1.15, 0.0], [0.35, -0.55, 0.55]])
    colour = np.repeat(base[None], len(points), axis=0)
    for swatch, seed in ((GERMAN_CAMO_GREEN, 5.3), (GERMAN_CAMO_BROWN, 61.7)):
        field = _patches(leaned, 0.95, seed, 2)
        colour = _towards(colour, np.array(swatch.base_color()[:3]), (field - 0.24) / 0.16 * 0.80)
    return colour


def _aged(name: str, base: np.ndarray, *, open_: np.ndarray, wear: np.ndarray, up: np.ndarray, height: np.ndarray, broad: np.ndarray, patch: np.ndarray, fine: np.ndarray, airborne: bool) -> np.ndarray:
    """One swatch's colour at each corner, given what surrounds it."""
    colour = base * (1.0 + 0.18 * broad + 0.12 * patch)[:, None]
    hidden = 1.0 - open_
    dust = np.clip(up, 0.0, 1.0) ** 1.5 * (0.22 + 0.26 * broad + 0.18 * patch) + 0.40 * hidden * np.clip(up, 0.0, 1.0)
    filth = 0.95
    if name.startswith("german_dunkelgelb"):
        # Dunkelgelb bleached paler than any other paint. Without this, and
        # with as much dirt as the rest, it falls below the terrain's value
        # and the two sides stop being told apart by it (ADR-004).
        colour, dust, filth = colour * 1.22, dust * 0.5, 0.50
    low = np.clip((1.30 - height) / 1.05, 0.0, 1.0)
    mud = low**1.2 * (0.92 + 1.0 * patch + 0.55 * fine)
    if airborne:
        dust, mud = dust * 0.15, mud * 0.0

    if name == "glass":
        return _towards(colour, DUST, 0.10 + dust * 0.6)
    if name in ("track_steel", "gun_steel", "exhaust_rust"):
        colour = _towards(colour, RUST, 0.18 + 0.40 * patch + 0.2 * fine)
        colour = _towards(colour, BARE, wear * (0.40 + 0.5 * fine))
        if name == "track_steel":
            mud = np.maximum(mud, 0.30 * low + 0.55 * hidden * (0.7 + 0.6 * patch))
    elif name == "rubber":
        mud = mud * 0.65 + (0.0 if airborne else 0.10)
    elif name not in ("british_tilt_green", "wood"):
        # Sun and rain bleach paint towards a paler, greyer self.
        pale = colour * 0.72 + colour.mean(axis=1, keepdims=True) * 0.28 + 0.035
        colour = colour + (pale - colour) * (0.35 * np.clip(up, 0.0, 1.0) * (0.6 + 0.5 * broad))[:, None]
        if name.startswith("marking"):
            colour = _towards(colour, DUST, (0.16 + 0.22 * patch + 0.18 * fine) * (0.3 if airborne else 1.0))
        colour = _towards(colour, BARE, wear * np.clip(0.34 + 0.75 * fine + 0.35 * patch, 0.0, 0.85))

    if name == "british_tilt_green":
        hidden = hidden * 0.45        # cloth lies against its ropes and seams
    colour = _towards(colour, GRIME, filth * hidden**1.15 * (0.85 + 0.5 * patch))
    colour = _towards(colour, DUST, np.clip(dust, 0.0, 0.55))
    # Fresh mud is dark and lies lowest; it dries pale further up.
    wet = np.clip(0.75 - height * 1.1 + 0.6 * fine, 0.0, 1.0)[:, None]
    mud_colour = MUD + (WET_MUD - MUD) * wet
    return colour + (mud_colour - colour) * np.clip(mud, 0.0, 0.72)[:, None]


def apply(objects: Sequence[bpy.types.Object], *, airborne: bool, stains: Sequence[Stain] = (), camouflaged: bool = False) -> None:
    """Age a whole vehicle: refine, unwrap and colour every group's mesh.

    Raises:
        ValueError: on a material that is not a palette swatch.
    """
    base = {swatch.name: np.array(swatch.base_color()[:3]) for swatch in ALL_SWATCHES}
    for obj in objects:
        _refine(obj)

    # One tree over every group, so a turret shelters the deck beneath it.
    corners, triangles = [], []
    for obj in objects:
        offset, start = np.array(obj.matrix_world.translation), len(corners)
        corners += [Vector(vertex.co) + Vector(offset) for vertex in obj.data.vertices]
        triangles += [[start + i for i in face.vertices] for face in obj.data.polygons]
    tree = BVHTree.FromPolygons(corners, triangles, all_triangles=True)

    for obj in objects:
        mesh = obj.data
        counts = len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons)

        def read(collection, attribute: str, count: int, width: int, kind=np.float32) -> np.ndarray:
            out = np.empty(count * width, kind)
            collection.foreach_get(attribute, out)
            return out.reshape(count, width) if width > 1 else out

        points = read(mesh.vertices, "co", counts[0], 3) + np.array(obj.matrix_world.translation, np.float32)
        normals = read(mesh.vertices, "normal", counts[0], 3)
        edges = read(mesh.edges, "vertices", counts[1], 2, np.int32)
        corner_vertex = read(mesh.loops, "vertex_index", counts[2], 1, np.int32)
        face_normal = read(mesh.polygons, "normal", counts[3], 3)
        face_area = read(mesh.polygons, "area", counts[3], 1)
        face_slot = read(mesh.polygons, "material_index", counts[3], 1, np.int32)
        corner_face = np.repeat(np.arange(counts[3]), 3)

        names = [material.name for material in mesh.materials]
        unknown = [name for name in names if name not in base]
        if unknown:
            raise ValueError(f"{obj.name}: not palette swatches: {', '.join(unknown)}")
        kinds = [surface.kind_of(name) for name in names]
        slot = face_slot[corner_face]
        scale = np.array([surface.TILE.get(kind, 1.0) for kind in kinds])[slot]
        _box_uvs(obj, points, face_normal, corner_vertex, corner_face, scale)

        # Wear belongs to the narrow bevel along an edge. The wide plate
        # beside it shares the vertex, so it has to be told to stay painted.
        shape = points[corner_vertex].reshape(-1, 3, 3)
        longest = np.linalg.norm(shape - np.roll(shape, 1, axis=1), axis=2).max(axis=1)
        narrow = np.clip(1.4 - (2.0 * face_area / np.maximum(longest, 1e-9)) / 0.022, 0.0, 1.0)

        fields = {
            "open_": _shelter(tree, points, normals)[corner_vertex],
            "wear": _edge_wear(points, normals, edges)[corner_vertex] * narrow[corner_face],
            "up": (0.5 * normals[corner_vertex] + 0.5 * face_normal[corner_face])[:, 2],
            "height": points[corner_vertex, 2],
            "broad": _patches(points, 0.8, 3.1)[corner_vertex],
            "patch": _patches(points, 3.4, 17.0)[corner_vertex],
            "fine": _patches(points, 15.0, 41.0, 2)[corner_vertex],
        }
        colour = np.ones((counts[2], 4), np.float32)
        for index, name in enumerate(names):
            here = slot == index
            if not here.any():
                continue
            clean = base[name]
            if camouflaged and name.startswith("german_dunkelgelb"):
                clean = camouflage(points, clean)[corner_vertex][here]
            aged = _aged(name, clean, airborne=airborne, **{key: value[here] for key, value in fields.items()})
            aged = _stained(aged, points[corner_vertex][here], stains, fields["patch"][here])
            if kinds[index] is not None:
                aged = aged / np.array(surface.mean(kinds[index]))
            colour[here, :3] = np.clip(aged, 0.0, 1.0)

        for old in list(mesh.color_attributes):
            mesh.color_attributes.remove(old)
        layer = mesh.color_attributes.new(COLOUR, "FLOAT_COLOR", "CORNER")
        layer.data.foreach_set("color", colour.ravel())
        mesh.color_attributes.active_color = layer
        mesh.color_attributes.render_color_index = 0
