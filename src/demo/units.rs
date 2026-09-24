//! Driving: vehicles follow their paths at believable speeds and turn rates.
//!
//! Each vehicle turns towards its next waypoint no faster than its handling
//! allows, slows for tight turns and soft ground, and brakes to stop at the
//! end of its path. Tracked vehicles can turn on the spot; wheeled ones need
//! to be moving and have a turning circle.

use super::Battlefield;
use super::scene::vehicle_rotation;
use crate::worldgen::scenario::{Condition, Faction, VehicleType};
use bevy::prelude::*;
use std::f32::consts::{PI, TAU};

/// A vehicle of the scenario.
#[derive(Component, Clone, Copy, Debug)]
pub struct Vehicle {
    pub kind: VehicleType,
    pub faction: Faction,
    pub condition: Condition,
}

impl Vehicle {
    /// Whether it can take orders: burning and burnt-out vehicles cannot.
    pub fn can_move(&self) -> bool {
        self.condition == Condition::Active && self.kind != VehicleType::Typhoon
    }
}

/// The name of a side.
pub fn side(faction: Faction) -> &'static str {
    match faction {
        Faction::British => "British",
        Faction::German => "German",
    }
}

/// What a vehicle is doing, in a few words.
pub fn status(v: &Vehicle, m: &Motion) -> String {
    match v.condition {
        Condition::Burning => "Burning".to_string(),
        Condition::Wreck => "Burnt out".to_string(),
        Condition::Active if m.speed > 0.3 => format!("Moving at {:.0} km/h", m.speed * 3.6),
        Condition::Active if !m.path.is_empty() => "Setting off".to_string(),
        Condition::Active => "Halted".to_string(),
    }
}

/// Where a vehicle is and where it is going, in map coordinates.
#[derive(Component, Clone, Debug, PartialEq)]
pub struct Motion {
    pub pos: Vec2,
    /// Radians anticlockwise from east.
    pub heading: f32,
    /// Metres per second, forwards.
    pub speed: f32,
    /// Waypoints still to reach, next first.
    pub path: Vec<Vec2>,
    /// Where each ordered leg ends, in order: the destination and any
    /// waypoints set on the way. Each is also a point of `path`.
    pub legs: Vec<Vec2>,
}

impl Motion {
    pub fn at_rest(pos: Vec2, heading: f32) -> Self {
        Motion {
            pos,
            heading,
            speed: 0.0,
            path: Vec::new(),
            legs: Vec::new(),
        }
    }

    /// Where the vehicle's orders leave it: the end of its last leg, or
    /// where it is if it has none.
    pub fn orders_end(&self) -> Vec2 {
        self.path.last().copied().unwrap_or(self.pos)
    }

    /// Gives the vehicle a leg to drive: in place of its orders, or after
    /// them if `queue`d.
    pub fn order(&mut self, leg: Vec<Vec2>, queue: bool) {
        if !queue {
            self.path.clear();
            self.legs.clear();
        }
        if let Some(&end) = leg.last() {
            self.path.extend(leg);
            self.legs.push(end);
        }
    }
}

/// How a kind of vehicle drives.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Handling {
    /// Cruising speed on a road, m/s.
    pub road_speed: f32,
    /// m/s².
    pub accel: f32,
    pub brake: f32,
    /// Fastest turn, radians per second.
    pub turn_rate: f32,
    /// Tightest turning circle's radius, metres; zero turns on the spot.
    pub turn_radius: f32,
}

/// Cruising on a road at 60% of the vehicle's quoted top road speed. The top
/// speeds are commonly quoted figures, recalled rather than checked against
/// a source: Firefly 40 km/h, Panzer IV 38, Sd.Kfz. 251 52, Bedford QL 60,
/// Willys MB 105.
pub fn handling(kind: VehicleType) -> Handling {
    let kmh = |top: f32| top * 0.6 / 3.6;
    let tracked = |top: f32| Handling {
        road_speed: kmh(top),
        accel: 1.2,
        brake: 3.0,
        turn_rate: 0.45,
        turn_radius: 0.0,
    };
    match kind {
        VehicleType::Firefly => tracked(40.0),
        VehicleType::PanzerIv => tracked(38.0),
        VehicleType::Sdkfz251 => Handling {
            road_speed: kmh(52.0),
            accel: 1.5,
            brake: 3.5,
            turn_rate: 0.5,
            turn_radius: 7.0,
        },
        VehicleType::Bedford => Handling {
            road_speed: kmh(60.0),
            accel: 1.3,
            brake: 3.5,
            turn_rate: 0.5,
            turn_radius: 8.5,
        },
        VehicleType::Jeep => Handling {
            road_speed: kmh(105.0),
            accel: 2.5,
            brake: 5.0,
            turn_rate: 0.9,
            turn_radius: 5.5,
        },
        // Aircraft do not drive; it never receives a path.
        VehicleType::Typhoon => Handling {
            road_speed: 0.0,
            accel: 0.0,
            brake: 0.0,
            turn_rate: 0.0,
            turn_radius: 0.0,
        },
    }
}

