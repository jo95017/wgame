//! Reinforcements: every few minutes each side is sent a small group, which
//! arrives by road at its own rear edge of the map and drives up to its
//! side's position. British arrivals then wait for orders.

use super::force::{Roll, form};
use super::news::News;
use super::orders::{formation, least_mobile, plan_column};
use super::scene::spawn_vehicle;
use super::units::{Motion, Vehicle, pace_for, side};
use super::{Battlefield, MapRoot};
use crate::worldgen::HALF;
use crate::worldgen::geom::Polyline;
use crate::worldgen::scenario::{Condition, Faction, VehicleType};
use bevy::prelude::*;

/// When the first groups arrive, and then how often, seconds.
const FIRST: f32 = 90.0;
const EVERY: f32 = 150.0;
/// A side is sent nobody while it has this many live vehicles.
const CAP: usize = 10;
/// How far inside the map edge a group appears, and the gap between its
/// vehicles in column, metres.
const EDGE_INSET: f32 = 40.0;
const COLUMN_GAP: f32 = 14.0;

/// Seconds until the next groups, and how many have come.
#[derive(Resource)]
struct Schedule {
    next_in: f32,
    waves: usize,
}

pub fn plugin(app: &mut App) {
    app.insert_resource(Schedule {
        next_in: FIRST,
        waves: 0,
    })
    .add_systems(Update, arrive);
}

/// The vehicles in a side's `wave`th group, one unit of one kind; the
/// kinds take turns.
pub fn group(faction: Faction, wave: usize) -> Vec<VehicleType> {
    use VehicleType::*;
    match (faction, wave % 2) {
        (Faction::British, 0) => vec![Firefly; 3],
        (Faction::British, _) => vec![Bedford; 2],
        (Faction::German, 0) => vec![PanzerIv; 2],
        (Faction::German, _) => vec![Sdkfz251; 2],
    }
}

/// Where a side's reinforcements come on: the point on any road furthest
/// towards `rear`, at least `EDGE_INSET` inside the map, with the direction
/// along the road that leads inwards.
pub fn entry_point(roads: &[&Polyline], rear: Vec2) -> Option<(Vec2, Vec2)> {
    let reach = HALF - EDGE_INSET;
    let mut best: Option<(f32, Vec2, Vec2)> = None;
    for line in roads {
        let length = line.length();
        let steps = (length / 10.0).ceil().max(1.0) as usize;
        for k in 0..=steps {
            let s = length * k as f32 / steps as f32;
            let p = line.point_at(s);
            if p.x.abs() > reach || p.y.abs() > reach {
                continue;
            }
            let score = p.dot(rear);
            if best.is_none_or(|b| score > b.0) {
                let tangent = line.tangent_at(s);
                let inwards = if tangent.dot(rear) > 0.0 {
                    -tangent
                } else {
                    tangent
                };
                best = Some((score, p, inwards));
            }
        }
    }
    best.map(|(_, p, dir)| (p, dir))
}

/// The compass point a direction on the map leans towards (x east, y
/// north).
pub fn compass(dir: Vec2) -> &'static str {
    const POINTS: [&str; 8] = [
        "east",
        "north-east",
        "north",
        "north-west",
        "west",
        "south-west",
        "south",
        "south-east",
    ];
    let eighth = (dir.to_angle() / (std::f32::consts::TAU / 8.0)).round() as i32;
    POINTS[eighth.rem_euclid(8) as usize]
}

/// A short list of what arrived: "2 x Sherman Firefly VC, Willys MB Jeep".
/// Plain "x": Bevy's built-in font has no multiplication sign.
pub fn roll_call(kinds: &[VehicleType]) -> String {
    let mut seen: Vec<(VehicleType, usize)> = Vec::new();
    for &k in kinds {
        match seen.iter_mut().find(|(s, _)| *s == k) {
            Some(entry) => entry.1 += 1,
            None => seen.push((k, 1)),
        }
    }
    seen.iter()
        .map(|(k, n)| {
            if *n > 1 {
                format!("{n} x {}", k.name())
            } else {
                k.name().to_string()
            }
        })
        .collect::<Vec<_>>()
        .join(", ")
}

