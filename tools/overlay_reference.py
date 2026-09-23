"""Overlay a built model on a reference drawing, at the drawing's own scale.

Measuring a drawing by eye gets individual heights right, but it will not
show a whole component sitting in the wrong place. Laying the model's
silhouette over the drawing shows it at once. That is how the Typhoon's wing
and tailplane were each found about 0.8 m too far aft, after a round of
careful measuring had missed both.

The model is rendered by Blender with an orthographic camera at exactly the
drawing's scale, as a flat translucent silhouette, then composited onto the
drawing with Pillow:

    .venv/bin/python tools/overlay_reference.py typhoon side \\
        reference/typhoon.png --px-per-m 198 --anchor 152,1087 --level 12

Views, as rendered before any ``--nose`` turn:

- ``side`` looks at the vehicle's port side, nose to the left.
- ``top`` looks down, nose to the left, port side at the bottom.
- ``front`` looks at the front, port side on the right.

``--anchor`` is the reference pixel for one point of the silhouette: for
``side`` the nose end at the lowest point (the ground, for a vehicle), for
``top`` the nose on the centre line, and for ``front`` the centre line at the
lowest point. Anchor on a feature you trust, such as
the ground line and the front of the hull, not on the part being checked.

Reference drawings are kept out of the repository (see ``.gitignore``), so
the paths passed here are local.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GLTF_DIR = PROJECT_ROOT / "assets" / "gltf"
sys.path.insert(0, str(PROJECT_ROOT / "assets" / "src"))

from wgame_assets import registry

VIEWS = ("side", "top", "front")
NOSE_TURNS = {"left": 0, "up": -90, "right": 180, "down": 90}

# Renders one flat silhouette with an orthographic camera. The camera is
# framed on the model's bounding box, so the tool never has to know where the
# model sits in the build frame, only its scale.
#
# Build frame: forward is -Y, up is +Z, and Blender is right-handed, so the
# vehicle's port side is +X. A camera on +X looking back toward -X therefore
# sees the port side with the nose to its left.
_RENDER_SCRIPT = """
import bpy, math
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={glb!r})

points = [o.matrix_world @ Vector(c) for o in bpy.context.scene.objects
          if o.type == 'MESH' for c in o.bound_box]
low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
centre = (low + high) / 2
size = high - low

scene = bpy.context.scene
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type = 'ORTHO'

view = {view!r}
margin = 0.2
if view == 'side':
    across, down = size.y, size.z
    camera.location = (centre.x + 50, centre.y, centre.z)
    camera.rotation_euler = (math.pi / 2, 0, math.pi / 2)
elif view == 'top':
    across, down = size.y, size.x
    camera.location = (centre.x, centre.y, centre.z + 50)
    camera.rotation_euler = (0, 0, math.pi / 2)
else:
    across, down = size.x, size.z
    camera.location = (centre.x, centre.y - 50, centre.z)
    camera.rotation_euler = (math.pi / 2, 0, 0)

span_x, span_y = across + margin, down + margin
camera.data.ortho_scale = max(span_x, span_y)
camera.data.clip_end = 200
scene.render.resolution_x = round(span_x * {px_per_m})
scene.render.resolution_y = round(span_y * {px_per_m})
camera.data.sensor_fit = 'HORIZONTAL' if span_x >= span_y else 'VERTICAL'

scene.render.engine = 'BLENDER_WORKBENCH'
if {shaded!r}:
    # The glTF importer sets each material's node Base Color but not the
    # viewport colour the Workbench engine draws, which stays grey.
    for material in bpy.data.materials:
        if material.node_tree:
            for node in material.node_tree.nodes:
                if node.type == 'BSDF_PRINCIPLED':
                    material.diffuse_color = node.inputs['Base Color'].default_value
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
else:
    scene.display.shading.light = 'FLAT'
    scene.display.shading.color_type = 'SINGLE'
    scene.display.shading.single_color = (0.05, 0.55, 0.1)
