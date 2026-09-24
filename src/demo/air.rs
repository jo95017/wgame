//! Air support: a Typhoon flies sorties against German vehicles.
//!
//! Each sortie comes in from the British rear at height, rolls in on a
//! German vehicle, dives and looses its eight RP-3 rockets in pairs, pulls
//! out and climbs away home, and after a while comes back. Rockets are
//! devastating when they hit and scatter widely, as RP-3s did; their blast
//! can wreck soft vehicles near the point of impact. Game values
//! throughout, not historical data.

use super::camera::Rig;
use super::combat::{BREW_UP_LIGHT, Dice, brew_up, dust_puff, fireball};
use super::effects::{self, EffectAssets, Fade, Flying, emitter_light};
use super::news::News;
use super::scene::TyphoonModel;
use super::units::{Motion, Vehicle};
use super::{Battlefield, MapRoot};
use crate::worldgen::HALF;
use crate::worldgen::scenario::{CameraPose, Condition, Faction, VehicleType};
use bevy::light::NotShadowCaster;
use bevy::prelude::*;

const CRUISE_SPEED: f32 = 130.0;
const DIVE_SPEED: f32 = 180.0;
/// Fastest turn, radians per second.
const TURN_RATE: f32 = 0.45;
/// Height flown to and from the target, above the ground.
const CRUISE_HEIGHT: f32 = 450.0;
/// How far short of the target the dive begins, metres.
const ROLL_IN: f32 = 1600.0;
/// Slant range at which the rockets go, metres.
const RELEASE_RANGE: f32 = 800.0;
/// Lowest the aircraft will go above the ground.
const MIN_CLEARANCE: f32 = 60.0;
/// Seconds between sorties, and before the first one of the game.
const COOLDOWN: (f32, f32) = (75.0, 110.0);
const FIRST_TURNROUND: f32 = 25.0;
const ROCKETS: u32 = 8;
/// Seconds between pairs of rockets.
const PAIR_GAP: f32 = 0.2;
const ROCKET_SPEED: f32 = 350.0;
/// Spread of rocket impacts about the aim point, metres.
const SCATTER: f32 = 14.0;
/// Within this of the impact a rocket has hit a vehicle; out to the blast
/// radius it can still wreck a soft one.
const DIRECT: f32 = 3.5;
const BLAST: f32 = 12.0;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Phase {
    /// Out of sight, waiting for the next sortie.
    Away,
    Inbound,
    Attack,
    PullOut,
    Home,
}

/// A Typhoon's sortie.
#[derive(Component)]
pub struct Sortie {
    phase: Phase,
    pos: Vec3,
    /// Unit vector the aircraft is flying along.
    dir: Vec3,
    speed: f32,
    bank: f32,
    target: Option<Entity>,
    rockets_left: u32,
    next_pair_in: f32,
    /// Seconds left of the current wait or climb.
    timer: f32,
    /// Where it comes from and goes back to, beyond the British rear edge.
    base: Vec2,
    /// Sorties flown, counting the one under way at the start.
    flown: u32,
}

/// A rocket in flight.
#[derive(Component)]
struct Rocket {
    from: Vec3,
    to: Vec3,
    age: f32,
    flight: f32,
    /// Seconds until the next puff of trail smoke.
    puff_in: f32,
}

/// Whether the camera follows the Typhoon's sorties. T toggles it.
#[derive(Resource, Default)]
pub struct FollowAir(pub bool);

pub fn plugin(app: &mut App) {
    app.init_resource::<FollowAir>()
        .add_systems(Startup, take_off.after(super::scene::setup))
        .add_systems(Update, (fly, rockets, follow).chain());
}

/// T toggles following the Typhoon.
pub fn toggle_follow(
    keys: Res<ButtonInput<KeyCode>>,
    mut following: ResMut<FollowAir>,
    mut news: MessageWriter<News>,
) {
    if keys.just_pressed(KeyCode::KeyT) {
        following.0 = !following.0;
        let words = if following.0 {
            "Following the Typhoon (T to stop)"
        } else {
            "Stopped following the Typhoon"
        };
        news.write(News(words.to_string()));
    }
}