#[allow(clippy::too_many_arguments)]
fn arrive(
    mut commands: Commands,
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    assets: Res<AssetServer>,
    root: Single<Entity, With<MapRoot>>,
    mut schedule: ResMut<Schedule>,
    mut news: MessageWriter<News>,
    mut roll: ResMut<Roll>,
    vehicles: Query<&Vehicle>,
) {
    schedule.next_in -= time.delta_secs();
    if schedule.next_in > 0.0 {
        return;
    }
    schedule.next_in = EVERY;
    let wave = schedule.waves;
    schedule.waves += 1;
    let world = &battlefield.world;
    let sc = &battlefield.scenario;
    let roads: Vec<&Polyline> = world.roads.iter().map(|r| &r.line).collect();
    for faction in [Faction::British, Faction::German] {
        let alive = vehicles
            .iter()
            .filter(|v| v.faction == faction && v.condition == Condition::Active)
            .count();
        if alive >= CAP {
            continue;
        }
        let rear = if faction == Faction::British {
            sc.british_rear()
        } else {
            -sc.british_rear()
        };
        let Some((entry, inwards)) = entry_point(&roads, rear) else {
            warn!("no road for {} reinforcements", side(faction));
            continue;
        };
        let kinds = group(faction, wave);
        debug!(
            "{} reinforcements enter at {entry:.0?}, heading {inwards:.2?}",
            side(faction)
        );
        let rally = sc.centroid(faction);
        let slots = formation(rally, rally - entry, kinds.len());
        let mut members = Vec::new();
        let mut starts = Vec::new();
        for (k, &kind) in kinds.iter().enumerate() {
            // In column behind the entry point, nearest the front first.
            let behind = entry - inwards * COLUMN_GAP * k as f32;
            let at = world
                .nav
                .nearest_passable(behind, kind.mobility())
                .unwrap_or(behind);
            let vehicle = Vehicle {
                kind,
                faction,
                condition: Condition::Active,
            };
            members.push(spawn_vehicle(
                &mut commands,
                &assets,
                *root,
                world,
                vehicle,
                at,
                inwards.to_angle(),
            ));
            starts.push(at);
        }
        // Up to the side's position together, in column along one route.
        let mobility = least_mobile(&kinds);
        let route = |a: Vec2, b: Vec2| world.nav.find_path(a, b, mobility, &|_| 0.0);
        let paths = plan_column(&starts, &slots, rally, route);
        let pace = pace_for(&kinds);
        for ((&entity, path), at) in members.iter().zip(paths).zip(&starts) {
            if let Some(path) = path {
                let mut motion = Motion::at_rest(*at, inwards.to_angle());
                motion.order(path, false);
                motion.pace = pace;
                commands.entity(entity).insert(motion);
            }
        }
        let (_, name) = form(&mut commands, &mut roll, faction, kinds[0], &members);
        news.write(News(format!(
            "{} reinforcements arriving from the {}: {name} ({})",
            side(faction),
            compass(rear),
            roll_call(&kinds)
        )));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn groups_take_turns() {
        assert_ne!(group(Faction::British, 0), group(Faction::British, 1));
        assert_eq!(group(Faction::German, 0), group(Faction::German, 2));
    }

    #[test]
    fn the_entry_is_the_road_point_furthest_to_the_rear_and_faces_inwards() {
        // A road running north-south through the middle of the map.
        let road = Polyline::new(vec![Vec2::new(0.0, -HALF), Vec2::new(0.0, HALF)]);
        let (at, inwards) = entry_point(&[&road], Vec2::NEG_Y).unwrap();
        assert!(
            (at.y - (-(HALF - EDGE_INSET))).abs() < 11.0,
            "entered at {at}"
        );
        assert!(inwards.y > 0.9, "should head north, inwards: {inwards}");
        let (at, inwards) = entry_point(&[&road], Vec2::Y).unwrap();
        assert!(at.y > HALF - EDGE_INSET - 11.0 && inwards.y < -0.9);
        assert!(entry_point(&[], Vec2::Y).is_none());
    }

    #[test]
    fn compass_points_name_the_way_a_direction_leans() {
        assert_eq!(compass(Vec2::new(0.0, -1.0)), "south");
        assert_eq!(compass(Vec2::new(1.0, 1.0)), "north-east");
        assert_eq!(compass(Vec2::new(-1.0, 0.1)), "west");
    }

    #[test]
    fn a_roll_call_counts_repeats() {
        use VehicleType::*;
        assert_eq!(
            roll_call(&[Firefly, Firefly, Jeep]),
            "2 x Sherman Firefly VC, Willys MB Jeep"
        );
        assert_eq!(roll_call(&[PanzerIv]), "Panzer IV Ausf. H");
    }
}
