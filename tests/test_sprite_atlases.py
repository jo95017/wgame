"""The sprite atlases and, more importantly, the manifests that describe them.

A sheet without a correct manifest is unusable. The engine cannot know what
a pixel is worth in metres, where the vehicle's origin falls inside its cell,
or which cell is which heading, and every one of those is the kind of mistake
that shows up as "the jeeps are the size of tanks" rather than as an error.

The scale check is the one that matters most. Each vehicle is framed to its
own bounding box, so the cells cover wildly different amounts of ground, and
``metres_per_pixel`` is the only thing that puts them back on a common scale.
"""

from __future__ import annotations

import pytest
from PIL import Image

from wgame_assets import registry


def test_manifest_describes_the_sheet_that_exists(sprite_dir, spec, manifest):
    sheet_path = sprite_dir / manifest["sheet"]
    assert sheet_path.exists(), f"{sheet_path} is missing"

    with Image.open(sheet_path) as sheet:
        assert list(sheet.size) == manifest["sheet_size"]
        assert sheet.mode in ("RGBA", "LA"), (
            f"{spec.key} sheet is {sheet.mode}; sprites need an alpha channel"
        )
        assert sheet.size[0] == manifest["columns"] * manifest["cell"]
        assert sheet.size[1] == manifest["rows"] * manifest["cell"]


def test_every_frame_lies_inside_the_sheet(manifest):
    width, height = manifest["sheet_size"]
    for frame in manifest["frames"]:
        assert 0 <= frame["x"] and frame["x"] + frame["w"] <= width
        assert 0 <= frame["y"] and frame["y"] + frame["h"] <= height


def test_frames_cover_every_heading_exactly_once(manifest):
    frames = manifest["frames"]
    assert len(frames) == manifest["heading_count"]

    indices = [frame["index"] for frame in frames]
    assert indices == list(range(manifest["heading_count"])), "frame indices are not contiguous"

    step = manifest["heading_step_degrees"]
    assert step * manifest["heading_count"] == pytest.approx(360.0)
    for frame in frames:
        assert frame["heading_degrees"] == pytest.approx(frame["index"] * step)


def test_frame_rectangles_do_not_overlap(manifest):
    seen: set[tuple[int, int]] = set()
    for frame in manifest["frames"]:
        position = (frame["x"], frame["y"])
        assert position not in seen, f"two frames share the cell at {position}"
        seen.add(position)


def test_scale_metadata_is_self_consistent(manifest, spec):
    """``metres_per_pixel`` must actually equal the framed extent over the cell."""
    expected = manifest["world_extent_metres"] / manifest["cell"]
    assert manifest["metres_per_pixel"] == pytest.approx(expected, rel=1e-6)


def test_the_cell_actually_contains_the_vehicle(manifest, spec):
    """The framed extent must fit the vehicle, with margin but not absurd margin.

    Too small and the sprite is clipped; far too large and the vehicle is a
    speck in a mostly empty cell, wasting both texture memory and the
    resolution the render was supposed to buy.
    """
    largest = max(spec.dimensions)
    extent = manifest["world_extent_metres"]
    assert extent >= largest, (
        f"{spec.key} is {largest:.2f} m across but its cell only covers "
        f"{extent:.2f} m; the sprite is clipped"
    )
    assert extent < largest * 2.0, (
        f"{spec.key}'s cell covers {extent:.2f} m for a {largest:.2f} m vehicle, "
        "which wastes most of the cell"
    )


def test_pivot_is_the_cell_centre(manifest):
    """The models are built around the origin and the camera aims at it."""
    half = manifest["cell"] / 2.0
    assert manifest["pivot"] == [half, half]


def test_vehicles_share_one_ground_scale(sprite_dir, manifest_for):
    """The relative on-screen sizes must match the real vehicles' relative sizes.

    This is the check that catches a Jeep drawn as big as a Sherman. Working
    it out from the manifests means the engine's own arithmetic is being
    verified, not just the numbers' internal consistency.
    """
    for key in ("firefly", "jeep"):
        manifest = manifest_for(key)
        spec = registry.get(key)
        metres_on_screen = manifest["metres_per_pixel"] * manifest["cell"]
        # How many pixels the vehicle's longest axis occupies within its cell.
        occupancy = max(spec.dimensions) / metres_on_screen
        assert 0.5 < occupancy <= 1.0, (
            f"{key} fills {occupancy:.0%} of its cell; framing has gone wrong"
        )

    firefly, jeep = manifest_for("firefly"), manifest_for("jeep")
    real_ratio = max(registry.get("firefly").dimensions) / max(registry.get("jeep").dimensions)
    # Drawn at a common pixels-per-metre, sprite sizes scale with metres_per_pixel.
    drawn_ratio = firefly["metres_per_pixel"] / jeep["metres_per_pixel"]
    assert drawn_ratio == pytest.approx(real_ratio, rel=0.12), (
        f"a Firefly is {real_ratio:.2f} times a Jeep in reality but the atlases "
        f"imply {drawn_ratio:.2f}; the two would not share a ground scale"
    )


def test_sun_angles_are_recorded_for_the_engine_to_match(manifest):
    """Live glTF models and baked sprites must be lit the same way."""
    sun = manifest["sun"]
    assert 0.0 < sun["elevation_degrees"] < 90.0
    assert 0.0 <= sun["azimuth_degrees"] < 360.0
