"""Compose the distance renders into one magnified sheet you can actually judge.

The preview stage renders each vehicle at the pixel sizes the game will draw
it at. Those files are, correctly, tiny, and a tiny file is impossible to
assess on a modern display: the viewer scales it with a smooth filter and you
end up judging the scaler rather than the asset.

This tool magnifies each one with **nearest neighbour** so every rendered
pixel becomes a visible block, composites them side by side over a terrain
coloured background, and writes one sheet. That is the artefact to look at
when deciding whether a vehicle reads at distance, because it shows the
actual pixels a player gets.

The background matters as much as the magnification. A sprite judged against
white or against a checkerboard looks completely different from the same
sprite against Normandy pasture, and pasture is what it has to work against.

Run it from the project virtual environment:

    .venv/bin/python tools/legibility_sheet.py --vehicles firefly
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PREVIEW_DIR = PROJECT_ROOT / "assets" / "previews"
sys.path.insert(0, str(PROJECT_ROOT / "assets" / "src"))

from wgame_assets import registry  # noqa: E402
from wgame_assets.core import palette  # noqa: E402

MAGNIFICATION = 6
GUTTER = 18
LABEL_HEIGHT = 20


def _terrain_tile(width: int, height: int, seed: int = 0) -> Image.Image:
    """A two tone background in the terrain colours the palette is tuned against.

    Deliberately not a flat fill. A vehicle can read perfectly well against
    uniform green and then disappear where grass meets earth, and that
    boundary is where the contrast claim needs testing.
    """
    grass = tuple(int(c * 255) for c in _srgb_bytes(palette.TERRAIN_GRASS))
    earth = tuple(int(c * 255) for c in _srgb_bytes(palette.TERRAIN_EARTH))
    tile = Image.new("RGB", (width, height), grass)
    draw = ImageDraw.Draw(tile)
    # A diagonal band of bare earth across the lower half of each cell.
    draw.polygon(
        [(0, height), (width, height), (width, int(height * 0.45)), (0, int(height * 0.72))],
        fill=earth,
    )
    del seed
    return tile


def _srgb_bytes(value: str) -> tuple[float, float, float]:
    """Hex to 0..1 sRGB, without the linearisation the render pipeline needs."""
    text = value.lstrip("#")
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def build_sheet(key: str, sizes: list[int], magnification: int) -> Path:
    """Compose one vehicle's distance renders into a magnified sheet.

    Raises:
        FileNotFoundError: if the preview stage has not been run for this
            vehicle, naming the command that produces the missing files.
    """
    source_dir = PREVIEW_DIR / key
    frames: list[tuple[int, Image.Image]] = []
    for size in sizes:
        path = source_dir / f"{key}_at{size:03d}.png"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} is missing. Run: "
                f"blender -b -P assets/src/build.py -- --vehicles {key} --stages previews"
            )
        frames.append((size, Image.open(path).convert("RGBA")))

    cell_width = max(size * magnification for size, _ in frames)
    total_width = sum(size * magnification for size, _ in frames) + GUTTER * (len(frames) + 1)
    total_height = cell_width + GUTTER * 2 + LABEL_HEIGHT

    sheet = Image.new("RGB", (total_width, total_height), (26, 26, 28))
    draw = ImageDraw.Draw(sheet)

    x = GUTTER
    for size, frame in frames:
        scaled = size * magnification
        magnified = frame.resize((scaled, scaled), Image.Resampling.NEAREST)
        y = GUTTER + (cell_width - scaled)  # bottom align, so the sizes compare
        background = _terrain_tile(scaled, scaled)
        background.paste(magnified, (0, 0), magnified)
        sheet.paste(background, (x, y))
        draw.text((x, GUTTER + cell_width + 6), f"{size} px", fill=(210, 210, 200))
        x += scaled + GUTTER

    out_path = source_dir / f"{key}_legibility.png"
    sheet.save(out_path)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vehicles", default="all", help="comma separated, or 'all'")
    parser.add_argument("--sizes", default="32,48,64,96", help="comma separated pixel sizes")
    parser.add_argument("--magnification", type=int, default=MAGNIFICATION)
    args = parser.parse_args()

    keys = registry.KEYS if args.vehicles == "all" else tuple(
        k.strip() for k in args.vehicles.split(",")
    )
    sizes = [int(s) for s in args.sizes.split(",")]

    failures = 0
    for key in keys:
        try:
            path = build_sheet(key, sizes, args.magnification)
            print(f"wrote {path.relative_to(PROJECT_ROOT)}")
        except FileNotFoundError as exc:
            print(f"skipped {key}: {exc}")
            failures += 1
    return 1 if failures == len(keys) else 0


if __name__ == "__main__":
    raise SystemExit(main())
