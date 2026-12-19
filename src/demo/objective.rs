//! The objective: the village the Germans hold. The British take it by
//! having vehicles in it, and no live German vehicle, for a spell. When the
//! computer has the Germans, they move up to meet British vehicles that come
//! near it; when it has the British, their idle armed vehicles advance into
//! it. A panel at the top left shows who holds it, and a ring marks it on
//! the ground. Taking it is announced but does not end the battle.

use super::Battlefield;
use super::MapRoot;
use super::combat::weapon;
use super::news::News;
use super::side::Player;
use super::units::{Motion, Vehicle};
use crate::worldgen::scenario::{Condition, Faction};
use bevy::prelude::*;

/// Seconds the British must hold the village, uncontested, to take it.
pub const HOLD_TO_TAKE: f32 = 45.0;
/// The smallest the objective zone is, metres across its radius.
const MIN_ZONE: f32 = 150.0;
/// Germans within this of the village move up to meet British vehicles
/// that come within `ALERT` of its edge; they stop this far short of them.
const DEFEND_RANGE: f32 = 800.0;
const ALERT: f32 = 250.0;
const STAND_OFF: f32 = 200.0;
/// Seconds between the computer's decisions.
const THINK_EVERY: f32 = 4.0;

/// Who has the village.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hold {
    German,
    /// British and German vehicles both in it.
    Contested,
    British,
    /// Nobody in it.
    Empty,
}

/// Who holds the zone, given the live vehicles of each side in it.
pub fn hold(british: usize, german: usize) -> Hold {
    match (british > 0, german > 0) {
        (true, true) => Hold::Contested,
        (true, false) => Hold::British,
        (false, true) => Hold::German,
        (false, false) => Hold::Empty,
    }
}

/// The battle for the village.
#[derive(Resource)]
pub struct Village {
    pub name: String,
    pub centre: Vec2,
    pub zone: f32,
    pub hold: Hold,
    /// Seconds the British have held it uncontested, so far.
    pub held_for: f32,
    pub taken: bool,
    think_in: f32,
}

#[derive(Component)]
struct Panel;

pub fn plugin(app: &mut App) {
    let objective = app
        .world()
        .resource::<Battlefield>()
        .scenario
        .objective
        .clone();
    app.insert_resource(Village {
        name: objective.name,
        centre: objective.centre,
        zone: objective.radius.max(MIN_ZONE),
        hold: Hold::German,
        held_for: 0.0,
        taken: false,
        think_in: THINK_EVERY,
    })
    .add_systems(Startup, setup)
    .add_systems(Update, (judge, defend, attack, show, mark).chain());
}

fn setup(mut commands: Commands) {
    commands.spawn((
        Panel,
        Node {
            position_type: PositionType::Absolute,
            top: px(14.0),
            left: px(16.0),
            padding: UiRect::axes(px(10.0), px(5.0)),
            border_radius: BorderRadius::all(px(4.0)),
            ..default()
        },
        BackgroundColor(Color::srgba(0.05, 0.05, 0.04, 0.75)),
        children![(
            Text::new(""),
            TextFont {
                font_size: FontSize::Px(16.0),
                ..default()
            },
            TextColor(Color::srgb(0.96, 0.94, 0.86))
        )],
    ));
}

/// Counts who is in the village and runs the clock towards its capture.
fn judge(
    time: Res<Time>,
    mut village: ResMut<Village>,
    mut news: MessageWriter<News>,
    vehicles: Query<(&Vehicle, &Motion)>,
) {
    let inside = |f: Faction| {
        vehicles
            .iter()
            .filter(|(v, m)| {
                v.faction == f
                    && v.condition == Condition::Active
                    && m.pos.distance(village.centre) <= village.zone
            })
            .count()
    };
    village.hold = hold(inside(Faction::British), inside(Faction::German));
    if village.taken {
        return;
    }
    if village.hold == Hold::British {
        village.held_for += time.delta_secs();
        if village.held_for >= HOLD_TO_TAKE {
            village.taken = true;
            news.write(News(format!("The British have taken {}", village.name)));
        }
    } else {
        village.held_for = 0.0;
    }
}

