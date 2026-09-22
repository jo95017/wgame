"""Does the vehicle actually read against terrain at the sizes we ship it at?

Every other test in this suite checks a property of a file. These check the
thing the brief was actually about: that a vehicle can be seen and told apart
at twenty-four to forty-eight pixels against Normandy ground.

The method is the same one a player's eye performs. Take the sprite, scale it
down to the target size with a proper filter, composite it over the terrain
colour, and measure. Assertions are made on linear light, not on the sRGB
byte values, because a difference of thirty counts near black and thirty near
white are wildly different to look at and only the linear numbers reflect
that.

These are deliberately loose. They exist to catch an asset that has become
invisible, not to freeze the art direction: a vehicle that drifts to within a
few percent of the ground it stands on is a bug, and anything above that is a
judgement call belonging to whoever is looking at the previews.
"""

from __future__ import annotations

import pytest
from PIL import Image

from wgame_assets import registry
from wgame_assets.core import palette

# The bottom of the range the brief asked to work at. If an asset reads here,
# it reads everywhere above.
TEST_DISPLAY_SIZE = 32

# A pixel must differ from the ground by at least this much linear light to
# count as visibly part of a vehicle rather than as part of the field.
MINIMUM_CONTRAST = 0.035

# And at least this fraction of a vehicle's pixels must clear that bar. Every
# vehicle currently sits between 88% and 99%, so this is a floor that catches
# a collapse rather than a bar tuned to let the current assets through.
MINIMUM_VISIBLE_FRACTION = 0.75


def _linear(channel: int) -> float:
    return palette.srgb_to_linear(channel / 255.0)


