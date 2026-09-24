//! The water surface of the streams: a ribbon along each channel at its
//! water level, tucked a little into the banks.

use super::{Chunked, Layer, srgb};
use crate::worldgen::{HALF, World};
use bevy::math::Vec3;

pub fn build(world: &World) -> Chunked {
    let mut out = Chunked::new(Layer::Water);
    let colour = srgb(0x2c312b);
    for stream in &world.streams {
        let line = &stream.line;
        let half = stream.width * 0.5 + 0.5;
        for i in 0..line.pts.len().saturating_sub(1) {
            let (a, b) = (line.pts[i], line.pts[i + 1]);
            if a.x.abs() > HALF + 20.0 || a.y.abs() > HALF + 20.0 {
                continue;
            }
            let na = line.tangent_at(line.cum[i]).perp() * half;
            let nb = line.tangent_at(line.cum[i + 1] - 1e-3).perp() * half;
            let (za, zb) = (stream.level[i], stream.level[i + 1]);
            let m = out.at(a);
            let base = m.positions.len() as u32;
            for (p, z) in [(a - na, za), (b - nb, zb), (b + nb, zb), (a + na, za)] {
                m.vertex(p.extend(z), Vec3::Z, colour);
            }
            m.indices
                .extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
        }
    }
    out
}