/// Wraps an angle into [-pi, pi).
fn wrap(a: f32) -> f32 {
    (a + PI).rem_euclid(TAU) - PI
}

/// Metres left to drive along the path from `pos`.
fn remaining(pos: Vec2, path: &[Vec2]) -> f32 {
    let mut total = 0.0;
    let mut at = pos;
    for &p in path {
        total += at.distance(p);
        at = p;
    }
    total
}

/// Advances a vehicle by `dt` seconds. `ground_factor` is the fraction of
/// road speed the ground under it allows.
pub fn step(m: &mut Motion, h: &Handling, ground_factor: f32, dt: f32) {
    // Close enough to a waypoint: on to the next. Wheeled vehicles accept a
    // wider miss, or a waypoint inside their turning circle would keep them
    // circling it.
    let last_reach = (h.turn_radius * 0.8).max(2.0);
    while let Some(&next) = m.path.first() {
        let reach = if m.path.len() == 1 {
            last_reach
        } else {
            last_reach.max(4.0)
        };
        if m.pos.distance(next) > reach {
            break;
        }
        let reached = m.path.remove(0);
        if m.legs.first() == Some(&reached) {
            m.legs.remove(0);
        }
    }
    let Some(&next) = m.path.first() else {
        m.speed = (m.speed - h.brake * dt).max(0.0);
        m.pos += Vec2::from_angle(m.heading) * m.speed * dt;
        return;
    };

    let error = wrap((next - m.pos).to_angle() - m.heading);
    let mut max_turn = h.turn_rate;
    if h.turn_radius > 0.0 {
        // A wheeled vehicle turns only as it rolls, creeping if need be.
        max_turn = max_turn.min(m.speed.max(1.5) / h.turn_radius);
    }
    m.heading = (m.heading + error.clamp(-max_turn * dt, max_turn * dt)).rem_euclid(TAU);

    // Slow for a tight turn: a tracked vehicle all but stops to swing round,
    // a wheeled one creeps round its turning circle.
    let alignment = error.cos().max(0.0).powi(2);
    let floor: f32 = if h.turn_radius > 0.0 { 1.5 } else { 0.0 };
    let mut wanted = (h.road_speed * ground_factor * alignment).max(floor.min(h.road_speed));
    // Brake in time to stop at the end.
    wanted = wanted.min((2.0 * h.brake * remaining(m.pos, &m.path)).sqrt());
    m.speed = if wanted > m.speed {
        (m.speed + h.accel * dt).min(wanted)
    } else {
        (m.speed - h.brake * dt).max(wanted)
    };
    m.pos += Vec2::from_angle(m.heading) * m.speed * dt;
}

