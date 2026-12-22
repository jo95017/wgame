"""The colour system for the wargame vehicle assets.

This module is the art direction expressed as data, and it exists as its own
file because the colour decisions are the single thing most likely to be
revisited once the assets are seen in-engine against real terrain.

The governing constraint is that a vehicle occupies roughly 24-48 pixels on
screen. At that size a viewer does not resolve shapes as shapes; each vehicle
collapses toward its *average* colour against the terrain behind it. Detail
that survives is detail expressed as large areas of contrasting value.

Three rules follow from that, and every swatch below obeys them:

1. **Factions separate from the terrain in opposite directions.**
   Historical paint already does this and we lean into it rather than
   inventing colours. British SCC15 olive is darker and cooler than sunlit
   Normandy grass; German dunkelgelb is lighter and warmer than it. So the
   Allied vehicles are pushed *down* in luminance and *toward blue-green*,
   the German vehicles *up* in luminance and *toward yellow*. Terrain sits
   between them. This produces maximum separation from the background AND
   from each other using one decision, and it never reads as cartoonish,
   because it is an exaggeration of something real.

2. **Saturation is pushed, hue is not invented.** Every swatch is recognisably
   the historical colour, just more of it. Authentic olive drab photographed
   in daylight is almost neutral, and a neutral vehicle on a neutral field is
   invisible. We raise chroma until the vehicle reads, and stop there.

3. **Nothing is pure black or pure white.** Pure black destroys the shading
   that tells the eye an object is solid, and pure white clips to a flat
   blob. Tracks and tyres bottom out near 0.02 linear, markings top out
   around 0.85.

Colours are authored as sRGB hex because that is how they are judged by eye,
and converted to linear for Blender, which expects linear values in a
Principled BSDF Base Color socket. Doing that conversion here, once, keeps
every downstream module from having to remember it.
"""

from __future__ import annotations

from dataclasses import dataclass