/// The computer's German plan: meet British vehicles that come near the
/// village, and bring back idle vehicles that have strayed from it.
fn defend(
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    player: Res<Player>,
    mut village: ResMut<Village>,
    mut vehicles: Query<(&Vehicle, &mut Motion)>,
) {
    if player.0 == Faction::German {
        return;
    }
    village.think_in -= time.delta_secs();
    if village.think_in > 0.0 {
        return;
    }
    village.think_in = THINK_EVERY;
    let world = &battlefield.world;
    let intruders: Vec<Vec2> = vehicles
        .iter()
        .filter(|(v, m)| {
            v.faction == Faction::British
                && v.condition == Condition::Active
                && m.pos.distance(village.centre) <= village.zone + ALERT
        })
        .map(|(_, m)| m.pos)
        .collect();
    for (vehicle, mut motion) in &mut vehicles {
        if vehicle.faction != Faction::German || !vehicle.can_move() || !motion.path.is_empty() {
            continue;
        }
        let from_centre = motion.pos.distance(village.centre);
        let goal = match plan(motion.pos, village.centre, village.zone, &intruders) {
            Some(goal) if from_centre <= DEFEND_RANGE || intruders.is_empty() => goal,
            _ => continue,
        };
        if goal.distance(motion.pos) < 20.0 {
            continue;
        }
        if let Some(path) = world
            .nav
            .find_path(motion.pos, goal, vehicle.kind.mobility(), &|_| 0.0)
        {
            motion.order(path, false);
        }
    }
}

/// The computer's British plan: every idle armed vehicle drives into the
/// village.
// ponytail: no fire and movement or waiting to mass; each tank goes in on
// its own as soon as it is idle. Coordinate them if the attack proves too
// easy to beat in detail.
fn attack(
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    player: Res<Player>,
    mut village: ResMut<Village>,
    mut vehicles: Query<(&Vehicle, &mut Motion)>,
) {
    if player.0 == Faction::British {
        return;
    }
    village.think_in -= time.delta_secs();
    if village.think_in > 0.0 {
        return;
    }
    village.think_in = THINK_EVERY;
    let world = &battlefield.world;
    for (vehicle, mut motion) in &mut vehicles {
        if vehicle.faction != Faction::British
            || !vehicle.can_move()
            || weapon(vehicle.kind).is_none()
            || !motion.path.is_empty()
        {
            continue;
        }
        let Some(goal) = assault(motion.pos, village.centre, village.zone) else {
            continue;
        };
        if let Some(path) = world
            .nav
            .find_path(motion.pos, goal, vehicle.kind.mobility(), &|_| 0.0)
        {
            motion.order(path, false);
        }
    }
}

/// Where an idle attacker at `pos` should go: well inside the village, on
/// its own side of it; or nowhere once it is there.
pub fn assault(pos: Vec2, centre: Vec2, zone: f32) -> Option<Vec2> {
    (pos.distance(centre) > zone * 0.5)
        .then(|| centre + (pos - centre).normalize_or(Vec2::X) * zone * 0.3)
}

/// Where an idle German vehicle at `pos` should go: towards the nearest
/// British intruder, stopping `STAND_OFF` short; or, with none, back into
/// the village if it has strayed out; or nowhere.
pub fn plan(pos: Vec2, centre: Vec2, zone: f32, intruders: &[Vec2]) -> Option<Vec2> {
    match intruders
        .iter()
        .min_by(|a, b| a.distance(pos).total_cmp(&b.distance(pos)))
    {
        Some(&enemy) => {
            let d = enemy.distance(pos);
            (d > STAND_OFF + 20.0).then(|| enemy + (pos - enemy).normalize_or(Vec2::X) * STAND_OFF)
        }
        None => (pos.distance(centre) > zone)
            .then(|| centre + (pos - centre).normalize_or(Vec2::X) * zone * 0.6),
    }
}