/// Drives every vehicle and sits it on the ground.
pub fn drive(
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    mut vehicles: Query<(&Vehicle, &mut Motion, &mut Transform)>,
) {
    let world = &battlefield.world;
    let dt = time.delta_secs();
    for (vehicle, mut motion, mut transform) in &mut vehicles {
        if motion.path.is_empty() && motion.speed == 0.0 {
            continue;
        }
        let ground = vehicle
            .kind
            .mobility()
            .speed_factor(world.nav.at(motion.pos));
        step(&mut motion, &handling(vehicle.kind), ground, dt);
        transform.translation = motion.pos.extend(world.height.at(motion.pos));
        transform.rotation =
            vehicle_rotation(motion.heading, world.height.normal(motion.pos), 0.0, 0.0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn drive_until_stopped(m: &mut Motion, h: &Handling) -> (f32, f32) {
        let dt = 1.0 / 60.0;
        let mut worst_turn: f32 = 0.0;
        for tick in 0..60 * 120 {
            let before = m.heading;
            step(m, h, 1.0, dt);
            worst_turn = worst_turn.max(wrap(m.heading - before).abs() / dt);
            if m.path.is_empty() && m.speed == 0.0 {
                return (tick as f32 * dt, worst_turn);
            }
        }
        panic!("never arrived: {m:?}");
    }

    fn start(path: Vec<Vec2>) -> Motion {
        let mut m = Motion::at_rest(Vec2::ZERO, 0.0);
        m.order(path, false);
        m
    }

    #[test]
    fn a_tank_reaches_a_goal_behind_it_and_stops_there() {
        let h = handling(VehicleType::PanzerIv);
        let mut m = start(vec![Vec2::new(-100.0, 0.0)]);
        let (_, worst_turn) = drive_until_stopped(&mut m, &h);
        assert!(
            m.pos.distance(Vec2::new(-100.0, 0.0)) < 4.0,
            "stopped at {:?}",
            m.pos
        );
        assert!(
            worst_turn <= h.turn_rate + 1e-3,
            "turned at {worst_turn} rad/s"
        );
    }

    #[test]
    fn a_jeep_turns_round_its_circle_not_on_the_spot() {
        let h = handling(VehicleType::Jeep);
        let mut m = start(vec![Vec2::new(-60.0, 0.0)]);
        let dt = 1.0 / 60.0;
        // Early in the turn it must be moving to turn at all.
        for _ in 0..30 {
            let before = m.heading;
            step(&mut m, &h, 1.0, dt);
            let rate = wrap(m.heading - before).abs() / dt;
            assert!(
                rate <= m.speed.max(1.5) / h.turn_radius + 1e-3,
                "turned faster than its circle allows"
            );
        }
        drive_until_stopped(&mut m, &h);
        assert!(m.pos.distance(Vec2::new(-60.0, 0.0)) < h.turn_radius);
    }

    #[test]
    fn soft_ground_is_slower_than_road() {
        let h = handling(VehicleType::Bedford);
        let run = |factor: f32| {
            let mut m = start(vec![Vec2::new(2000.0, 0.0)]);
            for _ in 0..60 * 20 {
                step(&mut m, &h, factor, 1.0 / 60.0);
            }
            m.pos.x
        };
        assert!(run(1.0) > 1.5 * run(0.4));
    }

    #[test]
    fn a_path_is_followed_waypoint_by_waypoint() {
        let h = handling(VehicleType::Firefly);
        let corner = Vec2::new(80.0, 0.0);
        let mut m = start(vec![corner, Vec2::new(80.0, 80.0)]);
        let mut passed_corner = false;
        for _ in 0..60 * 120 {
            step(&mut m, &h, 1.0, 1.0 / 60.0);
            passed_corner |= m.pos.distance(corner) < 5.0;
        }
        assert!(passed_corner, "cut the corner");
        assert!(m.pos.distance(Vec2::new(80.0, 80.0)) < 4.0);
    }

    #[test]
    fn only_active_ground_vehicles_take_orders() {
        let v = |kind, condition| Vehicle {
            kind,
            faction: Faction::British,
            condition,
        };
        assert!(v(VehicleType::Firefly, Condition::Active).can_move());
        assert!(!v(VehicleType::Firefly, Condition::Burning).can_move());
        assert!(!v(VehicleType::Typhoon, Condition::Active).can_move());
    }

    #[test]
    fn status_says_what_a_vehicle_is_doing() {
        let v = Vehicle {
            kind: VehicleType::PanzerIv,
            faction: Faction::German,
            condition: Condition::Active,
        };
        let mut m = Motion {
            speed: 5.0,
            ..start(vec![Vec2::X])
        };
        assert_eq!(status(&v, &m), "Moving at 18 km/h");
        m.speed = 0.0;
        assert_eq!(status(&v, &m), "Setting off");
        m.path.clear();
        assert_eq!(status(&v, &m), "Halted");
        let wreck = Vehicle {
            condition: Condition::Wreck,
            ..v
        };
        assert_eq!(status(&wreck, &m), "Burnt out");
    }

    #[test]
    fn queued_legs_are_driven_in_turn_and_crossed_off() {
        let h = handling(VehicleType::Firefly);
        let first = Vec2::new(60.0, 0.0);
        let second = Vec2::new(60.0, 60.0);
        let mut m = start(vec![first]);
        assert_eq!(m.orders_end(), first);
        m.order(vec![second], true);
        assert_eq!(m.legs, vec![first, second]);
        assert_eq!(m.orders_end(), second);
        let mut crossed_first = false;
        for _ in 0..60 * 120 {
            step(&mut m, &h, 1.0, 1.0 / 60.0);
            crossed_first |= m.legs == vec![second];
        }
        assert!(crossed_first && m.legs.is_empty() && m.path.is_empty());
        assert!(m.pos.distance(second) < 4.0);
        // A fresh order replaces whatever was queued.
        m.order(vec![first], true);
        m.order(vec![Vec2::ZERO], false);
        assert_eq!(m.legs, vec![Vec2::ZERO]);
    }
}
