//! What the ground is like to drive over, path finding across it, and line of
//! sight over it.

use super::terrain::Heightfield;
use bevy::math::{Vec2, Vec3};
use std::cmp::Ordering;
use std::collections::BinaryHeap;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum Ground {
    Open,
    Road,
    Hedge,
    Water,
    Bridge,
    Building,
    Wood,
    Marsh,
    Rubble,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mobility {
    Tracked,
    HalfTracked,
    Wheeled,
}

impl Mobility {
    /// Relative cost per metre of crossing `g`, or `None` if impassable.
    /// Road is 1.0; everything else is dearer.
    pub fn cost(self, g: Ground) -> Option<f32> {
        use Ground::*;
        match (self, g) {
            (_, Water | Building) => None,
            (_, Road | Bridge) => Some(1.0),
            (Mobility::Tracked, Open) => Some(1.5),
            (Mobility::Tracked, Marsh) => Some(3.5),
            (Mobility::Tracked, Wood) => Some(5.0),
            // A tank can bull its way through a hedgerow bank, slowly and
            // belly up to the enemy, so it is a last resort.
            (Mobility::Tracked, Hedge) => Some(14.0),
            (Mobility::Tracked, Rubble) => Some(2.5),
            (Mobility::HalfTracked, Open) => Some(1.8),
            (Mobility::HalfTracked, Marsh) => Some(4.5),
            (Mobility::HalfTracked, Rubble) => Some(3.0),
            (Mobility::HalfTracked, Wood | Hedge) => None,
            (Mobility::Wheeled, Open) => Some(2.6),
            (Mobility::Wheeled, Rubble) => Some(5.0),
            (Mobility::Wheeled, Marsh | Wood | Hedge) => None,
        }
    }

    /// Fraction of road speed achievable on `g`.
    pub fn speed_factor(self, g: Ground) -> f32 {
        match self.cost(g) {
            Some(c) => (1.0 / c).max(0.12),
            None => 0.1,
        }
    }
}

pub struct NavGrid {
    pub n: usize,
    pub cell: f32,
    pub origin: Vec2,
    pub ground: Vec<Ground>,
}

#[derive(Copy, Clone, PartialEq)]
struct Node {
    f: f32,
    idx: u32,
}

impl Eq for Node {}

impl Ord for Node {
    fn cmp(&self, other: &Self) -> Ordering {
        // Min-heap on f.
        other
            .f
            .total_cmp(&self.f)
            .then_with(|| self.idx.cmp(&other.idx))
    }
}

impl PartialOrd for Node {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

/// Cap on nodes expanded by one search, so a hopeless request cannot stall a frame.
const SEARCH_BUDGET: usize = 350_000;

impl NavGrid {
    pub fn build(
        n: usize,
        cell: f32,
        origin: Vec2,
        classify: impl Fn(Vec2) -> Ground + Sync,
    ) -> Self {
        use rayon::prelude::*;
        let ground = (0..n * n)
            .into_par_iter()
            .map(|k| classify(origin + (Vec2::new((k % n) as f32, (k / n) as f32) + 0.5) * cell))
            .collect();
        Self {
            n,
            cell,
            origin,
            ground,
        }
    }

    pub fn cell_of(&self, p: Vec2) -> Option<(usize, usize)> {
        let q = ((p - self.origin) / self.cell).floor();
        (q.x >= 0.0 && q.y >= 0.0 && (q.x as usize) < self.n && (q.y as usize) < self.n)
            .then_some((q.x as usize, q.y as usize))
    }

    pub fn centre(&self, i: usize, j: usize) -> Vec2 {
        self.origin + (Vec2::new(i as f32, j as f32) + 0.5) * self.cell
    }

    pub fn at(&self, p: Vec2) -> Ground {
        self.cell_of(p)
            .map(|(i, j)| self.ground[j * self.n + i])
            .unwrap_or(Ground::Water)
    }

    pub fn passable(&self, p: Vec2, m: Mobility) -> bool {
        m.cost(self.at(p)).is_some()
    }

    /// The passable cell centre nearest `p`, searching outwards ring by ring.
    pub fn nearest_passable(&self, p: Vec2, m: Mobility) -> Option<Vec2> {
        let (ci, cj) = self.cell_of(p.clamp(
            self.origin,
            self.origin + Vec2::splat(self.n as f32 * self.cell - 1e-3),
        ))?;
        for r in 0..40i32 {
            let mut best: Option<(f32, Vec2)> = None;
            for dj in -r..=r {
                for di in -r..=r {
                    if di.abs() != r && dj.abs() != r {
                        continue;
                    }
                    let (i, j) = (ci as i32 + di, cj as i32 + dj);
                    if i < 0 || j < 0 || i >= self.n as i32 || j >= self.n as i32 {
                        continue;
                    }
                    let c = self.centre(i as usize, j as usize);
                    if m.cost(self.ground[j as usize * self.n + i as usize])
                        .is_some()
                    {
                        let d = c.distance_squared(p);
                        if best.is_none_or(|b| d < b.0) {
                            best = Some((d, c));
                        }
                    }
                }
            }
            if let Some((_, c)) = best {
                return Some(c);
            }
        }
        None
    }

    /// A* from `from` to `to` for a vehicle of mobility `m`. `extra(p)` adds
    /// a per-metre penalty at a point — used to steer round the enemy. The
    /// path is returned as waypoints, straightened where the ground allows.
    /// If `to` cannot be reached, for instance inside a hedged field with no
    /// gate for a wheeled vehicle, the path goes as close to it as it can;
    /// `None` only if the vehicle cannot move at all.
    pub fn find_path(
        &self,
        from: Vec2,
        to: Vec2,
        m: Mobility,
        extra: &dyn Fn(Vec2) -> f32,
    ) -> Option<Vec<Vec2>> {
        let start = self.nearest_passable(from, m)?;
        let goal = self.nearest_passable(to, m)?;
        let (si, sj) = self.cell_of(start)?;
        let (gi, gj) = self.cell_of(goal)?;
        let n = self.n;
        let idx = |i: usize, j: usize| (j * n + i) as u32;
        let s = idx(si, sj);
        let g = idx(gi, gj);

        let mut cost_so_far = vec![f32::INFINITY; n * n];
        let mut came_from = vec![u32::MAX; n * n];
        let mut open = BinaryHeap::new();
        let h = |i: usize, j: usize| {
            let dx = (i as f32 - gi as f32).abs();
            let dy = (j as f32 - gj as f32).abs();
            (dx.max(dy) + (std::f32::consts::SQRT_2 - 1.0) * dx.min(dy)) * self.cell
        };
        cost_so_far[s as usize] = 0.0;
        open.push(Node {
            f: h(si, sj),
            idx: s,
        });
        let mut expanded = 0;
        let mut found = false;
        // The reached cell nearest the goal, in case the goal is out of reach.
        let mut closest = (h(si, sj), s);
        while let Some(Node { idx: cur, .. }) = open.pop() {
            if cur == g {
                found = true;
                break;
            }
            let here_h = h((cur as usize) % n, (cur as usize) / n);
            if here_h < closest.0 {
                closest = (here_h, cur);
            }
            expanded += 1;
            if expanded > SEARCH_BUDGET {
                break;
            }
            let (ci, cj) = ((cur as usize) % n, (cur as usize) / n);
            let here = cost_so_far[cur as usize];
            for (di, dj) in [
                (-1, 0),
                (1, 0),
                (0, -1),
                (0, 1),
                (-1, -1),
                (1, -1),
                (-1, 1),
                (1, 1),
            ] {
                let (ni, nj) = (ci as i32 + di, cj as i32 + dj);
                if ni < 0 || nj < 0 || ni >= n as i32 || nj >= n as i32 {
                    continue;
                }
                let (ni, nj) = (ni as usize, nj as usize);
                let Some(step_cost) = m.cost(self.ground[nj * n + ni]) else {
                    continue;
                };
                // No cutting corners diagonally between two blocked cells.
                if di != 0 && dj != 0 {
                    let a = m.cost(self.ground[cj * n + ni]);
                    let b = m.cost(self.ground[nj * n + ci]);
                    if a.is_none() || b.is_none() {
                        continue;
                    }
                }
                let len = if di != 0 && dj != 0 {
                    std::f32::consts::SQRT_2
                } else {
                    1.0
                } * self.cell;
                let next_cost = here + len * (step_cost + extra(self.centre(ni, nj)));
                let k = nj * n + ni;
                if next_cost < cost_so_far[k] {
                    cost_so_far[k] = next_cost;
                    came_from[k] = cur;
                    open.push(Node {
                        f: next_cost + h(ni, nj),
                        idx: k as u32,
                    });
                }
            }
        }
        let end = if found { g } else { closest.1 };
        if end == s {
            return None;
        }
        let mut cells = vec![end];
        let mut cur = end;
        while cur != s {
            cur = came_from[cur as usize];
            cells.push(cur);
        }
        cells.reverse();
        let pts: Vec<Vec2> = cells
            .iter()
            .map(|&c| self.centre(c as usize % n, c as usize / n))
            .collect();
        let exact = if found { to } else { pts[pts.len() - 1] };
        Some(self.straighten(&pts, m, exact, extra))
    }

    /// Per-metre cost of standing at `p`, penalty included; `None` if impassable.
    fn full_cost(&self, p: Vec2, m: Mobility, extra: &dyn Fn(Vec2) -> f32) -> Option<f32> {
        m.cost(self.at(p)).map(|c| c + extra(p))
    }

    /// Whether a straight run from `a` to `b` stays on ground no dearer than
    /// `limit` for mobility `m`, penalty included.
    fn clear_run(
        &self,
        a: Vec2,
        b: Vec2,
        m: Mobility,
        limit: f32,
        extra: &dyn Fn(Vec2) -> f32,
    ) -> bool {
        let steps = (a.distance(b) / (self.cell * 0.5)).ceil().max(1.0) as usize;
        (0..=steps).all(|k| {
            let p = a.lerp(b, k as f32 / steps as f32);
            self.full_cost(p, m, extra)
                .is_some_and(|c| c <= limit + 1e-4)
        })
    }

    /// Removes waypoints wherever a straight line to a later one crosses no
    /// dearer ground, so vehicles drive lines rather than grid staircases.
    fn straighten(
        &self,
        pts: &[Vec2],
        m: Mobility,
        exact_goal: Vec2,
        extra: &dyn Fn(Vec2) -> f32,
    ) -> Vec<Vec2> {
        let mut out = vec![pts[0]];
        let mut anchor = 0;
        while anchor < pts.len() - 1 {
            let cost_at = |p: Vec2| self.full_cost(p, m, extra).unwrap_or(1.0);
            let limit = cost_at(pts[anchor]).max(cost_at(pts[anchor + 1]));
            let mut reach = anchor + 1;
            for k in (anchor + 2..pts.len()).rev().take(160) {
                if self.clear_run(pts[anchor], pts[k], m, limit, extra) {
                    reach = k;
                    break;
                }
            }
            out.push(pts[reach]);
            anchor = reach;
        }
        // Finish on the exact point asked for if the vehicle can stand there.
        if self.passable(exact_goal, m)
            && let Some(last) = out.last_mut()
            && last.distance(exact_goal) < self.cell * 2.0
        {
            *last = exact_goal;
        }
        out
    }

    /// Whether an observer at `a` can see a target at `b` (both world points,
    /// map x, map y, height). Hedgerows, woods, buildings and the lie of the
    /// land all block; the first and last few metres are ignored so a
    /// vehicle standing against a hedge can still see over it.
    pub fn line_of_sight(&self, a: Vec3, b: Vec3, terrain: &Heightfield) -> bool {
        let flat = (b.truncate() - a.truncate()).length();
        let steps = (flat / 2.0).ceil() as usize;
        for k in 1..steps {
            let t = k as f32 / steps as f32;
            let along = flat * t;
            if along < 7.0 || flat - along < 7.0 {
                continue;
            }
            let p = a.lerp(b, t);
            let ground = terrain.at(p.truncate());
            let clearance = p.z - ground;
            let blocker = match self.at(p.truncate()) {
                Ground::Hedge => 3.4,
                Ground::Wood => 14.0,
                Ground::Building => 7.5,
                _ => 0.0,
            };
            if clearance < blocker || clearance < 0.0 {
                return false;
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A 40 x 40 grid of open ground with a wall of hedge down the middle,
    /// with one gap, and a road along the bottom row.
    fn test_grid() -> NavGrid {
        NavGrid::build(40, 3.0, Vec2::ZERO, |p| {
            let (i, j) = ((p.x / 3.0) as i32, (p.y / 3.0) as i32);
            if i == 20 && j != 30 {
                Ground::Hedge
            } else if j == 0 {
                Ground::Road
            } else {
                Ground::Open
            }
        })
    }

    #[test]
    fn wheeled_vehicles_use_the_gate() {
        let grid = test_grid();
        let path = grid
            .find_path(
                Vec2::new(30.0, 60.0),
                Vec2::new(90.0, 60.0),
                Mobility::Wheeled,
                &|_| 0.0,
            )
            .expect("there is a gate");
        // Every leg stays on passable ground.
        for w in path.windows(2) {
            assert!(
                grid.clear_run(w[0], w[1], Mobility::Wheeled, f32::MAX, &|_| 0.0),
                "leg {w:?} crosses the hedge"
            );
        }
        assert!(
            path.iter().any(|p| (p.y - 91.5).abs() < 6.0),
            "path should pass the gate at y~91: {path:?}"
        );
    }

    #[test]
    fn a_blocked_goal_is_reached_at_its_nearest_passable_cell() {
        let grid = NavGrid::build(10, 3.0, Vec2::ZERO, |p| {
            if p.x > 15.0 {
                Ground::Water
            } else {
                Ground::Open
            }
        });
        let path = grid
            .find_path(
                Vec2::new(2.0, 2.0),
                Vec2::new(28.0, 2.0),
                Mobility::Tracked,
                &|_| 0.0,
            )
            .unwrap();
        assert!(path.last().unwrap().x < 15.0);
    }

    #[test]
    fn enemy_penalty_bends_the_route() {
        let grid = NavGrid::build(40, 3.0, Vec2::ZERO, |_| Ground::Open);
        let enemy = Vec2::new(60.0, 60.0);
        let avoid = |p: Vec2| if p.distance(enemy) < 25.0 { 20.0 } else { 0.0 };
        let path = grid
            .find_path(
                Vec2::new(5.0, 60.0),
                Vec2::new(115.0, 60.0),
                Mobility::Tracked,
                &avoid,
            )
            .unwrap();
        let closest = path
            .windows(2)
            .map(|w| crate::worldgen::geom::seg_dist(enemy, w[0], w[1]).0)
            .fold(f32::INFINITY, f32::min);
        assert!(closest > 20.0, "route passes {closest} m from the enemy");
    }

    #[test]
    fn hedges_block_sight_but_open_ground_does_not() {
        let grid = test_grid();
        let flat = Heightfield::build(41, 3.0, Vec2::ZERO, |_| 0.0);
        let eye = 2.5;
        assert!(grid.line_of_sight(
            Vec3::new(30.0, 45.0, eye),
            Vec3::new(50.0, 45.0, eye),
            &flat
        ));
        assert!(!grid.line_of_sight(
            Vec3::new(30.0, 45.0, eye),
            Vec3::new(90.0, 45.0, eye),
            &flat
        ));
        // Through the gate is clear.
        assert!(grid.line_of_sight(
            Vec3::new(40.0, 91.5, eye),
            Vec3::new(80.0, 91.5, eye),
            &flat
        ));
    }

    #[test]
    fn a_hill_blocks_sight() {
        let grid = NavGrid::build(40, 3.0, Vec2::ZERO, |_| Ground::Open);
        let hill = Heightfield::build(41, 3.0, Vec2::ZERO, |p| {
            12.0 * (-(p.x - 60.0).powi(2) / 200.0).exp()
        });
        assert!(!grid.line_of_sight(
            Vec3::new(10.0, 60.0, 2.5),
            Vec3::new(110.0, 60.0, 2.5),
            &hill
        ));
    }

    #[test]
    fn an_unreachable_goal_is_approached_as_closely_as_possible() {
        // A hedged pen with no gate in the middle of open ground.
        let grid = NavGrid::build(40, 3.0, Vec2::ZERO, |p| {
            let (i, j) = ((p.x / 3.0) as i32, (p.y / 3.0) as i32);
            let on_ring = (i == 25 || i == 35) && (25..=35).contains(&j)
                || (j == 25 || j == 35) && (25..=35).contains(&i);
            if on_ring { Ground::Hedge } else { Ground::Open }
        });
        let goal = Vec2::new(90.0, 90.0);
        let path = grid
            .find_path(Vec2::new(10.0, 10.0), goal, Mobility::Wheeled, &|_| 0.0)
            .expect("gets as close as it can");
        let end = *path.last().unwrap();
        assert!(
            end.distance(goal) < 20.0,
            "stopped at {end}, far from the pen"
        );
        let inside_pen = (78.0..105.0).contains(&end.x) && (78.0..105.0).contains(&end.y);
        assert!(
            !inside_pen && grid.passable(end, Mobility::Wheeled),
            "ended at {end}"
        );
    }
}
