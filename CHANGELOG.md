# Changelog

## 2026-12-22

### Added

- **A much closer camera** (see [FDR-004](docs/fdr/FDR-004-battle.md)): zoom
  in to 7 m, down from 40, and look almost level. Trees in the way are cut
  away. `--view` also takes a pitch and a yaw.
- **Weathered vehicles** (see
  [ADR-008](docs/adr/ADR-008-vertex-colour-weathering-and-shared-textures.md)):
  dust, mud, grime, faded paint, worn edges, soot and stains, with fine
  surface grain. The Panzer IV and half-track have sprayed camouflage.
- Turf underfoot close up, flames with tongues, and wrecks that keep their
  detail under the char.

### Changed

- **All six vehicles remodelled in close-up detail** (see
  [FDR-001](docs/fdr/FDR-001-vehicle-asset-set.md)): link-by-link tracks,
  suspension, hatches, tools and interiors, 58,000 to 183,000 triangles each.
  A Mac still holds 60 fps with them; a Raspberry Pi has not been tried.
- The Panzer IV's turret is a separate part and can traverse.
- Tank gun barrels are nearer their true thickness, and the Firefly's star is
  smaller.

### Fixed

- Shapes that were wrong: the Panzer IV's superstructure was too narrow, the
  half-track's open top too wide, the Typhoon's wing flat where it should be
  cranked, and the Bedford had a second headlamp.

## 2026-12-19

### Added

- **Choose a side** (see [FDR-004](docs/fdr/FDR-004-battle.md)): command
  the British or the Germans, from an opening screen or with
  `--side british|german`. The computer runs the other side; as the
  British it drives its tanks into the village.
- **Raspberry Pi 5 package**: `--low` renders for a small GPU, and a
  release workflow builds an arm64 package downloadable with `wget`. Its
  `install.sh` puts a launcher with an icon on the desktop.

### Changed

- **Clearer light** (see [FDR-003](docs/fdr/FDR-003-battlefield-scene.md)):
  a stronger sun, a weaker sky and a third of the haze, so the battlefield
  is easier to read. It no longer matches the Blender target frame.

### Fixed

- The opening view looked from behind the German lines while the player
  commanded the British; it now looks from behind the player's side.
- German vehicles could be selected and ordered; only the player's own
  vehicles take orders now.

## 2026-09-25

### Added

- **Units** (see [FDR-004](docs/fdr/FDR-004-battle.md)): vehicles are
  organised into named units at the start and arrive as units; clicking a
  vehicle selects its unit; a roster at the right lists the British units
  with live strength (click or 1-9 to select, twice to centre); a unit sent
  somewhere moves in column along one route and fans out to its formation.
  The unit is named on the vehicle card.
- **Fog of war**: German vehicles are shown only while British vehicles or
  the Typhoon can see them, and briefly after; firing gives a gun away.
- **An objective**: take the German-held village by holding it
  uncontested for 45 s; the Germans move up to defend it.
- **A minimap** (click to move the camera) and a **controls panel** (`?`).
- **Vehicles no longer drive through each other**: columns queue behind
  slower vehicles going the same way, and overlaps are pushed apart.

### Changed

- The fog of war toggle is V; F tilts the camera.
- Player-made control groups (briefly Cmd + 1-9) are replaced by units.

## 2026-09-24

### Added

- **The battle** (see [FDR-004](docs/fdr/FDR-004-battle.md)): an RTS camera
  for mouse and trackpad; selection, formation moves, waypoints, engage and
  hold-fire orders; driving with believable handling on A* routes that
  avoid enemy guns; automatic fire with armour by face and movement
  penalties; fires, smoke pillars and wrecks; Typhoon rocket strikes;
  reinforcements by road; a vehicle card, Tab spotting markers, a news
  feed, pause and game speed. `--live`, `--after`, `--speed`,
  `--follow-air` and `--view` capture a running battle.
- **Live battlefield scene in Bevy** (`src/demo`): the generated world with
  its baked ground, instanced foliage, vehicles, sun, sky, haze and the frozen
  battle moment (tracers, muzzle flashes, rockets, fire and a smoke pillar),
  matched to the Blender target frame over five judged rounds. See
  [FDR-003](docs/fdr/FDR-003-battlefield-scene.md).
- **`--capture`**, which renders the scene off-screen, times it and saves a
  screenshot, and `examples/tonemap_chart.rs` for calibrating the tone
  mapping against Blender.
