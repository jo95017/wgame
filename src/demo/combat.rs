//! Fighting: every armed vehicle fires at the nearest enemy it can see and
//! reach, rounds fly as tracers, and hits can brew a vehicle up.
//!
//! The numbers here (ranges, reloads, hit and kill chances) are game tuning
//! for the feel of a bocage fight, not historical ballistics. The same seed
//! fights the same battle, given the same orders at the same moments.

use super::effects::{self, EffectAssets, Fade, Flying};
use super::news::News;
use super::scene::Burnt;
use super::units::{Motion, Vehicle, side};
use super::{Battlefield, MapRoot};
use crate::worldgen::rng::Rng;
use crate::worldgen::scenario::{Condition, VehicleType};
use bevy::prelude::*;
use bevy::world_serialization::WorldInstanceReady;

/// Height of a gun above the ground, and of the point it aims at, metres.
const GUN_HEIGHT: f32 = 2.2;
const AIM_HEIGHT: f32 = 1.5;
/// Light of a vehicle brewing up, lumens.
pub const BREW_UP_LIGHT: f32 = 3.0e8;
/// How long a vehicle burns before the fire dies, seconds.
const BURN_TIME: f32 = 60.0;
/// How long a muzzle flash lasts, seconds.
const FLASH_TIME: f32 = 0.09;

/// What a weapon can do. Game values, not historical data.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WeaponSpec {
    /// Furthest it engages, metres.
    pub range: f32,
    /// Seconds between shots.
    pub reload: f32,
    /// Chance to hit at 100 m and at full range; straight between.
    pub hit_near: f32,
    pub hit_far: f32,
    /// How fast its tracer flies, m/s: slower than a real round, so a shot
    /// can be followed by eye.
    pub tracer_speed: f32,
    /// A tank gun rather than a machine gun.
    pub gun: bool,
}

/// The weapon a kind of vehicle carries, if any. Jeeps and lorries are
/// unarmed here; the Typhoon attacks separately.
pub fn weapon(kind: VehicleType) -> Option<WeaponSpec> {
    let tank_gun = WeaponSpec {
        range: 850.0,
        reload: 7.5,
        hit_near: 0.85,
        hit_far: 0.25,
        tracer_speed: 450.0,
        gun: true,
    };
    match kind {
        VehicleType::Firefly | VehicleType::PanzerIv => Some(tank_gun),
        VehicleType::Sdkfz251 => Some(WeaponSpec {
            range: 500.0,
            reload: 2.5,
            hit_near: 0.6,
            hit_far: 0.15,
            tracer_speed: 600.0,
            gun: false,
        }),
        VehicleType::Jeep | VehicleType::Bedford | VehicleType::Typhoon => None,
    }
}

/// Chance a shot at `distance` metres hits.
///
/// Movement spoils aim. Tanks of the period had no stabilised guns, so
/// firing on the move hits a third as often; a moving target is harder to
/// lay on, down to half as often at road speed.
pub fn hit_chance(w: &WeaponSpec, distance: f32, shooter_speed: f32, target_speed: f32) -> f32 {
    let t = ((distance - 100.0) / (w.range - 100.0).max(1.0)).clamp(0.0, 1.0);
    let steady = w.hit_near + (w.hit_far - w.hit_near) * t;
    let own = if shooter_speed > 0.5 { 1.0 / 3.0 } else { 1.0 };
    let theirs = 1.0 - 0.5 * (target_speed / 10.0).clamp(0.0, 1.0);
    steady * own * theirs
}

/// Which face of a vehicle a shot strikes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Face {
    Front,
    Side,
    Rear,
}

