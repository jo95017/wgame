"""A minimal, dependency-free reader and writer for a ``.glb``'s JSON chunk.

This exists so that the validation tests can inspect exported assets from the
host Python interpreter, which has no ``bpy``, without pulling in a glTF
library for what turns out to be about sixty lines of work.

It reads the JSON chunk only and never decodes the binary buffer. That is
enough for everything we need to assert, because the glTF specification
requires every ``POSITION`` accessor to carry ``min`` and ``max``. Bounding
boxes, orientation, mesh and material counts and triangle counts are all
available without touching a single vertex.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path

_MAGIC = 0x46546C67          # "glTF"
_CHUNK_JSON = 0x4E4F534A     # "JSON"

# glTF primitive mode 4 is TRIANGLES. Everything we export is triangles or
# n-gons triangulated by the exporter, so any other mode means something
# unexpected happened and the triangle count would be wrong.
_MODE_TRIANGLES = 4


class GlbError(ValueError):
    """Raised when a file is not a readable binary glTF."""


@dataclass(frozen=True)
class Bounds:
    """An axis-aligned bounding box in glTF axes: +X left, +Y up, +Z forward.

    The glTF specification: "+Y as up, +Z as forward, and -X as right".
    """

    min: tuple[float, float, float]
    max: tuple[float, float, float]

    @property
    def size(self) -> tuple[float, float, float]:
        return tuple(high - low for low, high in zip(self.min, self.max))

    @property
    def width(self) -> float:
        """Extent across the vehicle, left to right."""
        return self.size[0]

    @property
    def height(self) -> float:
        """Extent from the ground upward."""
        return self.size[1]

    @property
    def length(self) -> float:
        """Extent along the facing axis, tail to nose."""
        return self.size[2]


def read_json_chunk(path: str | Path) -> dict:
    """Parse and return the glTF JSON document embedded in a ``.glb``.

    Raises:
        GlbError: if the file is too short, is not a glb, declares an
            unsupported container version, or has no JSON chunk first.
    """
    data = Path(path).read_bytes()
    if len(data) < 20:
        raise GlbError(f"{path}: file is {len(data)} bytes, too short to be a glb")

    magic, version, total = struct.unpack_from("<III", data, 0)
    if magic != _MAGIC:
        raise GlbError(f"{path}: not a glb, magic was {magic:#x}")
    if version != 2:
        raise GlbError(f"{path}: unsupported glb container version {version}")
    if total != len(data):
        raise GlbError(f"{path}: header declares {total} bytes but the file is {len(data)}")

    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != _CHUNK_JSON:
        raise GlbError(f"{path}: first chunk is {chunk_type:#x}, expected JSON")

    raw = data[20 : 20 + chunk_length]
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GlbError(f"{path}: JSON chunk is not valid UTF-8 JSON") from exc


def write_json_chunk(path: str | Path, document: dict) -> None:
    """Replace a ``.glb``'s JSON chunk, leaving its binary chunk as it is.

    Raises:
        GlbError: if the file is not a readable binary glTF.
    """
    read_json_chunk(path)         # refuses anything malformed
    data = Path(path).read_bytes()
    after = data[20 + struct.unpack_from("<I", data, 12)[0] :]
    raw = json.dumps(document, separators=(",", ":")).encode("utf-8")
    raw += b" " * (-len(raw) % 4)
    head = struct.pack("<III", _MAGIC, 2, 20 + len(raw) + len(after))
    Path(path).write_bytes(head + struct.pack("<II", len(raw), _CHUNK_JSON) + raw + after)


def link_textures(document: dict, maps: dict[str, tuple[str, str]]) -> None:
    """Point materials at shared image files, by relative path.

    ``maps`` gives each material name's colour and normal map. Sharing the
    files keeps one copy on disk and one on the graphics card, where an
    exporter would put a copy in every vehicle.
    """
    uris = sorted({uri for pair in maps.values() for uri in pair})
    document["images"] = [{"uri": uri} for uri in uris]
    # Linear with mipmaps, repeating.
    document["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
    document["textures"] = [{"source": index, "sampler": 0} for index in range(len(uris))]
    for material in document.get("materials", []):
        # The vertex colours are the whole colour, so nothing else tints it.
        material["pbrMetallicRoughness"]["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
        if material["name"] in maps:
            colour, normal = maps[material["name"]]
            material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": uris.index(colour)}
            material["normalTexture"] = {"index": uris.index(normal)}


def _accessor_bounds(document: dict, accessor_index: int) -> Bounds:
    accessors = document.get("accessors", [])
    if not 0 <= accessor_index < len(accessors):
        raise GlbError(f"accessor {accessor_index} does not exist")
    accessor = accessors[accessor_index]
    low, high = accessor.get("min"), accessor.get("max")
    if not low or not high or len(low) != 3 or len(high) != 3:
        raise GlbError(
            f"accessor {accessor_index} has no 3-component min/max; "
            "the glTF specification requires them on POSITION"
        )
    return Bounds(tuple(float(v) for v in low), tuple(float(v) for v in high))


def mesh_instances(document: dict) -> list[tuple[int, tuple[float, float, float]]]:
    """Every ``(mesh index, world translation)`` in the scene graph.

    Vehicles export as a small node hierarchy so that turrets can traverse, so
    a mesh's vertices are stored relative to its own node's pivot and the
    pivot lives in the node's translation. Anything measuring the vehicle has
    to put the two back together.

    Translations accumulate down the tree. Rotations and scales are not
    handled and do not need to be: the build refuses to export a node
    carrying either, and :func:`has_identity_rotations_and_scales` re-checks
    that on the exported file, so a translation-only walk is exact rather
    than approximate.
    """
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    scene_index = document.get("scene", 0)
    roots = scenes[scene_index].get("nodes", []) if scenes else list(range(len(nodes)))

    found: list[tuple[int, tuple[float, float, float]]] = []
    seen: set[int] = set()

    def walk(index: int, offset: tuple[float, float, float]) -> None:
        if index in seen:
            raise GlbError(f"node {index} reached twice; the scene graph is not a tree")
        seen.add(index)

        node = nodes[index]
        translation = node.get("translation", (0.0, 0.0, 0.0))
        here = tuple(offset[axis] + float(translation[axis]) for axis in range(3))

        if "mesh" in node:
            found.append((node["mesh"], here))
        for child in node.get("children", []):
            walk(child, here)

    for root in roots:
        walk(root, (0.0, 0.0, 0.0))
    return found


def _primitive_boxes(
    document: dict, material_name: str | None = None
) -> list[Bounds]:
    """Bounds of every primitive in the scene, placed by its node.

    Args:
        material_name: when given, only primitives painted with that material
            are included.
    """
    materials = material_names(document)
    wanted: int | None = None
    if material_name is not None:
        if material_name not in materials:
            return []
        wanted = materials.index(material_name)

    meshes = document.get("meshes", [])
    boxes: list[Bounds] = []
    for mesh_index, offset in mesh_instances(document):
        for primitive in meshes[mesh_index].get("primitives", []):
            if wanted is not None and primitive.get("material") != wanted:
                continue
            if "POSITION" not in primitive.get("attributes", {}):
                continue
            local = _accessor_bounds(document, primitive["attributes"]["POSITION"])
            boxes.append(
                Bounds(
                    tuple(local.min[axis] + offset[axis] for axis in range(3)),
                    tuple(local.max[axis] + offset[axis] for axis in range(3)),
                )
            )
    return boxes


def scene_bounds(document: dict) -> Bounds:
    """The union of every mesh primitive's bounds, placed by its node.

    Raises:
        GlbError: if the document contains no positioned geometry.
    """
    boxes = _primitive_boxes(document)
    if not boxes:
        raise GlbError("document contains no mesh primitives with POSITION data")

    return Bounds(
        tuple(min(b.min[axis] for b in boxes) for axis in range(3)),
        tuple(max(b.max[axis] for b in boxes) for axis in range(3)),
    )


def triangle_count(document: dict) -> int:
    """Total triangles across every primitive in the document.

    Raises:
        GlbError: if a primitive uses a mode other than TRIANGLES, since the
            count would then be meaningless rather than merely wrong.
    """
    accessors = document.get("accessors", [])
    total = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            mode = primitive.get("mode", _MODE_TRIANGLES)
            if mode != _MODE_TRIANGLES:
                raise GlbError(f"primitive uses mode {mode}, expected TRIANGLES ({_MODE_TRIANGLES})")
            index = primitive.get("indices")
            if index is None:
                index = primitive["attributes"]["POSITION"]
            total += accessors[index]["count"] // 3
    return total


def bounds_for_material(document: dict, material_name: str) -> Bounds | None:
    """Bounds of the geometry painted with one material, or ``None`` if absent.

    Each material becomes its own glTF primitive, so a part painted in a
    swatch nothing else uses can be located precisely from the accessor
    min/max alone, without decoding any vertex data. That is what makes a
    chirality assertion possible from the JSON chunk.
    """
    boxes = _primitive_boxes(document, material_name)
    if not boxes:
        return None
    return Bounds(
        tuple(min(b.min[axis] for b in boxes) for axis in range(3)),
        tuple(max(b.max[axis] for b in boxes) for axis in range(3)),
    )


def material_names(document: dict) -> list[str]:
    """Material names in declaration order."""
    return [material.get("name", "") for material in document.get("materials", [])]


def node_names(document: dict) -> list[str]:
    """Node names in declaration order."""
    return [node.get("name", "") for node in document.get("nodes", [])]


def has_identity_rotations_and_scales(document: dict) -> bool:
    """True when no node is rotated or scaled; translations are allowed.

    Nodes legitimately carry translations, because a turret's node sits at
    its turret ring. Rotations and scales are another matter: allowing them
    would make the translation-only walk in :func:`mesh_instances` wrong, and
    a scaled vehicle would silently pass its dimension checks.
    """
    for node in document.get("nodes", []):
        if "matrix" in node:
            return False
        scale = node.get("scale", (1.0, 1.0, 1.0))
        if any(abs(v - 1.0) > 1e-6 for v in scale):
            return False
        rotation = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
        if any(abs(v - e) > 1e-6 for v, e in zip(rotation, (0.0, 0.0, 0.0, 1.0))):
            return False
    return True
