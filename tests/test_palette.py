"""The colour system's rules, asserted rather than left as intentions.

The palette module's docstring makes three claims about how the colours
behave. Claims in a docstring drift; these tests are what stop that. The
faction separation rule in particular is the kind of thing that gets quietly
broken by one well-meant "that green looks a bit dark" adjustment.
"""

from __future__ import annotations

import pytest

from wgame_assets.core import palette


def test_srgb_to_linear_matches_the_specification_at_known_points():
    """The exact piecewise transfer function, not the 2.2 power approximation."""
    assert palette.srgb_to_linear(0.0) == pytest.approx(0.0)
    assert palette.srgb_to_linear(1.0) == pytest.approx(1.0)
    # Mid grey. The power approximation gives 0.2176 here and is visibly wrong.
    assert palette.srgb_to_linear(0.5) == pytest.approx(0.2140, abs=1e-4)
    # Inside the linear segment, where the approximation is worst.
    assert palette.srgb_to_linear(0.04) == pytest.approx(0.04 / 12.92, abs=1e-9)


def test_hex_conversion_round_trips_a_known_colour():
    red, green, blue, alpha = palette.hex_to_linear_rgba("#808080")
    assert alpha == 1.0
    assert red == green == blue
    assert red == pytest.approx(palette.srgb_to_linear(128 / 255.0))


@pytest.mark.parametrize("bad", ["#fff", "not a colour", "#12345", "#gggggg", ""])
def test_hex_conversion_rejects_malformed_input(bad: str):
    """Bad colour data must fail loudly at import, not render as silent grey."""
    with pytest.raises(ValueError):
        palette.hex_to_linear_rgba(bad)


def test_allied_armour_sits_below_the_terrain_and_german_above_it():
    """The core faction separation rule.

    Allied vehicles are darker than the ground and German vehicles lighter,
    so the two factions diverge from the terrain in opposite directions and
    therefore maximally from each other. This is the single decision the
    whole palette rests on.
    """
    terrain = palette.TERRAIN_REFERENCE_LUMINANCE
    for swatch in palette.ALLIED_SWATCHES:
        assert swatch.luminance() < terrain, (
            f"{swatch.name} at {swatch.luminance():.4f} is not darker than the "
            f"terrain reference {terrain:.4f}; Allied armour must read as a dark object"
        )
    for swatch in palette.GERMAN_SWATCHES:
        assert swatch.luminance() > terrain, (
            f"{swatch.name} at {swatch.luminance():.4f} is not lighter than the "
            f"terrain reference {terrain:.4f}; German armour must read as a light object"
        )


def test_factions_are_separated_by_a_usable_margin():
    """Opposite sides of the terrain is not enough; the gap must be visible."""
    allied = max(swatch.luminance() for swatch in palette.ALLIED_SWATCHES)
    german = min(swatch.luminance() for swatch in palette.GERMAN_SWATCHES)
    assert german > allied * 2.0, (
        f"the lightest Allied swatch is {allied:.4f} and the darkest German one "
        f"{german:.4f}; they need to differ by more than a factor of two to be "
        "told apart at 32 px"
    )


def test_the_turret_step_is_visible_without_breaking_the_faction_rule():
    """The turret must separate from the hull and still read as Allied."""
    hull = palette.BRITISH_OLIVE.luminance()
    turret = palette.BRITISH_OLIVE_TURRET.luminance()
    assert turret > hull * 1.2, "the turret value step is too small to read at distance"
    assert turret < palette.TERRAIN_REFERENCE_LUMINANCE, (
        "the turret has been lightened past the terrain and the tank now reads "
        "as a light object with a dark hull"
    )


def test_nothing_is_pure_black_or_pure_white():
    """Clipped extremes destroy the shading that makes an object read as solid."""
    for swatch in palette.ALL_SWATCHES:
        luminance = swatch.luminance()
        assert luminance > 0.004, f"{swatch.name} is effectively pure black"
        assert luminance < 0.86, f"{swatch.name} is effectively pure white"


def test_every_swatch_has_a_unique_name():
    """Materials are cached by name, so a duplicate would silently win."""
    names = [swatch.name for swatch in palette.ALL_SWATCHES]
    assert len(names) == len(set(names)), f"duplicate swatch names: {names}"


def test_physically_sensible_material_parameters():
    for swatch in palette.ALL_SWATCHES:
        assert 0.0 <= swatch.roughness <= 1.0, f"{swatch.name} roughness out of range"
        assert 0.0 <= swatch.metallic <= 1.0, f"{swatch.name} metallic out of range"
