"""Build entry point. Run under Blender, never as plain Python.

    blender -b -P assets/src/build.py -- --vehicles all --stages gltf,sprites,previews

Everything after the bare ``--`` is ours; everything before it belongs to
Blender. That is why the argument parsing below slices ``sys.argv`` rather
than using it directly.

Stages are independent and can be run alone, which matters because they cost
wildly different amounts of time. Exporting the whole fleet to glTF takes a
few seconds; rendering sprite atlases for it is a couple of minutes of GPU
path tracing. During modelling you want ``--stages previews`` on one vehicle
and nothing else.
"""

from __future__ import annotations

import argparse
import importlib
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bpy  # noqa: E402  - must follow the sys.path setup above

from wgame_assets import registry  # noqa: E402
from wgame_assets.core import assembly, export, meshbuild, render, scene, surface, weathering  # noqa: E402

PROJECT_ROOT = HERE.parent.parent
GLTF_DIR = PROJECT_ROOT / "assets" / "gltf"
SPRITE_DIR = PROJECT_ROOT / "assets" / "sprites"
PREVIEW_DIR = PROJECT_ROOT / "assets" / "previews"

# The display sizes the previews are rendered at, to check what actually
# survives. The brief's working range is 24-48 px with the lower end of
# 64-128 px still needing to hold up, so the strip brackets that.
PREVIEW_DISPLAY_SIZES = (32, 48, 64, 96)

ALL_STAGES = ("gltf", "sprites", "previews")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse the arguments that follow a bare ``--`` in Blender's command line."""
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(
        prog="build.py",
        description="Build the wargame vehicle assets with Blender.",
    )
    parser.add_argument(
        "--vehicles",
        default="all",
        help=f"comma separated, or 'all'. Available: {', '.join(registry.KEYS)}",
    )
    parser.add_argument(
        "--stages",
        default="gltf",
        help=f"comma separated, or 'all'. Available: {', '.join(ALL_STAGES)}",
    )
    parser.add_argument(
        "--headings",
        type=int,
        default=render.DEFAULT_HEADINGS,
        help="sprite headings per vehicle",
    )
    parser.add_argument(
        "--cell",
        type=int,
        default=render.DEFAULT_CELL,
        help="sprite cell size in pixels",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=128,
        help="Cycles samples per pixel",
    )
    parser.add_argument(
        "--pitch",
        type=float,
        default=render.DEFAULT_PITCH_DEGREES,
        help="camera elevation above the horizon, in degrees",
    )
    return parser.parse_args(argv)


def resolve_stages(value: str) -> list[str]:
    """Validate a stage selection.

    Raises:
        SystemExit: on an unknown stage, listing the valid ones. A typo here
            would otherwise silently run nothing and look like success.
    """
    if value == "all":
        return list(ALL_STAGES)
    stages = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [stage for stage in stages if stage not in ALL_STAGES]
    if unknown:
        raise SystemExit(f"unknown stage(s): {', '.join(unknown)}; available: {', '.join(ALL_STAGES)}")
    return stages


def build_vehicle(spec: registry.VehicleSpec) -> bpy.types.Object:
    """Construct one vehicle into the current scene and return its root object.

    A vehicle is built as one or more rigid groups. Each becomes a joined
    mesh and one glTF node, so a turret can traverse independently of its
    hull. Most vehicles have a single group and come out as a single node,
    exactly as they did before.

    Each group's pivot is subtracted from its vertices and put back as the
    object's location, which is what gives an exported turret node a local
    origin at its own turret ring.

    Returns:
        The root group's object, with any others parented beneath it.

    Raises:
        RuntimeError: if the vehicle's module does not expose ``build``, which
            is the whole contract between the registry and a vehicle module.
    """
    module_name = f"wgame_assets.vehicles.{spec.module}"
    module = importlib.import_module(module_name)
    builder = getattr(module, "build", None)
    if not callable(builder):
        raise RuntimeError(f"{module_name} does not define a callable build(spec)")

    groups = builder(spec)
    if not groups:
        raise RuntimeError(f"{module_name}.build returned no geometry")
    assembly.validate(groups, spec.key)

    joined: dict[str, bpy.types.Object] = {}
    for group in groups:
        obj = meshbuild.join(group.parts, f"{spec.key}_{group.name}")
        if any(abs(value) > 1e-9 for value in group.pivot):
            meshbuild.translate(obj, tuple(-value for value in group.pivot))
            obj.location = group.pivot
        joined[group.name] = obj

    for group in groups:
        if group.parent is not None:
            joined[group.name].parent = joined[group.parent]

    bpy.context.view_layer.update()
    weathering.apply(list(joined.values()), airborne=spec.airborne, stains=getattr(module, "STAINS", ()), camouflaged=spec.camouflaged)
    return next(joined[group.name] for group in groups if group.is_root())


