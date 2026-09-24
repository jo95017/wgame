//! Foliage and tree trunks.
//!
//! Every foliage blob becomes an instance of one of a few lumpy, subdivided
//! icosahedra, stretched to the blob's shape and coloured by its tint. Trunks
//! are ordinary chunked meshes: one per tree, and few triangles each.

use super::{Chunked, Layer, MeshData, mix, scale, srgb};
use crate::worldgen::World;
use crate::worldgen::rng::hash01;
use crate::worldgen::scatter::{Tint, TreeKind};
use bevy::math::Vec3;
use std::io::{self, Write};

/// Unit icosahedron subdivided once: 42 vertices, 80 triangles.
fn icosphere() -> (Vec<Vec3>, Vec<[u32; 3]>) {
    let t = (1.0 + 5f32.sqrt()) / 2.0;
    let mut v: Vec<Vec3> = [
        (-1.0, t, 0.0),
        (1.0, t, 0.0),
        (-1.0, -t, 0.0),
        (1.0, -t, 0.0),
        (0.0, -1.0, t),
        (0.0, 1.0, t),
        (0.0, -1.0, -t),
        (0.0, 1.0, -t),
        (t, 0.0, -1.0),
        (t, 0.0, 1.0),
        (-t, 0.0, -1.0),
        (-t, 0.0, 1.0),
    ]
    .iter()
    .map(|&(x, y, z)| Vec3::new(x, y, z).normalize())
    .collect();
    let faces: [[u32; 3]; 20] = [
        [0, 11, 5],
        [0, 5, 1],
        [0, 1, 7],
        [0, 7, 10],
        [0, 10, 11],
        [1, 5, 9],
        [5, 11, 4],
        [11, 10, 2],
        [10, 7, 6],
        [7, 1, 8],
        [3, 9, 4],
        [3, 4, 2],
        [3, 2, 6],
        [3, 6, 8],
        [3, 8, 9],
        [4, 9, 5],
        [2, 4, 11],
        [6, 2, 10],
        [8, 6, 7],
        [9, 8, 1],
    ];
    let mut cache = std::collections::HashMap::new();
    let mut midpoint = |a: u32, b: u32, v: &mut Vec<Vec3>| -> u32 {
        let key = (a.min(b), a.max(b));
        *cache.entry(key).or_insert_with(|| {
            v.push(((v[a as usize] + v[b as usize]) * 0.5).normalize());
            (v.len() - 1) as u32
        })
    };
    let mut out = Vec::with_capacity(80);
    for [a, b, c] in faces {
        let ab = midpoint(a, b, &mut v);
        let bc = midpoint(b, c, &mut v);
        let ca = midpoint(c, a, &mut v);
        out.extend_from_slice(&[[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]);
    }
    (v, out)
}

fn tint_colour(t: Tint) -> [f32; 4] {
    srgb(match t {
        Tint::Hedge => 0x3c4724,
        Tint::Oak => 0x434d25,
        Tint::Apple => 0x4c572b,
        Tint::Poplar => 0x4b552d,
        Tint::Autumn => 0x6a5528,
        Tint::Willow => 0x59624a,
        Tint::Dead => 0x4a4034,
    })
}

/// Number of distinct crown shapes the foliage instances are drawn from.
pub const VARIANTS: u32 = 8;

/// One foliage blob: a crown prototype placed, scaled, turned and tinted.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FoliageInstance {
    pub pos: Vec3,
    /// Scale applied to the unit-radius prototype along x, y and z.
    pub scale: Vec3,
    /// Rotation about z, radians.
    pub yaw: f32,
    /// Linear RGB, multiplied by the prototype's shading.
    pub tint: [f32; 3],
    /// Index of the prototype, below `VARIANTS`.
    pub variant: u32,
}

/// The foliage as instanced geometry: a few shared crown shapes and a
/// placement for every blob. Drawn as copies of the prototypes, the tens of
/// thousands of blobs cost the memory of a handful.
pub struct Foliage {
    pub protos: Vec<MeshData>,
    pub instances: Vec<FoliageInstance>,
}

