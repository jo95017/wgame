"""The authoritative list of vehicles, with their real-world dimensions.

This module deliberately does **not** import ``bpy``. It is the one place
that both the Blender build and the host-side validation tests can read, so
the dimensions a vehicle is checked against are the same numbers it was built
from rather than a second set copied into the test file.

Dimensions are in metres and come from published figures for each vehicle.
``length`` is the overall extent along the facing axis, which for the two
tanks means gun-forward, because that is the extent that matters for
occupancy and for the sprite cell that has to contain it.

``tolerance`` is fractional and is per-vehicle on purpose. A tank is a box
with published dimensions and can be held to a few percent. An aircraft's
"height" depends entirely on where the propeller blades happen to be stopped,
so it gets a looser bound rather than a precise one that would be arbitrary.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class VehicleSpec:
    """Everything known about one vehicle that is not its geometry."""

    key: str
    display_name: str
    faction: str
    length: float
    width: float
    height: float
    triangle_budget: int
    module: str
    tolerance: float = 0.08
    airborne: bool = False
    camouflaged: bool = False     # green and brown sprayed over dunkelgelb
    # A material used by exactly one off-centre part, plus the side it must
    # fall on. Mirroring is an isometry, so it preserves size, triangle count,
    # axis order, centring and ground contact: every dimensional test passes
    # on a mirrored model. Naming a genuinely one-sided feature is the only
    # way to catch it automatically.
    chirality_material: str | None = None
    chirality_side: str = "port"
    # The rigid groups this vehicle exports as, and therefore the glTF nodes
    # the engine will see. Most vehicles are a single body; a tank adds a
    # turret that traverses.
    groups: tuple[str, ...] = ("hull",)
    notes: str = ""

    @property
    def dimensions(self) -> tuple[float, float, float]:
        """``(width, height, length)``, matching glTF axis order X, Y, Z."""
        return (self.width, self.height, self.length)


VEHICLES: tuple[VehicleSpec, ...] = (
    VehicleSpec(
        key="firefly",
        display_name="Sherman Firefly VC",
        faction="british",
        length=7.85,     # 6.27 m hull, 7.85 m overall with the 17-pdr forward
        # 2.67 m over the tracks. Sandshields are not modelled: late-war
        # Fireflies routinely lost them, and leaving them off keeps the track
        # visible along the hull side.
        width=2.67,
        height=2.74,
        triangle_budget=170_000,
        module="firefly",
        # The loader's hatch is the only part painted british_olive_dark, and
        # it sits to port at x = +0.40. The commander's cupola is offset to
        # starboard opposite it.
        chirality_material="british_olive_dark",
        chirality_side="port",
        groups=("hull", "turret"),
        notes=(
            "Close-up detail, measured from the four-view. The 17-pdr barrel is "
            "true in length and 1.25 times true in diameter, so that it holds "
            "together at a distance."
        ),
    ),
    VehicleSpec(
        key="jeep",
        display_name="Willys MB Jeep",
        faction="british",
        length=3.33,
        # 1.57 m over the body. The hand grips round the rear corners, which the
        # plan view shows, stand out beyond it to 1.71 m.
        width=1.71,
        # Measured from the model with the windscreen folded flat, which is
        # the configuration modelled. The commonly quoted 1.32 m is the
        # folded height to the body; the spare wheel standing on the tail
        # rises above that, to 1.41 m in the reference drawing.
        height=1.41,
        triangle_budget=65_000,
        module="jeep",
        # The steering column is the only part painted british_olive_dark,
        # and the Willys MB is left-hand drive.
        chirality_material="british_olive_dark",
        chirality_side="port",
        notes=(
            "Kept at true scale rather than upscaled for legibility. It is "
            "supposed to read as small; the contrast against terrain does the "
            "work instead, and upscaling would break the shared ground scale."
        ),
    ),
    VehicleSpec(
        key="bedford",
        display_name="Bedford QLD 3-ton 4x4 lorry",
        faction="british",
        # 5.99 m by 2.26 m as published. Wikipedia's infobox gives the height
        # as "10 feet / 2.54m", which contradict each other; the reference
        # drawing measures 2.99 m over the tilt, which is the 10 ft figure.
        length=5.99,
        width=2.26,
        height=2.99,
        triangle_budget=140_000,
        module="bedford",
        # The cab-roof observation hatch is the only part painted
        # british_olive_dark, and it sits to port, over the passenger.
        chirality_material="british_olive_dark",
        chirality_side="port",
        notes=(
            "Forward-control cab and a square tilt. The pale green tilt is the "
            "tallest, lightest mass in the British set."
        ),
    ),
    VehicleSpec(
        key="panzer_iv",
        display_name="Panzer IV Ausf. H",
        faction="german",
        length=7.02,     # 5.92 m hull, 7.02 m overall with the KwK 40 forward
        width=3.33,      # 2.88 m over tracks, 3.33 m over the Schuerzen
        height=2.68,
        triangle_budget=200_000,
        module="panzer_iv",
        camouflaged=True,
        # The Bosch headlamp, on the port guard only, is the only glass.
        chirality_material="glass",
        chirality_side="port",
        groups=("hull", "turret"),
        notes="Schuerzen side skirts make the plan view a distinctly slab-sided rectangle.",
    ),
    VehicleSpec(
        key="sdkfz251",
        display_name="Sd.Kfz. 251/1 Ausf. D half-track",
        faction="german",
        length=5.80,
        width=2.10,
        # Measured over the MG shield. The printed 1.75 m is the hull, which
        # the side view measures at 1.77 m.
        height=2.15,
        triangle_budget=145_000,
        module="sdkfz251",
        camouflaged=True,
        # The Bosch headlight, on the left front fender only on the late
        # Ausf. D, is the only part in glass.
        chirality_material="glass",
        chirality_side="port",
        notes=(
            "Open-topped, faceted hull on a half-track. The only German soft "
            "target in the set, and the only half-track."
        ),
    ),
    VehicleSpec(
        key="typhoon",
        display_name="Hawker Typhoon Mk IB",
        faction="raf",
        length=9.73,
        width=12.67,     # wingspan
        # The airborne bounding box, measured from the built model, not the
        # 4.67 m quoted for a Typhoon sitting on its tailwheel. Modelled in
        # flight with the gear up, the vertical extent runs from the heads of
        # the rockets to the fin tip.
        #
        # This was 3.06 m while the propeller had modelled blades, which set
        # the extremes themselves. Removing them - a spinning propeller is at
        # most a haze, never four static blades - moved both extremes onto
        # the airframe, where they belong and are far more stable. It rose
        # from 2.59 m when the fuselage, radiator and wing were re-measured
        # against the three-view: the belly and wing root sit lower than the
        # first model had them.
        height=2.72,
        triangle_budget=90_000,
        module="typhoon",
        tolerance=0.06,
        airborne=True,
        notes=(
            "Modelled in flight with the gear up. The D-Day invasion stripes "
            "are the highest contrast feature in the whole asset set."
        ),
    ),
)

BY_KEY: dict[str, VehicleSpec] = {spec.key: spec for spec in VEHICLES}
KEYS: tuple[str, ...] = tuple(spec.key for spec in VEHICLES)


def get(key: str) -> VehicleSpec:
    """Look up one vehicle spec.

    Raises:
        KeyError: with the full list of valid keys, because the most likely
            cause is a typo on the command line and the useful response is to
            show what was actually available.
    """
    try:
        return BY_KEY[key]
    except KeyError:
        raise KeyError(f"unknown vehicle {key!r}; available: {', '.join(KEYS)}") from None


def resolve(keys: list[str] | None) -> list[VehicleSpec]:
    """Turn a command line selection into specs. ``None`` or ``["all"]`` means all."""
    if not keys or keys == ["all"]:
        return list(VEHICLES)
    return [get(key) for key in keys]
