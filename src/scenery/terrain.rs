//! The ground mesh: the heightfield, one vertex per height sample, textured
//! with the baked ground.

use super::{CHUNK, Chunked, Layer, chunks_per_side};
use crate::worldgen::bake::Baked;
use crate::worldgen::{HEIGHT_CELL, World};

pub fn build(world: &World) -> Chunked {
    let mut out = Chunked::new(Layer::Terrain);
    let hf = &world.height;
    let per = (CHUNK / HEIGHT_CELL) as usize;
    let n = chunks_per_side();
    for cj in 0..n {
        for ci in 0..n {
            let mesh = &mut out.chunks[cj * n + ci];
            let i0 = ci * per;
            let j0 = cj * per;
            let i1 = (i0 + per).min(hf.n - 1);
            let j1 = (j0 + per).min(hf.n - 1);
            let w = i1 - i0 + 1;
            for j in j0..=j1 {
                for i in i0..=i1 {
                    let p = hf.vertex(i, j);
                    let v = mesh.vertex(p.extend(hf.get(i, j)), hf.normal(p), [1.0; 4]);
                    debug_assert_eq!(v as usize, mesh.uvs.len());
                    mesh.uvs.push(Baked::uv(p));
                }
            }
            for j in 0..(j1 - j0) {
                for i in 0..(i1 - i0) {
                    let a = (j * w + i) as u32;
                    let b = a + 1;
                    let c = a + w as u32 + 1;
                    let d = a + w as u32;
                    // Counter-clockwise seen from above (z up).
                    mesh.indices.extend_from_slice(&[a, b, c, a, c, d]);
                }
            }
        }
    }
    out
}