/// While following, keeps the camera on the Typhoon's target, or on the
/// aircraft itself when it has none. It lets go while the aircraft is away.
fn follow(
    following: Res<FollowAir>,
    aircraft: Query<&Sortie>,
    vehicles: Query<&Motion>,
    mut rig: Single<&mut Rig>,
) {
    if !following.0 {
        return;
    }
    // Not on the way home: it heads off the map, and the camera would
    // follow it to the edge of the world.
    let Some(s) = aircraft
        .iter()
        .find(|s| matches!(s.phase, Phase::Inbound | Phase::Attack | Phase::PullOut))
    else {
        return;
    };
    let focus = s
        .target
        .and_then(|t| vehicles.get(t).ok())
        .map_or(s.pos.truncate(), |m| m.pos);
    rig.target = super::camera::clamp(CameraPose {
        focus,
        ..rig.target
    });
}

/// Turns `dir` towards `goal` direction by at most `max_angle` radians.
pub fn steer(dir: Vec3, goal: Vec3, max_angle: f32) -> Vec3 {
    let goal = goal.normalize_or(dir);
    let angle = dir.angle_between(goal);
    if angle <= max_angle || angle < 1e-5 {
        return goal;
    }
    let axis = dir.cross(goal).normalize_or(Vec3::Z);
    (Quat::from_axis_angle(axis, max_angle) * dir).normalize()
}

/// The aircraft's rotation flying along `dir`, banked by `bank` radians
/// (positive into a left turn). The model faces glTF +Z with +Y up and +X
/// to port.
pub fn attitude(dir: Vec3, bank: f32) -> Quat {
    let forward = dir.normalize_or(Vec3::X);
    let level_up = (Vec3::Z - forward * forward.dot(Vec3::Z)).normalize_or(Vec3::Y);
    let port = level_up.cross(forward);
    let up = level_up * bank.cos() + port * bank.sin();
    Quat::from_mat3(&Mat3::from_cols(up.cross(forward), up, forward))
}

/// The point beyond the British rear edge the aircraft flies from and to.
fn base_point(battlefield: &Battlefield) -> Vec2 {
    let sc = &battlefield.scenario;
    let rear = sc.british_rear();
    let from = sc.centroid(Faction::British);
    // Far enough along the rear direction to be off the map.
    from + rear * (2.0 * HALF + 600.0)
}

/// The Typhoon starts where the target frame shows it, just after its
/// rockets have gone: pulling out, then home.
fn take_off(
    mut commands: Commands,
    battlefield: Res<Battlefield>,
    typhoon: Single<Entity, With<TyphoonModel>>,
) {
    let ty = &battlefield.scenario.tableau.typhoon;
    commands.entity(*typhoon).insert(Sortie {
        phase: Phase::PullOut,
        pos: ty.pos,
        dir: Vec2::from_angle(ty.heading).extend(0.0),
        speed: CRUISE_SPEED,
        bank: 0.0,
        target: None,
        rockets_left: 0,
        next_pair_in: 0.0,
        timer: 6.0,
        base: base_point(&battlefield),
        flown: 1,
    });
}

/// Picks a sortie's target: a German tank if any is left, else any live
/// German vehicle.
fn choose_target(vehicles: &Query<(Entity, &Vehicle, &Motion)>, dice: &mut Dice) -> Option<Entity> {
    let live: Vec<(Entity, VehicleType)> = vehicles
        .iter()
        .filter(|(_, v, _)| v.faction == Faction::German && v.condition == Condition::Active)
        .map(|(e, v, _)| (e, v.kind))
        .collect();
    let tanks: Vec<Entity> = live
        .iter()
        .filter(|(_, k)| *k == VehicleType::PanzerIv)
        .map(|(e, _)| *e)
        .collect();
    let pool: Vec<Entity> = if tanks.is_empty() {
        live.iter().map(|(e, _)| *e).collect()
    } else {
        tanks
    };
    dice.0.pick(&pool).copied()
}