/// The face of a vehicle at `target` heading `heading` (radians
/// anticlockwise from east) that a shooter at `shooter` sees: the front
/// within 50 degrees of its nose, the rear beyond 130.
pub fn face(target: Vec2, heading: f32, shooter: Vec2) -> Face {
    let to_shooter = (shooter - target).normalize_or(Vec2::X);
    let off_nose = Vec2::from_angle(heading)
        .dot(to_shooter)
        .clamp(-1.0, 1.0)
        .acos()
        .to_degrees();
    match off_nose {
        a if a <= 50.0 => Face::Front,
        a if a >= 130.0 => Face::Rear,
        _ => Face::Side,
    }
}

/// Chance a hit from `shooter`'s weapon on `target`'s `face` destroys it.
/// Tanks are thickest in front, so a head-on fight takes several hits and a
/// flank shot usually decides it. The Firefly's 17-pounder was the Allied
/// answer to German armour, so it is the surer killer of the two tanks; a
/// machine gun only threatens soft vehicles.
pub fn kill_chance(shooter: VehicleType, target: VehicleType, face: Face) -> f32 {
    use Face::*;
    use VehicleType::*;
    let by_face = |front: f32, side: f32, rear: f32| match face {
        Front => front,
        Side => side,
        Rear => rear,
    };
    match (shooter, target) {
        (Firefly, PanzerIv) => by_face(0.55, 0.85, 0.95),
        (PanzerIv, Firefly) => by_face(0.40, 0.80, 0.90),
        // Tank against tank of its own kind: as the weaker case.
        (Firefly | PanzerIv, Firefly | PanzerIv) => by_face(0.40, 0.80, 0.90),
        (Firefly | PanzerIv, Sdkfz251) => by_face(0.85, 0.95, 0.95),
        (Firefly | PanzerIv, _) => 0.95,
        (Sdkfz251, Jeep | Bedford) => 0.35,
        (Sdkfz251, Sdkfz251) => 0.05,
        _ => 0.0,
    }
}

/// A gun has just fired, from this vehicle.
#[derive(Message, Clone, Copy, Debug)]
pub struct Shot(pub Entity);

/// A vehicle's gun: seconds until it can fire again.
#[derive(Component)]
pub struct Gun {
    pub spec: WeaponSpec,
    pub ready_in: f32,
    /// A target ordered by the player, engaged in preference to any other
    /// whenever it can be seen and reached.
    pub focus: Option<Entity>,
    /// Holding fire: silent until an enemy comes within `HOLD_RANGE`.
    pub hold: bool,
    /// Where the current target is, for a turret to follow.
    pub aim: Option<Vec2>,
}

/// A turret that traverses: its model node, that node's resting rotation,
/// and how far round it is from dead ahead (radians, anticlockwise).
#[derive(Component)]
pub struct Turret {
    node: Entity,
    rest: Quat,
    pub angle: f32,
}

/// Fastest a turret traverses, radians per second, and how close to its
/// target it must be before the gun fires.
const TRAVERSE_RATE: f32 = 0.42;
const LAID_ON: f32 = 3.0 * std::f32::consts::PI / 180.0;
/// How close an enemy must come before a vehicle holding fire opens up.
pub const HOLD_RANGE: f32 = 250.0;
/// Extra route cost per metre deep inside an enemy gun's reach, falling
/// to nothing at the edge of its range.
const DANGER_WEIGHT: f32 = 3.0;

