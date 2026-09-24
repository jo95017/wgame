//! The seeded generator for the Normandy battlefield.
//!
//! Pure data, no rendering: the live demo builds its meshes from a `World`,
//! and `export_world` writes the same `World` out for the Blender renderer
//! that produces the dream-loop target image. One generator, two renderers,
//! so both show exactly the same fields, hedges and villages.

pub mod bake;
pub mod fields;
pub mod geom;
pub mod hydro;
pub mod nav;
pub mod noise;
pub mod rng;
pub mod roads;
pub mod scatter;
pub mod scenario;
pub mod settlements;
pub mod terrain;

use bevy::math::Vec2;
use fields::{FieldKind, Fields, Hedge};
use geom::{Polyline, SegIndex, smoothstep};
use hydro::Stream;
use nav::{Ground, NavGrid};
use rng::Rng;
use roads::{Bridge, Road, Settlement};
use scatter::Scatter;
use settlements::{Building, Damage, Wall};
use terrain::{BaseTerrain, Heightfield};

/// Half the side of the square map, metres.
pub const HALF: f32 = 768.0;
/// Heightfield vertex spacing, metres.
pub const HEIGHT_CELL: f32 = 4.0;
/// Navigation cell size, metres.
pub const NAV_CELL: f32 = 3.0;

pub struct World {
    pub seed: u64,
    pub streams: Vec<Stream>,
    pub roads: Vec<Road>,
    pub bridges: Vec<Bridge>,
    pub settlements: Vec<Settlement>,
    pub fields: Fields,
    pub hedges: Vec<Hedge>,
    pub buildings: Vec<Building>,
    pub walls: Vec<Wall>,
    pub scatter: Scatter,
    pub height: Heightfield,
    pub road_index: SegIndex,
    pub stream_index: SegIndex,
    pub hedge_index: SegIndex,
    pub nav: NavGrid,
}

/// Terrain shaping that the roads and streams impose on the base landform.
struct Shaper<'a> {
    base: BaseTerrain,
    streams: &'a [Stream],
    stream_index: &'a SegIndex,
    roads: &'a [Road],
    road_index: &'a SegIndex,
}

impl Shaper<'_> {
    /// The base land with stream valleys cut into it.
    fn carved(&self, p: Vec2) -> f32 {
        let mut h = self.base.height(p);
        if let Some(hit) = self.stream_index.nearest(p) {
            let s = &self.streams[hit.owner as usize];
            let level = s.level_at(hit.s);
            let half = s.width * 0.5;
            let d = hit.dist;
            let target = if d < half {
                let t = d / half;
                level - 1.1 + 0.9 * t * t
            } else {
                level + 0.35 + (d - half) * 0.12
            };
            let w = 1.0 - smoothstep(half, half + 38.0, d);
            h = h + (target - h) * w;
        }
        h
    }

    /// The final ground: roads laid level across the carved land, except in
    /// a stream channel, which the bridges span.
    fn ground(&self, p: Vec2) -> f32 {
        let h = self.carved(p);
        let Some(hit) = self.road_index.nearest(p) else {
            return h;
        };
        let road = &self.roads[hit.owner as usize];
        let half = road.width * 0.5;
        let mut w = 1.0 - smoothstep(half + 0.5, half + 7.0, hit.dist);
        if let Some(sh) = self.stream_index.nearest(p) {
            let sw = self.streams[sh.owner as usize].width * 0.5;
            w *= smoothstep(sw + 0.5, sw + 3.5, sh.dist);
        }
        h + (road.level_at(hit.s) - h) * w
    }
}

/// Road surface heights: the carved ground along the road, smoothed so the
/// road rises and falls gently, and held level across each bridge.
fn road_levels(
    roads: &[Road],
    bridges: &mut [Bridge],
    carved: &dyn Fn(Vec2) -> f32,
    streams: &[Stream],
) -> Vec<Vec<f32>> {
    let mut out = Vec::with_capacity(roads.len());
    for (ri, road) in roads.iter().enumerate() {
        let raw: Vec<f32> = road.line.pts.iter().map(|&p| carved(p)).collect();
        let n = raw.len();
        let mut level = raw.clone();
        for _ in 0..3 {
            let prev = level.clone();
            for (i, l) in level.iter_mut().enumerate() {
                let lo = i.saturating_sub(5);
                let hi = (i + 5).min(n - 1);
                *l = prev[lo..=hi].iter().sum::<f32>() / (hi - lo + 1) as f32;
            }
        }
        for bridge in bridges.iter_mut().filter(|b| b.road == ri) {
            let half = bridge.length * 0.5;
            let ends = [
                bridge.pos - bridge.dir * (half + 1.0),
                bridge.pos + bridge.dir * (half + 1.0),
            ];
            let water =
                streams[bridge.stream].level_at(streams[bridge.stream].line.closest(bridge.pos).1);
            bridge.deck = ends.iter().map(|&e| carved(e)).fold(water + 2.4, f32::max) + 0.2;
            for (i, &s) in road.line.cum.iter().enumerate() {
                let ramp = 1.0 - smoothstep(half + 1.0, half + 22.0, (s - bridge.road_s).abs());
                level[i] += (bridge.deck - level[i]) * ramp;
            }
        }
        out.push(level);
    }
    out
}