def _luminance(pixel: tuple[int, int, int]) -> float:
    red, green, blue = (_linear(channel) for channel in pixel[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _first_cell(sprite_dir, spec: registry.VehicleSpec, manifest: dict) -> Image.Image:
    """The heading-0 cell, downsampled to the smallest supported display size."""
    sheet_path = sprite_dir / manifest["sheet"]
    if not sheet_path.exists():
        pytest.fail(f"{sheet_path} is missing; run the sprites stage")

    frame = manifest["frames"][0]
    sheet = Image.open(sheet_path).convert("RGBA")
    cell = sheet.crop(
        (frame["x"], frame["y"], frame["x"] + frame["w"], frame["y"] + frame["h"])
    )
    return cell.resize((TEST_DISPLAY_SIZE, TEST_DISPLAY_SIZE), Image.Resampling.LANCZOS)


def _opaque_pixels(cell: Image.Image) -> list[tuple[int, int, int]]:
    """Pixels solid enough to count as the vehicle rather than as its edge."""
    raw = cell.tobytes()
    return [
        (raw[i], raw[i + 1], raw[i + 2])
        for i in range(0, len(raw), 4)
        if raw[i + 3] > 200
    ]


def test_vehicle_still_occupies_pixels_when_shrunk(sprite_dir, spec, manifest):
    """A vehicle that covers almost nothing at 32 px has effectively vanished."""
    cell = _first_cell(sprite_dir, spec, manifest)
    covered = len(_opaque_pixels(cell))
    total = TEST_DISPLAY_SIZE * TEST_DISPLAY_SIZE
    fraction = covered / total
    assert fraction > 0.03, (
        f"{spec.key} covers only {fraction:.1%} of its cell at {TEST_DISPLAY_SIZE} px "
        "and has effectively disappeared"
    )


def test_vehicle_contrasts_with_both_terrain_colours(sprite_dir, spec, manifest):
    """Most of a vehicle's pixels must differ from grass AND from bare earth.

    Checking only one ground colour would pass an asset that is obvious on
    grass and invisible the moment it drives onto a ploughed field.

    The measure is the *fraction of pixels* that clear a contrast threshold,
    not the vehicle's mean luminance. An earlier version of this test used
    the mean and failed the Bedford, the Panzer IV and the Typhoon, all of
    which are plainly visible. The mean is simply the wrong statistic for a
    multi-toned object: the Bedford's pixels run from 0.01 to 0.47 because it
    is a dark cab under a pale canvas tilt, and averaging those together
    lands near the terrain value and calls a highly visible vehicle
    invisible. A vehicle whose tones straddle the background is *more*
    legible than one uniformly slightly off it, and counting pixels captures
    that where averaging inverts it.
    """
    cell = _first_cell(sprite_dir, spec, manifest)
    pixels = _opaque_pixels(cell)
    assert pixels, f"{spec.key} has no solid pixels at {TEST_DISPLAY_SIZE} px"

    luminances = [_luminance(pixel) for pixel in pixels]

    for name, colour in (("grass", palette.TERRAIN_GRASS), ("earth", palette.TERRAIN_EARTH)):
        ground = palette.relative_luminance(colour)
        visible = sum(1 for value in luminances if abs(value - ground) > MINIMUM_CONTRAST)
        fraction = visible / len(luminances)
        assert fraction > MINIMUM_VISIBLE_FRACTION, (
            f"only {fraction:.0%} of {spec.key}'s pixels stand out against {name} "
            f"(luminance {ground:.4f}); below {MINIMUM_VISIBLE_FRACTION:.0%} it has "
            "started to dissolve into the ground"
        )


def test_vehicle_has_internal_tonal_range(sprite_dir, spec, manifest):
    """A vehicle needs light and dark areas of its own, not one flat tone.

    Internal contrast is what makes a shape read as a solid object rather
    than as a coloured blob, and it is what keeps a vehicle visible when it
    happens to cross ground close to its own average value. It is the
    property the mean-based contrast check was accidentally punishing.
    """
    cell = _first_cell(sprite_dir, spec, manifest)
    luminances = sorted(_luminance(pixel) for pixel in _opaque_pixels(cell))
    assert luminances

    low = luminances[int(len(luminances) * 0.1)]
    high = luminances[int(len(luminances) * 0.9)]
    assert high - low > 0.05, (
        f"{spec.key} spans only {high - low:.4f} in luminance between its 10th "
        "and 90th percentile pixels, and is reading as a flat silhouette"
    )


def test_the_two_tanks_are_told_apart_by_value_alone(sprite_dir, manifest_for):
    """The faction rule, measured on shipped pixels rather than on swatches.

    This is the strongest claim the palette makes: that a Firefly and a
    Panzer IV never need to be distinguished by shape, because one is a dark
    object and the other a light one. Testing it on the rendered sprites
    rather than on the palette constants means it survives lighting, shading
    and material changes too.
    """
    means = {}
    for key in ("firefly", "panzer_iv"):
        spec = registry.get(key)
        cell = _first_cell(sprite_dir, spec, manifest_for(key))
        pixels = _opaque_pixels(cell)
        means[key] = sum(_luminance(pixel) for pixel in pixels) / len(pixels)

    terrain = palette.TERRAIN_REFERENCE_LUMINANCE
    assert means["firefly"] < terrain, (
        f"the Firefly averages {means['firefly']:.4f}, not darker than the "
        f"terrain at {terrain:.4f}"
    )
    assert means["panzer_iv"] > terrain, (
        f"the Panzer IV averages {means['panzer_iv']:.4f}, not lighter than the "
        f"terrain at {terrain:.4f}"
    )
    assert means["panzer_iv"] > means["firefly"] * 1.8, (
        "the two tanks are too close in value to be told apart without "
        f"resolving their shapes: {means['firefly']:.4f} against {means['panzer_iv']:.4f}"
    )


def test_typhoon_invasion_stripes_provide_a_bright_mark(sprite_dir, manifest_for):
    """The stripes must survive downscaling, or they were not worth modelling.

    They are the highest contrast feature in the asset set and the whole
    reason the aircraft is identifiable in one frame. If they blur away into
    the surrounding green they have stopped doing their job.
    """
    spec = registry.get("typhoon")
    cell = _first_cell(sprite_dir, spec, manifest_for("typhoon"))
    pixels = _opaque_pixels(cell)
    assert pixels

    luminances = sorted(_luminance(pixel) for pixel in pixels)
    brightest = luminances[int(len(luminances) * 0.95)]
    median = luminances[len(luminances) // 2]
    assert brightest > median * 3.0, (
        f"the Typhoon's brightest pixels ({brightest:.4f}) are not standing out "
        f"from its body ({median:.4f}); the invasion stripes have been lost"
    )
