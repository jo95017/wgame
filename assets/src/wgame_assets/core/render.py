"""Camera rigs and rendering, for both the sprite atlases and the previews.

Two rigs live here.

The **sprite rig** renders each vehicle from a fixed orthographic camera while
the *model* rotates through sixteen compass headings. Rotating the model
rather than orbiting the camera is the detail that makes a set of sprites
look like one scene: the sun stays fixed in the world, so a vehicle facing
into the light is lit differently from one facing away, exactly as it would
be in the engine. Orbiting the camera instead would carry the sun round with
the view and light every heading identically, which reads as flat and subtly
wrong the moment two vehicles on different headings sit side by side.

The projection is orthographic because a perspective sprite is only correct
at the one screen position it was rendered for. An orthographic sprite tiles
anywhere on the map.

The **preview rig** is for human inspection: a three-quarter view for judging
the model, and a downsampled strip for judging what actually survives at the
sizes the game draws at. The second one is the more useful of the two, and it
is the reason the previews exist at all.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import bpy
from mathutils import Vector

# The game camera's elevation above the horizon. High enough to be the
# "high level 3D view" the brief asked for, shallow enough that vehicles
# still present a recognisable side as well as a roof; at true top-down
# every tracked vehicle becomes the same rectangle.
DEFAULT_PITCH_DEGREES = 50.0

# Sixteen headings, 22.5 degrees apart. Eight is visibly steppy when a
# vehicle turns; thirty-two doubles the atlas for a difference nobody sees.
DEFAULT_HEADINGS = 16

# Rendered cell size. Four times the upper end of the supported display size,
# so downsampling does the antialiasing and the sprite stays clean if the
# camera is later allowed closer than planned.
DEFAULT_CELL = 256


@dataclass(frozen=True)
class CameraRig:
    """A placed camera plus the framing numbers the engine needs."""

    camera: bpy.types.Object
    pitch_degrees: float
    ortho_scale: float

    def metres_per_pixel(self, cell_pixels: int) -> float:
        return self.ortho_scale / cell_pixels


def _look_at(camera: bpy.types.Object, target: Vector) -> None:
    """Aim a camera at a point, with its up vector as close to world up as possible.

    Done by direct quaternion construction rather than a Track To constraint.
    A constraint is only evaluated on a dependency graph update, and in
    background mode it is easy to render a frame before that has happened,
    which produces a handful of correctly framed images and a few pointing at
    nothing with no obvious reason why.
    """
    direction = target - camera.location
    if direction.length_squared < 1e-12:
        raise ValueError("camera is at its own target; cannot derive an orientation")
    # A Blender camera looks along its local -Z with +Y up.
    camera.rotation_mode = "QUATERNION"
    camera.rotation_quaternion = (-direction).to_track_quat("Z", "Y")


def place_orthographic(
    name: str,
    *,
    pitch_degrees: float,
    yaw_degrees: float = 0.0,
    target: tuple[float, float, float] = (0.0, 0.0, 0.0),
    distance: float = 40.0,
    ortho_scale: float = 10.0,
) -> CameraRig:
    """Create an orthographic camera looking down at ``target``.

    Args:
        pitch_degrees: elevation above the horizon. 90 is straight down.
        yaw_degrees: compass bearing of the camera around the target.
        distance: how far back along the view direction. Orthographic
            projection makes this cosmetic, but it must clear the model's
            bounding sphere or the near clip plane will slice through it.
    """
    data = bpy.data.cameras.new(name)
    data.type = "ORTHO"
    data.ortho_scale = ortho_scale
    # Generous clipping: orthographic, so this costs no depth precision.
    data.clip_start = 0.1
    data.clip_end = distance * 3.0

    camera = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(camera)

    pitch = math.radians(pitch_degrees)
    yaw = math.radians(yaw_degrees)
    focus = Vector(target)
    camera.location = focus + Vector(
        (
            math.sin(yaw) * math.cos(pitch) * distance,
            -math.cos(yaw) * math.cos(pitch) * distance,
            math.sin(pitch) * distance,
        )
    )
    _look_at(camera, focus)

    bpy.context.scene.camera = camera
    return CameraRig(camera=camera, pitch_degrees=pitch_degrees, ortho_scale=ortho_scale)


def _assembly_corners(obj: bpy.types.Object) -> list[Vector]:
    """World-space bounding box corners of an object and all its children.

    A vehicle with a traversing turret is a small node hierarchy, and the
    turret's own bounding box is stored relative to its turret ring. Framing
    on the root object alone would leave the turret and gun out of the shot,
    which for a Firefly means cropping the longest thing about it.
    """
    members = [obj]
    index = 0
    while index < len(members):
        members.extend(members[index].children)
        index += 1

    return [
        member.matrix_world @ Vector(corner)
        for member in members
        for corner in member.bound_box
    ]


def fit_ortho_scale(
    obj: bpy.types.Object,
    rig: CameraRig,
    *,
    headings: int,
    margin: float = 1.10,
) -> float:
    """The orthographic width that contains the model at every heading.

    Computed by projecting the model's eight bounding box corners into camera
    space once per heading and taking the largest extent found, rather than
    by estimating from the vehicle's length. Estimating gets the Typhoon
    wrong, whose widest presentation is across the wings at some headings and
    along the fuselage at others, and gets any gun-forward tank wrong at the
    diagonals where the barrel sweeps furthest from the origin.

    The rig's ``ortho_scale`` is updated in place and also returned.
    """
    corners = _assembly_corners(obj)
    view = rig.camera.matrix_world.inverted()

    widest = 0.0
    for index in range(headings):
        angle = 2.0 * math.pi * index / headings
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        for corner in corners:
            spun = Vector((
                corner.x * cos_a - corner.y * sin_a,
                corner.x * sin_a + corner.y * cos_a,
                corner.z,
            ))
            in_view = view @ spun
            widest = max(widest, abs(in_view.x) * 2.0, abs(in_view.y) * 2.0)

    scale = widest * margin
    rig.camera.data.ortho_scale = scale
    return scale


def render_frame(path: Path) -> Path:
    """Render the current scene to ``path``, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    if not path.exists():
        raise RuntimeError(f"render reported success but {path} was not written")
    return path


def render_headings(
    obj: bpy.types.Object,
    out_dir: Path,
    *,
    headings: int = DEFAULT_HEADINGS,
    stem: str = "frame",
) -> list[Path]:
    """Render one frame per compass heading, rotating the model between them.

    The model's rotation is restored to zero afterwards, so a caller can
    render sprites and then still export or inspect the asset in its
    canonical pose.
    """
    original = tuple(obj.rotation_euler)
    paths: list[Path] = []
    try:
        for index in range(headings):
            obj.rotation_euler = (0.0, 0.0, 2.0 * math.pi * index / headings)
            bpy.context.view_layer.update()
            paths.append(render_frame(out_dir / f"{stem}_{index:02d}.png"))
    finally:
        obj.rotation_euler = original
        bpy.context.view_layer.update()
    return paths
