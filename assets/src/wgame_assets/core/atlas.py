"""Sprite atlas assembly: render the headings, pack a sheet, emit a manifest.

The sheet is only half the deliverable. A sprite sheet without a manifest is
a puzzle, because the engine has no way to know what one pixel is worth in
metres, where the vehicle's origin sits inside its cell, or which cell
corresponds to which heading. All of that is measured here, while the camera
that produced the frames is still in hand, and written out beside the image.

The number that matters most is ``metres_per_pixel``. Every vehicle is framed
to its own bounding box, so a Jeep's cell covers about four metres of ground
and the Typhoon's covers nearly fourteen. Drawing them both at the same pixel
size would put the Jeep and the fighter at the same apparent scale, which is
nonsense. The engine must scale each sprite by its own ``metres_per_pixel``
to put them all on one ground scale, and the manifest is what makes that
possible.

The origin is easy by construction: the camera aims at the world origin and
the vehicles are built with their origin between the tracks at ground level,
so the vehicle's ground point always lands exactly at the centre of its cell.
That is recorded explicitly as ``pivot`` rather than left as folklore.
"""

from __future__ import annotations

import json
import math
import shutil
from collections.abc import Callable
from pathlib import Path

import bpy
import numpy as np

from . import render, scene
from ..registry import VehicleSpec


def _grid_shape(count: int) -> tuple[int, int]:
    """Columns and rows for ``count`` cells, as square as possible."""
    if count < 1:
        raise ValueError(f"an atlas needs at least one frame, got {count}")
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    return columns, rows


def _load_frame(path: Path, cell: int) -> np.ndarray:
    """Read one rendered PNG as an ``(cell, cell, 4)`` float array.

    Raises:
        ValueError: if the frame is not the expected size, which would
            otherwise corrupt the pack with a silently misaligned block.
    """
    image = bpy.data.images.load(str(path))
    try:
        width, height = image.size
        if (width, height) != (cell, cell):
            raise ValueError(f"{path.name} is {width}x{height}, expected {cell}x{cell}")
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        return pixels.reshape(height, width, 4)
    finally:
        bpy.data.images.remove(image)


def _pack_sheet(frames: list[Path], out_path: Path, cell: int) -> tuple[int, int, int, int]:
    """Composite frames into one image. Returns ``(columns, rows, width, height)``.

    Blender stores image rows bottom-up, so the first frame is written into
    the *top* row of the buffer by indexing from the end. Getting this
    backwards produces a sheet that is correct cell by cell and vertically
    mirrored as a whole, which is easy to miss and maddening to debug in the
    engine.
    """
    columns, rows = _grid_shape(len(frames))
    width, height = columns * cell, rows * cell

    buffer = np.zeros((height, width, 4), dtype=np.float32)
    for index, path in enumerate(frames):
        column, row = index % columns, index // columns
        top = height - (row + 1) * cell
        left = column * cell
        buffer[top : top + cell, left : left + cell] = _load_frame(path, cell)

    sheet = bpy.data.images.new(out_path.stem, width=width, height=height, alpha=True)
    try:
        sheet.alpha_mode = "STRAIGHT"
        sheet.pixels.foreach_set(buffer.reshape(-1))
        sheet.file_format = "PNG"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sheet.filepath_raw = str(out_path)
        sheet.save()
    finally:
        bpy.data.images.remove(sheet)

    return columns, rows, width, height


def build_atlas(
    spec: VehicleSpec,
    build_vehicle: Callable[[VehicleSpec], bpy.types.Object],
    out_dir: Path,
    *,
    headings: int = render.DEFAULT_HEADINGS,
    cell: int = render.DEFAULT_CELL,
    pitch: float = render.DEFAULT_PITCH_DEGREES,
    samples: int = 128,
) -> dict:
    """Render, pack and describe one vehicle's sprite atlas.

    Args:
        build_vehicle: callable that constructs the vehicle into the current
            scene. Injected rather than imported so this module does not have
            to know how the build entry point is organised.
        out_dir: where ``<key>.png`` and ``<key>.json`` are written.

    Returns:
        The manifest, which is also written to disk as JSON.
    """
    current = scene.reset()
    obj = build_vehicle(spec)
    scene.apply_light_rig(current)
    scene.configure_cycles(current, samples=samples)
    scene.configure_output(current, cell, cell, transparent=True)

    rig = render.place_orthographic("sprite_cam", pitch_degrees=pitch, yaw_degrees=0.0)
    ortho_scale = render.fit_ortho_scale(obj, rig, headings=headings, margin=1.06)

    work_dir = out_dir / f"_{spec.key}_frames"
    try:
        frames = render.render_headings(obj, work_dir, headings=headings, stem=spec.key)
        columns, rows, width, height = _pack_sheet(frames, out_dir / f"{spec.key}.png", cell)
    finally:
        # The individual frames are an implementation detail of the pack and
        # only invite someone to ship them by mistake.
        shutil.rmtree(work_dir, ignore_errors=True)

    metres_per_pixel = ortho_scale / cell
    manifest = {
        "vehicle": spec.key,
        "display_name": spec.display_name,
        "faction": spec.faction,
        "sheet": f"{spec.key}.png",
        "sheet_size": [width, height],
        "cell": cell,
        "columns": columns,
        "rows": rows,
        "heading_count": headings,
        "heading_step_degrees": 360.0 / headings,
        # One cell covers this many metres across. Multiply by the engine's
        # pixels-per-metre to get the on-screen size that puts this vehicle
        # on the same ground scale as every other.
        "world_extent_metres": round(ortho_scale, 6),
        "metres_per_pixel": round(metres_per_pixel, 8),
        # The vehicle's ground origin, in pixels from the cell's top left.
        # Always the exact centre, because the camera aims at the world
        # origin and the models are built around it.
        "pivot": [cell / 2.0, cell / 2.0],
        "camera": {
            "projection": "orthographic",
            "pitch_degrees": pitch,
            # Verified against the rendered sheet rather than derived: at
            # index 0 the camera sits on the model's nose side, so the
            # vehicle faces the viewer and its nose points toward the BOTTOM
            # of the cell. Successive indices turn it clockwise on screen.
            "note": (
                "Index 0 has the vehicle facing the viewer, nose toward the "
                "bottom edge of the cell. Index n is n * heading_step_degrees "
                "further clockwise as seen on screen."
            ),
        },
        "sun": {
            "elevation_degrees": scene.SUN_ELEVATION_DEGREES,
            "azimuth_degrees": scene.SUN_AZIMUTH_DEGREES,
            "note": (
                "World-fixed during the render, so each heading is lit "
                "differently. Match these angles in the engine's directional "
                "light or live geometry will not sit with the sprites."
            ),
        },
        "frames": [
            {
                "index": index,
                "heading_degrees": round(index * 360.0 / headings, 4),
                "x": (index % columns) * cell,
                "y": (index // columns) * cell,
                "w": cell,
                "h": cell,
            }
            for index in range(headings)
        ],
    }

    manifest_path = out_dir / f"{spec.key}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