fn index_lines<'a>(lines: impl Iterator<Item = &'a Polyline>, reach: f32) -> SegIndex {
    let mut idx = SegIndex::new(HALF + 200.0, 16.0, reach);
    for (k, line) in lines.enumerate() {
        idx.insert_polyline(line, k as u32);
    }
    idx
}

/// Breaks walls where they would cross a road.
fn clip_walls(walls: Vec<Wall>, roads: &[Road], road_index: &SegIndex) -> Vec<Wall> {
    let mut out = Vec::new();
    for w in walls {
        let steps = (w.a.distance(w.b) / 1.5).ceil().max(1.0) as usize;
        let mut run_start: Option<Vec2> = None;
        let mut last = w.a;
        for k in 0..=steps {
            let p = w.a.lerp(w.b, k as f32 / steps as f32);
            let mut clear = true;
            road_index.for_each_near(p, |owner, d, _| {
                if d < roads[owner as usize].width * 0.5 + 0.8 {
                    clear = false;
                }
            });
            match (clear, run_start) {
                (true, None) => run_start = Some(p),
                (false, Some(a)) => {
                    if a.distance(last) > 1.0 {
                        out.push(Wall { a, b: last, h: w.h });
                    }
                    run_start = None;
                }
                _ => {}
            }
            last = p;
        }
        if let Some(a) = run_start
            && a.distance(last) > 1.0
        {
            out.push(Wall { a, b: last, h: w.h });
        }
    }
    out
}

pub fn generate(seed: u64) -> World {
    let root = Rng::new(seed);
    let base = BaseTerrain::new(root.fork(1).next_u64() as u32);

    let streams = hydro::generate(&mut root.fork(2), &base);
    let stream_index = index_lines(streams.iter().map(|s| &s.line), 60.0);

    let villages = roads::place_villages(&mut root.fork(3), &streams);
    let (mut roads, farms) = roads::generate(&mut root.fork(4), &villages, &streams);
    let mut bridges = roads::find_bridges(&roads, &streams);
    let road_index = index_lines(roads.iter().map(|r| &r.line), 16.0);
    let settlements: Vec<Settlement> = villages.into_iter().chain(farms).collect();

    let levels = {
        let shaper = Shaper {
            base,
            streams: &streams,
            stream_index: &stream_index,
            roads: &roads,
            road_index: &road_index,
        };
        road_levels(&roads, &mut bridges, &|p| shaper.carved(p), &streams)
    };
    for (road, level) in roads.iter_mut().zip(levels) {
        road.level = level;
    }
    let shaper = Shaper {
        base,
        streams: &streams,
        stream_index: &stream_index,
        roads: &roads,
        road_index: &road_index,
    };
    let n = (2.0 * HALF / HEIGHT_CELL) as usize + 1;
    let height = Heightfield::build(n, HEIGHT_CELL, Vec2::splat(-HALF), |p| shaper.ground(p));

    let (mut buildings, walls) = settlements::generate(
        &mut root.fork(5),
        &settlements,
        &roads,
        &road_index,
        &streams,
    );
    for b in &mut buildings {
        b.base = height.min_over(b.pos, b.radius() * 0.7) - 0.3;
    }
    let walls = clip_walls(walls, &roads, &road_index);

    let obstacles = fields::Obstacles {
        roads: &roads,
        road_index: &road_index,
        stream_index: &stream_index,
        streams: &streams,
        settlements: &settlements,
        buildings: &buildings,
    };
    let fields = fields::generate(&mut root.fork(6), &obstacles);
    let hedges = fields::hedges(&mut root.fork(7), &fields, &obstacles);
    let hedge_index = index_lines(hedges.iter().map(|h| &h.line), 12.0);

    let ground = |p: Vec2| height.at(p);
    let clear = |p: Vec2, margin: f32| {
        let mut ok = true;
        road_index.for_each_near(p, |owner, d, _| {
            if d < roads[owner as usize].width * 0.5 + margin + 0.5 {
                ok = false;
            }
        });
        stream_index.for_each_near(p, |owner, d, _| {
            if d < streams[owner as usize].width * 0.5 + margin + 0.5 {
                ok = false;
            }
        });
        ok && !buildings.iter().any(|b| b.contains(p, margin + 1.0))
    };
    let scatter = scatter::generate(
        &mut root.fork(8),
        &scatter::Context {
            fields: &fields,
            hedges: &hedges,
            roads: &roads,
            streams: &streams,
            settlements: &settlements,
            buildings: &buildings,
            ground: &ground,
            clear: &clear,
        },
    );

    let nav_n = (2.0 * HALF / NAV_CELL) as usize;
    let nav = NavGrid::build(nav_n, NAV_CELL, Vec2::splat(-HALF), |p| {
        classify(
            p,
            &roads,
            &road_index,
            &streams,
            &stream_index,
            &bridges,
            &hedge_index,
            &buildings,
            &fields,
        )
    });

    World {
        seed,
        streams,
        roads,
        bridges,
        settlements,
        fields,
        hedges,
        buildings,
        walls,
        scatter,
        height,
        road_index,
        stream_index,
        hedge_index,
        nav,
    }
}

