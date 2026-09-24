//! The bocage: small irregular fields, each enclosed by a hedgerow on an
//! earth bank.
//!
//! Fields are cells of a Voronoi diagram over a jittered grid of sites, with
//! a smooth domain warp so their boundaries wander. Some neighbouring cells
//! are merged into one larger field. Hedgerows run along the remaining cell
//! boundaries, and along both sides of every road outside the villages.

use super::HALF;
use super::geom::{Polyline, SegIndex};
use super::hydro::Stream;
use super::noise::fbm;
use super::rng::Rng;
use super::roads::{Road, Settlement};
use super::settlements::Building;
use bevy::math::Vec2;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FieldKind {
    Pasture,
    Ploughed,
    Stubble,
    /// Winter wheat or beet, in rows.
    Crop,
    Orchard,
    Wood,
    /// Waterlogged meadow by a stream.
    Marsh,
    /// Gardens, yards and closes inside a village or farm.
    Yard,
}

/// Site spacing, east-west and north-south. A rectangular lattice gives the
/// roughly four-sided fields of real bocage rather than a honeycomb; a
/// typical field is a hectare or so.
pub const SPACING: Vec2 = Vec2::new(96.0, 70.0);
const WARP_SCALE: f32 = 120.0;
const WARP_AMOUNT: f32 = 10.0;

#[derive(Clone, Debug)]
pub struct Fields {
    /// Sites per side of the grid.
    pub n: usize,
    pub origin: Vec2,
    pub sites: Vec<Vec2>,
    /// Union-find root of each site: sites with the same root are one field.
    pub group: Vec<u32>,
    pub kind: Vec<FieldKind>,
    /// Direction of ploughing, rows or orchard lines, radians.
    pub angle: Vec<f32>,
    /// Per-field variation in colour, 0-1.
    pub tone: Vec<f32>,
    warp_seed: u32,
}

/// Where a map point falls among the fields.
#[derive(Clone, Copy, Debug)]
pub struct FieldHit {
    pub site: usize,
    /// Distance to the nearest boundary with a different site.
    pub edge: f32,
    /// The site across that boundary.
    pub neighbour: usize,
}

impl Fields {
    fn warp(&self, p: Vec2) -> Vec2 {
        let q = p / WARP_SCALE;
        Vec2::new(
            fbm(q, 2, self.warp_seed),
            fbm(q + Vec2::new(31.7, -12.3), 2, self.warp_seed),
        ) * WARP_AMOUNT
    }

    /// Maps a point on a site-space boundary back into the world, inverting
    /// the warp by fixed-point iteration (the warp is small and smooth).
    fn unwarp(&self, q: Vec2) -> Vec2 {
        let mut p = q;
        for _ in 0..3 {
            p = q - self.warp(p);
        }
        p
    }

    fn cell_of(&self, q: Vec2) -> (i32, i32) {
        let c = ((q - self.origin) / SPACING).floor();
        (c.x as i32, c.y as i32)
    }

    fn site_index(&self, i: i32, j: i32) -> Option<usize> {
        let n = self.n as i32;
        (i >= 0 && j >= 0 && i < n && j < n).then(|| (j * n + i) as usize)
    }

    pub fn at(&self, p: Vec2) -> FieldHit {
        let q = p + self.warp(p);
        let (ci, cj) = self.cell_of(q);
        let mut best = (f32::INFINITY, 0usize);
        let mut second = (f32::INFINITY, 0usize);
        for dj in -1..=1 {
            for di in -1..=1 {
                if let Some(k) = self.site_index(ci + di, cj + dj) {
                    let d2 = self.sites[k].distance_squared(q);
                    if d2 < best.0 {
                        second = best;
                        best = (d2, k);
                    } else if d2 < second.0 {
                        second = (d2, k);
                    }
                }
            }
        }
        let gap = self.sites[best.1].distance(self.sites[second.1]).max(1e-3);
        FieldHit {
            site: best.1,
            edge: (second.0 - best.0) / (2.0 * gap),
            neighbour: second.1,
        }
    }

    pub fn kind_at(&self, p: Vec2) -> FieldKind {
        self.kind[self.at(p).site]
    }

    pub fn same_field(&self, a: usize, b: usize) -> bool {
        self.group[a] == self.group[b]
    }
}

fn find(parent: &mut [u32], mut x: u32) -> u32 {
    while parent[x as usize] != x {
        parent[x as usize] = parent[parent[x as usize] as usize];
        x = parent[x as usize];
    }
    x
}

fn union(parent: &mut [u32], a: u32, b: u32) {
    let (ra, rb) = (find(parent, a), find(parent, b));
    if ra != rb {
        parent[ra.max(rb) as usize] = ra.min(rb);
    }
}

