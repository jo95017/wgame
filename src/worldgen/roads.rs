//! Villages, farms and the roads and lanes that join them, with bridges where
//! a road meets a stream.

use super::HALF;
use super::geom::{Polyline, catmull_rom, seg_intersect};
use super::hydro::Stream;
use super::rng::Rng;
use bevy::math::Vec2;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RoadKind {
    /// A tarred route nationale, lined with poplars.
    Main,
    /// A metalled lane between villages.
    Lane,
    /// A muddy farm track.
    Track,
}

#[derive(Clone, Debug)]
pub struct Road {
    pub kind: RoadKind,
    pub line: Polyline,
    pub width: f32,
    /// Surface height at each vertex, filled in once the ground is shaped.
    pub level: Vec<f32>,
}

impl Road {
    pub fn level_at(&self, s: f32) -> f32 {
        self.line.value_at(&self.level, s)
    }
}

#[derive(Clone, Debug)]
pub struct Bridge {
    pub road: usize,
    pub stream: usize,
    pub pos: Vec2,
    /// Unit direction along the road.
    pub dir: Vec2,
    pub length: f32,
    pub width: f32,
    /// Deck height, filled in once the ground is shaped.
    pub deck: f32,
    /// Arc length along the road of the bridge centre.
    pub road_s: f32,
}

#[derive(Clone, Debug)]
pub struct Settlement {
    pub name: String,
    pub centre: Vec2,
    pub radius: f32,
    /// Share of its buildings that are shell-damaged or ruined, 0-1.
    pub damage: f32,
    pub is_farm: bool,
}

const VILLAGE_NAMES: [&str; 3] = [
    "Saint-Aubin-des-Haies",
    "Le Mesnil-Tison",
    "Cambes-la-Rivière",
];
const FARM_NAMES: [&str; 7] = [
    "Ferme de la Croix",
    "La Butte",
    "Ferme du Pavé",
    "Le Haut Bosq",
    "La Cour Mauger",
    "Ferme des Aulnes",
    "Le Vieux Pressoir",
];

fn stream_distance(streams: &[Stream], p: Vec2) -> f32 {
    streams
        .iter()
        .map(|s| s.line.closest(p).0)
        .fold(f32::INFINITY, f32::min)
}

pub fn place_villages(rng: &mut Rng, streams: &[Stream]) -> Vec<Settlement> {
    let mut out: Vec<Settlement> = Vec::new();
    let mut spacing = 520.0;
    let mut attempts = 0;
    while out.len() < 3 {
        attempts += 1;
        if attempts % 400 == 0 {
            spacing *= 0.9; // relax rather than fail on an awkward seed
        }
        let c = Vec2::new(rng.range(-500.0, 500.0), rng.range(-500.0, 500.0));
        let near_water = stream_distance(streams, c);
        // One village sits on the brook, where it can have a bridge in its
        // street; the others keep well clear of it.
        let wants_river = out.len() == 2;
        let water_ok = if wants_river {
            (35.0..90.0).contains(&near_water)
        } else {
            near_water > 110.0
        };
        if !water_ok && attempts < 3000 {
            continue;
        }
        if out.iter().any(|v| v.centre.distance(c) < spacing) {
            continue;
        }
        let damage = [0.6, 0.3, 0.15][out.len()];
        out.push(Settlement {
            name: VILLAGE_NAMES[out.len()].into(),
            centre: c,
            radius: rng.range(105.0, 130.0),
            damage,
            is_farm: false,
        });
    }
    out
}

/// A road through `keys`, with extra jittered control points on long legs so
/// it wanders like a real country road.
fn road_through(rng: &mut Rng, keys: &[Vec2], jitter: f32, kind: RoadKind) -> Road {
    let mut ctrl = vec![keys[0]];
    for w in keys.windows(2) {
        let (a, b) = (w[0], w[1]);
        let len = a.distance(b);
        let legs = (len / 140.0).floor().max(1.0) as usize;
        let side = (b - a).normalize_or(Vec2::X).perp();
        for k in 1..legs {
            let t = k as f32 / legs as f32;
            ctrl.push(a.lerp(b, t) + side * rng.range(-jitter, jitter));
        }
        ctrl.push(b);
    }
    let line = Polyline::new(catmull_rom(&ctrl, 2.0)).resample(4.0);
    let width = match kind {
        RoadKind::Main => 7.0,
        RoadKind::Lane => 5.0,
        RoadKind::Track => 3.6,
    };
    let n = line.pts.len();
    Road {
        kind,
        line,
        width,
        level: vec![0.0; n],
    }
}

fn edge_point_towards(p: Vec2, dir: Vec2) -> Vec2 {
    // Push well past the map edge so the road leaves the visible area.
    let t = (HALF + 60.0) / dir.x.abs().max(dir.y.abs()).max(1e-3);
    p + dir * t * 1.02
}