/// What the panel says to a player of `faction`.
pub fn panel_text(village: &Village, faction: Faction) -> String {
    let state = match (village.taken, village.hold) {
        (true, _) => "taken by the British".to_string(),
        (false, Hold::British) => format!(
            "British holding: {:.0} of {HOLD_TO_TAKE:.0} s",
            village.held_for
        ),
        (false, Hold::Contested) => "contested".to_string(),
        (false, Hold::German) => "held by the Germans".to_string(),
        (false, Hold::Empty) => "empty".to_string(),
    };
    let task = match faction {
        Faction::British => "take",
        Faction::German => "hold",
    };
    format!("Objective: {task} {}\n{state}", village.name)
}

fn show(
    village: Res<Village>,
    player: Res<Player>,
    panel: Single<&Children, With<Panel>>,
    mut texts: Query<&mut Text>,
) {
    if let Some(mut text) = panel.first().and_then(|&c| texts.get_mut(c).ok()) {
        let words = panel_text(&village, player.0);
        if text.0 != words {
            text.0 = words;
        }
    }
}

/// A ring on the ground round the village: red while the Germans hold it,
/// gold otherwise.
fn mark(
    mut gizmos: Gizmos,
    village: Res<Village>,
    battlefield: Res<Battlefield>,
    root: Single<&GlobalTransform, With<MapRoot>>,
) {
    let colour = match (village.taken, village.hold) {
        (false, Hold::German) => Color::srgba(1.0, 0.35, 0.25, 0.7),
        _ => Color::srgba(1.0, 0.85, 0.35, 0.7),
    };
    let segments = 96;
    let points = (0..=segments).map(|k| {
        let p = village.centre
            + Vec2::from_angle(k as f32 / segments as f32 * std::f32::consts::TAU) * village.zone;
        root.affine()
            .transform_point3(p.extend(battlefield.world.height.at(p) + 1.5))
    });
    gizmos.linestrip(points, colour);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_zone_is_held_by_whoever_alone_is_in_it() {
        assert_eq!(hold(2, 0), Hold::British);
        assert_eq!(hold(2, 1), Hold::Contested);
        assert_eq!(hold(0, 1), Hold::German);
        assert_eq!(hold(0, 0), Hold::Empty);
    }

    #[test]
    fn germans_meet_intruders_short_of_them_and_otherwise_come_home() {
        let centre = Vec2::ZERO;
        let enemy = Vec2::new(0.0, 500.0);
        let goal = plan(Vec2::ZERO, centre, 150.0, &[enemy]).unwrap();
        assert!(
            (goal.distance(enemy) - STAND_OFF).abs() < 1e-3,
            "stops short: {goal}"
        );
        assert!(
            plan(Vec2::new(0.0, 350.0), centre, 150.0, &[enemy]).is_none(),
            "already close enough"
        );
        let home = plan(Vec2::new(600.0, 0.0), centre, 150.0, &[]).unwrap();
        assert!(home.length() < 150.0, "back inside the village: {home}");
        assert!(
            plan(Vec2::new(50.0, 0.0), centre, 150.0, &[]).is_none(),
            "already home"
        );
    }

    #[test]
    fn the_panel_counts_down_the_hold() {
        let mut v = Village {
            name: "Ste-Marie".into(),
            centre: Vec2::ZERO,
            zone: 150.0,
            hold: Hold::British,
            held_for: 12.4,
            taken: false,
            think_in: 0.0,
        };
        assert_eq!(
            panel_text(&v, Faction::British),
            "Objective: take Ste-Marie\nBritish holding: 12 of 45 s"
        );
        assert!(panel_text(&v, Faction::German).starts_with("Objective: hold Ste-Marie"));
        v.taken = true;
        assert!(panel_text(&v, Faction::British).ends_with("taken by the British"));
    }

    #[test]
    fn attackers_drive_well_into_the_village_and_then_stop() {
        let goal = assault(Vec2::new(0.0, 900.0), Vec2::ZERO, 150.0).unwrap();
        assert!(goal.length() < 75.0, "well inside: {goal}");
        assert!(goal.y > 0.0, "on the side it came from: {goal}");
        assert!(assault(Vec2::new(0.0, 60.0), Vec2::ZERO, 150.0).is_none());
    }
}
