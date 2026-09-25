//! The opening situation: who is where when the demo starts, and the frozen
//! mid-battle moment used for the dream-loop comparison frame.
//!
//! The Germans hold the most battered village. The British come at it
//! through the bocage from the side of the map with more room.

use super::World;
use super::nav::{Ground, Mobility};
use super::rng::Rng;
use super::roads::RoadKind;
use bevy::math::{Vec2, Vec3};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum VehicleType {
    Firefly,
    Jeep,
    Bedford,
    PanzerIv,
    Sdkfz251,
    Typhoon,
}

impl VehicleType {
    /// The asset's file stem under `assets/gltf/`.
    pub fn asset(self) -> &'static str {
        match self {
            VehicleType::Firefly => "firefly",
            VehicleType::Jeep => "jeep",
            VehicleType::Bedford => "bedford",
            VehicleType::PanzerIv => "panzer_iv",
            VehicleType::Sdkfz251 => "sdkfz251",
            VehicleType::Typhoon => "typhoon",
        }
    }

    /// The vehicle's full name, as the asset registry gives it.
    pub fn name(self) -> &'static str {
        match self {
            VehicleType::Firefly => "Sherman Firefly VC",
            VehicleType::Jeep => "Willys MB Jeep",
            VehicleType::Bedford => "Bedford QLD lorry",
            VehicleType::PanzerIv => "Panzer IV Ausf. H",
            VehicleType::Sdkfz251 => "Sd.Kfz. 251/1 Ausf. D",
            VehicleType::Typhoon => "Hawker Typhoon Mk IB",
        }
    }

    /// A short name, for tight spaces.
    pub fn short_name(self) -> &'static str {
        match self {
            VehicleType::Firefly => "Firefly",
            VehicleType::Jeep => "Jeep",
            VehicleType::Bedford => "Bedford",
            VehicleType::PanzerIv => "Panzer IV",
            VehicleType::Sdkfz251 => "251",
            VehicleType::Typhoon => "Typhoon",
        }
    }

    pub fn mobility(self) -> Mobility {
        match self {
            VehicleType::Firefly | VehicleType::PanzerIv => Mobility::Tracked,
            VehicleType::Sdkfz251 => Mobility::HalfTracked,
            VehicleType::Jeep | VehicleType::Bedford | VehicleType::Typhoon => Mobility::Wheeled,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Faction {
    British,
    German,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Condition {
    Active,
    /// Hit moments ago: fireball, burning.
    Burning,
    /// Burnt out, still smoking.
    Wreck,
}

#[derive(Clone, Copy, Debug)]
pub struct Deployment {
    pub vehicle: VehicleType,
    pub faction: Faction,
    pub pos: Vec2,
    /// Direction the vehicle faces, radians anticlockwise from east.
    pub heading: f32,
    pub condition: Condition,
}

/// A shell in flight from one deployment to another, `progress` of the way.
#[derive(Clone, Copy, Debug)]
pub struct Shot {
    pub from: usize,
    pub to: usize,
    pub progress: f32,
}

#[derive(Clone, Debug)]
pub struct TyphoonPass {
    /// Map x, map y, height.
    pub pos: Vec3,
    pub heading: f32,
    /// Rockets fired, each from its rail to its target, `progress` along.
    pub rockets: Vec<(Vec3, Vec3, f32)>,
}

/// The frozen moment the comparison frame shows.
#[derive(Clone, Debug)]
pub struct Tableau {
    pub shots: Vec<Shot>,
    pub typhoon: TyphoonPass,
}

/// Where the overview camera looks from.
#[derive(Clone, Copy, Debug)]
pub struct CameraPose {
    pub focus: Vec2,
    /// Compass direction the camera faces, radians anticlockwise from east.
    pub yaw: f32,
    /// Depression below the horizon, radians.
    pub pitch: f32,
    pub distance: f32,
    /// Vertical field of view, radians.
    pub fov_y: f32,
}

/// The village the battle is for: the Germans hold it, the British must
/// take it.
#[derive(Clone, Debug, PartialEq)]
pub struct Objective {
    pub name: String,
    pub centre: Vec2,
    pub radius: f32,
}

#[derive(Clone, Debug)]
pub struct Scenario {
    pub front: Vec2,
    pub objective: Objective,
    pub deployments: Vec<Deployment>,
    pub tableau: Tableau,
    pub camera: CameraPose,
}

/// A spot a vehicle can plausibly stand: its own ground passable, and clear
/// of hedges, walls and water for a few metres all round.
fn standable(w: &World, p: Vec2, m: Mobility, on_road: bool) -> bool {
    let g = w.nav.at(p);
    if m.cost(g).is_none() || g == Ground::Hedge {
        return false;
    }
    if on_road != matches!(g, Ground::Road) {
        return false;
    }
    for k in 0..12 {
        let q = p + Vec2::from_angle(k as f32 * std::f32::consts::TAU / 12.0) * 6.0;
        if matches!(
            w.nav.at(q),
            Ground::Hedge | Ground::Building | Ground::Water | Ground::Wood
        ) {
            return false;
        }
    }
    true
}

fn place_in(
    rng: &mut Rng,
    w: &World,
    taken: &[Deployment],
    centre: Vec2,
    spread: Vec2,
    m: Mobility,
    on_road: bool,
) -> Vec2 {
    for attempt in 0..4000 {
        let grow = 1.0 + attempt as f32 / 800.0;
        let p = centre
            + Vec2::new(
                rng.range(-1.0, 1.0) * spread.x,
                rng.range(-1.0, 1.0) * spread.y,
            ) * grow;
        if standable(w, p, m, on_road) && taken.iter().all(|d| d.pos.distance(p) > 22.0) {
            return p;
        }
    }
    w.nav.nearest_passable(centre, m).unwrap_or(centre)
}

/// A point on a road near `centre`, facing along the road.
fn on_road(
    rng: &mut Rng,
    w: &World,
    taken: &[Deployment],
    centre: Vec2,
    radius: f32,
    facing: Vec2,
) -> (Vec2, f32) {
    let mut best: Option<(f32, Vec2, f32)> = None;
    for road in w.roads.iter().filter(|r| r.kind != RoadKind::Track) {
        let mut s = rng.range(0.0, 12.0);
        while s < road.line.length() {
            let p = road.line.point_at(s);
            let d = p.distance(centre);
            if d < radius
                && taken.iter().all(|t| t.pos.distance(p) > 25.0)
                && w.nav.at(p) == Ground::Road
            {
                let t = road.line.tangent_at(s);
                let t = if t.dot(facing) < 0.0 { -t } else { t };
                let score = d + rng.range(0.0, radius * 0.6);
                if best.is_none_or(|b| score < b.0) {
                    best = Some((score, p, t.to_angle()));
                }
            }
            s += 12.0;
        }
    }
    best.map(|(_, p, a)| (p, a))
        .unwrap_or((centre, facing.to_angle()))
}

impl Scenario {
    /// The centre of a side's opening deployment.
    pub fn centroid(&self, faction: Faction) -> Vec2 {
        let side: Vec<Vec2> = self
            .deployments
            .iter()
            .filter(|d| d.faction == faction)
            .map(|d| d.pos)
            .collect();
        side.iter().sum::<Vec2>() / side.len().max(1) as f32
    }

    /// Unit vector from the German side towards the British: the way to
    /// the British rear.
    pub fn british_rear(&self) -> Vec2 {
        (self.centroid(Faction::British) - self.centroid(Faction::German)).normalize_or(Vec2::NEG_Y)
    }
}

pub fn generate(w: &World, seed: u64) -> Scenario {
    let mut rng = Rng::new(seed ^ 0x5CE9_A410);
    let held = w
        .settlements
        .iter()
        .filter(|s| !s.is_farm)
        .max_by(|a, b| a.damage.total_cmp(&b.damage))
        .expect("there are always villages");
    let village = held.centre;
    // "north" is the British side, whichever way that really is.
    let north = if village.y <= 0.0 { Vec2::Y } else { -Vec2::Y };
    let mut d: Vec<Deployment> = Vec::new();
    let face =
        |from: Vec2, to: Vec2, rng: &mut Rng| (to - from).to_angle() + rng.range(-0.25, 0.25);

    // Panzers dug in along the village's northern edge.
    let screen = village + north * 110.0;
    for _ in 0..3 {
        let pos = place_in(
            &mut rng,
            w,
            &d,
            screen,
            Vec2::new(150.0, 45.0),
            Mobility::Tracked,
            false,
        );
        let heading = face(pos, pos + north * 100.0, &mut rng);
        d.push(Deployment {
            vehicle: VehicleType::PanzerIv,
            faction: Faction::German,
            pos,
            heading,
            condition: Condition::Active,
        });
    }
    // Half-tracks in the village street.
    for _ in 0..2 {
        let (pos, heading) = on_road(&mut rng, w, &d, village, held.radius, north);
        d.push(Deployment {
            vehicle: VehicleType::Sdkfz251,
            faction: Faction::German,
            pos,
            heading,
            condition: Condition::Active,
        });
    }
    // A Panzer covering the road east out of the village.
    let (pos, heading) = on_road(&mut rng, w, &d, village + Vec2::X * 200.0, 150.0, north);
    d.push(Deployment {
        vehicle: VehicleType::PanzerIv,
        faction: Faction::German,
        pos,
        heading,
        condition: Condition::Active,
    });

    // The British squadron coming down through the fields.
    let line = village + north * 290.0;
    for _ in 0..4 {
        let pos = place_in(
            &mut rng,
            w,
            &d,
            line,
            Vec2::new(190.0, 55.0),
            Mobility::Tracked,
            false,
        );
        let heading = face(pos, village, &mut rng);
        d.push(Deployment {
            vehicle: VehicleType::Firefly,
            faction: Faction::British,
            pos,
            heading,
            condition: Condition::Active,
        });
    }
    // Soft-skins behind them on the roads.
    for kind in [
        VehicleType::Jeep,
        VehicleType::Bedford,
        VehicleType::Jeep,
        VehicleType::Bedford,
    ] {
        let (pos, heading) = on_road(&mut rng, w, &d, village + north * 460.0, 260.0, -north);
        d.push(Deployment {
            vehicle: kind,
            faction: Faction::British,
            pos,
            heading,
            condition: Condition::Active,
        });
    }

    // What the battle has already cost.
    let pos = place_in(
        &mut rng,
        w,
        &d,
        village + north * 200.0,
        Vec2::new(120.0, 40.0),
        Mobility::Tracked,
        false,
    );
    let heading = face(pos, pos + north * 100.0, &mut rng);
    let brewing = d.len();
    d.push(Deployment {
        vehicle: VehicleType::PanzerIv,
        faction: Faction::German,
        pos,
        heading,
        condition: Condition::Burning,
    });
    let pos = place_in(
        &mut rng,
        w,
        &d,
        village + north * 250.0,
        Vec2::new(160.0, 40.0),
        Mobility::Tracked,
        false,
    );
    let heading = face(pos, village, &mut rng);
    d.push(Deployment {
        vehicle: VehicleType::Firefly,
        faction: Faction::British,
        pos,
        heading,
        condition: Condition::Wreck,
    });
    let (pos, heading) = on_road(&mut rng, w, &d, village + north * 150.0, 160.0, north);
    d.push(Deployment {
        vehicle: VehicleType::Sdkfz251,
        faction: Faction::German,
        pos,
        heading,
        condition: Condition::Wreck,
    });

    let panzers: Vec<usize> = (0..3).collect();
    let fireflies: Vec<usize> = (6..10).collect();
    let shots = vec![
        Shot {
            from: fireflies[0],
            to: brewing,
            progress: 1.0,
        },
        Shot {
            from: fireflies[1],
            to: panzers[1],
            progress: 0.55,
        },
        Shot {
            from: panzers[2],
            to: fireflies[2],
            progress: 0.4,
        },
        Shot {
            from: fireflies[3],
            to: panzers[0],
            progress: 0.25,
        },
    ];

    // A Typhoon running in low over the German line, rockets away.
    let target = d[panzers[0]].pos;
    let ground = |p: Vec2| w.height.at(p);
    let typhoon_xy = target + Vec2::new(-230.0, -60.0);
    let heading = (target - typhoon_xy).to_angle();
    let typhoon_pos = typhoon_xy.extend(ground(typhoon_xy) + 85.0);
    let fwd = Vec2::from_angle(heading);
    let rockets = [-3.2f32, 3.2]
        .iter()
        .enumerate()
        .map(|(k, side)| {
            let rail = (typhoon_xy + fwd.perp() * *side + fwd * 1.0).extend(typhoon_pos.z - 0.8);
            let hit = (target + Vec2::new(rng.range(-6.0, 6.0), rng.range(-6.0, 6.0)))
                .extend(ground(target) + 1.0);
            (rail, hit, 0.35 + 0.15 * k as f32)
        })
        .collect();

    let british_centre = fireflies.iter().map(|&i| d[i].pos).sum::<Vec2>() / fireflies.len() as f32;
    let german_centre = panzers.iter().map(|&i| d[i].pos).sum::<Vec2>() / panzers.len() as f32;
    let focus = (british_centre + german_centre) * 0.5;

    Scenario {
        front: focus,
        objective: Objective {
            name: held.name.clone(),
            centre: held.centre,
            radius: held.radius,
        },
        deployments: d,
        tableau: Tableau {
            shots,
            typhoon: TyphoonPass {
                pos: typhoon_pos,
                heading,
                rockets,
            },
        },
        camera: CameraPose {
            focus,
            yaw: north.to_angle(),
            pitch: 50f32.to_radians(),
            distance: 520.0,
            fov_y: 30f32.to_radians(),
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_vehicle_stands_on_ground_it_can_drive() {
        let w = crate::worldgen::generate(1944);
        let s = generate(&w, 1944);
        assert!(s.deployments.len() >= 15);
        for d in &s.deployments {
            assert!(
                w.nav.passable(d.pos, d.vehicle.mobility()),
                "{:?} stranded at {:?}",
                d.vehicle,
                d.pos
            );
        }
        for (i, a) in s.deployments.iter().enumerate() {
            for b in &s.deployments[i + 1..] {
                assert!(
                    a.pos.distance(b.pos) > 10.0,
                    "{:?} and {:?} overlap",
                    a.vehicle,
                    b.vehicle
                );
            }
        }
        // The sides start on their own sides of the line.
        let toward = Vec2::from_angle(s.camera.yaw);
        let mean = |f: Faction| {
            let active: Vec<_> = s
                .deployments
                .iter()
                .filter(|d| d.faction == f && d.condition == Condition::Active)
                .collect();
            active.iter().map(|d| d.pos.dot(toward)).sum::<f32>() / active.len() as f32
        };
        assert!(mean(Faction::British) > mean(Faction::German) + 100.0);
    }
}
