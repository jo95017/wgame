"""Rigid groups within a vehicle, and how they become a glTF node hierarchy.

A vehicle is not always one rigid body. A tank's turret traverses, and
everything bolted to it — the gun, the cupola, the Firefly's counterweight —
has to travel with it. That cannot be expressed in a single joined mesh, so a
vehicle is described as a handful of named :class:`Group` objects instead,
each of which becomes one node in the exported file.

The count is deliberately tiny. Bevy spawns an entity per glTF node, and a
wargame may have hundreds of vehicles on screen, so this is two nodes for a
tank and one for everything else — not a joint for every hatch.

**Pivots are baked out of the geometry and into the node.** A group declares
the point it rotates about; the build subtracts that point from the group's
vertices and puts it back as the node's translation. The engine then gets a
turret whose local origin is its own ring, so ``rotate_z`` traverses it
correctly, with no per-vehicle offset to look up.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import bpy

Vec3 = tuple[float, float, float]

# The name every vehicle's root group uses. Vehicles with nothing that moves
# have exactly this one group.
ROOT = "hull"


@dataclass
class Group:
    """One rigid part of a vehicle, destined to become one glTF node.

    Attributes:
        name: the node's name within the vehicle, such as ``hull`` or
            ``turret``. Becomes ``<vehicle>_<name>`` in the exported file.
        parts: the painted objects making it up, joined into one mesh.
        pivot: the point this group rotates about, in build-frame
            coordinates. Baked out of the vertices and into the node.
        parent: the name of the group this one hangs from, or ``None`` for
            the root.
    """

    name: str
    parts: list[bpy.types.Object] = field(default_factory=list)
    pivot: Vec3 = (0.0, 0.0, 0.0)
    parent: str | None = None

    def is_root(self) -> bool:
        return self.parent is None


def single(parts: list[bpy.types.Object]) -> list[Group]:
    """Wrap a flat list of parts as one rigid group.

    For every vehicle with nothing that moves, which is most of them.
    """
    return [Group(ROOT, parts)]


def validate(groups: list[Group], vehicle: str) -> None:
    """Check a vehicle's groups form a sane tree before anything is built.

    Raises:
        ValueError: on an empty group list, duplicate names, a missing or
            self-referential parent, more than one root, or a group with no
            geometry. Every one of these produces a confusing export rather
            than an obvious error if it is allowed through.
    """
    if not groups:
        raise ValueError(f"{vehicle}: build() returned no groups")

    names = [group.name for group in groups]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise ValueError(f"{vehicle}: duplicate group name(s): {', '.join(sorted(duplicates))}")

    roots = [group.name for group in groups if group.is_root()]
    if len(roots) != 1:
        raise ValueError(
            f"{vehicle}: expected exactly one root group, found {len(roots)}: {roots}"
        )

    known = set(names)
    for group in groups:
        if not group.parts:
            raise ValueError(f"{vehicle}: group {group.name!r} has no geometry")
        if group.parent is None:
            continue
        if group.parent == group.name:
            raise ValueError(f"{vehicle}: group {group.name!r} is its own parent")
        if group.parent not in known:
            raise ValueError(
                f"{vehicle}: group {group.name!r} names an unknown parent "
                f"{group.parent!r}; known groups are {', '.join(sorted(known))}"
            )