#[allow(clippy::too_many_arguments)]
fn fly(
    mut commands: Commands,
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    fx: Res<EffectAssets>,
    root: Single<Entity, With<MapRoot>>,
    mut dice: ResMut<Dice>,
    mut news: MessageWriter<News>,
    mut aircraft: Query<(&mut Sortie, &mut Transform, &mut Visibility)>,
    vehicles: Query<(Entity, &Vehicle, &Motion)>,
) {
    let dt = time.delta_secs();
    if dt <= 0.0 {
        return;
    }
    let ground = |p: Vec2| battlefield.world.height.at(p);
    for (mut s, mut transform, mut visibility) in &mut aircraft {
        let phase_before = s.phase;
        let target_at = s
            .target
            .and_then(|t| vehicles.get(t).ok())
            .filter(|(_, v, _)| v.condition == Condition::Active)
            .map(|(_, _, m)| m.pos);
        let mut goal: Option<Vec3> = None;
        match s.phase {
            Phase::Away => {
                *visibility = Visibility::Hidden;
                s.timer -= dt;
                if s.timer <= 0.0 {
                    match choose_target(&vehicles, &mut dice) {
                        Some(t) => {
                            let at = vehicles.get(t).map(|(_, _, m)| m.pos).unwrap_or(Vec2::ZERO);
                            let lateral = Vec2::from_angle(dice.0.angle()) * 400.0;
                            let start = s.base + lateral;
                            s.pos = start.extend(
                                ground(start.clamp(Vec2::splat(-HALF), Vec2::splat(HALF)))
                                    + CRUISE_HEIGHT,
                            );
                            s.dir = (at - start).normalize_or(Vec2::X).extend(0.0);
                            s.speed = CRUISE_SPEED;
                            s.target = Some(t);
                            s.rockets_left = ROCKETS;
                            s.flown += 1;
                            s.phase = Phase::Inbound;
                            debug!(
                                "Typhoon: sortie {} inbound from {:.0?} on {t:?}",
                                s.flown,
                                s.pos.truncate()
                            );
                            *visibility = Visibility::Visible;
                            if let Ok((_, v, _)) = vehicles.get(t) {
                                news.write(News(format!("Typhoon inbound on a {}", v.kind.name())));
                            }
                        }
                        None => s.timer = 20.0,
                    }
                }
                continue;
            }
            Phase::Inbound => match target_at {
                Some(at) => {
                    let approach = (at - s.pos.truncate()).normalize_or(Vec2::X);
                    let roll_in = at - approach * ROLL_IN;
                    if s.pos.truncate().distance(roll_in) < 250.0
                        || s.pos.truncate().distance(at) < ROLL_IN
                    {
                        s.phase = Phase::Attack;
                    }
                    goal = Some(roll_in.extend(ground(roll_in) + CRUISE_HEIGHT));
                }
                None => s.phase = Phase::Home,
            },
            Phase::Attack => match target_at {
                Some(at) => {
                    let aim = at.extend(ground(at) + 1.5);
                    goal = Some(aim);
                    s.speed = (s.speed + 15.0 * dt).min(DIVE_SPEED);
                    let low = s.pos.z - ground(s.pos.truncate()) < MIN_CLEARANCE * 2.0;
                    if s.pos.distance(aim) < RELEASE_RANGE && s.rockets_left > 0 {
                        s.next_pair_in -= dt;
                        if s.next_pair_in <= 0.0 {
                            s.next_pair_in = PAIR_GAP;
                            s.rockets_left -= 2;
                            let (pos, dir) = (s.pos, s.dir);
                            loose_pair(
                                &mut commands,
                                &fx,
                                *root,
                                &mut dice,
                                pos,
                                dir,
                                aim,
                                &battlefield,
                            );
                        }
                    }
                    if s.rockets_left == 0 || low {
                        s.phase = Phase::PullOut;
                        s.timer = 7.0;
                    }
                }
                None => {
                    s.phase = Phase::PullOut;
                    s.timer = 7.0;
                }
            },
            Phase::PullOut => {
                let ahead = s.pos.truncate() + s.dir.truncate().normalize_or(Vec2::X) * 1500.0;
                goal = Some(ahead.extend(ground(ahead) + CRUISE_HEIGHT));
                s.speed = (s.speed - 10.0 * dt).max(CRUISE_SPEED);
                s.timer -= dt;
                if s.timer <= 0.0 {
                    s.phase = Phase::Home;
                }
            }
            Phase::Home => {
                goal = Some(s.base.extend(
                    ground(s.base.clamp(Vec2::splat(-HALF), Vec2::splat(HALF))) + CRUISE_HEIGHT,
                ));
                let off_map = s.pos.x.abs().max(s.pos.y.abs()) > HALF + 500.0;
                if off_map || s.pos.truncate().distance(s.base) < 300.0 {
                    s.phase = Phase::Away;
                    s.target = None;
                    // The first turn-round is quick, so the player sees a
                    // strike early; later ones take their time.
                    s.timer = if s.flown == 1 {
                        FIRST_TURNROUND
                    } else {
                        dice.0.range(COOLDOWN.0, COOLDOWN.1)
                    };
                }
            }
        }

        // Never below the minimum height: climb away from the ground.
        let mut towards = goal.map_or(s.dir, |g| g - s.pos);
        if s.pos.z - ground(s.pos.truncate()) < MIN_CLEARANCE {
            towards = towards.normalize_or(s.dir) + Vec3::Z;
        }
        let before = s.dir;
        s.dir = steer(s.dir, towards, TURN_RATE * dt);
        let step = s.dir * s.speed * dt;
        s.pos += step;
        // Bank into the turn: the steady-turn bank for this rate of turn.
        let yaw_rate = before.truncate().angle_to(s.dir.truncate()) / dt;
        let wanted = (s.speed * yaw_rate / 9.81).atan().clamp(-1.2, 1.2);
        s.bank += (wanted - s.bank) * (1.0 - (-3.0 * dt).exp());
        transform.translation = s.pos;
        transform.rotation = attitude(s.dir, s.bank);
        if s.phase != phase_before {
            debug!(
                "Typhoon at {:.1} s: {:?} -> {:?} at {:.0?}, {:.0} m up",
                time.elapsed_secs(),
                phase_before,
                s.phase,
                s.pos.truncate(),
                s.pos.z - ground(s.pos.truncate())
            );
        }
    }
}