scene.render.film_transparent = True
scene.render.filepath = {out!r}
bpy.ops.render.render(write_still=True)
"""


def _pixel_pair(text: str) -> tuple[int, int]:
    """Parse ``"x,y"`` into two integers, for argparse."""
    try:
        x, y = (int(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected two integers as x,y, got {text!r}") from None
    return x, y


def render_silhouette(
    key: str, view: str, px_per_m: float, out: Path, *, shaded: bool = False
) -> Image.Image:
    """Render one vehicle's silhouette at ``px_per_m`` and return it as RGBA.

    ``shaded`` renders with studio lighting in each material's colour rather
    than as a flat silhouette, so edges inside the outline show too.

    Raises:
        SystemExit: if Blender is missing, the model is unbuilt, or the render
            produced nothing.
    """
    blender = shutil.which("blender")
    if blender is None:
        raise SystemExit("blender is not on PATH; cannot render the model")

    glb = GLTF_DIR / f"{registry.get(key).key}.glb"
    if not glb.exists():
        raise SystemExit(f"{glb} does not exist. Build it first.")

    script = _RENDER_SCRIPT.format(
        glb=str(glb), view=view, px_per_m=px_per_m, out=str(out), shaded=shaded
    )
    result = subprocess.run(
        [blender, "-b", "--python-expr", script], capture_output=True, text=True, check=False
    )
    if result.returncode != 0 or not out.exists():
        raise SystemExit(f"Blender failed to render {key}:\n{result.stdout[-2000:]}{result.stderr[-2000:]}")
    return Image.open(out).convert("RGBA")


def place(silhouette: Image.Image, view: str, nose: str, anchor: tuple[int, int]) -> tuple[int, int]:
    """Where to paste ``silhouette`` so its anchor point lands on ``anchor``.

    ``side`` anchors the nose end at the lowest point, ``top`` the nose on the
    centre line, and ``front`` the centre line at the lowest point.
    """
    box = silhouette.getchannel("A").getbbox()
    if box is None:
        raise SystemExit("the render is empty: nothing to overlay")
    left, top, right, bottom = box
    mid_x, mid_y = (left + right) // 2, (top + bottom) // 2
    if view == "front":
        point = (mid_x, bottom)
    elif view == "side":
        point = (right if nose == "right" else left, bottom)
    else:
        point = {"left": (left, mid_y), "right": (right, mid_y), "up": (mid_x, top), "down": (mid_x, bottom)}[nose]
    return anchor[0] - point[0], anchor[1] - point[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("vehicle", choices=registry.KEYS)
    parser.add_argument("view", choices=VIEWS)
    parser.add_argument("reference", type=Path, help="the drawing, as any raster Pillow reads")
    parser.add_argument("--px-per-m", type=float, required=True, help="the drawing's scale")
    parser.add_argument("--anchor", type=_pixel_pair, required=True, help="reference pixel x,y; see above")
    parser.add_argument(
        "--nose", choices=tuple(NOSE_TURNS), default="left",
        help="which way the nose points in the drawing (default: left)",
    )
    parser.add_argument(
        "--mirror", action="store_true",
        help="flip the model left-right, for a drawing of the other side",
    )
    parser.add_argument(
        "--level", type=float, default=0.0,
        help="rotate the drawing counter-clockwise by this many degrees first, "
        "to level a view drawn tail-down; the anchor is read on the levelled image",
    )
    parser.add_argument(
        "--shaded", action="store_true",
        help="render lit and in material colours instead of a flat silhouette. "
        "A silhouette only tests the outline; an edge hidden inside it, such as "
        "the bottom of a skirt in front of the wheels, needs this",
    )
    parser.add_argument("--crop", type=str, default=None, help="left,top,right,bottom of the output")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if not args.reference.is_file():
        raise SystemExit(f"{args.reference} is not a file")
    if args.px_per_m <= 0:
        raise SystemExit("--px-per-m must be positive")

    drawing = Image.open(args.reference).convert("RGBA")
    if args.level:
        drawing = drawing.rotate(args.level, resample=Image.BICUBIC, expand=True, fillcolor="white")

    with tempfile.TemporaryDirectory() as scratch:
        silhouette = render_silhouette(
            args.vehicle, args.view, args.px_per_m, Path(scratch) / "model.png", shaded=args.shaded
        )

    turn = NOSE_TURNS[args.nose]
    if turn:
        silhouette = silhouette.rotate(turn, expand=True)
    if args.mirror:
        silhouette = ImageOps.mirror(silhouette)
    opacity = 150 if args.shaded else 90
    silhouette.putalpha(silhouette.getchannel("A").point(lambda alpha: opacity if alpha else 0))

    drawing.alpha_composite(silhouette, place(silhouette, args.view, args.nose, args.anchor))
    if args.crop:
        drawing = drawing.crop(tuple(int(value) for value in args.crop.split(",")))

    drawing.convert("RGB").save(args.out)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
