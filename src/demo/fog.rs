//! Fog of war: the player sees an enemy vehicle only while one of their
//! own live vehicles can see it (and, for the British, the Typhoon), and
//! for a few seconds after. Firing gives a vehicle away. Burning and
//! burnt-out vehicles stay in view, their smoke plain to all. V toggles the
//! fog. The computer's side is not blinded; this is the player's view only.

use super::Battlefield;
use super::combat::Shot;
use super::news::News;
use super::scene::TyphoonModel;
use super::side::Player;
use super::units::{Motion, Vehicle};
use crate::worldgen::scenario::{Condition, Faction};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;

/// Furthest a vehicle spots, metres; how long a sighting lasts,
/// seconds; how often sight is checked; how high an observer's eye is.
const SPOT_RANGE: f32 = 900.0;
const MEMORY: f32 = 8.0;
const LOOK_EVERY: f32 = 0.5;
const EYE: f32 = 2.5;

/// An enemy vehicle the player cannot currently see.
#[derive(Component)]
pub struct Concealed;

/// The fog, and how long ago each enemy vehicle was last seen.
#[derive(Resource)]
pub struct Fog {
    pub on: bool,
    since_seen: HashMap<Entity, f32>,
    look_in: f32,
}

pub fn plugin(app: &mut App) {
    app.insert_resource(Fog {
        on: true,
        since_seen: HashMap::default(),
        look_in: 0.0,
    })
    .add_systems(Update, (toggle, reveal_shooters, look, apply).chain());
}

/// Whether any observer can see `target`: within range and with a clear
/// line, as `sight` judges it.
pub fn visible_now(
    target: Vec3,
    observers: &[Vec3],
    range: f32,
    sight: impl Fn(Vec3, Vec3) -> bool,
) -> bool {
    observers
        .iter()
        .any(|&eye| eye.truncate().distance(target.truncate()) <= range && sight(eye, target))
}

/// Whether an enemy vehicle last seen `since_seen` seconds ago, in the
/// given condition, is shown.
pub fn shown(condition: Condition, since_seen: Option<f32>) -> bool {
    condition != Condition::Active || since_seen.is_some_and(|t| t < MEMORY)
}

fn toggle(keys: Res<ButtonInput<KeyCode>>, mut fog: ResMut<Fog>, mut news: MessageWriter<News>) {
    // V for visibility: F is taken by the camera's tilt.
    if keys.just_pressed(KeyCode::KeyV) {
        fog.on = !fog.on;
        news.write(News(
            if fog.on {
                "Fog of war on (V)"
            } else {
                "Fog of war off (V)"
            }
            .to_string(),
        ));
    }
}

/// A gun firing gives its vehicle away.
fn reveal_shooters(mut shots: MessageReader<Shot>, mut fog: ResMut<Fog>) {
    for shot in shots.read() {
        fog.since_seen.insert(shot.0, 0.0);
    }
}

/// Ages every sighting, and every so often looks again from each of the
/// player's vehicles and, for the British, the Typhoon.
fn look(
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    player: Res<Player>,
    mut fog: ResMut<Fog>,
    vehicles: Query<(Entity, &Vehicle, &Motion)>,
    aircraft: Query<(&Transform, &Visibility), With<TyphoonModel>>,
) {
    let dt = time.delta_secs();
    for t in fog.since_seen.values_mut() {
        *t += dt;
    }
    fog.look_in -= dt;
    if fog.look_in > 0.0 {
        return;
    }
    fog.look_in = LOOK_EVERY;
    let world = &battlefield.world;
    let eye = |p: Vec2| p.extend(world.height.at(p) + EYE);
    let mut observers: Vec<Vec3> = vehicles
        .iter()
        .filter(|(_, v, _)| v.faction == player.0 && v.condition == Condition::Active)
        .map(|(_, _, m)| eye(m.pos))
        .collect();
    if player.0 == Faction::British {
        observers.extend(
            aircraft
                .iter()
                .filter(|(_, vis)| **vis != Visibility::Hidden)
                .map(|(t, _)| t.translation),
        );
    }
    for (entity, vehicle, motion) in &vehicles {
        if vehicle.faction != player.enemy() || vehicle.condition != Condition::Active {
            continue;
        }
        let target = eye(motion.pos);
        if visible_now(target, &observers, SPOT_RANGE, |a, b| {
            world.nav.line_of_sight(a, b, &world.height)
        }) {
            fog.since_seen.insert(entity, 0.0);
        }
    }
}

/// Hides the enemy vehicles the player cannot see, and shows the rest.
fn apply(
    mut commands: Commands,
    fog: Res<Fog>,
    player: Res<Player>,
    mut vehicles: Query<(Entity, &Vehicle, &mut Visibility, Has<Concealed>)>,
) {
    for (entity, vehicle, mut visibility, concealed) in &mut vehicles {
        let hide = fog.on
            && vehicle.faction == player.enemy()
            && !shown(vehicle.condition, fog.since_seen.get(&entity).copied());
        if hide && !concealed {
            *visibility = Visibility::Hidden;
            commands.entity(entity).insert(Concealed);
        } else if !hide && concealed {
            *visibility = Visibility::Inherited;
            commands.entity(entity).remove::<Concealed>();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_vehicle_is_seen_only_within_range_and_with_a_clear_line() {
        let target = Vec3::new(0.0, 500.0, 2.5);
        let clear = |_: Vec3, _: Vec3| true;
        let blocked = |_: Vec3, _: Vec3| false;
        assert!(visible_now(
            target,
            &[Vec3::new(0.0, 0.0, 2.5)],
            900.0,
            clear
        ));
        assert!(!visible_now(
            target,
            &[Vec3::new(0.0, 0.0, 2.5)],
            900.0,
            blocked
        ));
        assert!(
            !visible_now(target, &[Vec3::new(0.0, -600.0, 2.5)], 900.0, clear),
            "out of range"
        );
        assert!(!visible_now(target, &[], 900.0, clear));
    }

    #[test]
    fn sightings_fade_but_wrecks_stay_in_view() {
        assert!(shown(Condition::Active, Some(0.0)));
        assert!(!shown(Condition::Active, Some(MEMORY + 1.0)));
        assert!(!shown(Condition::Active, None), "never seen");
        assert!(shown(Condition::Burning, None));
        assert!(shown(Condition::Wreck, None));
    }
}