/// Bytes per record written by `write_instances`.
pub const INSTANCE_STRIDE: usize = 44;

/// A unit-radius lumpy crown. Its vertex colour is grey: the ambient
/// occlusion an overcast sky would give a real crown, darkening towards the
/// underside, for the instance tint to multiply.
fn prototype(variant: u32, sphere: &[Vec3], faces: &[[u32; 3]]) -> MeshData {
    let mut mesh = MeshData::default();
    for (vi, &dir) in sphere.iter().enumerate() {
        let lump = 1.0 + 0.22 * (hash01(variant as i32, vi as i32, 11) - 0.5);
        let ao = 0.55 + 0.45 * (dir.z * 0.5 + 0.5);
        mesh.vertex(dir * lump, dir, [ao, ao, ao, 1.0]);
    }
    for f in faces {
        mesh.indices.extend_from_slice(f);
    }
    mesh
}

pub fn foliage(world: &World) -> Foliage {
    let (sphere, faces) = icosphere();
    let protos = (0..VARIANTS)
        .map(|v| prototype(v, &sphere, &faces))
        .collect();
    let instances = world
        .scatter
        .foliage
        .iter()
        .enumerate()
        .map(|(k, b)| {
            let base = tint_colour(b.tint);
            // Per-blob variation in value and a little in hue.
            let shade = 0.75 + 0.45 * b.shade;
            let warm = mix(base, srgb(0x5e5a2a), (b.shade - 0.5).max(0.0) * 0.4);
            let [r, g, bl, _] = scale(warm, shade);
            let variant = ((hash01(k as i32, 13, 5) * VARIANTS as f32) as u32).min(VARIANTS - 1);
            FoliageInstance {
                pos: b.c,
                scale: Vec3::new(b.r, b.r, b.r * b.stretch),
                yaw: hash01(k as i32, 7, 3) * std::f32::consts::TAU,
                tint: [r, g, bl],
                variant,
            }
        })
        .collect();
    Foliage { protos, instances }
}

/// Writes instances as packed little-endian records of `INSTANCE_STRIDE`
/// bytes: position f32x3, scale f32x3, yaw f32, tint f32x3, variant u32.
pub fn write_instances(instances: &[FoliageInstance], out: &mut impl Write) -> io::Result<()> {
    let mut buf = Vec::with_capacity(instances.len() * INSTANCE_STRIDE);
    for i in instances {
        let floats = i
            .pos
            .to_array()
            .into_iter()
            .chain(i.scale.to_array())
            .chain([i.yaw])
            .chain(i.tint);
        for f in floats {
            buf.extend_from_slice(&f.to_le_bytes());
        }
        buf.extend_from_slice(&i.variant.to_le_bytes());
    }
    out.write_all(&buf)
}

pub fn trunks(world: &World) -> Chunked {
    let mut trunks = Chunked::new(Layer::Trunks);
    let bark = srgb(0x3a332b);
    let charred = srgb(0x2a2622);
    for (k, t) in world.scatter.trees.iter().enumerate() {
        let top_frac = match t.kind {
            TreeKind::Oak => 0.6,
            TreeKind::Apple => 0.5,
            TreeKind::Poplar => 0.45,
            TreeKind::Willow => 0.55,
            TreeKind::Snag => 1.0,
        };
        let mesh = trunks.at(t.pos);
        let bottom = t.base - 0.4;
        let top = t.base + t.height * top_frac;
        let sides = 6;
        let colour = if t.kind == TreeKind::Snag {
            charred
        } else {
            bark
        };
        for s in 0..sides {
            let a0 = s as f32 / sides as f32 * std::f32::consts::TAU;
            let a1 = (s + 1) as f32 / sides as f32 * std::f32::consts::TAU;
            let (d0, d1) = (
                Vec3::new(a0.cos(), a0.sin(), 0.0),
                Vec3::new(a1.cos(), a1.sin(), 0.0),
            );
            // A snag's top is splintered: each side ends at a different height.
            let jag = |a: usize| {
                if t.kind == TreeKind::Snag {
                    hash01(k as i32, a as i32, 5) * 1.5
                } else {
                    0.0
                }
            };
            let r_top = t.trunk * 0.55;
            let c = t.pos.extend(0.0);
            push_side(
                mesh,
                c,
                d0,
                d1,
                bottom,
                top - jag(s),
                top - jag(s + 1),
                t.trunk,
                r_top,
                colour,
            );
        }
    }
    trunks
}