/// A convex polygon whose every edge remembers which neighbouring site's
/// bisector made it.
type Cell = Vec<(Vec2, i32)>;

fn clip(poly: &Cell, mid: Vec2, normal: Vec2, owner: i32) -> Cell {
    let inside = |v: Vec2| (v - mid).dot(normal) <= 0.0;
    let mut out = Vec::with_capacity(poly.len() + 1);
    for k in 0..poly.len() {
        let (a, ea) = poly[k];
        let (b, _) = poly[(k + 1) % poly.len()];
        let (ia, ib) = (inside(a), inside(b));
        let cross = || {
            let da = (a - mid).dot(normal);
            let db = (b - mid).dot(normal);
            a.lerp(b, da / (da - db))
        };
        match (ia, ib) {
            (true, true) => out.push((a, ea)),
            (true, false) => {
                out.push((a, ea));
                out.push((cross(), owner));
            }
            (false, true) => out.push((cross(), ea)),
            (false, false) => {}
        }
    }
    out
}

pub struct Hedge {
    pub line: Polyline,
    /// Lines a road rather than dividing two fields.
    pub road_side: bool,
}

/// Everything the hedge layout has to keep clear of.
pub struct Obstacles<'a> {
    pub roads: &'a [Road],
    pub road_index: &'a SegIndex,
    pub stream_index: &'a SegIndex,
    pub streams: &'a [Stream],
    pub settlements: &'a [Settlement],
    pub buildings: &'a [Building],
}

impl Obstacles<'_> {
    fn clear_of_roads(&self, p: Vec2, margin: f32) -> bool {
        let mut clear = true;
        self.road_index.for_each_near(p, |owner, d, _| {
            if d < self.roads[owner as usize].width * 0.5 + margin {
                clear = false;
            }
        });
        clear
    }

    fn clear_of_streams(&self, p: Vec2, margin: f32) -> bool {
        let mut clear = true;
        self.stream_index.for_each_near(p, |owner, d, _| {
            if d < self.streams[owner as usize].width * 0.5 + margin {
                clear = false;
            }
        });
        clear
    }

    fn clear_of_buildings(&self, p: Vec2, margin: f32) -> bool {
        !self.buildings.iter().any(|b| b.contains(p, margin))
    }

    fn in_settlement(&self, p: Vec2, scale: f32) -> bool {
        self.settlements
            .iter()
            .any(|s| s.centre.distance(p) < s.radius * scale)
    }
}

pub fn generate(rng: &mut Rng, obstacles: &Obstacles) -> Fields {
    // Enough sites to cover the map along the denser axis, plus a margin ring.
    let n = ((2.0 * HALF) / SPACING.min_element()).ceil() as usize + 2;
    let origin = -Vec2::splat(HALF) - SPACING;
    let mut sites = Vec::with_capacity(n * n);
    for j in 0..n {
        for i in 0..n {
            let jitter = Vec2::new(rng.range(-0.33, 0.33), rng.range(-0.33, 0.33)) * SPACING;
            sites.push(origin + (Vec2::new(i as f32, j as f32) + 0.5) * SPACING + jitter);
        }
    }
    let count = sites.len();
    let mut fields = Fields {
        n,
        origin,
        sites,
        group: (0..count as u32).collect(),
        kind: vec![FieldKind::Pasture; count],
        angle: (0..count).map(|_| rng.angle()).collect(),
        tone: (0..count).map(|_| rng.f32()).collect(),
        warp_seed: rng.next_u64() as u32,
    };

    // Merge some neighbours into larger fields.
    let mut parent: Vec<u32> = (0..count as u32).collect();
    for j in 0..n as i32 {
        for i in 0..n as i32 {
            let k = fields.site_index(i, j).unwrap() as u32;
            for (di, dj) in [(1, 0), (0, 1)] {
                if let Some(m) = fields.site_index(i + di, j + dj)
                    && rng.chance(0.24)
                {
                    union(&mut parent, k, m as u32);
                }
            }
        }
    }

    // Village closes and farmyards take priority, then the wet meadows.
    let site_kind = |p: Vec2, rng: &mut Rng| -> Option<FieldKind> {
        if obstacles.in_settlement(p, 0.95) {
            return Some(FieldKind::Yard);
        }
        let near_water = obstacles
            .streams
            .iter()
            .map(|s| s.line.closest(p).0)
            .fold(f32::INFINITY, f32::min);
        (near_water < 50.0 && rng.chance(0.45)).then_some(FieldKind::Marsh)
    };
    let forced: Vec<Option<FieldKind>> = (0..count)
        .map(|k| site_kind(fields.sites[k], rng))
        .collect();
    // A settlement cell never shares a field with open country.
    for k in 0..count {
        if forced[k] == Some(FieldKind::Yard) {
            parent[k] = k as u32;
        }
    }
    for k in 0..count {
        if forced[k] == Some(FieldKind::Yard) {
            continue;
        }
        let root = find(&mut parent, k as u32);
        if forced[root as usize] == Some(FieldKind::Yard) {
            parent[k] = k as u32;
        }
    }

    for k in 0..count {
        let root = find(&mut parent, k as u32) as usize;
        fields.group[k] = root as u32;
    }
    for (k, &forced_kind) in forced.iter().enumerate() {
        let root = fields.group[k] as usize;
        if root != k {
            continue;
        }
        let kind = forced_kind.unwrap_or_else(|| {
            let roll = rng.f32();
            match roll {
                r if r < 0.38 => FieldKind::Pasture,
                r if r < 0.60 => FieldKind::Ploughed,
                r if r < 0.72 => FieldKind::Stubble,
                r if r < 0.82 => FieldKind::Crop,
                r if r < 0.95 => FieldKind::Orchard,
                _ => FieldKind::Wood,
            }
        });
        fields.kind[k] = kind;
    }
    for k in 0..count {
        let root = fields.group[k] as usize;
        fields.kind[k] = fields.kind[root];
        fields.angle[k] = fields.angle[root];
        fields.tone[k] = fields.tone[root];
    }
    fields
}