- **Normandy world generator** (Rust, `src/worldgen`): a seeded 1.5 km map of
  bocage fields and hedgerows, streams, roads, bridges and villages, with
  scattered trees, craters and rubble, an opening scenario and a baked ground
  texture. See [FDR-002](docs/fdr/FDR-002-world-generator.md).
- **Scenery meshes** (`src/scenery`) built from a world, and
  **`export_world`**, which writes a world as JSON, PLY, textures and a
  foliage instance table for an offline renderer. Foliage is eight crown
  prototypes placed ~79k times: 3.5 MB, where a merged mesh was 167 MB and
  6.3M triangles.

### Fixed

- Tank ruts no longer join in a semicircle past the end of a track.

## 2026-09-23, evening

### Added

- **Sd.Kfz. 251/1 Ausf. D half-track**, the sixth vehicle and the first
  German soft target. Measured from the side view and the plan, front and
  rear views of two drawings in a saved blog post, whose printed 5.8 x 2.1 m
  they reproduce at a common scale. Built around its distinctive
  characteristics: an open-topped hull whose lower sides flare out to a
  waist above the tracks and whose upper sides slope back in, a long
  tapered hood, a rear plate overhanging at the top, the MG shield, and
  interleaved road wheels. The Bosch headlight on the left fender is its
  mirror-check marker. `meshbuild.loft_rings` lofts through explicit 3D
  rings, for sections with slanted end plates.

### Fixed

- `running_gear.bogie_row` and `bogie_housings` still labelled their `+X`
  parts `_r`, missed in the ADR-007 pass.

### Changed

- **Sd.Kfz. 251 lower hull and running gear.** Seen from the front, the
  wheels and tracks hung from nothing. The nose now comes down to 0.45 m
  between the front wheels, as the front view shows. A front axle and the
  down-turned fender fronts are added, and a lower hull under the
  compartment has vertical sides down to 0.30 m, as the rear view shows. It
  also has a shelf out to each track's inner face. The track ends are
  rounded round the sprocket and idler by the new
  `running_gear.rounded_track_profile`. Road wheels are a muddy
  dunkelgelb (`GERMAN_RUNNING_GEAR`, provisional) instead of pale dusty
  dunkelgelb against dark track.
- **Jeep rear interior squared off**, after a photograph of a restored MB:
  each rear wheel sits inside a flat-topped box along the side of the tub,
  with a rear bench seat between the pair. The floor runs full width only
  ahead of the boxes. The previous curved humps had the floor running
  through the tyres and the arches visible from inside.
- **Typhoon undersides are Medium Sea Grey**, as in the reference scheme for
  No. 247 Squadron, summer 1944, with Dark Green above. Wings, tailplanes
  and fuselage are each built as upper and lower halves meeting on a split
  line, since a material covers a whole object; the radiator is grey. The
  unused `raf_sky_underside` swatch, the 1941-43 colour, is replaced by
  `raf_medium_sea_grey`. `meshbuild.loft_ellipse` takes an `arc` to loft
  part of an oval. Triangle budget raised from 3600 to 4000.
- **Jeep rear arches and wheel houses.** The arch was a tall half-circle cut
  to within 6 cm of the top of the body, and the box meant to cover the tyre
  sat low and inboard, so the side read as having a hole in it. The arch is
  now the drawing's wide, flat arc, rising to 0.92 m and running out through
  the tail, with a wheel house behind it: an arched roof, which is also the
  wheel hump inside the tub, and a wall inboard of the tyre. Body top raised
  to the drawing's 1.04 m.
- **Bedford front wheel arch lowered.** Its edge is now about 0.17 m above
  the tyre, with a 0.15 m mudguard lip above that, as drawn. It stood at
  1.40 m, leaving about half a wheel of empty space: the drawing's lip line
  had been read as the opening.
  Wheel-well walls inboard of each front tyre close the arch, which is cut
  through the whole cab and could be seen straight through from any angle.
- **Jeep steering wheel** is a black rim with three spokes, tilted about 44
  degrees as drawn, on a column running down into the scuttle. It was a
  flat green disc floating above the floor. New `meshbuild.ring` and
  `meshbuild.rod` build a ring facing any direction and a cylinder between
  any two points, since every other primitive is axis-aligned. The column
  is now the Jeep's mirror-check marker. The folded windscreen frame gains
  its centre bar between the two panes.
