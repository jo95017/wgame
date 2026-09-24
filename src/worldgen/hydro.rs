//! Streams: meandering channels that run downhill across the map.

use super::HALF;
use super::geom::{Polyline, catmull_rom};
use super::noise::perlin;
use super::rng::Rng;
use super::terrain::BaseTerrain;
use bevy::math::Vec2;

#[derive(Clone, Debug)]
pub struct Stream {
    pub name: String,
    pub line: Polyline,
    pub width: f32,
    /// Water surface height at each vertex, never rising downstream.
    pub level: Vec<f32>,
}

impl Stream {
    pub fn level_at(&self, s: f32) -> f32 {
        self.line.value_at(&self.level, s)
    }
}

/// Walks from `start` towards `goal`, meandering, until `stop` says so.
fn meander(
    rng: &mut Rng,
    start: Vec2,
    goal: impl Fn(Vec2) -> Vec2,
    stop: impl Fn(Vec2) -> bool,
) -> Vec<Vec2> {
    let seed = rng.next_u64() as u32;
    let mut pts = vec![start];
    let mut p = start;
    let step = 6.0;
    for k in 0..1200 {
        let to_goal = (goal(p) - p).normalize_or(Vec2::X);
        let wander = perlin(Vec2::splat(k as f32 * step / 130.0), seed) * 1.15;
        let dir = Vec2::from_angle(to_goal.to_angle() + wander);
        p += dir * step;
        pts.push(p);
        if stop(p) {
            break;
        }
    }
    // Two rounds of corner cutting turn the walk into smooth bends.
    for _ in 0..2 {
        pts = chaikin(&pts);
    }
    catmull_rom(&pts, 4.0)
}

fn chaikin(pts: &[Vec2]) -> Vec<Vec2> {
    let mut out = vec![pts[0]];
    for w in pts.windows(2) {
        out.push(w[0].lerp(w[1], 0.25));
        out.push(w[0].lerp(w[1], 0.75));
    }
    out.push(*pts.last().unwrap());
    out
}

/// Water surface along a line: the ground below it, smoothed, then made
/// monotonic so the stream never flows uphill, and set down into a channel.
fn water_levels(line: &Polyline, base: &BaseTerrain, floor: f32) -> Vec<f32> {
    let ground: Vec<f32> = line.pts.iter().map(|&p| base.height(p)).collect();
    let n = ground.len();
    let window = 10;
    let mut smooth = vec![0.0; n];
    for (i, s) in smooth.iter_mut().enumerate() {
        let lo = i.saturating_sub(window);
        let hi = (i + window).min(n - 1);
        *s = ground[lo..=hi].iter().sum::<f32>() / (hi - lo + 1) as f32;
    }
    let mut running = f32::INFINITY;
    smooth
        .iter()
        .map(|&h| {
            running = running.min(h - 1.6);
            running.max(floor)
        })
        .collect()
}

pub fn generate(rng: &mut Rng, base: &BaseTerrain) -> Vec<Stream> {
    let edge = HALF + 40.0;
    let outside = move |p: Vec2| p.x.abs() > edge || p.y.abs() > edge;

    // The main brook crosses the map roughly west to east.
    let y_in = rng.range(-260.0, 260.0);
    let exit = Vec2::new(edge + 60.0, rng.range(-420.0, 420.0));
    let main_pts = meander(rng, Vec2::new(-edge, y_in), move |_| exit, outside);
    let main_line = Polyline::new(main_pts);
    let main_level = water_levels(&main_line, base, f32::MIN);
    let main = Stream {
        name: "la Seulles".into(),
        line: main_line,
        width: 7.0,
        level: main_level,
    };

    // A tributary comes down from the north and joins it part way along.
    let join_s = main.line.length() * rng.range(0.35, 0.65);
    let join = main.line.point_at(join_s);
    let start = Vec2::new(
        (join.x + rng.range(-350.0, 350.0)).clamp(-HALF + 100.0, HALF - 100.0),
        edge,
    );
    let main_ref = &main;
    let trib_pts = meander(
        rng,
        start,
        move |_| join,
        move |p| main_ref.line.closest(p).0 < 3.0,
    );
    let trib_line = Polyline::new(trib_pts);
    // The walk stops on reaching the brook anywhere, not necessarily at the
    // point it aimed for, so meet the water level where it actually arrives.
    let arrival = *trib_line.pts.last().expect("a walk has points");
    let join_level = main.level_at(main.line.closest(arrival).1);
    let mut trib_level = water_levels(&trib_line, base, join_level);
    let len = trib_line.length();
    for (level, &s) in trib_level.iter_mut().zip(&trib_line.cum) {
        let w = super::geom::smoothstep(len - 80.0, len, s);
        *level += (join_level - *level) * w;
    }
    let trib = Stream {
        name: "le Ruisseau des Aulnes".into(),
        line: trib_line,
        width: 3.8,
        level: trib_level,
    };

    vec![main, trib]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn streams_cross_the_map_and_never_flow_uphill() {
        let base = BaseTerrain::new(11);
        let streams = generate(&mut Rng::new(3), &base);
        assert_eq!(streams.len(), 2);
        for s in &streams {
            assert!(
                s.line.length() > 500.0,
                "{} is only {} m",
                s.name,
                s.line.length()
            );
            for w in s.level.windows(2) {
                assert!(w[1] <= w[0] + 1e-4, "{} rises downstream", s.name);
            }
        }
        // The tributary ends at the main stream.
        let end = *streams[1].line.pts.last().unwrap();
        assert!(streams[0].line.closest(end).0 < 6.0);
    }
}
