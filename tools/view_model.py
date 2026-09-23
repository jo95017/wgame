"""Open a built ``.glb`` in Blender's GUI, to inspect the model itself.

The preview renders answer "what does this look like from the angles the game
uses". They cannot answer "is that panel actually attached", "is anything
floating", or "what is going on round the back", and those are exactly the
questions that produced the last two rounds of corrections. For those you
need to orbit the real geometry.

Blender is already a dependency of the build, so it is also the viewer: no
extra tool, and what you see is what the exporter actually wrote, read back
from the shipped file rather than rebuilt from source.

    .venv/bin/python tools/view_model.py firefly
    .venv/bin/python tools/view_model.py --all

Other options, for reference:

- **macOS Quick Look** does not preview ``.glb``. Quick Look handles USDZ,
  not glTF, so selecting one in Finder and pressing space shows nothing
  useful.
- **VS Code** has glTF viewer extensions, which are convenient if you are
  already in the editor.
- **Online viewers** such as the Khronos sample viewer or Babylon sandbox
  work well, but mean uploading the assets somewhere, which is a poor habit
  to get into even for a model of a tank.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GLTF_DIR = PROJECT_ROOT / "assets" / "gltf"
sys.path.insert(0, str(PROJECT_ROOT / "assets" / "src"))

from wgame_assets import registry  # noqa: E402

# Imports the file into an empty scene and frames it. Kept as an expression
# rather than a script file so the viewer stays a single self-contained tool.
_VIEW_SCRIPT = """
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
for path in {paths!r}:
    bpy.ops.import_scene.gltf(filepath=path)

bpy.ops.object.select_all(action='SELECT')
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        for region in area.regions:
            if region.type == 'WINDOW':
                with bpy.context.temp_override(area=area, region=region):
                    bpy.ops.view3d.view_selected()
                    area.spaces[0].shading.type = 'MATERIAL'
        break
bpy.ops.object.select_all(action='DESELECT')
"""


def resolve_paths(keys: list[str]) -> list[Path]:
    """Map vehicle keys to built ``.glb`` paths.

    Raises:
        SystemExit: if a vehicle is unknown, or built nothing yet. Both are
            far more useful reported here than as an empty Blender scene.
    """
    paths: list[Path] = []
    for key in keys:
        try:
            spec = registry.get(key)
        except KeyError as exc:
            raise SystemExit(str(exc)) from None

        path = GLTF_DIR / f"{spec.key}.glb"
        if not path.exists():
            raise SystemExit(
                f"{path} does not exist. Build it first:\n"
                f"  blender -b -P assets/src/build.py -- --vehicles {spec.key} --stages gltf"
            )
        paths.append(path)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vehicles", nargs="*", help=f"one or more of: {', '.join(registry.KEYS)}")
    parser.add_argument("--all", action="store_true", help="open every built vehicle at once")
    args = parser.parse_args()

    blender = shutil.which("blender")
    if blender is None:
        raise SystemExit("blender is not on PATH; cannot open a viewer")

    keys = list(registry.KEYS) if args.all else args.vehicles
    if not keys:
        parser.print_help()
        return 2

    paths = resolve_paths(keys)
    script = _VIEW_SCRIPT.format(paths=[str(path) for path in paths])

    print(f"opening {', '.join(path.name for path in paths)} in Blender")
    # Not captured: this is an interactive window, and its lifetime is the
    # user's, not ours.
    return subprocess.call([blender, "--python-expr", script])


if __name__ == "__main__":
    raise SystemExit(main())