- **Jeep windscreen** kept folded, now at its true size of about 0.6 m
  and as an empty frame with no glass pane, so the bonnet star shows
  through it and no opaque or translucent glass is needed.
- **Jeep bonnet narrowed** from 1.30 m to 1.06 m, with the flat front wings
  running outboard of it and a scuttle widening to the body behind. The
  plan view's wings had been read as part of the bonnet. Wheel housings added
  inside the tub, where the rear tyres had been coming up through the floor;
  the bonnet star turned to match the drawing, point toward the windscreen.
- **Correction:** the Jeep commit said the reference plan view shows the
  windscreen folded. It does not: both views show it raised, and what was
  taken for a folded screen is the raised one seen edge-on from above. The
  folded screen is the fix proposed in review, not something the drawing
  shows.
- `tools/overlay_reference.py --shaded` renders the model lit in its own
  colours, so edges inside the silhouette can be checked as well as the
  outline. A flat silhouette passed the Panzer IV's skirts at the wrong
  height because the wheels behind them filled the same outline.
- **Panzer IV skirts hang to the top of the road wheels**, at 0.51 m, and
  are chamfered at all four corners. They had stopped at 0.75 m, a
  misreading of the drawing that left their whole lower band missing.
- **Panzer IV Schuerzen shaped as drawn.** The hull skirts' top edge is
  chamfered down at both ends and a front panel angles in toward the track
  guard; the turret skirt wraps the whole turret, closing in to the turret
  front and cutting off its rear corners. Built with a new
  `meshbuild.plan_wall`, a thin wall along a plan-view path with its own
  height at each point, since boxes can only sit square to the axes.
- **Dunkelgelb lightened** from `#b09355` to `#bfa05e`, provisionally. The
  accurate Panzer IV carries much more self-shadow than the first model,
  and had fallen below the terrain in value, breaking ADR-004. It now
  clears it by about 6%. Colour is to be revisited once shapes settle.
- **Willys Jeep** measured against a four-view. The windscreen is folded
  flat on the bonnet, as the plan view shows, instead of standing raised
  with opaque glass; raised glass would have needed the alpha blending
  ADR-003 rules out. The body was about 0.2 m too low: the bonnet is now at
  1.07 m. The tub is 1.58 m wide, wider than the tyres, so the wheels are
  hidden from above as on the real vehicle. Larger 0.72 m wheels on the
  80 inch wheelbase, a doorless side cut-out, the spare wheel to starboard
  and jerrycan to port on the tail, and the aerial star-in-circle on the
  bonnet. The steering wheel, on the left, is its mirror-check marker.
  Recorded height is now the folded-screen figure, 1.41 m.

## 2026-09-23, afternoon

Measured against reference drawings. Four vehicles are now built from
drawings rather than from memory, and each is checked by laying its
silhouette over the drawing.

### Added

- **`tools/overlay_reference.py`**, which renders a model's silhouette with an
  orthographic camera at a reference drawing's scale and composites it over
  the drawing. Careful measuring by eye missed whole components in the wrong
  place; the overlay shows them at once.
- **`meshbuild.loft_ellipse`, `interpolate_station` and `loft_profile`**:
  lofts through oval sections along `Y`, and through a side-view profile
  along `X` with a free scale and offset per station. The first gives bodies
  that change shape along their length; the second, wings whose tips round
  off about their mid-chord.
- `reference/` is ignored by git. Several of the drawings are copyrighted.

### Changed

- **Hawker Typhoon** measured against a three-view. The spinner was back to
  front and too small; it now points forward at 0.41 m radius. The fuselage
  is one oval loft, deeper than wide, and the chin radiator fairs back into
  the belly instead of ending in a flat disc under it. The wing and the
  tailplane were each about 0.8 m too far aft; both moved, with planforms
  fitted to the drawing and rounded tips. Canopy moved 0.4 m aft; fin and
  rudder redrawn. Recorded height re-measured at 2.72 m.
- **Sherman Firefly** measured against a four-view. A sharp cast
  final-drive nose replaces the round one, the glacis lies at 35 degrees
  rather than 43, the roof is 2.0 m, and the engine deck slopes from just
  behind the turret front. The rear bogie was 0.4 m too far aft. The turret
  is lower, the mantlet a wide low shield, and the counterweight is buried
  into the turret so no deck shows between them from above. The rear
  applique plates, absent from the drawing, are gone.