/// Wraps an angle into [-pi, pi).
fn wrap(a: f32) -> f32 {
    (a + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI
}

/// Whether `shooter`'s weapon can destroy `target` from any side.
pub fn threatens(shooter: VehicleType, target: VehicleType) -> bool {
    weapon(shooter).is_some()
        && [Face::Front, Face::Side, Face::Rear]
            .iter()
            .any(|&f| kill_chance(shooter, target, f) > 0.0)
}

/// Route cost per metre at `p` from enemy guns, given as `(position,
/// range)`: highest close in, nothing out of range.
pub fn danger(p: Vec2, threats: &[(Vec2, f32)]) -> f32 {
    threats
        .iter()
        .map(|&(q, range)| {
            let d = p.distance(q);
            if d < range {
                DANGER_WEIGHT * (1.0 - d / range)
            } else {
                0.0
            }
        })
        .sum()
}

/// A round in flight from `from` to `to`, arriving after `flight` seconds.
#[derive(Component)]
struct Round {
    from: Vec3,
    to: Vec3,
    age: f32,
    flight: f32,
    /// The vehicle it will hit, if it hits, and whether that destroys it.
    hit: Option<(Entity, bool)>,
    gun: bool,
    /// Who fired it, for the news.
    shooter: VehicleType,
}

/// A burning vehicle: its flames and their light, and how long they have left.
#[derive(Component)]
pub struct OnFire {
    left: f32,
    flames: Vec<Entity>,
}

/// The battle's dice.
#[derive(Resource)]
pub struct Dice(pub Rng);

/// Needs the `Battlefield` resource inserted first, for the battle's seed.
pub fn plugin(app: &mut App) {
    let seed = app.world().resource::<Battlefield>().world.seed;
    app.insert_resource(Dice(Rng::new(seed ^ 0xC0_4BA7)))
        .add_message::<Shot>()
        .add_observer(arm)
        .add_observer(fit_turret)
        .add_systems(Update, (fire, traverse, fly, ignite, burn_down).chain());
}

/// Gives every armed vehicle its gun as it arrives, loaded at a random
/// point in its reload so the opening shots do not all go off together.
fn arm(
    add: On<Add, Vehicle>,
    mut commands: Commands,
    vehicles: Query<&Vehicle>,
    mut dice: ResMut<Dice>,
) {
    if let Ok(vehicle) = vehicles.get(add.entity)
        && let Some(spec) = weapon(vehicle.kind)
    {
        let ready_in = dice.0.range(0.5, spec.reload);
        commands.entity(add.entity).insert(Gun {
            spec,
            ready_in,
            focus: None,
            hold: false,
            aim: None,
        });
    }
}

/// The nearest enemy a shooter at `from` can see and reach, as `(index,
/// distance)` into `targets`, which are `(position, is an enemy)`. Sight is
/// checked nearest first, and only as far as needed, since it is the costly
/// test.
pub fn choose_target(
    from: Vec2,
    range: f32,
    targets: &[(Vec2, bool)],
    visible: impl Fn(usize) -> bool,
) -> Option<(usize, f32)> {
    let mut near: Vec<(usize, f32)> = targets
        .iter()
        .enumerate()
        .filter(|(_, (_, enemy))| *enemy)
        .map(|(i, (p, _))| (i, p.distance(from)))
        .filter(|&(_, d)| d <= range)
        .collect();
    near.sort_by(|a, b| a.1.total_cmp(&b.1));
    near.into_iter().find(|&(i, _)| visible(i))
}

/// Guns that are loaded fire at the nearest enemy they can see and reach.
#[allow(clippy::too_many_arguments)]
fn fire(
    mut commands: Commands,
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    fx: Res<EffectAssets>,
    root: Single<Entity, With<MapRoot>>,
    mut dice: ResMut<Dice>,
    mut shooters: Query<(Entity, &Vehicle, &Motion, &mut Gun, Option<&Turret>)>,
    targets: Query<(Entity, &Vehicle, &Motion)>,
    mut shots: MessageWriter<Shot>,
) {
    let world = &battlefield.world;
    let dt = time.delta_secs();
    // Each live vehicle: entity, what it is, where, which way it faces, how fast.
    let live: Vec<(Entity, Vehicle, Vec2, f32, f32)> = targets
        .iter()
        .filter(|(_, v, _)| v.condition == Condition::Active)
        .map(|(e, v, m)| (e, *v, m.pos, m.heading, m.speed))
        .collect();
    for (shooter_entity, shooter, motion, mut gun, turret) in &mut shooters {
        gun.ready_in -= dt;
        if gun.ready_in > 0.0 || shooter.condition != Condition::Active {
            continue;
        }
        if gun.focus.is_some_and(|f| !live.iter().any(|l| l.0 == f)) {
            gun.focus = None;
        }
        let range = if gun.hold {
            gun.spec.range.min(HOLD_RANGE)
        } else {
            gun.spec.range
        };
        let eye = motion.pos.extend(world.height.at(motion.pos) + GUN_HEIGHT);
        let candidates: Vec<(Vec2, bool)> = live
            .iter()
            .map(|(_, v, p, _, _)| (*p, v.faction != shooter.faction))
            .collect();
        let seen = |i: usize| {
            let p = live[i].2;
            world.nav.line_of_sight(
                eye,
                p.extend(world.height.at(p) + AIM_HEIGHT),
                &world.height,
            )
        };
        // An ordered target first, at full range even when holding fire.
        let focused = gun
            .focus
            .and_then(|f| live.iter().position(|l| l.0 == f))
            .map(|i| (i, live[i].2.distance(motion.pos)))
            .filter(|&(i, d)| d <= gun.spec.range && seen(i));
        let Some((i, distance)) =
            focused.or_else(|| choose_target(motion.pos, range, &candidates, seen))
        else {
            // Nothing in sight: look again shortly rather than every frame.
            gun.aim = None;
            gun.ready_in = 0.5;
            continue;
        };
        gun.aim = Some(live[i].2);
        // A turret must come round onto the target before the gun fires.
        if let Some(t) = turret {
            let wanted = wrap((live[i].2 - motion.pos).to_angle() - motion.heading);
            if wrap(wanted - t.angle).abs() > LAID_ON {
                gun.ready_in = 0.1;
                continue;
            }
        }
        let (target, victim, at, their_heading, their_speed) = live[i];
        let dice = &mut dice.0;
        gun.ready_in = gun.spec.reload * dice.range(0.85, 1.15);

        let aim = at.extend(world.height.at(at) + AIM_HEIGHT);
        let hits = dice.f32() < hit_chance(&gun.spec, distance, motion.speed, their_speed);
        let struck = face(at, their_heading, motion.pos);
        let (to, hit) = if hits {
            (
                aim,
                Some((
                    target,
                    dice.f32() < kill_chance(shooter.kind, victim.kind, struck),
                )),
            )
        } else {
            // A miss falls short or long, and a little to one side.
            let along = (at - motion.pos).normalize_or(Vec2::X);
            let side = Vec2::new(-along.y, along.x);
            let spot = at + along * dice.range(-35.0, 45.0) + side * dice.range(-8.0, 8.0);
            (spot.extend(world.height.at(spot)), None)
        };
        let dir = (to - eye).normalize_or(Vec3::X);
        let muzzle = eye + dir * 4.0;
        for part in effects::spawn_flash(&mut commands, &fx, *root, muzzle, dir) {
            commands
                .entity(part)
                .insert(Fade::new(FLASH_TIME, 1.0, 1.0));
        }
        shots.write(Shot(shooter_entity));
        let round = effects::spawn_tracer(&mut commands, &fx, *root, muzzle, dir, 0.0);
        commands.entity(round).insert(Round {
            from: muzzle,
            to,
            age: 0.0,
            flight: muzzle.distance(to) / gun.spec.tracer_speed,
            hit,
            gun: gun.spec.gun,
            shooter: shooter.kind,
        });
    }
}

/// Moves rounds along, and lands them: a destroyed vehicle brews up, a hit
/// that does not destroy sparks off the armour, a miss throws up the mud.
#[allow(clippy::too_many_arguments)]
fn fly(
    mut commands: Commands,
    time: Res<Time>,
    fx: Res<EffectAssets>,
    root: Single<Entity, With<MapRoot>>,
    mut rounds: Query<(Entity, &mut Round, &mut Transform)>,
    mut vehicles: Query<(&mut Vehicle, &mut Motion)>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut news: MessageWriter<News>,
) {
    let root = *root;
    for (entity, mut round, mut transform) in &mut rounds {
        round.age += time.delta_secs();
        let t = (round.age / round.flight.max(1e-3)).min(1.0);
        transform.translation = round.from.lerp(round.to, t);
        if t < 1.0 {
            continue;
        }
        commands.entity(entity).despawn();
        match round.hit {
            Some((target, true)) => {
                if let Ok((mut vehicle, mut motion)) = vehicles.get_mut(target) {
                    let by = format!("a {}", round.shooter.name());
                    brew_up(
                        &mut commands,
                        &fx,
                        root,
                        &mut news,
                        target,
                        &mut vehicle,
                        &mut motion,
                        round.to,
                        &by,
                    );
                }
            }
            Some((_, false)) => {
                // A glancing hit: a brief spray of sparks off the armour.
                effects::spawn_sparks(&mut commands, &fx, root, round.to, Some(0.4));
            }
            None => {
                let size = if round.gun { 7.0 } else { 2.0 };
                dust_puff(&mut commands, &fx, &mut materials, root, round.to, size);
            }
        }
    }
}

/// Destroys a vehicle, if it is not already: it brews up in a fireball,
/// stops, drops its orders and is charred, and the news says what did it.
#[allow(clippy::too_many_arguments)]
pub fn brew_up(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    news: &mut MessageWriter<News>,
    target: Entity,
    vehicle: &mut Vehicle,
    motion: &mut Motion,
    at: Vec3,
    by: &str,
) {
    if vehicle.condition != Condition::Active {
        return;
    }
    vehicle.condition = Condition::Burning;
    news.write(News(format!(
        "{} ({}) destroyed by {by}",
        vehicle.kind.name(),
        side(vehicle.faction)
    )));
    motion.order(Vec::new(), false);
    motion.speed = 0.0;
    commands.entity(target).insert(Burnt);
    fireball(commands, fx, root, at, 4.0, BREW_UP_LIGHT);
}

/// A hot flash swelling and dying in a second, lighting the ground round
/// it with `light` lumens, with debris sparks thrown out.
pub fn fireball(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    at: Vec3,
    size: f32,
    light: f32,
) {
    let ball =
        effects::spawn_billboard(commands, fx, root, &fx.fire, at + Vec3::Z * 2.0, size, 0.0);
    commands.entity(ball).insert(Fade::new(1.0, 1.0, 4.0));
    commands.spawn((
        PointLight {
            color: Color::srgb(1.0, 0.6, 0.3),
            intensity: light,
            range: 200.0,
            ..default()
        },
        Transform::from_translation(at + Vec3::Z * 4.0),
        Fade::new(0.35, 1.0, 1.0),
        ChildOf(root),
    ));
    effects::spawn_sparks(commands, fx, root, at, Some(1.2));
}

/// Mud and smoke thrown up where a round lands, `size` metres across, with
/// its own material so it can fade.
pub fn dust_puff(
    commands: &mut Commands,
    fx: &EffectAssets,
    materials: &mut Assets<StandardMaterial>,
    root: Entity,
    at: Vec3,
    size: f32,
) {
    let dust = materials.add(StandardMaterial {
        base_color: Color::linear_rgba(0.12, 0.1, 0.07, 0.9),
        base_color_texture: Some(fx.smoke_textures[1].clone()),
        alpha_mode: AlphaMode::Blend,
        unlit: true,
        ..default()
    });
    let puff = effects::spawn_billboard(
        commands,
        fx,
        root,
        &dust,
        at + Vec3::Z * size * 0.4,
        size,
        0.0,
    );
    commands.entity(puff).insert((
        Fade {
            fade_alpha: true,
            ..Fade::new(2.5, 1.0, 2.2)
        },
        Flying(Vec3::Z * 1.5),
    ));
}

/// Fits a turret to a vehicle whose model has a turret node (named, as the
/// asset pipeline names them, `<vehicle>_turret`), once the model has
/// spawned. The node's origin is its turret ring (ADR-006), so it turns in
/// place.
fn fit_turret(
    ready: On<WorldInstanceReady>,
    mut commands: Commands,
    guns: Query<(), With<Gun>>,
    children: Query<&Children>,
    names: Query<(&Name, &Transform)>,
) {
    if !guns.contains(ready.entity) {
        return;
    }
    for part in children.iter_descendants(ready.entity) {
        if let Ok((name, transform)) = names.get(part)
            && name.as_str().ends_with("turret")
        {
            debug!("turret fitted to {:?}", ready.entity);
            commands.entity(ready.entity).insert(Turret {
                node: part,
                rest: transform.rotation,
                angle: 0.0,
            });
            return;
        }
    }
}

/// Swings turrets round towards their targets, and back to the front when
/// there is none, at a limited rate.
fn traverse(
    time: Res<Time>,
    mut turrets: Query<(&Motion, &Gun, &mut Turret)>,
    mut nodes: Query<&mut Transform>,
) {
    let step = TRAVERSE_RATE * time.delta_secs();
    for (motion, gun, mut turret) in &mut turrets {
        let wanted = gun
            .aim
            .map_or(0.0, |a| wrap((a - motion.pos).to_angle() - motion.heading));
        turret.angle = wrap(turret.angle + wrap(wanted - turret.angle).clamp(-step, step));
        if let Ok(mut node) = nodes.get_mut(turret.node) {
            // The model's up is +Y; a positive turn about it swings the gun
            // to port, anticlockwise, as the angle counts.
            node.rotation = Quat::from_rotation_y(turret.angle) * turret.rest;
        }
    }
}

/// Sets a newly burning vehicle alight: flames, light and a smoke pillar.
fn ignite(
    mut commands: Commands,
    battlefield: Res<Battlefield>,
    fx: Res<EffectAssets>,
    root: Single<Entity, With<MapRoot>>,
    burning: Query<(Entity, &Vehicle, &Motion), Without<OnFire>>,
) {
    for (entity, vehicle, motion) in &burning {
        if vehicle.condition != Condition::Burning {
            continue;
        }
        let base = motion
            .pos
            .extend(battlefield.world.height.at(motion.pos) + 2.0);
        let flames = effects::spawn_burning(&mut commands, &fx, *root, base, entity.to_bits());
        commands.entity(entity).insert(OnFire {
            left: BURN_TIME,
            flames,
        });
    }
}

/// Puts fires out when they have burnt down: the vehicle is a wreck, still
/// smoking.
fn burn_down(
    mut commands: Commands,
    time: Res<Time>,
    mut fires: Query<(&mut OnFire, &mut Vehicle)>,
) {
    for (mut fire, mut vehicle) in &mut fires {
        if vehicle.condition != Condition::Burning {
            continue;
        }
        fire.left -= time.delta_secs();
        if fire.left <= 0.0 {
            vehicle.condition = Condition::Wreck;
            for &flame in &fire.flames {
                commands.entity(flame).despawn();
            }
            fire.flames.clear();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hits_get_rarer_with_range() {
        let w = weapon(VehicleType::Firefly).unwrap();
        assert_eq!(hit_chance(&w, 50.0, 0.0, 0.0), w.hit_near);
        assert_eq!(hit_chance(&w, w.range, 0.0, 0.0), w.hit_far);
        assert!(hit_chance(&w, 400.0, 0.0, 0.0) < hit_chance(&w, 200.0, 0.0, 0.0));
    }

    #[test]
    fn movement_spoils_aim_on_both_sides() {
        let w = weapon(VehicleType::PanzerIv).unwrap();
        let still = hit_chance(&w, 300.0, 0.0, 0.0);
        assert!(
            (hit_chance(&w, 300.0, 5.0, 0.0) - still / 3.0).abs() < 1e-5,
            "firing on the move"
        );
        assert!(
            (hit_chance(&w, 300.0, 0.0, 20.0) - still / 2.0).abs() < 1e-5,
            "target at speed"
        );
        assert!(
            hit_chance(&w, 300.0, 0.0, 4.0) < still
                && hit_chance(&w, 300.0, 0.0, 4.0) > still / 2.0
        );
    }

    #[test]
    fn the_firefly_is_the_surer_tank_killer_and_machine_guns_spare_tanks() {
        use VehicleType::*;
        for f in [Face::Front, Face::Side, Face::Rear] {
            assert!(kill_chance(Firefly, PanzerIv, f) > kill_chance(PanzerIv, Firefly, f));
            assert_eq!(kill_chance(Sdkfz251, Firefly, f), 0.0);
            assert_eq!(kill_chance(Jeep, PanzerIv, f), 0.0);
        }
        assert!(kill_chance(Sdkfz251, Jeep, Face::Side) > 0.0);
        assert!(weapon(Jeep).is_none() && weapon(Bedford).is_none());
    }

    #[test]
    fn the_nearest_visible_enemy_in_range_is_chosen() {
        let targets = [
            (Vec2::new(100.0, 0.0), false), // a friend, nearest of all
            (Vec2::new(200.0, 0.0), true),  // nearest enemy, but hidden
            (Vec2::new(300.0, 0.0), true),  // the one to shoot
            (Vec2::new(250.0, 0.0), true),  // nearer, but out of range
        ];
        let (i, d) = choose_target(Vec2::ZERO, 320.0, &targets[..3], |i| i != 1).unwrap();
        assert_eq!((i, d), (2, 300.0));
        assert!(choose_target(Vec2::ZERO, 240.0, &targets[..3], |i| i != 1).is_none());
        assert_eq!(
            choose_target(Vec2::ZERO, 1000.0, &targets, |i| i != 1)
                .unwrap()
                .0,
            3
        );
    }

    #[test]
    fn a_tank_is_hardest_to_kill_from_the_front() {
        use VehicleType::*;
        let (front, side, rear) = (
            kill_chance(Firefly, PanzerIv, Face::Front),
            kill_chance(Firefly, PanzerIv, Face::Side),
            kill_chance(Firefly, PanzerIv, Face::Rear),
        );
        assert!(front < side && side < rear);
        assert!(front < 0.6, "a head-on hit should often fail to kill");
    }

    #[test]
    fn the_face_struck_follows_the_target_heading() {
        // A target at the origin facing east.
        assert_eq!(face(Vec2::ZERO, 0.0, Vec2::new(100.0, 10.0)), Face::Front);
        assert_eq!(face(Vec2::ZERO, 0.0, Vec2::new(0.0, 100.0)), Face::Side);
        assert_eq!(face(Vec2::ZERO, 0.0, Vec2::new(-100.0, -5.0)), Face::Rear);
        // Turned to face north, the same eastern shooter now sees its side.
        assert_eq!(
            face(
                Vec2::ZERO,
                std::f32::consts::FRAC_PI_2,
                Vec2::new(100.0, 10.0)
            ),
            Face::Side
        );
    }

    #[test]
    fn danger_is_worst_close_to_a_gun_and_nothing_beyond_its_reach() {
        let threats = [(Vec2::ZERO, 500.0)];
        assert!(danger(Vec2::new(100.0, 0.0), &threats) > danger(Vec2::new(400.0, 0.0), &threats));
        assert_eq!(danger(Vec2::new(600.0, 0.0), &threats), 0.0);
        assert!((danger(Vec2::ZERO, &threats) - DANGER_WEIGHT).abs() < 1e-6);
    }

    #[test]
    fn machine_guns_threaten_lorries_but_not_tanks() {
        use VehicleType::*;
        assert!(threatens(Sdkfz251, Bedford));
        assert!(!threatens(Sdkfz251, Firefly));
        assert!(threatens(PanzerIv, Firefly));
        assert!(!threatens(Jeep, PanzerIv));
    }
}
