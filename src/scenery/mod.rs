//! Static scenery geometry built from a generated `World`: the ground, the
//! foliage, tree trunks, masonry (buildings, walls, bridges, rubble) and
//! water.
//!
//! Pure data, independent of any renderer. Meshes are in map space (x east,
//! y north, z up, metres) with linear-light vertex colours, split into square
//! chunks so a renderer can cull them. Foliage is the exception: far too many
//! blobs to merge into meshes, it is a few prototypes and a table of
//! instances (`foliage::foliage`). The live demo converts them to Bevy
//! meshes; `export_world` writes them as PLY for the Blender target renderer.

pub mod foliage;
pub mod masonry;
pub mod ply;
pub mod terrain;
pub mod water;

use crate::worldgen::{HALF, World};
use bevy::math::{Vec2, Vec3};

/// Side of a scenery chunk, metres.
pub const CHUNK: f32 = 256.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Layer {
    Terrain,
    Trunks,
    Masonry,
    Water,
}

impl Layer {
    pub const ALL: [Layer; 4] = [Layer::Terrain, Layer::Trunks, Layer::Masonry, Layer::Water];

    pub fn name(self) -> &'static str {
        match self {
            Layer::Terrain => "terrain",
            Layer::Trunks => "trunks",
            Layer::Masonry => "masonry",
            Layer::Water => "water",
        }
    }
}

/// An indexed triangle mesh. Counter-clockwise front faces seen from outside.
#[derive(Clone, Debug, Default)]
pub struct MeshData {
    pub positions: Vec<Vec3>,
    pub normals: Vec<Vec3>,
    /// Linear RGBA.
    pub colors: Vec<[f32; 4]>,
    pub uvs: Vec<Vec2>,
    pub indices: Vec<u32>,
}

impl MeshData {
    pub fn is_empty(&self) -> bool {
        self.indices.is_empty()
    }

    pub fn vertex(&mut self, p: Vec3, n: Vec3, c: [f32; 4]) -> u32 {
        let i = self.positions.len() as u32;
        self.positions.push(p);
        self.normals.push(n);
        self.colors.push(c);
        i
    }

    /// A flat-shaded quad a-b-c-d, counter-clockwise seen from the front.
    pub fn quad(&mut self, a: Vec3, b: Vec3, c: Vec3, d: Vec3, colour: [f32; 4]) {
        let n = (b - a).cross(d - a).normalize_or_zero();
        let i = self.vertex(a, n, colour);
        self.vertex(b, n, colour);
        self.vertex(c, n, colour);
        self.vertex(d, n, colour);
        self.indices
            .extend_from_slice(&[i, i + 1, i + 2, i, i + 2, i + 3]);
    }

    /// A flat-shaded triangle, counter-clockwise seen from the front.
    pub fn tri(&mut self, a: Vec3, b: Vec3, c: Vec3, colour: [f32; 4]) {
        let n = (b - a).cross(c - a).normalize_or_zero();
        let i = self.vertex(a, n, colour);
        self.vertex(b, n, colour);
        self.vertex(c, n, colour);
        self.indices.extend_from_slice(&[i, i + 1, i + 2]);
    }

    /// An oriented box: centre, half extents along its three axes.
    pub fn cuboid(&mut self, centre: Vec3, axes: [Vec3; 3], half: Vec3, colour: [f32; 4]) {
        let [ax, ay, az] = [axes[0] * half.x, axes[1] * half.y, axes[2] * half.z];
        let p = |sx: f32, sy: f32, sz: f32| centre + ax * sx + ay * sy + az * sz;
        self.quad(
            p(-1., -1., 1.),
            p(1., -1., 1.),
            p(1., 1., 1.),
            p(-1., 1., 1.),
            colour,
        ); // top
        self.quad(
            p(-1., 1., -1.),
            p(1., 1., -1.),
            p(1., -1., -1.),
            p(-1., -1., -1.),
            colour,
        ); // bottom
        self.quad(
            p(-1., -1., -1.),
            p(1., -1., -1.),
            p(1., -1., 1.),
            p(-1., -1., 1.),
            colour,
        ); // -y
        self.quad(
            p(1., 1., -1.),
            p(-1., 1., -1.),
            p(-1., 1., 1.),
            p(1., 1., 1.),
            colour,
        ); // +y
        self.quad(
            p(1., -1., -1.),
            p(1., 1., -1.),
            p(1., 1., 1.),
            p(1., -1., 1.),
            colour,
        ); // +x
        self.quad(
            p(-1., 1., -1.),
            p(-1., -1., -1.),
            p(-1., -1., 1.),
            p(-1., 1., 1.),
            colour,
        ); // -x
    }