- **Panzer IV** measured against two Ausf. H drawings. The hull and
  superstructure are 1.85 m wide and sit between the tracks, with a track
  guard over each; the first model made the superstructure wider than the
  tracks, which is the Sherman's layout. The Schuerzen hang from a rail on
  brackets rather than floating beside the hull, and the turret Schuerzen
  wrap the sides and back of the turret on standoffs. The road wheels are
  evenly pitched, the mantlet smaller, the spare track links rust-brown.
- **Bedford** is now a **QLD**, as in the reference drawing, instead of an
  OY: a forward-control cab over the engine, an upright spare wheel behind
  it, a square tilt rather than a half-round one, and single wheels on a
  3.65 m wheelbase. The star is removed. The tilt is a new pale khaki-green,
  `british_tilt_green`, replacing the stone-coloured `british_canvas`; it is
  still well above the terrain in value. The cab-roof hatch, to port, is the
  lorry's mirror-check marker.

**Weak point:** the Panzer IV now passes the faction luminance rule of
ADR-004 by 0.0001. The narrower hull swapped a broad sunlit roof for
shadowed track guards; painting the guards in the dusty variant and the
spare links rust recovered it, but only just.

### Fixed

- **`+X` is the vehicle's left, not its right.** The build frame faces `-Y`
  with `+Z` up in a right-handed system, so its right is `-X`; the glTF
  specification says the same ("-X as right"), and a render from `+X` shows
  every vehicle's left side. The docs had it backwards, and so the
  **Sherman Firefly's turret roof was mirrored**: its commander's cupola and
  loader's hatch were each on the wrong side. `test_vehicle_is_not_mirrored`
  used the same wrong convention and passed. Recorded in ADR-007, which
  supersedes ADR-002's label for `+X`; object names now use `_l` for `+X`.

## 2026-09-23

Accuracy pass, after review feedback. The governing rule for the asset set is
now explicit: a simple shape still has to be recognisable to someone who knows
the original, so it must carry the distinctive characteristics of the design.
Where that conflicts with a legibility tweak, accuracy wins.

### Changed

- **Sherman Firefly** reworked. Hull widened to 2.62 m, flush with the track
  outer faces, reversing a first-pass tweak that had narrowed it so the tracks
  would read as dark strips from above. Glacis is now the dominant front plate
  with the driver hatches lying flush on the slope, the cast nose protrudes
  properly, the side view is a trapezoid rather than a box, and applique
  armour was added. The separate turret bustle is gone, so the counterweight
  now bolts straight onto the round turret.
- **Hawker Typhoon** reworked. The wing is low-mounted rather than mid, and
  its planform now pivots on the leading edge, so the taper falls on the
  trailing edge as it should instead of producing a symmetrical dart. Canopy,
  chin radiator and tail are curved rather than bevelled boxes. Roundels moved
  outboard of the identification stripes. The propeller blades are removed: a
  propeller in flight is at most a haze, and four static blades read as a
  stopped engine.
- Typhoon recorded height corrected from 3.06 m to 2.59 m. The old figure was
  set by the propeller blades themselves; the extremes are now the chin
  radiator and the fin tip.
- Sherman recorded width corrected from 2.72 m to 2.67 m, since sandshields
  are not modelled.
- **Sherman engine deck now slopes down toward the tail**, which is a real and
  visible part of the side profile. It had been flat for two rounds, justified
  by a comment claiming the slope was "about 80 mm over two and a half metres,
  invisible at any supported zoom". The figure was asserted from memory and
  never checked, and "invisible at this zoom" is the wrong test: the rule is
  that the shape must be recognisable to someone who knows the original.

### Added

- **Vehicles export as a node hierarchy, so turrets can traverse.** A
  vehicle is now described as named rigid groups, each becoming one glTF
  node with its pivot baked into the node's translation. The Firefly is a
  hull plus a turret carrying its gun, cupola and counterweight; every
  other vehicle is a single node exactly as before. This invalidated a
  standing assumption that no node carried a transform, so the export
  validator, the bounds reader, the ground-contact check and the camera
  framing all had to learn about the hierarchy. See ADR-006.
- The Sherman's recognition marking is now the 1943 aerial recognition
  star-in-circle rather than a plain star, drawn as a star inside a white
  ring with hull colour showing between. Sourced after the original claim
  about Allied stars on British vehicles was challenged and found to be
  overstated.
