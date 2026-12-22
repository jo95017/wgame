"""Detail geometry for close-up vehicle models, in the build frame.

:mod:`meshbuild` makes the big shapes. This module makes what sits on them:
turned parts, bent bars, bolts, weld beads, periscopes. Two ideas carry it.

* **Seats.** A fitting is modelled lying on the local XY plane, then moved
  onto the armour by a matrix from :func:`seat`, whose local Z is the
  surface normal. Nothing has to be modelled at an angle by hand.
* **A kit.** :class:`Kit` builds, finishes, places and paints a part in one
  call and keeps the list, so a vehicle module reads as a parts list.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence

import bpy
from mathutils import Matrix, Vector

from . import meshbuild
from .materials import assign, material_for
from .meshbuild import Vec3
from .palette import Swatch


# --- placement ---------------------------------------------------------------


def seat(origin: Vec3, normal: Vec3 = (0.0, 0.0, 1.0), turn: float = 0.0) -> Matrix:
    """A matrix putting local XY on a surface, local Z along its normal.

    Local X stays as close to the vehicle's X as the surface allows, which
    leaves local Y pointing aft on a deck and up the slope on a glacis.
    ``turn`` then spins the part about the normal, in degrees.

    Raises:
        ValueError: for a zero-length normal.
    """
    up = Vector(normal)
    if up.length < 1e-9:
        raise ValueError("a seat needs a non-zero normal")
    up.normalize()
    across = Vector((1.0, 0.0, 0.0))
    across -= up * across.dot(up)
    if across.length < 1e-3:
        # The surface faces sideways: run local X along the vehicle instead.
        across = Vector((0.0, 1.0, 0.0)) - up * up.y
    across.normalize()
    along = up.cross(across)
    basis = Matrix((across, along, up)).transposed().to_4x4()
    return Matrix.Translation(origin) @ basis @ Matrix.Rotation(math.radians(turn), 4, "Z")


def place(obj: bpy.types.Object, matrix: Matrix) -> bpy.types.Object:
    """Bake a placement into an object's vertices."""
    obj.data.transform(matrix)
    obj.data.update()
    return obj


def repeat(obj: bpy.types.Object, matrices: Iterable[Matrix], name: str) -> bpy.types.Object:
    """One mesh holding a copy of ``obj`` at every matrix. Consumes ``obj``.

    Track links and bolts come in hundreds. Joining that many objects is
    slow; writing one mesh is not.
    """
    verts = [v.co.copy() for v in obj.data.vertices]
    faces = [tuple(p.vertices) for p in obj.data.polygons]
    all_verts: list[Vec3] = []
    all_faces: list[list[int]] = []
    for matrix in matrices:
        base = len(all_verts)
        all_verts += [tuple(matrix @ v) for v in verts]
        all_faces += [[base + i for i in face] for face in faces]
    if not all_verts:
        raise ValueError(f"{name}: nothing to repeat")

    mesh = obj.data
    bpy.data.objects.remove(obj)
    bpy.data.meshes.remove(mesh)
    return meshbuild.mesh_from_pydata(name, all_verts, all_faces)


# --- shapes ------------------------------------------------------------------