    pub fn append(&mut self, other: &MeshData) {
        let base = self.positions.len() as u32;
        self.positions.extend_from_slice(&other.positions);
        self.normals.extend_from_slice(&other.normals);
        self.colors.extend_from_slice(&other.colors);
        self.uvs.extend_from_slice(&other.uvs);
        self.indices.extend(other.indices.iter().map(|i| i + base));
    }

    pub fn triangle_count(&self) -> usize {
        self.indices.len() / 3
    }
}

/// sRGB hex to linear RGBA.
pub fn srgb(hex: u32) -> [f32; 4] {
    let ch = |v: u32| {
        let c = (v & 255) as f32 / 255.0;
        if c <= 0.04045 {
            c / 12.92
        } else {
            ((c + 0.055) / 1.055).powf(2.4)
        }
    };
    [ch(hex >> 16), ch(hex >> 8), ch(hex), 1.0]
}

pub fn scale(c: [f32; 4], k: f32) -> [f32; 4] {
    [c[0] * k, c[1] * k, c[2] * k, c[3]]
}

pub fn mix(a: [f32; 4], b: [f32; 4], t: f32) -> [f32; 4] {
    [
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
        a[3] + (b[3] - a[3]) * t,
    ]
}

/// Chunk grid coordinates of a map point.
pub fn chunk_of(p: Vec2) -> (usize, usize) {
    let n = chunks_per_side();
    let c = ((p + Vec2::splat(HALF)) / CHUNK).floor();
    (
        (c.x.max(0.0) as usize).min(n - 1),
        (c.y.max(0.0) as usize).min(n - 1),
    )
}

pub fn chunks_per_side() -> usize {
    (2.0 * HALF / CHUNK).ceil() as usize
}

/// A layer's meshes, one per chunk (row-major, south-west first).
pub struct Chunked {
    pub layer: Layer,
    pub chunks: Vec<MeshData>,
}

impl Chunked {
    fn new(layer: Layer) -> Self {
        let n = chunks_per_side();
        Self {
            layer,
            chunks: vec![MeshData::default(); n * n],
        }
    }

    pub fn at(&mut self, p: Vec2) -> &mut MeshData {
        let (i, j) = chunk_of(p);
        &mut self.chunks[j * chunks_per_side() + i]
    }

    /// Map-space centre of chunk `k`.
    pub fn centre(k: usize) -> Vec2 {
        let n = chunks_per_side();
        Vec2::new((k % n) as f32 + 0.5, (k / n) as f32 + 0.5) * CHUNK - Vec2::splat(HALF)
    }

    pub fn merged(&self) -> MeshData {
        let mut all = MeshData::default();
        for c in &self.chunks {
            all.append(c);
        }
        all
    }
}

pub fn build(world: &World) -> Vec<Chunked> {
    vec![
        terrain::build(world),
        foliage::trunks(world),
        masonry::build(world),
        water::build(world),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quads_face_the_way_their_winding_says() {
        let mut m = MeshData::default();
        m.quad(
            Vec3::ZERO,
            Vec3::X,
            Vec3::new(1.0, 1.0, 0.0),
            Vec3::Y,
            [1.0; 4],
        );
        assert_eq!(m.normals[0], Vec3::Z);
        assert_eq!(m.triangle_count(), 2);
    }

    #[test]
    fn cuboid_normals_point_outwards() {
        let mut m = MeshData::default();
        m.cuboid(
            Vec3::new(5.0, 5.0, 5.0),
            [Vec3::X, Vec3::Y, Vec3::Z],
            Vec3::ONE,
            [1.0; 4],
        );
        for (p, n) in m.positions.iter().zip(&m.normals) {
            assert!(
                (*p - Vec3::splat(5.0)).dot(*n) > 0.0,
                "normal {n:?} at {p:?} points inwards"
            );
        }
    }

    #[test]
    fn srgb_conversion_hits_known_values() {
        let c = srgb(0xFF8000);
        assert!((c[0] - 1.0).abs() < 1e-6);
        assert!((c[1] - 0.2158).abs() < 1e-3);
        assert_eq!(c[2], 0.0);
    }

    #[test]
    fn every_map_point_has_a_chunk() {
        let n = chunks_per_side();
        assert_eq!(chunk_of(Vec2::splat(-HALF)), (0, 0));
        assert_eq!(chunk_of(Vec2::splat(HALF)), (n - 1, n - 1));
        assert_eq!(chunk_of(Vec2::splat(-HALF - 50.0)), (0, 0));
    }
}