- The Sherman's nose casting is spliced into the hull outline as an arc,
  with the glacis *derived* as the tangent to it, so the two are one
  continuous surface instead of a cylinder pushed through a flat plate.
- ``meshbuild.arc_points``, ``markings.ring_on_slope`` and
  ``markings.star_in_circle_on_slope``.
- ``markings.shape_on_slope`` and ``star_on_slope``, for markings on a
  surface that slopes along the vehicle's length. The recognition star sits
  on the Sherman's engine deck, so sloping that deck meant the star had to be
  projected onto it rather than drawn at a fixed height. Stowage boxes now
  use ``meshbuild.slope_plate_profile`` for the same reason.
- ``tools/view_model.py``, which opens built ``.glb`` files in Blender's GUI.
  The preview renders cannot answer "is that actually attached" or "what is
  going on round the back", which is what produced several of the corrections
  in this pass. macOS Quick Look does not preview glTF.

### Fixed

- **One Typhoon tailplane was built reversed left to right.** ``scale_end``
  always applies at the +X cap of an extrusion, which is the outboard end to
  starboard and the *inboard* end to port, so the port tailplane tapered
  toward the fuselage. It is now mirrored from the starboard one, as the wings
  already were.
- The Typhoon's tail was detached: the fin sat at z = 2.52 against a fuselage
  top of 2.45 and ran 0.8 m aft of where the fuselage ended. The tail cone now
  runs the full length.
- The Sherman's exhaust was buried inside the hull once the tail was
  straightened, contributing nothing but triangles.

### Added

- ``test_vehicle_is_not_mirrored``. Mirroring is an isometry: it preserves the
  bounding box, triangle count, axis order, lateral symmetry and ground
  contact, so every other test in the suite passes on a mirrored model.
  Vehicles now nominate a chirality marker in the registry - a material used
  by exactly one off-centre part. The Firefly uses its loader's hatch. The
  test was verified to fail by flipping the expected side.
- ``meshbuild.slope_plate_profile``, for plates lying flush on a sloped
  surface such as a glacis.
- ``glb.bounds_for_material``, which locates a single part inside an exported
  file from the accessor bounds alone.

### Notes

- Sourced the claim about Allied white stars on British vehicles, after being
  asked for a source I did not have. The marking was real, but "widely
  applied" overstated it: on British tanks it was rare and rear-turret only,
  and the ground star was 8-12 inches. A separate 1943 aerial recognition
  marking - a white star within a white circle, 15-60 inches, on horizontal
  surfaces - is the one our deck star actually matches, and it needs the
  circle adding. Recorded against git-bug 812be80.

## 2026-09-22

### Added

- Procedural vehicle asset pipeline, built by Blender from Python source under
  `assets/src/`. Three independent stages: `gltf`, `sprites`, `previews`.
- Five vehicles: Sherman Firefly VC, Willys MB Jeep, Bedford OY 3-ton lorry,
  Panzer IV Ausf. H, and a rocket-armed Hawker Typhoon Mk IB.
- Each vehicle ships as a single-mesh `.glb` and as a 16-heading orthographic
  sprite atlas with a JSON manifest carrying scale, pivot and sun metadata.
- A palette module encoding the art direction as checkable data, including the
  terrain colours the vehicles must be legible against.
- Export-time validation: orientation, bounding box against published
  dimensions, triangle budget, and a refusal to export anything carrying a node
  transform.
- `tools/legibility_sheet.py`, which magnifies the distance renders over
  terrain colours so an art change can actually be judged.
- 126 tests, run without Blender against the committed build products. They
  cover glTF structure, scale, budgets, material rules, atlas manifests, and
  whether each vehicle still stands out from terrain at 32 pixels.
- ADR-001 to ADR-005 and FDR-001 recording the decisions behind all of it.

### Notes

- The Blender-to-glTF axis mapping was measured rather than assumed. Blender
  `-Y` maps to glTF `+Z`, so vehicles are built nose along `-Y`.
- The Bevy-side orientation is documented from Bevy 0.19.1's documentation and
  has **not** been verified by running Bevy; there is no Bevy project here yet.
- The Jeep's recorded height was corrected from 1.40 m to 1.62 m: 1.40 was the
  figure for a folded windscreen, and the modelled configuration has it raised.
- The Typhoon's recorded height is the measured airborne bounding box, not the
  4.67 m quoted for it sitting on its tailwheel.

## 2026-09-22T20:45:12Z
- Project scaffold created by prepdir.
