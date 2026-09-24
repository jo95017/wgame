//! Ground height: the rolling base landform, and the sampled heightfield that
//! everything is finally placed on.

use super::noise::fbm;
use bevy::math::{Vec2, Vec3};
use rayon::prelude::*;

/// Gentle Normandy relief before any stream or road has shaped it: a few
/// tens of metres over the whole map, ridges a few hundred metres apart.
#[derive(Clone, Copy, Debug)]
pub struct BaseTerrain {
    seed: u32,
}

impl BaseTerrain {
    pub fn new(seed: u32) -> Self {
        Self { seed }
    }

    pub fn height(&self, p: Vec2) -> f32 {
        let broad = fbm(p / 900.0, 3, self.seed) * 16.0;
        let ridges = fbm(p / 260.0, 3, self.seed.wrapping_add(1)) * 4.5;
        let swell = fbm(p / 70.0, 2, self.seed.wrapping_add(2)) * 0.5;
        30.0 + broad + ridges + swell
    }
}

/// A square grid of heights with bilinear lookup.
#[derive(Clone, Debug)]
pub struct Heightfield {
    /// Vertices per side.
    pub n: usize,
    pub cell: f32,
    pub origin: Vec2,
    pub h: Vec<f32>,
}

impl Heightfield {
    /// Samples `f` on an `n` x `n` vertex grid starting at `origin`.
    pub fn build(n: usize, cell: f32, origin: Vec2, f: impl Fn(Vec2) -> f32 + Sync) -> Self {
        let h = (0..n * n)
            .into_par_iter()
            .map(|k| f(origin + Vec2::new((k % n) as f32, (k / n) as f32) * cell))
            .collect();
        Self { n, cell, origin, h }
    }

    pub fn vertex(&self, i: usize, j: usize) -> Vec2 {
        self.origin + Vec2::new(i as f32, j as f32) * self.cell
    }

    pub fn get(&self, i: usize, j: usize) -> f32 {
        self.h[j.min(self.n - 1) * self.n + i.min(self.n - 1)]
    }

    /// Bilinear height at `p`, clamped to the grid's edge outside it.
    pub fn at(&self, p: Vec2) -> f32 {
        let q = ((p - self.origin) / self.cell)
            .clamp(Vec2::ZERO, Vec2::splat((self.n - 1) as f32 - 1e-4));
        let (i, j) = (q.x as usize, q.y as usize);
        let (fx, fy) = (q.x - i as f32, q.y - j as f32);
        let a = self.get(i, j);
        let b = self.get(i + 1, j);
        let c = self.get(i, j + 1);
        let d = self.get(i + 1, j + 1);
        let top = a + (b - a) * fx;
        let bottom = c + (d - c) * fx;
        top + (bottom - top) * fy
    }

    /// Unit surface normal in map space (x east, y north, z up).
    pub fn normal(&self, p: Vec2) -> Vec3 {
        let e = self.cell;
        let dx = self.at(p + Vec2::X * e) - self.at(p - Vec2::X * e);
        let dy = self.at(p + Vec2::Y * e) - self.at(p - Vec2::Y * e);
        Vec3::new(-dx, -dy, 2.0 * e).normalize()
    }

    /// Lowest height over a disc, sampled coarsely; used to seat buildings.
    pub fn min_over(&self, c: Vec2, r: f32) -> f32 {
        let mut lo = self.at(c);
        for k in 0..8 {
            let a = k as f32 * std::f32::consts::FRAC_PI_4;
            lo = lo.min(self.at(c + Vec2::from_angle(a) * r));
        }
        lo
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bilinear_reproduces_a_plane() {
        let hf = Heightfield::build(17, 4.0, Vec2::new(-32.0, -32.0), |p| {
            0.5 * p.x - 0.25 * p.y + 3.0
        });
        for p in [
            Vec2::new(1.3, -7.7),
            Vec2::new(-20.0, 20.0),
            Vec2::new(12.1, 0.4),
        ] {
            assert!((hf.at(p) - (0.5 * p.x - 0.25 * p.y + 3.0)).abs() < 1e-3);
        }
        let n = hf.normal(Vec2::ZERO);
        let expected = Vec3::new(-0.5, 0.25, 1.0).normalize();
        assert!((n - expected).length() < 1e-3, "{n:?}");
    }

    #[test]
    fn lookups_outside_the_grid_clamp() {
        let hf = Heightfield::build(5, 1.0, Vec2::ZERO, |p| p.x);
        assert!((hf.at(Vec2::new(-10.0, 2.0)) - 0.0).abs() < 1e-3);
        assert!((hf.at(Vec2::new(99.0, 2.0)) - 4.0).abs() < 1e-3);
    }

    #[test]
    fn base_relief_is_gentle() {
        let base = BaseTerrain::new(5);
        let (mut lo, mut hi) = (f32::MAX, f32::MIN);
        for j in 0..40 {
            for i in 0..40 {
                let h = base.height(Vec2::new(i as f32 * 38.0 - 760.0, j as f32 * 38.0 - 760.0));
                lo = lo.min(h);
                hi = hi.max(h);
            }
        }
        assert!(hi - lo > 4.0 && hi - lo < 50.0, "relief {lo}..{hi}");
    }
}