/// Looses a pair of rockets from under the wings at `aim`, each landing
/// somewhere in the scatter round it.
#[allow(clippy::too_many_arguments)]
fn loose_pair(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    dice: &mut Dice,
    pos: Vec3,
    dir: Vec3,
    aim: Vec3,
    battlefield: &Battlefield,
) {
    let port = Vec3::Z.cross(dir).normalize_or(Vec3::Y);
    for side in [-1.0f32, 1.0] {
        let rail = pos + port * side * 3.2 - Vec3::Z * 0.8;
        let off = Vec2::new(dice.0.range(-1.0, 1.0), dice.0.range(-1.0, 1.0)) * SCATTER;
        let spot = aim.truncate() + off;
        let to = spot.extend(battlefield.world.height.at(spot));
        let rocket = commands
            .spawn((
                Mesh3d(fx.ball.clone()),
                MeshMaterial3d(fx.motor.clone()),
                Transform::from_translation(rail).with_scale(Vec3::splat(0.35)),
                NotShadowCaster,
                Rocket {
                    from: rail,
                    to,
                    age: 0.0,
                    flight: rail.distance(to) / ROCKET_SPEED,
                    puff_in: 0.0,
                },
                ChildOf(root),
            ))
            .id();
        // A 0.35 m sphere, 1.54 m², at strength 300.
        commands.spawn((
            emitter_light(Vec3::new(1.0, 0.7, 0.35), 300.0, 1.54, 60.0),
            ChildOf(rocket),
        ));
    }
}

/// Flies rockets to their impact points, trailing smoke, and resolves the
/// blast.
#[allow(clippy::too_many_arguments)]
fn rockets(
    mut commands: Commands,
    time: Res<Time>,
    fx: Res<EffectAssets>,
    root: Single<Entity, With<MapRoot>>,
    mut dice: ResMut<Dice>,
    mut news: MessageWriter<News>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut flying: Query<(Entity, &mut Rocket, &mut Transform)>,
    mut vehicles: Query<(Entity, &mut Vehicle, &mut Motion)>,
) {
    let root = *root;
    let dt = time.delta_secs();
    for (entity, mut rocket, mut transform) in &mut flying {
        rocket.age += dt;
        let t = (rocket.age / rocket.flight.max(1e-3)).min(1.0);
        transform.translation = rocket.from.lerp(rocket.to, t);
        rocket.puff_in -= dt;
        if rocket.puff_in <= 0.0 && t < 1.0 {
            // Close enough together that the puffs join into a streak.
            rocket.puff_in = 0.015;
            trail_puff(
                &mut commands,
                &fx,
                &mut materials,
                root,
                transform.translation,
            );
        }
        if t < 1.0 {
            continue;
        }
        commands.entity(entity).despawn();
        let at = rocket.to;
        // A salvo lands at once, so each burst lights far less than a
        // vehicle brewing up, or together they flood the field.
        fireball(&mut commands, &fx, root, at, 6.0, BREW_UP_LIGHT / 4.0);
        dust_puff(&mut commands, &fx, &mut materials, root, at, 12.0);
        for (target, mut vehicle, mut motion) in &mut vehicles {
            let d = motion.pos.distance(at.truncate());
            if d > BLAST || vehicle.condition != Condition::Active {
                continue;
            }
            let chance = blast_kill_chance(vehicle.kind, d);
            if dice.0.f32() < chance {
                let pos = motion.pos.extend(at.z);
                brew_up(
                    &mut commands,
                    &fx,
                    root,
                    &mut news,
                    target,
                    &mut vehicle,
                    &mut motion,
                    pos,
                    "Typhoon rockets",
                );
            }
        }
    }
}