/// Splits `pts` into runs where `keep` holds, dropping runs shorter than
/// `min_len`.
fn runs(pts: &[Vec2], keep: impl Fn(Vec2) -> bool, min_len: f32) -> Vec<Polyline> {
    let mut out = Vec::new();
    let mut cur: Vec<Vec2> = Vec::new();
    let mut flush = |cur: &mut Vec<Vec2>| {
        if cur.len() >= 2 {
            let line = Polyline::new(std::mem::take(cur));
            if line.length() >= min_len {
                out.push(line);
            }
        }
        cur.clear();
    };
    for &p in pts {
        if keep(p) {
            cur.push(p);
        } else {
            flush(&mut cur);
        }
    }
    flush(&mut cur);
    out
}

const GATE: f32 = 7.0;

/// The part of `line` between arc lengths `a` and `b`, if it is long enough
/// to be worth planting.
fn sub_line(line: &Polyline, a: f32, b: f32) -> Option<Polyline> {
    if b - a < 3.0 {
        return None;
    }
    let n = ((b - a) / 2.0).ceil() as usize;
    Some(Polyline::new(
        (0..=n)
            .map(|k| line.point_at(a + (b - a) * k as f32 / n as f32))
            .collect(),
    ))
}

/// Cuts gateways into a hedge, about one per `gate_every` metres: bocage
/// fields are entered through gaps, and the tanks rely on them.
fn gated(rng: &mut Rng, line: Polyline, gate_every: f32) -> Vec<Polyline> {
    let len = line.length();
    let gates = if len < 24.0 {
        0
    } else {
        (len / gate_every + rng.f32()).floor() as usize
    };
    let mut out = Vec::new();
    let mut start = 0.0;
    for g in 0..gates {
        let centre = len * (g as f32 + rng.range(0.3, 0.7)) / gates as f32;
        out.extend(sub_line(&line, start, centre - GATE * 0.5));
        start = centre + GATE * 0.5;
    }
    out.extend(sub_line(&line, start, len));
    out
}

