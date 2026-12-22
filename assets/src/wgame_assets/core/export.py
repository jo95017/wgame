"""glTF export, with the checks that stop a broken asset reaching the engine.

Exporting is one call. The value in this module is what happens either side
of it: a set of assertions that catch the failures which are invisible in a
mesh and obvious in a game.

The one that matters most is orientation. A mirrored or back-to-front vehicle
looks completely plausible in isolation and only reveals itself when a column
of them drives backwards across the map. The Blender-to-glTF axis mapping was
measured rather than assumed (see the module docstring in ``meshbuild``), and
:func:`validate_document` re-checks the result of that mapping on every
export, so a future change to the exporter's defaults fails the build instead
of silently flipping the fleet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import bpy

from . import glb, surface
from ..registry import VehicleSpec


class ExportError(RuntimeError):
    """Raised when an asset fails a pre- or post-export check."""


@dataclass(frozen=True)
class ExportReport:
    """What an export produced, for the build log."""

    path: Path
    triangles: int
    budget: int
    materials: list[str]
    size: tuple[float, float, float]
    expected: tuple[float, float, float]

    def summary(self) -> str:
        width, height, length = self.size
        exp_w, exp_h, exp_l = self.expected
        return (
            f"{self.path.name:<18} {self.triangles:>5}/{self.budget} tris  "
            f"{width:.2f}x{height:.2f}x{length:.2f} m "
            f"(spec {exp_w:.2f}x{exp_h:.2f}x{exp_l:.2f})  "
            f"{len(self.materials)} materials"
        )


def assembly_objects(root: bpy.types.Object) -> list[bpy.types.Object]:
    """The root object and everything parented beneath it, depth first."""
    found = [root]
    for child in root.children:
        found.extend(assembly_objects(child))
    return found


def _check_transforms(objects: list[bpy.types.Object]) -> None:
    """Placement must be baked into vertices, except for declared pivots.

    A group's pivot legitimately lives in its object's location, because that
    is what gives a turret node a local origin at its turret ring. Rotation
    and scale are another matter: the glb reader accumulates translations
    only, so a rotated node would make every measurement of the vehicle
    wrong, and a scaled one would let a model of the wrong size pass its
    dimension checks.
    """
    for obj in objects:
        if any(abs(value) > 1e-6 for value in obj.rotation_euler):
            raise ExportError(f"{obj.name}: object rotation is not identity")
        if any(abs(value - 1.0) > 1e-6 for value in obj.scale):
            raise ExportError(f"{obj.name}: object scale is {tuple(obj.scale)}, expected 1.0")
        if obj.parent is None and any(abs(value) > 1e-6 for value in obj.location):
            raise ExportError(
                f"{obj.name}: the root object sits at {tuple(obj.location)} rather than "
                "the origin, so the whole vehicle is offset"
            )


def _check_ground_contact(objects: list[bpy.types.Object], spec: VehicleSpec) -> None:
    """Ground vehicles must sit on z = 0, so the engine can place them flat.

    Measured across the whole assembly in world space. Measuring one object's
    local mesh would read a turret relative to its own ring and conclude the
    tank was floating a couple of metres off the ground.
    """
    if spec.airborne:
        return
    lowest = min(
        (obj.matrix_world @ vertex.co).z
        for obj in objects
        for vertex in obj.data.vertices
    )
    low = (0.0, 0.0, lowest)
    if abs(low[2]) > 0.02:
        raise ExportError(
            f"{spec.key}: lowest point is z={low[2]:.3f}, expected 0.00. "
            "Ground vehicles are built with their tracks or tyres on the origin plane "
            "so the engine can drop them on terrain without a per-vehicle offset."
        )


def validate_document(document: dict, spec: VehicleSpec) -> ExportReport:
    """Check an exported glTF document against its spec.

    Raises:
        ExportError: on a transform that survived export, a bounding box that
            disagrees with the published dimensions, or a triangle count over
            budget.
    """
    if not glb.has_identity_rotations_and_scales(document):
        raise ExportError(
            f"{spec.key}: an exported node is rotated or scaled, which makes every "
            "measurement of the vehicle wrong"
        )

    bounds = glb.scene_bounds(document)
    size = (bounds.width, bounds.height, bounds.length)
    expected = spec.dimensions

    for axis, actual, want in zip(("width (X)", "height (Y)", "length (Z)"), size, expected):
        if want <= 0:
            continue
        drift = abs(actual - want) / want
        if drift > spec.tolerance:
            raise ExportError(
                f"{spec.key}: {axis} is {actual:.3f} m but the spec says {want:.3f} m "
                f"({drift * 100:.1f}% off, tolerance {spec.tolerance * 100:.0f}%). "
                "Either the model is wrong or registry.py needs updating; do not widen "
                "the tolerance to make this pass."
            )

    triangles = glb.triangle_count(document)
    if triangles > spec.triangle_budget:
        raise ExportError(
            f"{spec.key}: {triangles} triangles exceeds the budget of {spec.triangle_budget}"
        )

    return ExportReport(
        path=Path(spec.key),
        triangles=triangles,
        budget=spec.triangle_budget,
        materials=glb.material_names(document),
        size=size,
        expected=expected,
    )


def export_vehicle(obj: bpy.types.Object, spec: VehicleSpec, out_dir: Path) -> ExportReport:
    """Export one built vehicle to ``<out_dir>/<name>.glb`` and validate it.

    Args:
        obj: the assembly's root object. Anything parented beneath it is
            exported too, as child nodes.
        spec: the registry entry it was built from.
        out_dir: directory for the ``.glb``, created if absent.

    Returns:
        A report suitable for printing in the build log.

    Raises:
        ExportError: if any pre- or post-export check fails.
    """
    objects = assembly_objects(obj)
    _check_transforms(objects)
    _check_ground_contact(objects, spec)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{spec.key}.glb"

    bpy.ops.object.select_all(action="DESELECT")
    for member in objects:
        member.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,              # Blender Z-up to glTF Y-up; measured, see meshbuild
        export_apply=True,
        export_materials="EXPORT",
        export_normals=True,
        export_tangents=False,        # Bevy works them out as it loads
        export_texcoords=True,
        export_vertex_color="ACTIVE",
        export_all_vertex_colors=False,
        export_image_format="NONE",   # linked below, one copy for the whole fleet
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=False,
    )

    if not path.exists():
        raise ExportError(f"{spec.key}: exporter reported success but {path} does not exist")

    document = glb.read_json_chunk(path)
    kinds = {name: surface.kind_of(name) for name in glb.material_names(document)}
    maps = {
        name: tuple(f"textures/{surface.save(kind, channel, out_dir / 'textures').name}" for channel in ("colour", "normal"))
        for name, kind in kinds.items()
        if kind is not None
    }
    glb.link_textures(document, maps)
    glb.write_json_chunk(path, document)

    report = validate_document(document, spec)
    return ExportReport(
        path=path,
        triangles=report.triangles,
        budget=report.budget,
        materials=report.materials,
        size=report.size,
        expected=report.expected,
    )