/// Chance a rocket bursting `distance` metres away destroys a vehicle.
pub fn blast_kill_chance(kind: VehicleType, distance: f32) -> f32 {
    let armoured = matches!(kind, VehicleType::Firefly | VehicleType::PanzerIv);
    match (distance <= DIRECT, armoured) {
        (true, true) => 0.75,
        (true, false) => 1.0,
        (false, _) if distance > BLAST => 0.0,
        (false, true) => 0.05,
        (false, false) if kind == VehicleType::Sdkfz251 => 0.3,
        (false, false) => 0.5,
    }
}

/// A puff of the rocket motor's grey smoke, left hanging to swell and fade.
fn trail_puff(
    commands: &mut Commands,
    fx: &EffectAssets,
    materials: &mut Assets<StandardMaterial>,
    root: Entity,
    at: Vec3,
) {
    let smoke = materials.add(StandardMaterial {
        base_color: Color::linear_rgba(0.3, 0.3, 0.29, 0.7),
        base_color_texture: Some(fx.smoke_textures[2].clone()),
        alpha_mode: AlphaMode::Blend,
        unlit: true,
        ..default()
    });
    let puff = effects::spawn_billboard(commands, fx, root, &smoke, at, 4.0, 0.0);
    commands.entity(puff).insert((
        Fade {
            fade_alpha: true,
            ..Fade::new(4.0, 1.0, 2.5)
        },
        Flying(Vec3::Z * 0.6),
    ));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn steering_turns_no_faster_than_allowed() {
        let east = Vec3::X;
        let turned = steer(east, Vec3::Y, 0.1);
        assert!((east.angle_between(turned) - 0.1).abs() < 1e-5);
        assert_eq!(
            steer(east, Vec3::new(1.0, 0.01, 0.0), 0.1),
            Vec3::new(1.0, 0.01, 0.0).normalize()
        );
    }

    #[test]
    fn level_flight_points_the_nose_along_the_path_and_the_wings_level() {
        let r = attitude(Vec3::X, 0.0);
        assert!(
            (r * Vec3::Z - Vec3::X).length() < 1e-5,
            "nose along the path"
        );
        assert!((r * Vec3::Y - Vec3::Z).length() < 1e-5, "canopy up");
        assert!(
            (r * Vec3::X - Vec3::Y).length() < 1e-5,
            "port wing to the left, north when flying east"
        );
    }

    #[test]
    fn banking_left_drops_the_port_wing() {
        let r = attitude(Vec3::X, 0.5);
        assert!((r * Vec3::X).z < 0.0, "port wing down in a left bank");
        assert!(
            (r * Vec3::Z - Vec3::X).length() < 1e-5,
            "banking keeps the nose on the path"
        );
    }

    #[test]
    fn rockets_wreck_what_they_hit_and_soft_vehicles_nearby() {
        use VehicleType::*;
        assert!(blast_kill_chance(PanzerIv, 1.0) > 0.5);
        assert_eq!(blast_kill_chance(Jeep, 1.0), 1.0);
        assert!(blast_kill_chance(Bedford, 8.0) > blast_kill_chance(PanzerIv, 8.0));
        assert_eq!(blast_kill_chance(Bedford, BLAST + 1.0), 0.0);
    }
}