pub fn hedges(rng: &mut Rng, fields: &Fields, obstacles: &Obstacles) -> Vec<Hedge> {
    let keep = |p: Vec2| {
        p.x.abs() < HALF + 20.0
            && p.y.abs() < HALF + 20.0
            && obstacles.clear_of_roads(p, 2.0)
            && obstacles.clear_of_streams(p, 3.0)
            && obstacles.clear_of_buildings(p, 2.5)
    };

    let mut out = Vec::new();
    let n = fields.n as i32;
    for j in 0..n {
        for i in 0..n {
            let k = fields.site_index(i, j).unwrap();
            let s = fields.sites[k];
            let mut cell: Cell = vec![
                (s + Vec2::new(-2.5, -2.5) * SPACING.max_element(), -1),
                (s + Vec2::new(2.5, -2.5) * SPACING.max_element(), -1),
                (s + Vec2::new(2.5, 2.5) * SPACING.max_element(), -1),
                (s + Vec2::new(-2.5, 2.5) * SPACING.max_element(), -1),
            ];
            for dj in -2..=2 {
                for di in -2..=2 {
                    if let Some(m) = fields.site_index(i + di, j + dj)
                        && m != k
                    {
                        let t = fields.sites[m];
                        cell = clip(&cell, (s + t) * 0.5, t - s, m as i32);
                    }
                }
            }
            for e in 0..cell.len() {
                let (a, owner) = cell[e];
                let (b, _) = cell[(e + 1) % cell.len()];
                if owner < 0 || (owner as usize) <= k {
                    continue; // each shared edge once, from its lower site
                }
                let m = owner as usize;
                if fields.same_field(k, m) {
                    continue;
                }
                if fields.kind[k] == FieldKind::Yard && fields.kind[m] == FieldKind::Yard {
                    continue;
                }
                let steps = (a.distance(b) / 3.0).ceil().max(1.0) as usize;
                let pts: Vec<Vec2> = (0..=steps)
                    .map(|t| fields.unwarp(a.lerp(b, t as f32 / steps as f32)))
                    .collect();
                for run in runs(&pts, keep, 6.0) {
                    for piece in gated(rng, run, 70.0) {
                        out.push(Hedge {
                            line: piece,
                            road_side: false,
                        });
                    }
                }
            }
        }
    }

    // Hedges line both sides of the roads in open country.
    for (ri, road) in obstacles.roads.iter().enumerate() {
        let offset = road.width * 0.5 + 2.4;
        for side in [-1.0f32, 1.0] {
            let pts: Vec<Vec2> = road
                .line
                .pts
                .iter()
                .enumerate()
                .map(|(v, &p)| {
                    let tangent = road.line.tangent_at(road.line.cum[v]);
                    p + tangent.perp() * side * offset
                })
                .collect();
            let keep_side = |p: Vec2| {
                keep_other_roads(p, ri, obstacles)
                    && obstacles.clear_of_streams(p, 3.0)
                    && obstacles.clear_of_buildings(p, 2.5)
                    && !obstacles.in_settlement(p, 0.85)
                    && p.x.abs() < HALF + 20.0
                    && p.y.abs() < HALF + 20.0
            };
            for run in runs(&pts, keep_side, 8.0) {
                for piece in gated(rng, run, 110.0) {
                    out.push(Hedge {
                        line: piece,
                        road_side: true,
                    });
                }
            }
        }
    }
    out
}

fn keep_other_roads(p: Vec2, own: usize, obstacles: &Obstacles) -> bool {
    let mut clear = true;
    obstacles.road_index.for_each_near(p, |owner, d, _| {
        let road = &obstacles.roads[owner as usize];
        let margin = if owner as usize == own { 1.0 } else { 2.0 };
        if d < road.width * 0.5 + margin {
            clear = false;
        }
    });
    clear
}

#[cfg(test)]
mod tests {
    use super::*;

    fn clipped_square() -> Cell {
        let sq: Cell = vec![
            (Vec2::new(-1.0, -1.0), -1),
            (Vec2::new(1.0, -1.0), -1),
            (Vec2::new(1.0, 1.0), -1),
            (Vec2::new(-1.0, 1.0), -1),
        ];
        clip(&sq, Vec2::new(0.5, 0.0), Vec2::X, 7)
    }

    #[test]
    fn clipping_labels_the_new_edge_with_its_neighbour() {
        let cell = clipped_square();
        assert_eq!(cell.len(), 4);
        // Exactly one edge lies on x = 0.5 and it belongs to site 7.
        let mut on_line = 0;
        for e in 0..cell.len() {
            let (a, owner) = cell[e];
            let (b, _) = cell[(e + 1) % cell.len()];
            if (a.x - 0.5).abs() < 1e-5 && (b.x - 0.5).abs() < 1e-5 {
                assert_eq!(owner, 7);
                on_line += 1;
            } else {
                assert_eq!(owner, -1);
            }
        }
        assert_eq!(on_line, 1);
    }

    #[test]
    fn gates_shorten_a_hedge_by_their_width() {
        let line = Polyline::new(vec![Vec2::ZERO, Vec2::new(100.0, 0.0)]);
        let mut rng = Rng::new(4);
        let pieces = gated(&mut rng, line, 40.0);
        let gates = pieces.len() - 1;
        assert!(gates >= 2, "expected gates in a 100 m hedge");
        let total: f32 = pieces.iter().map(|p| p.length()).sum();
        assert!(
            (total - (100.0 - GATE * gates as f32)).abs() < 1e-2,
            "{total}"
        );
    }

    #[test]
    fn runs_split_where_the_predicate_fails() {
        let pts: Vec<Vec2> = (0..20).map(|i| Vec2::new(i as f32 * 2.0, 0.0)).collect();
        let r = runs(&pts, |p| !(10.0..20.0).contains(&p.x), 4.0);
        assert_eq!(r.len(), 2);
    }
}