def stage_gltf(spec: registry.VehicleSpec) -> export.ExportReport:
    """Build and export one vehicle, with no lighting or cameras involved."""
    scene.reset()
    obj = build_vehicle(spec)
    return export.export_vehicle(obj, spec, GLTF_DIR)


def stage_previews(spec: registry.VehicleSpec, pitch: float, samples: int) -> list[Path]:
    """Render inspection views, including the downscale strip.

    The strip is the important one. Rendering the same framing at 32, 48, 64
    and 96 pixels shows what a viewer will actually see, and Cycles samples
    per pixel, so a 32 pixel render is properly supersampled rather than a
    naive point sample of a big image.
    """
    current = scene.reset()
    obj = build_vehicle(spec)
    scene.apply_light_rig(current)
    device = scene.configure_cycles(current, samples=samples)

    written: list[Path] = []
    out_dir = PREVIEW_DIR / spec.key

    # A three-quarter hero view for judging the model itself.
    rig = render.place_orthographic("preview_cam", pitch_degrees=pitch, yaw_degrees=35.0)
    render.fit_ortho_scale(obj, rig, headings=1, margin=1.12)
    scene.configure_output(current, 900, 900, transparent=False)
    written.append(render.render_frame(out_dir / f"{spec.key}_hero.png"))

    # The three orthogonal inspection views, which is where an orientation
    # mistake becomes obvious rather than merely possible.
    for label, (view_pitch, view_yaw) in {
        "front": (12.0, 0.0),
        "side": (12.0, 90.0),
        "top": (89.0, 0.0),
    }.items():
        rig = render.place_orthographic(
            f"cam_{label}", pitch_degrees=view_pitch, yaw_degrees=view_yaw
        )
        render.fit_ortho_scale(obj, rig, headings=1, margin=1.10)
        scene.configure_output(current, 640, 640, transparent=False)
        written.append(render.render_frame(out_dir / f"{spec.key}_{label}.png"))

    # The distance strip: the game camera's actual framing, at the sizes the
    # game actually draws.
    rig = render.place_orthographic("cam_game", pitch_degrees=pitch, yaw_degrees=22.5)
    render.fit_ortho_scale(obj, rig, headings=1, margin=1.06)
    for size in PREVIEW_DISPLAY_SIZES:
        scene.configure_output(current, size, size, transparent=True)
        written.append(render.render_frame(out_dir / f"{spec.key}_at{size:03d}.png"))

    print(f"  previews rendered on {device}")
    return written


def main() -> int:
    args = parse_args(sys.argv)
    stages = resolve_stages(args.stages)
    keys = None if args.vehicles == "all" else [k.strip() for k in args.vehicles.split(",")]

    try:
        specs = registry.resolve(keys)
    except KeyError as exc:
        raise SystemExit(str(exc)) from None

    print(f"building {len(specs)} vehicle(s), stages: {', '.join(stages)}")
    started = time.monotonic()
    failures: list[str] = []

    if "gltf" in stages:
        for channel in ("colour", "normal"):
            surface.save("ground", channel, GLTF_DIR / "textures")

    for spec in specs:
        print(f"\n== {spec.display_name} ({spec.key})")
        try:
            if "gltf" in stages:
                report = stage_gltf(spec)
                print(f"  {report.summary()}")
            if "previews" in stages:
                written = stage_previews(spec, args.pitch, args.samples)
                print(f"  {len(written)} preview image(s)")
            if "sprites" in stages:
                from wgame_assets.core import atlas

                manifest = atlas.build_atlas(
                    spec,
                    build_vehicle,
                    SPRITE_DIR,
                    headings=args.headings,
                    cell=args.cell,
                    pitch=args.pitch,
                    samples=args.samples,
                )
                print(f"  atlas {manifest['sheet']} ({manifest['columns']}x{manifest['rows']})")
        except Exception as exc:  # noqa: BLE001 - one bad vehicle must not stop the rest
            failures.append(f"{spec.key}: {exc}")
            print(f"  FAILED: {exc}")

    elapsed = time.monotonic() - started
    print(f"\ndone in {elapsed:.1f}s")
    if failures:
        print(f"{len(failures)} failure(s):")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
