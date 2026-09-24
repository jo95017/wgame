//! Gradient noise and fractal sums of it.

use super::rng::hash2;
use bevy::math::Vec2;
use std::f32::consts::FRAC_1_SQRT_2 as H;

/// Sixteen unit gradients evenly spaced round the circle, 22.5 degrees apart.
const GRADIENTS: [(f32, f32); 16] = [
    (1.0, 0.0),
    (0.92388, 0.38268),
    (H, H),
    (0.38268, 0.92388),
    (0.0, 1.0),
    (-0.38268, 0.92388),
    (-H, H),
    (-0.92388, 0.38268),
    (-1.0, 0.0),
    (-0.92388, -0.38268),
    (-H, -H),
    (-0.38268, -0.92388),
    (0.0, -1.0),
    (0.38268, -0.92388),
    (H, -H),
    (0.92388, -0.38268),
];

fn fade(t: f32) -> f32 {
    t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
}

fn corner(ix: i32, iy: i32, dx: f32, dy: f32, seed: u32) -> f32 {
    let (gx, gy) = GRADIENTS[(hash2(ix, iy, seed) & 15) as usize];
    gx * dx + gy * dy
}

/// Perlin gradient noise, roughly in [-1, 1].
pub fn perlin(p: Vec2, seed: u32) -> f32 {
    let x0 = p.x.floor();
    let y0 = p.y.floor();
    let (ix, iy) = (x0 as i32, y0 as i32);
    let (fx, fy) = (p.x - x0, p.y - y0);
    let u = fade(fx);
    let v = fade(fy);
    let a = corner(ix, iy, fx, fy, seed);
    let b = corner(ix + 1, iy, fx - 1.0, fy, seed);
    let c = corner(ix, iy + 1, fx, fy - 1.0, seed);
    let d = corner(ix + 1, iy + 1, fx - 1.0, fy - 1.0, seed);
    let top = a + (b - a) * u;
    let bottom = c + (d - c) * u;
    (top + (bottom - top) * v) * 1.4
}

/// Fractal sum of `octaves` layers of Perlin noise, normalised to roughly
/// [-1, 1]. `p` is in noise units: divide world metres by the feature size.
pub fn fbm(p: Vec2, octaves: u32, seed: u32) -> f32 {
    let mut sum = 0.0;
    let mut amp = 1.0;
    let mut norm = 0.0;
    let mut q = p;
    for o in 0..octaves {
        sum += perlin(q, seed.wrapping_add(o * 101)) * amp;
        norm += amp;
        amp *= 0.5;
        // A rotation between octaves stops the lattice axes lining up.
        q = Vec2::new(q.x * 1.6 - q.y * 1.2, q.x * 1.2 + q.y * 1.6);
    }
    sum / norm
}

/// Value noise at the integer lattice smoothly interpolated, in [0, 1].
pub fn value(p: Vec2, seed: u32) -> f32 {
    use super::rng::hash01;
    let x0 = p.x.floor();
    let y0 = p.y.floor();
    let (ix, iy) = (x0 as i32, y0 as i32);
    let u = fade(p.x - x0);
    let v = fade(p.y - y0);
    let a = hash01(ix, iy, seed);
    let b = hash01(ix + 1, iy, seed);
    let c = hash01(ix, iy + 1, seed);
    let d = hash01(ix + 1, iy + 1, seed);
    let top = a + (b - a) * u;
    let bottom = c + (d - c) * u;
    top + (bottom - top) * v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn perlin_is_zero_on_lattice_and_bounded() {
        assert_eq!(perlin(Vec2::new(3.0, -2.0), 9), 0.0);
        let mut lo: f32 = 0.0;
        let mut hi: f32 = 0.0;
        for i in 0..20_000 {
            let p = Vec2::new(i as f32 * 0.137, i as f32 * 0.071);
            let n = fbm(p, 4, 3);
            lo = lo.min(n);
            hi = hi.max(n);
        }
        assert!(lo > -1.2 && hi < 1.2, "fbm range {lo}..{hi}");
        assert!(hi - lo > 0.6, "fbm should actually vary: {lo}..{hi}");
    }

    #[test]
    fn gradients_are_unit_length() {
        for (x, y) in GRADIENTS {
            assert!(((x * x + y * y).sqrt() - 1.0).abs() < 1e-4);
        }
    }
}
