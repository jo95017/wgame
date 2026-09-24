//! 2D geometry on the map plane: polylines, segment queries and a bucket
//! index for fast nearest-segment lookups.
//!
//! Map coordinates are metres, `x` east and `y` north, origin at the centre.

use bevy::math::Vec2;

/// Distance from `p` to segment `a`-`b`, and the parameter of the closest
/// point along it in [0, 1].
pub fn seg_dist(p: Vec2, a: Vec2, b: Vec2) -> (f32, f32) {
    let ab = b - a;
    let len2 = ab.length_squared();
    let t = if len2 > 1e-12 {
        ((p - a).dot(ab) / len2).clamp(0.0, 1.0)
    } else {
        0.0
    };
    ((a + ab * t - p).length(), t)
}

/// Intersection parameters (t along a-b, u along c-d) of two segments.
pub fn seg_intersect(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> Option<(f32, f32)> {
    let r = b - a;
    let s = d - c;
    let denom = r.perp_dot(s);
    if denom.abs() < 1e-9 {
        return None;
    }
    let t = (c - a).perp_dot(s) / denom;
    let u = (c - a).perp_dot(r) / denom;
    ((0.0..=1.0).contains(&t) && (0.0..=1.0).contains(&u)).then_some((t, u))
}

pub fn smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Catmull-Rom spline through `ctrl`, sampled roughly every `step` metres.
pub fn catmull_rom(ctrl: &[Vec2], step: f32) -> Vec<Vec2> {
    if ctrl.len() < 2 {
        return ctrl.to_vec();
    }
    let mut out = Vec::new();
    for i in 0..ctrl.len() - 1 {
        let p0 = ctrl[i.saturating_sub(1)];
        let p1 = ctrl[i];
        let p2 = ctrl[i + 1];
        let p3 = ctrl[(i + 2).min(ctrl.len() - 1)];
        let n = ((p2 - p1).length() / step).ceil().max(1.0) as usize;
        for k in 0..n {
            let t = k as f32 / n as f32;
            let t2 = t * t;
            let t3 = t2 * t;
            let q = 0.5
                * ((2.0 * p1)
                    + (p2 - p0) * t
                    + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                    + (3.0 * p1 - p0 - 3.0 * p2 + p3) * t3);
            out.push(q);
        }
    }
    out.push(*ctrl.last().unwrap());
    out
}

/// A polyline with cumulative arc length at each vertex.
#[derive(Clone, Debug, Default)]
pub struct Polyline {
    pub pts: Vec<Vec2>,
    pub cum: Vec<f32>,
}

impl Polyline {
    pub fn new(pts: Vec<Vec2>) -> Self {
        let mut cum = Vec::with_capacity(pts.len());
        let mut s = 0.0;
        for i in 0..pts.len() {
            if i > 0 {
                s += (pts[i] - pts[i - 1]).length();
            }
            cum.push(s);
        }
        Self { pts, cum }
    }

    pub fn length(&self) -> f32 {
        self.cum.last().copied().unwrap_or(0.0)
    }

    /// Index of the segment containing arc length `s`, and the fraction along it.
    fn locate(&self, s: f32) -> (usize, f32) {
        if self.pts.len() < 2 {
            return (0, 0.0);
        }
        let s = s.clamp(0.0, self.length());
        let i = match self.cum.binary_search_by(|c| c.total_cmp(&s)) {
            Ok(i) => i.min(self.pts.len() - 2),
            Err(i) => i.saturating_sub(1).min(self.pts.len() - 2),
        };
        let seg = self.cum[i + 1] - self.cum[i];
        let f = if seg > 1e-9 {
            (s - self.cum[i]) / seg
        } else {
            0.0
        };
        (i, f)
    }

    pub fn point_at(&self, s: f32) -> Vec2 {
        if self.pts.len() < 2 {
            return self.pts.first().copied().unwrap_or(Vec2::ZERO);
        }
        let (i, f) = self.locate(s);
        self.pts[i].lerp(self.pts[i + 1], f)
    }

    pub fn tangent_at(&self, s: f32) -> Vec2 {
        if self.pts.len() < 2 {
            return Vec2::X;
        }
        let (i, _) = self.locate(s);
        (self.pts[i + 1] - self.pts[i]).normalize_or(Vec2::X)
    }

    /// Interpolates a per-vertex value at arc length `s`.
    pub fn value_at(&self, values: &[f32], s: f32) -> f32 {
        if values.len() < 2 || values.len() != self.pts.len() {
            return values.first().copied().unwrap_or(0.0);
        }
        let (i, f) = self.locate(s);
        values[i] + (values[i + 1] - values[i]) * f
    }

    /// Resampled at an even spacing no greater than `step`.
    pub fn resample(&self, step: f32) -> Polyline {
        let len = self.length();
        let n = (len / step).ceil().max(1.0) as usize;
        Polyline::new(
            (0..=n)
                .map(|k| self.point_at(len * k as f32 / n as f32))
                .collect(),
        )
    }

    /// Nearest distance from `p`, and the arc length of the closest point.
    /// Linear in the vertex count: use a `SegIndex` for bulk queries.
    pub fn closest(&self, p: Vec2) -> (f32, f32) {
        let mut best = (f32::INFINITY, 0.0);
        for i in 0..self.pts.len().saturating_sub(1) {
            let (d, t) = seg_dist(p, self.pts[i], self.pts[i + 1]);
            if d < best.0 {
                best = (d, self.cum[i] + t * (self.cum[i + 1] - self.cum[i]));
            }
        }
        best
    }
}

/// One indexed segment, remembering which feature it belongs to and where
/// along that feature it starts.
#[derive(Clone, Copy, Debug)]
pub struct Seg {
    pub a: Vec2,
    pub b: Vec2,
    pub owner: u32,
    pub s0: f32,
}

#[derive(Clone, Copy, Debug)]
pub struct SegHit {
    pub dist: f32,
    pub owner: u32,
    /// Arc length along the owning feature.
    pub s: f32,
}

/// A uniform bucket grid of segments over the map. Each segment is filed in
/// every bucket its bounding box, grown by `reach`, touches, so any query of
/// radius up to `reach` needs only the bucket containing the query point.
pub struct SegIndex {
    origin: Vec2,
    cell: f32,
    n: usize,
    reach: f32,
    buckets: Vec<Vec<u32>>,
    pub segs: Vec<Seg>,
}

impl SegIndex {
    pub fn new(half_extent: f32, cell: f32, reach: f32) -> Self {
        let n = ((2.0 * half_extent) / cell).ceil() as usize + 2;
        Self {
            origin: Vec2::splat(-half_extent - cell),
            cell,
            n,
            reach,
            buckets: vec![Vec::new(); n * n],
            segs: Vec::new(),
        }
    }

    fn bucket_coord(&self, v: f32, o: f32) -> usize {
        (((v - o) / self.cell).floor().max(0.0) as usize).min(self.n - 1)
    }

    pub fn insert(&mut self, seg: Seg) {
        let id = self.segs.len() as u32;
        let lo = seg.a.min(seg.b) - Vec2::splat(self.reach);
        let hi = seg.a.max(seg.b) + Vec2::splat(self.reach);
        let (x0, x1) = (
            self.bucket_coord(lo.x, self.origin.x),
            self.bucket_coord(hi.x, self.origin.x),
        );
        let (y0, y1) = (
            self.bucket_coord(lo.y, self.origin.y),
            self.bucket_coord(hi.y, self.origin.y),
        );
        for y in y0..=y1 {
            for x in x0..=x1 {
                self.buckets[y * self.n + x].push(id);
            }
        }
        self.segs.push(seg);
    }

    pub fn insert_polyline(&mut self, line: &Polyline, owner: u32) {
        for i in 0..line.pts.len().saturating_sub(1) {
            self.insert(Seg {
                a: line.pts[i],
                b: line.pts[i + 1],
                owner,
                s0: line.cum[i],
            });
        }
    }

    fn bucket(&self, p: Vec2) -> &[u32] {
        let x = self.bucket_coord(p.x, self.origin.x);
        let y = self.bucket_coord(p.y, self.origin.y);
        &self.buckets[y * self.n + x]
    }

    /// The nearest segment within `reach` of `p`, if any.
    pub fn nearest(&self, p: Vec2) -> Option<SegHit> {
        let mut best: Option<SegHit> = None;
        for &id in self.bucket(p) {
            let seg = self.segs[id as usize];
            let (d, t) = seg_dist(p, seg.a, seg.b);
            if d <= self.reach && best.is_none_or(|b| d < b.dist) {
                best = Some(SegHit {
                    dist: d,
                    owner: seg.owner,
                    s: seg.s0 + t * (seg.b - seg.a).length(),
                });
            }
        }
        best
    }

    /// The nearest distance from `p` to a segment owned by each feature,
    /// within `reach`, calling `f(owner, dist, s)` once per nearby segment.
    pub fn for_each_near(&self, p: Vec2, mut f: impl FnMut(u32, f32, f32)) {
        for &id in self.bucket(p) {
            let seg = self.segs[id as usize];
            let (d, t) = seg_dist(p, seg.a, seg.b);
            if d <= self.reach {
                f(seg.owner, d, seg.s0 + t * (seg.b - seg.a).length());
            }
        }
    }
}

/// A uniform bucket grid of points (with radii), for crater and blob lookups.
pub struct PointIndex {
    origin: Vec2,
    cell: f32,
    n: usize,
    buckets: Vec<Vec<u32>>,
}

impl PointIndex {
    /// Files each `(centre, radius)` in every bucket its disc touches.
    pub fn new(half_extent: f32, cell: f32, items: impl Iterator<Item = (Vec2, f32)>) -> Self {
        let n = ((2.0 * half_extent) / cell).ceil() as usize + 2;
        let origin = Vec2::splat(-half_extent - cell);
        let mut buckets = vec![Vec::new(); n * n];
        let coord = |v: f32, o: f32| (((v - o) / cell).floor().max(0.0) as usize).min(n - 1);
        for (id, (c, r)) in items.enumerate() {
            for y in coord(c.y - r, origin.y)..=coord(c.y + r, origin.y) {
                for x in coord(c.x - r, origin.x)..=coord(c.x + r, origin.x) {
                    buckets[y * n + x].push(id as u32);
                }
            }
        }
        Self {
            origin,
            cell,
            n,
            buckets,
        }
    }

    pub fn candidates(&self, p: Vec2) -> &[u32] {
        let coord =
            |v: f32, o: f32| (((v - o) / self.cell).floor().max(0.0) as usize).min(self.n - 1);
        &self.buckets[coord(p.y, self.origin.y) * self.n + coord(p.x, self.origin.x)]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn segment_distance_and_parameter() {
        let (d, t) = seg_dist(Vec2::new(5.0, 3.0), Vec2::ZERO, Vec2::new(10.0, 0.0));
        assert!((d - 3.0).abs() < 1e-6 && (t - 0.5).abs() < 1e-6);
        let (d, t) = seg_dist(Vec2::new(-4.0, 3.0), Vec2::ZERO, Vec2::new(10.0, 0.0));
        assert!((d - 5.0).abs() < 1e-6 && t == 0.0);
    }

    #[test]
    fn crossing_segments_intersect() {
        let hit = seg_intersect(
            Vec2::new(-1.0, 0.0),
            Vec2::new(1.0, 0.0),
            Vec2::new(0.0, -1.0),
            Vec2::new(0.0, 1.0),
        );
        let (t, u) = hit.expect("segments cross");
        assert!((t - 0.5).abs() < 1e-6 && (u - 0.5).abs() < 1e-6);
        assert!(seg_intersect(Vec2::ZERO, Vec2::X, Vec2::Y, Vec2::new(1.0, 1.0)).is_none());
    }

    #[test]
    fn polyline_arc_length_queries() {
        let line = Polyline::new(vec![
            Vec2::ZERO,
            Vec2::new(10.0, 0.0),
            Vec2::new(10.0, 10.0),
        ]);
        assert_eq!(line.length(), 20.0);
        assert!((line.point_at(15.0) - Vec2::new(10.0, 5.0)).length() < 1e-5);
        assert!((line.tangent_at(15.0) - Vec2::Y).length() < 1e-5);
        let (d, s) = line.closest(Vec2::new(12.0, 4.0));
        assert!((d - 2.0).abs() < 1e-5 && (s - 14.0).abs() < 1e-5);
        assert_eq!(line.value_at(&[0.0, 1.0, 3.0], 15.0), 2.0);
        // Resampling cuts the right-angle corner by less than a metre.
        let r = line.resample(3.0);
        assert!(r.length() < 20.0 && r.length() > 19.0, "{}", r.length());
    }

    #[test]
    fn index_agrees_with_brute_force() {
        let line = Polyline::new(catmull_rom(
            &[
                Vec2::new(-300.0, -50.0),
                Vec2::new(0.0, 80.0),
                Vec2::new(250.0, -20.0),
            ],
            4.0,
        ));
        let mut idx = SegIndex::new(400.0, 16.0, 20.0);
        idx.insert_polyline(&line, 7);
        for i in 0..400 {
            let p = Vec2::new(-320.0 + i as f32 * 1.6, ((i * 37) % 100) as f32 - 20.0);
            let (brute, _) = line.closest(p);
            match idx.nearest(p) {
                Some(hit) => {
                    assert!((hit.dist - brute).abs() < 1e-3);
                    assert_eq!(hit.owner, 7);
                }
                None => assert!(brute > 20.0 - 1e-3, "missed a segment {brute} m away"),
            }
        }
    }
}
