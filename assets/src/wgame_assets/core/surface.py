"""Tiling surface textures, generated in code (ADR-008).

Four kinds of vehicle surface, each a colour map that multiplies the vertex colour
and a normal map for its relief: chipped, streaked paint; pitted metal; woven
canvas; and wood grain. They supply everything finer than the mesh, down to a
few millimetres. Where the dirt lies is :mod:`weathering`'s job, not theirs.

Every map wraps, because its noise is made by filtering in the frequency
domain, and every one is seeded, so a build is the same each time.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import bpy
import numpy as np

SIZE = 1024

# Metres one repeat of each texture covers.
TILE = {"paint": 1.7, "metal": 0.9, "canvas": 0.55, "wood": 1.1, "ground": 3.4}

_KINDS = {
    "track_steel": "metal", "gun_steel": "metal", "exhaust_rust": "metal",
    "british_tilt_green": "canvas", "wood": "wood",
    "rubber": None, "glass": None,
}


def kind_of(swatch: str) -> str | None:
    """Which texture a palette swatch wears. Paint, unless it is listed."""
    return _KINDS.get(swatch, "paint")


def _noise(seed: int, falloff: float, *, across: float = 1.0, along: float = 1.0) -> np.ndarray:
    """Wrapping noise with zero mean and unit spread.

    ``falloff`` is the spectrum's slope: 1 is gritty, 2 is cloudy. ``across``
    and ``along`` above 1 stretch the features along U or V.
    """
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(SIZE)[:, None] * SIZE * along
    fx = np.fft.rfftfreq(SIZE)[None, :] * SIZE * across
    size = np.hypot(fx, fy)
    size[0, 0] = 1.0
    spectrum = np.fft.rfft2(rng.standard_normal((SIZE, SIZE))) / size**falloff
    spectrum[0, 0] = 0.0
    field = np.fft.irfft2(spectrum, s=(SIZE, SIZE))
    return field / field.std()


def _above(field: np.ndarray, level: float, soft: float) -> np.ndarray:
    """0 below ``level``, 1 above it, with a ``soft`` ramp between."""
    return np.clip((field - level) / soft, 0.0, 1.0)


def _scratches(seed: int, count: int) -> np.ndarray:
    """Fine straight scratches at random angles, wrapping at the edges."""
    rng = np.random.default_rng(seed)
    field = np.zeros((SIZE, SIZE))
    for _ in range(count):
        length = int(rng.integers(25, 170))
        angle = rng.uniform(0.0, 2.0 * np.pi)
        steps = np.arange(length)
        x = (rng.uniform(0, SIZE) + steps * np.cos(angle)).astype(int) % SIZE
        y = (rng.uniform(0, SIZE) + steps * np.sin(angle)).astype(int) % SIZE
        field[y, x] = np.maximum(field[y, x], rng.uniform(0.3, 1.0) * np.sin(np.pi * (steps + 1) / (length + 1)))
    return field


def _mix(a: np.ndarray, colour: tuple[float, float, float], amount: np.ndarray) -> np.ndarray:
    return a + (np.array(colour) - a) * amount[..., None]


def _grey(value: np.ndarray) -> np.ndarray:
    return np.repeat(value[..., None], 3, axis=2)


# Each returns (colour multiplier, height in millimetres).


def _paint() -> tuple[np.ndarray, np.ndarray]:
    grit, cloud = _noise(1, 0.6), _noise(2, 1.7)
    streak = _noise(3, 1.1, along=14.0)
    tone = 0.80 + 0.045 * cloud + 0.035 * streak + 0.018 * grit
    # Chips gather in patches: a coarse field decides where, a fine one how.
    where = _noise(4, 0.95) + 0.55 * _noise(5, 1.8)
    chip = _above(where, 3.35, 0.14)
    rim = np.clip(_above(where, 3.05, 0.2) - chip, 0.0, 1.0)
    scratch = _scratches(6, 230)
    colour = _mix(_grey(tone), (0.98, 0.96, 0.92), rim * 0.55)
    colour = _mix(colour, (0.34, 0.26, 0.21), chip * 0.9)
    colour = _mix(colour, (0.98, 0.95, 0.90), scratch * 0.45)
    # Rust weeps down from the chips.
    weep = sum(np.roll(chip, -shift, axis=0) * (1.0 - shift / 72.0) for shift in range(4, 72, 4)) / 9.0
    colour = _mix(colour, (0.62, 0.42, 0.29), np.clip(weep, 0.0, 1.0) * 0.40 * (1.0 - chip))
    return colour, 0.10 * _noise(7, 2.0) + 0.012 * grit - 0.22 * chip - 0.05 * scratch


def _metal() -> tuple[np.ndarray, np.ndarray]:
    cloud, grit = _noise(11, 1.5), _noise(12, 0.7)
    rust = _above(cloud + 0.4 * grit, 0.1, 1.2)
    colour = _mix(_grey(0.74 + 0.05 * grit), (0.86, 0.62, 0.44), rust * 0.75)
    colour = _mix(colour, (0.98, 0.98, 0.98), _scratches(13, 420) * 0.6)
    return colour, 0.10 * _noise(14, 1.2) + 0.05 * grit


def _canvas() -> tuple[np.ndarray, np.ndarray]:
    threads = 176
    v, u = np.mgrid[0:SIZE, 0:SIZE] / SIZE * 2.0 * np.pi * threads / 2.0
    weave = np.maximum(np.sin(u) * np.sign(np.sin(v / 2.0)), np.sin(v) * np.sign(np.sin(u / 2.0)))
    # Kept even: at this small a tile, any blotch would show as a pattern.
    tone = 0.80 + 0.05 * weave + 0.03 * _noise(21, 0.9)
    return _grey(tone), 0.05 * weave + 0.15 * _noise(23, 1.8)


def _wood() -> tuple[np.ndarray, np.ndarray]:
    # Grain runs along U.
    grain = _noise(31, 1.0, across=26.0)
    cloud = _noise(32, 1.7)
    ring = np.sin(5.0 * _noise(33, 1.9, across=9.0))
    tone = 0.76 + 0.07 * grain + 0.05 * ring + 0.04 * cloud
    colour = _mix(_grey(tone), (0.42, 0.33, 0.25), _above(grain, 1.7, 0.7) * 0.7)
    return colour, 0.09 * grain + 0.04 * ring


def _ground() -> tuple[np.ndarray, np.ndarray]:
    """Turf and clods, for the battlefield rather than the vehicles.

    The colour is a grey the game uses as shelter from the sky: open at the
    tips, dark between the tufts.
    """
    clod, tuft, blade = _lumps(41, 0.30), _lumps(42, 0.11), _lumps(43, 0.035)
    # Rounded tops with narrow gaps between them, as tussocks grow.
    relief = 16.0 * clod - 13.0 * np.abs(tuft) - 6.0 * np.abs(blade)
    depth = (relief - relief.mean()) / relief.std()
    return _grey(np.clip(0.95 + 0.20 * depth, 0.25, 1.0)), relief


def _lumps(seed: int, metres: float) -> np.ndarray:
    """Wrapping noise for the ground whose features are all about one size."""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(SIZE)[:, None] * SIZE
    fx = np.fft.rfftfreq(SIZE)[None, :] * SIZE
    octaves = np.log2(np.maximum(np.hypot(fx, fy), 0.5) * metres / TILE["ground"])
    field = np.fft.irfft2(
        np.fft.rfft2(rng.standard_normal((SIZE, SIZE))) * np.exp(-2.0 * octaves**2),
        s=(SIZE, SIZE),
    )
    return field / field.std()


_MAKERS: dict[str, Callable[[], tuple[np.ndarray, np.ndarray]]] = {
    "paint": _paint, "metal": _metal, "canvas": _canvas, "wood": _wood, "ground": _ground,
}


@lru_cache(maxsize=None)
def _maps(kind: str) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float]]:
    """A kind's colour (sRGB) and normal maps, and the colour's linear mean."""
    linear, height = _MAKERS[kind]()
    linear = np.clip(linear, 0.02, 1.0)
    encoded = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    texel = TILE[kind] * 1000.0 / SIZE        # millimetres
    slope_u = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2.0 * texel)
    slope_v = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2.0 * texel)
    normal = np.dstack((-slope_u, -slope_v, np.ones_like(height)))
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    return encoded, normal * 0.5 + 0.5, tuple(linear.mean(axis=(0, 1)))


def mean(kind: str) -> tuple[float, float, float]:
    """The average a kind's colour map multiplies by, for undoing it."""
    return _maps(kind)[2]


def image(kind: str, channel: str) -> bpy.types.Image:
    """The ``colour`` or ``normal`` map as a packed image, made once a file."""
    name = f"{kind}_{channel}"
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    pixels = _maps(kind)[0 if channel == "colour" else 1]
    made = bpy.data.images.new(name, SIZE, SIZE, alpha=False)
    made.colorspace_settings.name = "sRGB" if channel == "colour" else "Non-Color"
    # Row 0 is the bottom of the picture in Blender, so V runs up the array.
    made.pixels.foreach_set(np.dstack((pixels, np.ones((SIZE, SIZE)))).astype(np.float32).ravel())
    made.pack()
    return made


def save(kind: str, channel: str, folder: Path) -> Path:
    """Write a map as a PNG for the game to load."""
    path = folder / f"{kind}_{channel}.png"
    picture = image(kind, channel)
    folder.mkdir(parents=True, exist_ok=True)
    picture.file_format = "PNG"
    picture.save(filepath=str(path), save_copy=True)
    return path
