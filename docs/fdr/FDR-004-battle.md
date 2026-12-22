# FDR-004: The battle

**Status:** Active
**Last reviewed:** 2026-12-19

## Overview

The live game on the battlefield of FDR-003: the player commands vehicles
with an RTS camera while both sides fight automatically, a Typhoon flies
strikes against German vehicles, and reinforcements arrive by road. All
combat numbers are game tuning for the feel of a bocage fight, not
historical data.

## Behavior

- **Sides** (`demo/side.rs`): the player commands the British or the
  Germans, chosen with `--side` or on an opening screen that holds the game
  paused (click a side, or B / G). The opening view looks from behind the
  player's side. Only the player's vehicles can be selected; the computer
  runs the other side.
- **Camera** (`demo/camera.rs`): orbits a focus point; keys, edge pan,
  right-drag, wheel, trackpad pinch, twist, Command + two-finger swipe and
  Option + one-finger swipe. Eases to each move, stays over the ground and
  inside the map. Zooms in to 7 m and tilts down to 6 degrees there; the
  lowest tilt rises to 20 degrees as it zooms out.
- **Orders** (`demo/orders.rs`): click to select, Shift-click to add or
  remove, click the ground to move in formation, Shift-click to add
  waypoints, click an enemy to engage it, H to hold fire. Vehicles ordered
  together keep the slowest one's pace.
- **Units** (`demo/force.rs`, `demo/roster.rs`): vehicles are organised
  into named units at the start and arrive as units, with real structures
  and generic names (no real regiments). Clicking a vehicle selects its
  unit. The roster at the right lists the player's units with live strength;
  a click or 1-9 selects one, twice centres it. A group sent together moves
  in column along one route behind its most forward vehicle, then fans out
  to its formation (`orders::plan_column`). A ring marks the
  point clicked; selected vehicles show their routes.
- **Driving** (`demo/units.rs`): A* routes over the nav grid with turn-rate
  limits, turning circles for wheeled vehicles, slowing for tight turns and
  soft ground, braking to stop. Routes avoid enemy guns that could destroy
  the vehicle. An unreachable goal is approached as closely as possible.
  Vehicles queue behind slower ones going the same way and are pushed
  apart when they overlap; wrecks do not move.
- **Fighting** (`demo/combat.rs`): armed vehicles fire at the nearest
  enemy they can see and reach once reloaded, an engage order first. Hit
  chance falls with range and movement; kill chance depends on the face
  struck. Kills brew up, burn for a minute under a smoke pillar and smoke
  on as wrecks. The Firefly's turret traverses onto its target first.
- **Air** (`demo/air.rs`): Typhoon sorties from the British rear, with RP-3
  salvoes that scatter; direct hits and nearby blasts can kill. T follows.
- **Reinforcements** (`demo/reinforce.rs`): small groups per side by road
  every 150 s (first at 90 s) while a side has fewer than ten vehicles.
- **Objective** (`demo/objective.rs`): the German-held village. The British
  take it by holding it uncontested for 45 s. A computer German side moves
  up to meet British vehicles near it and brings strays home; a computer
  British side sends each idle armed vehicle into it. A panel ("take" or
  "hold") and a ring on the ground show its state. Taking it is announced; play continues.
- **Fog of war** (`demo/fog.rs`): enemy vehicles are shown only while one
  of the player's vehicles (or, for the British, the Typhoon) sees them (900 m, line of sight) and for
  8 s after; firing reveals the shooter; burning and wrecked vehicles stay
  shown. Hidden vehicles are also left off the markers, minimap and
  picking. V toggles it (F is the camera's tilt). It is the player's view
  only.
- **Interface**: the vehicle card, Tab spotting markers, a news feed,
  game speed (Space/P pause, `[` `]` speed), a minimap (north up, click to
  jump; interface panels that take the pointer block orders beneath them)
  and a controls panel (`?` or F1).
- **Captures**: `--live [--after S] [--speed X] [--follow-air]` and
  `--view X,Y,D[,PITCH[,YAW]]` capture a running battle, so new visuals can be checked
  without a person watching.

## Design Decisions

### 1. Automatic fire, with the player shaping it

**Decision:** Every armed vehicle fires by itself; the player chooses a
target (engage) or withholds fire (hold), rather than firing by hand.
**Rationale:** An RTS player manages many vehicles; firing each by hand
does not scale. The issue's "double-click to fire" was dropped because
automatic fire already does it.

### 2. Armour by face, movement spoils aim

**Decision:** Kill chance depends on front, side or rear, judged from the
target's heading; firing on the move hits a third as often, and a target
at road speed half as often.
**Rationale:** The first version killed with nearly every hit, which the
user noticed; manoeuvre and stopping to fire should matter, as they did.

### 3. One seeded RNG for the battle

**Decision:** Fire, rockets and reinforcements draw from one `Dice`
resource seeded from the world seed.
**Rationale:** The same seed with the same orders at the same moments
fights the same battle, which makes bugs reproducible.

### 4. Own picking, not mesh ray casts

**Decision:** Vehicles are picked on screen within 24 px; the ground by
marching the pointer's ray over the heightfield.
**Rationale:** The foliage is ~6M triangles; mesh ray casts would be
costly, and small distant vehicles are easier to hit on screen.

### 5. Queue behind movers, slide round the halted

**Decision:** A vehicle slows behind another only if that one is moving
the same way; halted vehicles and wrecks are obstacles that separation
pushes it round.
**Rationale:** Yielding to anything ahead deadlocks two vehicles meeting
head-on, and strands a column behind a wreck on the road.

### 6. Units, not player-made groups

**Decision:** Vehicles belong to units from the start; the player selects
units, and there are no player-defined control groups.
**Rationale:** The user preferred plausible units with plausible names to
groups made up in play; one idea of grouping is clearer than two. Names
follow real structures but no real regiment, so a fictional battle is not
pinned on real people.

### 7. Groups move in column

**Decision:** A group moves along one shared route, suited to its least
mobile vehicle, and deploys to its formation only at the end.
**Rationale:** Bocage is crossed by lanes and gates; separate routes sent
vehicles across different fields and hedges. A column keeps a unit
together and reads as one.

### 8. Camera and interface on real time

**Decision:** The camera, card and news run on real time; the battle on
virtual time.
**Rationale:** The view must still move while the game is paused.

### 9. Whatever stands between the camera and its subject is cut away

**Decision:** The view starts a third of the way to the point looked at
(at most 60 m out), and close in it aims at a vehicle's middle, not the
ground.
**Rationale:** Among bocage hedges a camera 7 to 20 m away is usually inside
a tree. Starting the view beyond it needs no search for what is in the way.
**Tradeoff:** A crown that reaches past that point is sliced open, and one
right beside the vehicle still hides it.

## Known gaps

- German behaviour is only local defence of the village: no flanking,
  withdrawal or use of cover. British behaviour is each idle tank driving
  into the village on its own, with no massing or fire and movement.
- Road speeds are recalled, not checked against sources.
- Taking the village does not end the battle, and the Germans cannot win.

## Future Work

- Richer German behaviour; an end to the battle.