def srgb_to_linear(channel: float) -> float:
    """Convert one sRGB channel in 0..1 to linear light.

    This is the exact piecewise sRGB transfer function, not the ``x ** 2.2``
    approximation. The approximation is wrong by several percent in the dark
    end, which is precisely where the track and shadow swatches live.
    """
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(value: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """Convert ``"#rrggbb"`` to a linear RGBA tuple for a Blender socket.

    Raises:
        ValueError: if the string is not a six digit hex colour. Bad colour
            data should fail at import time, not silently render grey.
    """
    text = value.lstrip("#")
    if len(text) != 6:
        raise ValueError(f"expected a six digit hex colour like '#4f6b32', got {value!r}")
    try:
        channels = [int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except ValueError as exc:
        raise ValueError(f"{value!r} is not valid hexadecimal") from exc
    red, green, blue = (srgb_to_linear(c) for c in channels)
    return (red, green, blue, alpha)


def relative_luminance(value: str) -> float:
    """Return the Rec. 709 relative luminance of an sRGB hex colour.

    Exposed because the faction separation rule above is testable: the
    Allied swatches must sit below the terrain reference and the German
    swatches above it. A test asserts exactly that, so the rule cannot
    quietly regress the next time somebody adjusts a colour by eye.
    """
    red, green, blue = hex_to_linear_rgba(value)[:3]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@dataclass(frozen=True)
class Swatch:
    """One surface appearance: a colour plus how light behaves on it.

    Roughness and metallic travel with the colour rather than being set at
    each call site, because "olive drab" is not just a hue. Painted armour is
    matte and dielectric; a gun barrel is worn steel. Keeping them together
    means a part is described by one name.
    """

    name: str
    hex: str
    roughness: float = 0.82
    metallic: float = 0.0

    def base_color(self) -> tuple[float, float, float, float]:
        """The linear RGBA to assign to a Principled BSDF Base Color socket."""
        return hex_to_linear_rgba(self.hex)

    def luminance(self) -> float:
        """Convenience wrapper over :func:`relative_luminance`."""
        return relative_luminance(self.hex)


# --- Terrain reference -------------------------------------------------------
#
# Not used to build anything. These are the colours the vehicles must be
# legible against, recorded so the contrast rules are checkable rather than
# a matter of opinion, and so a future terrain change makes the tests fail
# loudly instead of quietly making every vehicle harder to see.

TERRAIN_GRASS = "#6d7a46"      # sunlit Normandy pasture, high summer
TERRAIN_EARTH = "#8a7658"      # dry tracked-up dirt and chalk
TERRAIN_REFERENCE_LUMINANCE = (
    relative_luminance(TERRAIN_GRASS) + relative_luminance(TERRAIN_EARTH)
) / 2.0


# --- British and Commonwealth ------------------------------------------------
#
# SCC15 Olive Drab, rotated cool and dropped in value. Sits clearly BELOW the
# terrain reference, which is what makes an Allied vehicle read as a dark
# deliberate object on a bright field.

BRITISH_OLIVE = Swatch("british_olive", "#3f5340", roughness=0.86)
# The turret is painted a step lighter than the hull. This is the single
# highest-value readability change in the whole set: with one flat olive over
# everything, a tank at 32-48 px collapses into an undifferentiated wedge and
# stops reading as a *tank*, which is a hull with a turret on it. A value step
# of roughly a third of a stop restores that read at every size, and close up
# it looks like nothing more than a replaced or differently weathered turret,
# which was common enough to be unremarkable.
BRITISH_OLIVE_TURRET = Swatch("british_olive_turret", "#4b6049", roughness=0.84)
BRITISH_OLIVE_DUSTY = Swatch("british_olive_dusty", "#5a6549", roughness=0.92)
BRITISH_OLIVE_DARK = Swatch("british_olive_dark", "#31412f", roughness=0.86)
# The lorry's canvas tilt: a pale khaki-green, distinctly a different green
# from the paint rather than the neutral stone it once was. It stays well
# above the terrain in value (0.33 against 0.18), so the lorry still reads as
# the one light object in the British set; only its hue has moved.
BRITISH_TILT_GREEN = Swatch("british_tilt_green", "#98a070", roughness=0.95)


# --- German ------------------------------------------------------------------
#
# Dunkelgelb RAL 7028, rotated warm and raised in value, sitting clearly ABOVE
# the terrain reference. The camouflage swatches are deliberately held CLOSE
# to the base colour: at 24-48 px a high contrast blotch scheme shatters the
# silhouette into unreadable noise, so the camo exists to be plausible when
# the camera comes in, and to do as little as possible when it is far away.

# Raised from #b09355 on 2026-09-23. Measuring the Panzer IV against its
# drawings set the hull between the tracks and wrapped the turret in skirts,
# and the shadow that brought pulled the rendered tank below the terrain.
# This value gives it about a 6% margin again. Provisional: colour is to be
# revisited as a whole once the shapes settle.
GERMAN_DUNKELGELB = Swatch("german_dunkelgelb", "#bfa05e", roughness=0.86)
GERMAN_DUNKELGELB_DUSTY = Swatch("german_dunkelgelb_dusty", "#bda775", roughness=0.92)
# Road wheels and suspension: dunkelgelb under road dirt. Close enough to the
# hull and the track that the running gear reads as one muddy mass rather
# than a row of bright discs. Provisional, with the rest of the palette.
GERMAN_RUNNING_GEAR = Swatch("german_running_gear", "#7d6f52", roughness=0.94)
GERMAN_CAMO_GREEN = Swatch("german_camo_green", "#8a8a52", roughness=0.86)
GERMAN_CAMO_BROWN = Swatch("german_camo_brown", "#9a7449", roughness=0.86)


# --- Royal Air Force ---------------------------------------------------------
#
# Day Fighter Scheme over the standard 1944 recognition stripes. The stripes
# are the highest contrast feature in the entire asset set and are the main
# reason a Typhoon is identifiable in a single frame from any angle.

RAF_DARK_GREEN = Swatch("raf_dark_green", "#3a4a33", roughness=0.62)
RAF_OCEAN_GREY = Swatch("raf_ocean_grey", "#6b7278", roughness=0.62)
# Medium Sea Grey, the underside colour of 1944. It replaces Sky, which was
# the 1941-43 underside colour and never used on any asset here. Set a little
# darker than the flat light grey of the reference scheme drawing, which
# paint plates tend to show too light; provisional with the rest of the
# palette.
RAF_MEDIUM_SEA_GREY = Swatch("raf_medium_sea_grey", "#b4b7ba", roughness=0.62)


# --- Shared materials --------------------------------------------------------

TRACK_STEEL = Swatch("track_steel", "#2f2b27", roughness=0.58, metallic=0.55)
RUBBER = Swatch("rubber", "#2a2724", roughness=0.90)
GUN_STEEL = Swatch("gun_steel", "#4a4e4a", roughness=0.44, metallic=0.70)
EXHAUST_RUST = Swatch("exhaust_rust", "#6b4a33", roughness=0.94)
GLASS = Swatch("glass", "#4a5a63", roughness=0.16, metallic=0.0)
# Bare ash: the hafts of shovels, picks and axes. Provisional, with the rest.
WOOD = Swatch("wood", "#6f6350", roughness=0.90)
PROP_BLADE = Swatch("prop_blade", "#26241f", roughness=0.40, metallic=0.30)

MARKING_WHITE = Swatch("marking_white", "#ddd8c8", roughness=0.80)
MARKING_BLACK = Swatch("marking_black", "#1e1d1c", roughness=0.80)
MARKING_RED = Swatch("marking_red", "#9c3328", roughness=0.80)
MARKING_BLUE = Swatch("marking_blue", "#2a4a70", roughness=0.80)


ALLIED_SWATCHES = (BRITISH_OLIVE, BRITISH_OLIVE_TURRET, BRITISH_OLIVE_DARK)
GERMAN_SWATCHES = (GERMAN_DUNKELGELB, GERMAN_DUNKELGELB_DUSTY)

ALL_SWATCHES: tuple[Swatch, ...] = (
    BRITISH_OLIVE, BRITISH_OLIVE_TURRET, BRITISH_OLIVE_DUSTY, BRITISH_OLIVE_DARK, BRITISH_TILT_GREEN,
    GERMAN_DUNKELGELB, GERMAN_DUNKELGELB_DUSTY, GERMAN_RUNNING_GEAR, GERMAN_CAMO_GREEN, GERMAN_CAMO_BROWN,
    RAF_DARK_GREEN, RAF_OCEAN_GREY, RAF_MEDIUM_SEA_GREY,
    TRACK_STEEL, RUBBER, GUN_STEEL, EXHAUST_RUST, GLASS, WOOD, PROP_BLADE,
    MARKING_WHITE, MARKING_BLACK, MARKING_RED, MARKING_BLUE,
)