#[allow(clippy::too_many_arguments)]
fn classify(
    p: Vec2,
    roads: &[Road],
    road_index: &SegIndex,
    streams: &[Stream],
    stream_index: &SegIndex,
    bridges: &[Bridge],
    hedge_index: &SegIndex,
    buildings: &[Building],
    fields: &Fields,
) -> Ground {
    if buildings
        .iter()
        .any(|b| b.pos.distance_squared(p) < (b.radius() + 3.0).powi(2) && b.contains(p, 0.8))
    {
        return Ground::Building;
    }
    let on_bridge = bridges.iter().any(|b| {
        let r = p - b.pos;
        r.dot(b.dir).abs() < b.length * 0.5 + 1.0 && r.dot(b.dir.perp()).abs() < b.width * 0.5
    });
    if on_bridge {
        return Ground::Bridge;
    }
    let mut wet = false;
    stream_index.for_each_near(p, |owner, d, _| {
        if d < streams[owner as usize].width * 0.5 + 0.8 {
            wet = true;
        }
    });
    if wet {
        return Ground::Water;
    }
    let mut on_road = false;
    road_index.for_each_near(p, |owner, d, _| {
        if d < roads[owner as usize].width * 0.5 + 0.6 {
            on_road = true;
        }
    });
    if on_road {
        return Ground::Road;
    }
    if hedge_index
        .nearest(p)
        .is_some_and(|h| h.dist < NAV_CELL * 0.72)
    {
        return Ground::Hedge;
    }
    let near_ruin = buildings
        .iter()
        .any(|b| b.damage == Damage::Ruined && b.contains(p, 5.0));
    if near_ruin {
        return Ground::Rubble;
    }
    match fields.kind_at(p) {
        FieldKind::Wood => Ground::Wood,
        FieldKind::Marsh => Ground::Marsh,
        _ => Ground::Open,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generation_is_deterministic_and_populated() {
        let a = generate(1944);
        let b = generate(1944);
        assert_eq!(a.hedges.len(), b.hedges.len());
        assert_eq!(a.scatter.foliage.len(), b.scatter.foliage.len());
        assert_eq!(a.height.h, b.height.h);

        assert!(
            a.buildings.len() > 40,
            "only {} buildings",
            a.buildings.len()
        );
        assert!(a.hedges.len() > 200, "only {} hedges", a.hedges.len());
        assert!(
            a.scatter.trees.len() > 500,
            "only {} trees",
            a.scatter.trees.len()
        );
        assert!(!a.bridges.is_empty());
        let ruined = a
            .buildings
            .iter()
            .filter(|b| b.damage == Damage::Ruined)
            .count();
        assert!(ruined >= 5, "only {ruined} ruins");
    }

    #[test]
    fn water_lies_below_its_banks_and_bridges_above_the_water() {
        let w = generate(1944);
        for (si, s) in w.streams.iter().enumerate() {
            for (k, &p) in s.line.pts.iter().enumerate().step_by(10) {
                if p.x.abs() > HALF - 10.0 || p.y.abs() > HALF - 10.0 {
                    continue;
                }
                // At the confluence one stream's bank is the other's channel.
                let near_other = w
                    .streams
                    .iter()
                    .enumerate()
                    .any(|(oi, o)| oi != si && o.line.closest(p).0 < o.width + 12.0);
                if near_other {
                    continue;
                }
                let bank = s.line.tangent_at(s.line.cum[k]).perp() * (s.width * 0.5 + 4.0);
                let lowest_bank = w.height.at(p + bank).min(w.height.at(p - bank));
                assert!(lowest_bank > s.level[k] - 0.2, "{} floods at {p:?}", s.name);
            }
        }
        for b in &w.bridges {
            let s = &w.streams[b.stream];
            let water = s.level_at(s.line.closest(b.pos).1);
            assert!(
                b.deck > water + 2.0,
                "bridge deck {} too close to water {water}",
                b.deck
            );
        }
    }

    #[test]
    fn every_settlement_is_reachable_by_road_from_the_edge() {
        let w = generate(1944);
        let start = w.roads[0].line.point_at(30.0);
        for s in &w.settlements {
            let path = w
                .nav
                .find_path(start, s.centre, nav::Mobility::Wheeled, &|_| 0.0);
            let path = path.unwrap_or_else(|| panic!("no wheeled route to {}", s.name));
            assert!(
                path.last().unwrap().distance(s.centre) < 40.0,
                "route to {} stops short",
                s.name
            );
        }
    }
}