def lathe(
    name: str,
    profile: Sequence[tuple[float, float]],
    *,
    segments: int = 24,
    axis: str = "Z",
    closed: bool = False,
) -> bpy.types.Object:
    """Revolve ``(radius, along)`` points about an axis.

    An open profile is capped at both ends, or closed to a point where its
    radius is zero. ``closed=True`` joins the last point to the first, for
    rings with a hole through them: tyres, rims, hatch surrounds.

    Raises:
        ValueError: for too few points or segments, a negative radius, a
            closed profile touching the axis, or an unknown axis.
    """
    if len(profile) < (3 if closed else 2) or segments < 3:
        raise ValueError(f"{name}: too few profile points or segments")
    if any(r < 0.0 for r, _ in profile):
        raise ValueError(f"{name}: a lathe profile cannot have a negative radius")
    if closed and any(r < 1e-9 for r, _ in profile):
        raise ValueError(f"{name}: a closed lathe profile cannot touch the axis")
    order = {"X": (2, 0, 1), "Y": (1, 2, 0), "Z": (0, 1, 2)}
    if axis not in order:
        raise ValueError(f"{name}: axis must be X, Y or Z, got {axis!r}")

    verts: list[Vec3] = []
    rings: list[list[int]] = []
    for r, along in profile:
        base = len(verts)
        steps = 1 if r < 1e-9 else segments
        for step in range(steps):
            angle = 2.0 * math.pi * step / segments
            local = (math.cos(angle) * r, math.sin(angle) * r, along)
            verts.append(tuple(local[i] for i in order[axis]))
        rings.append([base + (step % steps) for step in range(segments)])

    faces: list[list[int]] = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for low, high in pairs:
        for step in range(segments):
            nxt = (step + 1) % segments
            face = list(dict.fromkeys((low[step], low[nxt], high[nxt], high[step])))
            if len(face) >= 3:
                faces.append(face)
    if not closed:
        for ring in (rings[0], rings[-1]):
            if len(set(ring)) > 2:
                faces.append(ring)
    return meshbuild.mesh_from_pydata(name, verts, faces)


def prism(name: str, outline: Sequence[tuple[float, float]], bottom: float, top: float, *, taper: float = 1.0) -> bpy.types.Object:
    """Extrude an ``(x, y)`` outline up local Z, optionally shrinking to the top.

    Raises:
        ValueError: with fewer than three points or ``top <= bottom``.
    """
    if len(outline) < 3 or top <= bottom:
        raise ValueError(f"{name}: a prism needs 3 or more points and top above bottom")
    count = len(outline)
    cx = sum(x for x, _ in outline) / count
    cy = sum(y for _, y in outline) / count
    return meshbuild.loft_rings(name, [
        [(x, y, bottom) for x, y in outline],
        [(cx + (x - cx) * taper, cy + (y - cy) * taper, top) for x, y in outline],
    ])


def rounded_rect(width: float, length: float, radius: float, *, steps: int = 3) -> list[tuple[float, float]]:
    """A rounded rectangle outline centred on the origin.

    Raises:
        ValueError: if the radius does not fit.
    """
    if not 0.0 < radius <= min(width, length) / 2.0:
        raise ValueError(f"corner radius {radius} does not fit a {width} x {length} rectangle")
    points = []
    for quarter, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        cx, cy = sx * (width / 2.0 - radius), sy * (length / 2.0 - radius)
        for step in range(steps + 1):
            angle = math.pi / 2.0 * (quarter + step / steps)
            points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    return points


def smooth_path(points: Sequence[Vec3], per: int = 5) -> list[Vector]:
    """A Catmull-Rom curve through ``points``, ``per`` steps to each span."""
    knots = [Vector(p) for p in points]
    knots = [knots[0] * 2 - knots[1], *knots, knots[-1] * 2 - knots[-2]]
    curve = []
    for a, b, c, d in zip(knots, knots[1:], knots[2:], knots[3:]):
        for step in range(per):
            t = step / per
            curve.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [*curve, knots[-2]]


def tube(name: str, points: Sequence[Vec3], radius: float, *, segments: int = 6) -> bpy.types.Object:
    """A round bar bent along a path, capped at both ends.

    The section is carried along without twisting, so a bent handle or a tow
    cable keeps an even thickness through its corners.

    Raises:
        ValueError: with fewer than two points or coincident neighbours.
    """
    path = [Vector(p) for p in points]
    if len(path) < 2:
        raise ValueError(f"{name}: a tube needs at least 2 points")
    if any((b - a).length < 1e-6 for a, b in zip(path, path[1:])):
        raise ValueError(f"{name}: two consecutive tube points coincide")

    directions = []
    for index in range(len(path)):
        ahead = path[min(index + 1, len(path) - 1)] - path[index]
        behind = path[index] - path[max(index - 1, 0)]
        directions.append((ahead.normalized() + behind.normalized()).normalized())

    side = directions[0].orthogonal().normalized()
    rings = []
    for point, direction in zip(path, directions):
        side = (side - direction * side.dot(direction)).normalized()
        other = direction.cross(side)
        rings.append([
            tuple(point + (side * math.cos(a) + other * math.sin(a)) * radius)
            for a in (2.0 * math.pi * step / segments for step in range(segments))
        ])
    return meshbuild.loft_rings(name, rings)