pub fn generate(
    rng: &mut Rng,
    villages: &[Settlement],
    streams: &[Stream],
) -> (Vec<Road>, Vec<Settlement>) {
    let mut roads = Vec::new();

    // Villages sorted west to east give the main road its route.
    let mut by_x: Vec<&Settlement> = villages.iter().collect();
    by_x.sort_by(|a, b| a.centre.x.total_cmp(&b.centre.x));
    let west = by_x[0].centre;
    let east = by_x[2].centre;
    let mid = by_x[1].centre;

    let main_keys = [
        Vec2::new(-HALF - 60.0, west.y + rng.range(-150.0, 150.0)),
        west,
        east,
        Vec2::new(HALF + 60.0, east.y + rng.range(-150.0, 150.0)),
    ];
    roads.push(road_through(rng, &main_keys, 30.0, RoadKind::Main));

    // A north-south lane through the middle village, meeting the main road.
    let n_end = edge_point_towards(mid, Vec2::new(rng.range(-0.3, 0.3), 1.0).normalize());
    let s_end = edge_point_towards(mid, Vec2::new(rng.range(-0.3, 0.3), -1.0).normalize());
    roads.push(road_through(
        rng,
        &[n_end, mid, s_end],
        45.0,
        RoadKind::Lane,
    ));

    // Lanes from the middle village to each of the others.
    roads.push(road_through(rng, &[mid, west], 55.0, RoadKind::Lane));
    roads.push(road_through(rng, &[mid, east], 55.0, RoadKind::Lane));

    // Isolated farms, each at the end of its own track.
    let mut farms: Vec<Settlement> = Vec::new();
    let mut attempts = 0;
    while farms.len() < FARM_NAMES.len() && attempts < 4000 {
        attempts += 1;
        let c = Vec2::new(
            rng.range(-HALF + 90.0, HALF - 90.0),
            rng.range(-HALF + 90.0, HALF - 90.0),
        );
        let (road_d, host, s) = roads
            .iter()
            .enumerate()
            .map(|(k, r)| {
                let (d, s) = r.line.closest(c);
                (d, k, s)
            })
            .min_by(|a, b| a.0.total_cmp(&b.0))
            .expect("the main road always exists");
        let clear_of_villages = villages
            .iter()
            .all(|v| v.centre.distance(c) > v.radius + 160.0);
        let clear_of_farms = farms.iter().all(|f| f.centre.distance(c) > 230.0);
        if !(70.0..220.0).contains(&road_d) || !clear_of_villages || !clear_of_farms {
            continue;
        }
        if stream_distance(streams, c) < 70.0 {
            continue;
        }
        let junction = roads[host].line.point_at(s);
        farms.push(Settlement {
            name: FARM_NAMES[farms.len()].into(),
            centre: c,
            radius: 32.0,
            damage: 0.25,
            is_farm: true,
        });
        let track = road_through(rng, &[junction, c], 20.0, RoadKind::Track);
        roads.push(track);
    }
    (roads, farms)
}

/// Every place a road crosses a stream.
pub fn find_bridges(roads: &[Road], streams: &[Stream]) -> Vec<Bridge> {
    let mut out: Vec<Bridge> = Vec::new();
    for (ri, road) in roads.iter().enumerate() {
        for (si, stream) in streams.iter().enumerate() {
            for i in 0..road.line.pts.len().saturating_sub(1) {
                let (a, b) = (road.line.pts[i], road.line.pts[i + 1]);
                for j in 0..stream.line.pts.len().saturating_sub(1) {
                    let (c, d) = (stream.line.pts[j], stream.line.pts[j + 1]);
                    if let Some((t, _)) = seg_intersect(a, b, c, d) {
                        let pos = a.lerp(b, t);
                        if out.iter().any(|br| br.pos.distance(pos) < 20.0) {
                            continue;
                        }
                        out.push(Bridge {
                            road: ri,
                            stream: si,
                            pos,
                            dir: (b - a).normalize_or(Vec2::X),
                            length: stream.width + 9.0,
                            width: road.width + 1.2,
                            deck: 0.0,
                            road_s: road.line.cum[i]
                                + t * (road.line.cum[i + 1] - road.line.cum[i]),
                        });
                    }
                }
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::worldgen::{hydro, terrain::BaseTerrain};

    #[test]
    fn network_joins_every_settlement() {
        let base = BaseTerrain::new(2);
        let mut rng = Rng::new(9);
        let streams = hydro::generate(&mut rng, &base);
        let villages = place_villages(&mut rng, &streams);
        assert_eq!(villages.len(), 3);
        let (roads, farms) = generate(&mut rng, &villages, &streams);
        assert!(farms.len() >= 4, "only {} farms placed", farms.len());
        for s in villages.iter().chain(&farms) {
            let d = roads
                .iter()
                .map(|r| r.line.closest(s.centre).0)
                .fold(f32::INFINITY, f32::min);
            assert!(d < 5.0, "{} is {d} m from any road", s.name);
        }
        // The main road runs off both edges of the map.
        let main = &roads[0];
        assert!(main.line.pts[0].x < -HALF && main.line.pts.last().unwrap().x > HALF);
    }

    #[test]
    fn bridges_sit_on_both_a_road_and_a_stream() {
        let base = BaseTerrain::new(2);
        let mut rng = Rng::new(9);
        let streams = hydro::generate(&mut rng, &base);
        let villages = place_villages(&mut rng, &streams);
        let (roads, _) = generate(&mut rng, &villages, &streams);
        let bridges = find_bridges(&roads, &streams);
        assert!(
            !bridges.is_empty(),
            "a road network across a brook needs a bridge"
        );
        for b in &bridges {
            assert!(roads[b.road].line.closest(b.pos).0 < 0.5);
            assert!(streams[b.stream].line.closest(b.pos).0 < 0.5);
        }
    }
}
