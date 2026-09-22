"""Shared fixtures. Tests run on the *built artefacts*, not on Blender.

The whole suite deliberately avoids importing ``bpy``. Blender's Python is a
separate interpreter with its own packages, and a test suite that could only
run inside it would be awkward to run, awkward to run in CI, and would tempt
everyone to skip it. Everything asserted here is a property of the files that
actually ship, read with the standard library and Pillow.

The assets are committed, so a missing file is a real failure rather than a
reason to skip. A suite that quietly skips when its inputs are absent reports
success for a project with no assets in it, which is the single most useless
thing a test suite can do.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "assets" / "src"))

GLTF_DIR = PROJECT_ROOT / "assets" / "gltf"
SPRITE_DIR = PROJECT_ROOT / "assets" / "sprites"

from wgame_assets import registry  # noqa: E402
from wgame_assets.core import glb  # noqa: E402


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Parametrise any test taking a ``spec`` over every registered vehicle."""
    if "spec" in metafunc.fixturenames:
        metafunc.parametrize(
            "spec", registry.VEHICLES, ids=[vehicle.key for vehicle in registry.VEHICLES]
        )


@pytest.fixture(scope="session")
def gltf_dir() -> Path:
    return GLTF_DIR


@pytest.fixture(scope="session")
def sprite_dir() -> Path:
    return SPRITE_DIR


@pytest.fixture
def document(spec: registry.VehicleSpec) -> dict:
    """The parsed glTF JSON for one vehicle."""
    path = GLTF_DIR / f"{spec.key}.glb"
    if not path.exists():
        pytest.fail(
            f"{path} is missing. Build the assets first:\n"
            f"  blender -b -P assets/src/build.py -- --vehicles all --stages gltf"
        )
    return glb.read_json_chunk(path)


@pytest.fixture
def manifest(spec: registry.VehicleSpec) -> dict:
    """The parsed sprite atlas manifest for one vehicle."""
    path = SPRITE_DIR / f"{spec.key}.json"
    if not path.exists():
        pytest.fail(
            f"{path} is missing. Build the sprites first:\n"
            f"  blender -b -P assets/src/build.py -- --vehicles all --stages sprites"
        )
    return json.loads(path.read_text())


@pytest.fixture(scope="session")
def manifest_for():
    """Look up any vehicle's atlas manifest by key.

    The ``manifest`` fixture is parametrised over one vehicle at a time,
    which is right for per-vehicle checks and useless for the ones that
    compare two vehicles against each other. This is the escape hatch for
    those.
    """

    def load(key: str) -> dict:
        path = SPRITE_DIR / f"{key}.json"
        if not path.exists():
            pytest.fail(
                f"{path} is missing. Build the sprites first:\n"
                f"  blender -b -P assets/src/build.py -- --vehicles all --stages sprites"
            )
        return json.loads(path.read_text())

    return load