def aerofoil(count: int = 20) -> list[tuple[float, float]]:
    """A symmetrical section as ``(fraction of chord, half-height)``.

    The NACA four-digit thickness curve, scaled so its deepest half-height is
    0.5: multiply by a thickness in metres. Points bunch toward the leading
    edge, where the curve is tightest, and it closes at the trailing edge.

    Raises:
        ValueError: with fewer than four points.
    """
    if count < 4:
        raise ValueError(f"an aerofoil needs at least 4 points, got {count}")
    points = []
    for index in range(count + 1):
        x = 1.0 - math.cos(math.pi / 2.0 * index / count)
        height = 5.0 * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
        points.append((x, max(height, 0.0)))
    return points


# --- the kit -----------------------------------------------------------------


class Kit:
    """Collects finished, painted parts for one rigid group."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.parts: list[bpy.types.Object] = []

    def add(
        self,
        obj: bpy.types.Object,
        swatch: Swatch,
        *,
        at: Matrix | None = None,
        bevel: float = 0.0,
        segments: int = 1,
        smooth: float | None = 35.0,
    ) -> bpy.types.Object:
        """Bevel, smooth, place and paint a part, and keep it."""
        obj.name = f"{self.prefix}_{obj.name}"
        if bevel > 0.0:
            meshbuild.bevel(obj, width=bevel, segments=segments)
        if smooth is not None:
            meshbuild.shade_smooth(obj, angle=smooth)
        if at is not None:
            place(obj, at)
        self.parts.append(assign(obj, swatch))
        return obj

    def paint_by(self, obj: bpy.types.Object, choose: Callable[[Vector, Vector], Swatch], *, smooth: float = 35.0) -> bpy.types.Object:
        """Keep a part painted face by face: ``choose(centre, normal)``.

        For one continuous skin in several colours. Splitting it into an
        object per colour would put a seam at every colour change.
        """
        obj.name = f"{self.prefix}_{obj.name}"
        slots: dict[str, int] = {}
        obj.data.materials.clear()
        for face in obj.data.polygons:
            swatch = choose(face.center, face.normal)
            if swatch.name not in slots:
                slots[swatch.name] = len(slots)
                obj.data.materials.append(material_for(swatch))
            face.material_index = slots[swatch.name]
        self.parts.append(meshbuild.shade_smooth(obj, angle=smooth))
        return obj

    def both(self, obj: bpy.types.Object, swatch: Swatch, **finish) -> None:
        """Keep a port-side part and its starboard mirror image."""
        port = self.add(obj, swatch, **finish)
        self.parts.append(meshbuild.mirror_x(port, f"{port.name}_r"))
        meshbuild.shade_smooth(self.parts[-1], angle=finish.get("smooth") or 35.0)

    def box(self, name: str, size: Vec3, center: Vec3, swatch: Swatch, *, bevel: float = 0.006, **finish) -> None:
        self.add(meshbuild.box(name, size, center), swatch, bevel=bevel, **finish)

    def bar(self, name: str, points: Sequence[Vec3], radius: float, swatch: Swatch, *, segments: int = 6, at: Matrix | None = None) -> None:
        """A bent bar: a handle, a guard, a cable."""
        self.add(tube(name, points, radius, segments=segments), swatch, at=at, smooth=60.0)

    def bolts(self, name: str, matrices: Iterable[Matrix], swatch: Swatch, *, radius: float = 0.016, height: float = 0.014) -> None:
        """Hexagonal bolt heads, one at each seat."""
        head = lathe("bolt", [(radius, 0.0), (radius, height * 0.7), (radius * 0.75, height)], segments=6)
        self.add(repeat(head, matrices, name), swatch, smooth=None)

    def weld(self, name: str, points: Sequence[Vec3], swatch: Swatch, *, radius: float = 0.011) -> None:
        """A weld bead laid along a seam."""
        self.add(tube(name, points, radius, segments=5), swatch, smooth=70.0)