#[allow(clippy::too_many_arguments)]
fn push_side(
    m: &mut MeshData,
    c: Vec3,
    d0: Vec3,
    d1: Vec3,
    z0: f32,
    z1a: f32,
    z1b: f32,
    r0: f32,
    r1: f32,
    colour: [f32; 4],
) {
    let a = c + d0 * r0 + Vec3::Z * z0;
    let b = c + d1 * r0 + Vec3::Z * z0;
    let cc = c + d1 * r1 + Vec3::Z * z1b;
    let d = c + d0 * r1 + Vec3::Z * z1a;
    m.quad(a, b, cc, d, colour);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn icosphere_is_closed_and_outward_facing() {
        let (v, f) = icosphere();
        assert_eq!(v.len(), 42);
        assert_eq!(f.len(), 80);
        for [a, b, c] in f {
            let (a, b, c) = (v[a as usize], v[b as usize], v[c as usize]);
            let n = (b - a).cross(c - a);
            assert!(n.dot(a + b + c) > 0.0, "face winds inwards");
        }
    }

    fn sample() -> FoliageInstance {
        FoliageInstance {
            pos: Vec3::new(1.0, 2.0, 3.0),
            scale: Vec3::new(4.0, 4.0, 6.0),
            yaw: 0.5,
            tint: [0.1, 0.2, 0.3],
            variant: 7,
        }
    }

    #[test]
    fn instance_records_have_the_documented_layout() {
        let mut out = Vec::new();
        write_instances(&[sample(), sample()], &mut out).unwrap();
        assert_eq!(out.len(), 2 * INSTANCE_STRIDE);
        let f = |i: usize| f32::from_le_bytes(out[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!([f(0), f(1), f(2)], [1.0, 2.0, 3.0]);
        assert_eq!([f(3), f(4), f(5)], [4.0, 4.0, 6.0]);
        assert_eq!(f(6), 0.5);
        assert_eq!([f(7), f(8), f(9)], [0.1, 0.2, 0.3]);
        assert_eq!(u32::from_le_bytes(out[40..44].try_into().unwrap()), 7);
    }

    #[test]
    fn prototypes_are_unit_crowns_shaded_darker_underneath() {
        let (sphere, faces) = icosphere();
        let p = prototype(3, &sphere, &faces);
        assert_eq!(p.triangle_count(), 80);
        for (pos, c) in p.positions.iter().zip(&p.colors) {
            assert!(
                (0.88..=1.12).contains(&pos.length()),
                "vertex {pos:?} strays from the unit sphere"
            );
            assert_eq!(c[0], c[1]);
        }
        let top = p
            .positions
            .iter()
            .zip(&p.colors)
            .max_by(|a, b| a.0.z.total_cmp(&b.0.z))
            .unwrap()
            .1;
        let bottom = p
            .positions
            .iter()
            .zip(&p.colors)
            .min_by(|a, b| a.0.z.total_cmp(&b.0.z))
            .unwrap()
            .1;
        assert!(top[0] > bottom[0]);
    }

    #[test]
    fn prototypes_differ_so_neighbouring_crowns_do_not_repeat() {
        let (sphere, faces) = icosphere();
        assert_ne!(
            prototype(0, &sphere, &faces).positions,
            prototype(1, &sphere, &faces).positions
        );
    }
}
