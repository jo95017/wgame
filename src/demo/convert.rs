//! Conversions from the renderer-independent world data to Bevy assets.

use crate::scenery::MeshData;
use crate::scenery::foliage::Foliage;
use crate::worldgen::bake::Baked;
use bevy::asset::RenderAssetUsages;
use bevy::image::{Image, ImageAddressMode, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::math::{Quat, Vec3};
use bevy::mesh::{Indices, Mesh, PrimitiveTopology};
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};

/// A Bevy mesh with the same vertices, colours and triangles. Texture
/// coordinates are carried over when the mesh has them.
pub fn mesh(data: &MeshData) -> Mesh {
    let mut mesh = Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::RENDER_WORLD,
    );
    mesh.insert_attribute(
        Mesh::ATTRIBUTE_POSITION,
        data.positions
            .iter()
            .map(|p| p.to_array())
            .collect::<Vec<_>>(),
    );
    mesh.insert_attribute(
        Mesh::ATTRIBUTE_NORMAL,
        data.normals
            .iter()
            .map(|n| n.to_array())
            .collect::<Vec<_>>(),
    );
    mesh.insert_attribute(Mesh::ATTRIBUTE_COLOR, data.colors.clone());
    if data.uvs.len() == data.positions.len() && !data.uvs.is_empty() {
        mesh.insert_attribute(
            Mesh::ATTRIBUTE_UV_0,
            data.uvs.iter().map(|uv| uv.to_array()).collect::<Vec<_>>(),
        );
    }
    mesh.insert_indices(Indices::U32(data.indices.clone()));
    mesh
}

/// The foliage instances expanded into plain meshes, one per `CHUNK` square
/// like the other scenery layers: each crown is its prototype transformed
/// and tinted. A rasteriser draws these millions of triangles far more
/// cheaply than a path tracer, and merged chunks cull and batch well.
pub fn foliage_chunks(foliage: &Foliage) -> Vec<MeshData> {
    let n = crate::scenery::chunks_per_side();
    let mut chunks = vec![MeshData::default(); n * n];
    for inst in &foliage.instances {
        let (i, j) = crate::scenery::chunk_of(inst.pos.truncate());
        let chunk = &mut chunks[j * n + i];
        let proto = &foliage.protos[inst.variant as usize];
        let spin = Quat::from_rotation_z(inst.yaw);
        let first = chunk.positions.len() as u32;
        for ((p, nrm), c) in proto
            .positions
            .iter()
            .zip(&proto.normals)
            .zip(&proto.colors)
        {
            let pos = inst.pos + spin * (*p * inst.scale);
            // Normals transform by the inverse scale to stay perpendicular.
            let normal = (spin * (*nrm / inst.scale)).normalize_or(Vec3::Z);
            let [r, g, b] = inst.tint;
            chunk.vertex(pos, normal, [c[0] * r, c[1] * g, c[2] * b, 1.0]);
        }
        chunk
            .indices
            .extend(proto.indices.iter().map(|i| i + first));
    }
    chunks
}

fn srgb_to_linear(v: u8) -> f32 {
    let c = v as f32 / 255.0;
    if c <= 0.04045 {
        c / 12.92
    } else {
        ((c + 0.055) / 1.055).powf(2.4)
    }
}

fn linear_to_srgb(c: f32) -> u8 {
    let v = if c <= 0.0031308 {
        c * 12.92
    } else {
        1.055 * c.powf(1.0 / 2.4) - 0.055
    };
    (v.clamp(0.0, 1.0) * 255.0).round() as u8
}

/// A full mip chain for a square RGBA8 texture, level 0 first, each level a
/// 2x2 box filter of the one above. Colour channels flagged in `srgb` are
/// averaged in linear light, so distant ground keeps its brightness.
pub fn mip_chain(size: usize, level0: &[u8], srgb: [bool; 4]) -> Vec<u8> {
    assert!(
        size.is_power_of_two() && level0.len() == size * size * 4,
        "mip_chain needs a square power-of-two RGBA8 image"
    );
    let mut out = level0.to_vec();
    let mut prev = level0.to_vec();
    let mut s = size;
    while s > 1 {
        let h = s / 2;
        let mut next = vec![0u8; h * h * 4];
        for y in 0..h {
            for x in 0..h {
                for ch in 0..4 {
                    let at = |xx: usize, yy: usize| prev[(yy * s + xx) * 4 + ch];
                    let texels = [
                        at(2 * x, 2 * y),
                        at(2 * x + 1, 2 * y),
                        at(2 * x, 2 * y + 1),
                        at(2 * x + 1, 2 * y + 1),
                    ];
                    next[(y * h + x) * 4 + ch] = if srgb[ch] {
                        linear_to_srgb(texels.iter().map(|&t| srgb_to_linear(t)).sum::<f32>() / 4.0)
                    } else {
                        ((texels.iter().map(|&t| t as u32).sum::<u32>() + 2) / 4) as u8
                    };
                }
            }
        }
        out.extend_from_slice(&next);
        prev = next;
        s = h;
    }
    out
}

fn mipmapped(size: usize, level0: &[u8], srgb: [bool; 4], format: TextureFormat) -> Image {
    let extent = Extent3d {
        width: size as u32,
        height: size as u32,
        depth_or_array_layers: 1,
    };
    let mut image = Image::new(
        extent,
        TextureDimension::D2,
        level0.to_vec(),
        format,
        RenderAssetUsages::RENDER_WORLD,
    );
    image.data = Some(mip_chain(size, level0, srgb));
    image.texture_descriptor.mip_level_count = size.trailing_zeros() + 1;
    image.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
        address_mode_u: ImageAddressMode::ClampToEdge,
        address_mode_v: ImageAddressMode::ClampToEdge,
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        mipmap_filter: ImageFilterMode::Linear,
        anisotropy_clamp: 16,
        ..ImageSamplerDescriptor::default()
    });
    image
}

/// The baked ground albedo, sRGB, with mipmaps.
pub fn albedo_image(baked: &Baked) -> Image {
    mipmapped(
        baked.size,
        &baked.albedo,
        [true, true, true, false],
        TextureFormat::Rgba8UnormSrgb,
    )
}

/// The baked roughness as a glTF-style metallic-roughness texture: roughness
/// in green, metallic (none) in blue.
pub fn roughness_image(baked: &Baked) -> Image {
    let texels: Vec<u8> = baked.rough.iter().flat_map(|&r| [0, r, 0, 255]).collect();
    mipmapped(baked.size, &texels, [false; 4], TextureFormat::Rgba8Unorm)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scenery::foliage::{FoliageInstance, VARIANTS};

    #[test]
    fn mip_chain_has_every_level_down_to_one_texel() {
        let chain = mip_chain(4, &[128; 4 * 4 * 4], [false; 4]);
        assert_eq!(chain.len(), (16 + 4 + 1) * 4);
        assert!(chain.iter().all(|&v| v == 128));
    }

    #[test]
    fn srgb_mips_average_in_linear_light() {
        // Black and white texels average to linear mid-grey, which is sRGB 188,
        // not the 128 a naive byte average gives.
        let level0 = [
            0, 0, 0, 255, 255, 255, 255, 255, 0, 0, 0, 255, 255, 255, 255, 255,
        ];
        let chain = mip_chain(2, &level0, [true, true, true, false]);
        assert_eq!(&chain[16..20], &[188, 188, 188, 255]);
    }

    #[test]
    fn roughness_lands_in_the_green_channel() {
        let baked = Baked {
            size: 2,
            albedo: vec![0; 16],
            rough: vec![10, 20, 30, 40],
        };
        let image = roughness_image(&baked);
        let data = image.data.as_ref().unwrap();
        assert_eq!(&data[0..8], &[0, 10, 0, 255, 0, 20, 0, 255]);
        assert_eq!(image.texture_descriptor.mip_level_count, 2);
    }

    #[test]
    fn foliage_chunks_place_each_crown_scaled_and_tinted() {
        let mut proto = MeshData::default();
        proto.vertex(Vec3::X, Vec3::X, [0.5, 0.5, 0.5, 1.0]);
        proto.vertex(Vec3::Z, Vec3::Z, [1.0, 1.0, 1.0, 1.0]);
        proto.indices.extend_from_slice(&[0, 1, 0]);
        let protos = (0..VARIANTS).map(|_| proto.clone()).collect();
        let inst = FoliageInstance {
            pos: Vec3::new(10.0, 20.0, 5.0),
            scale: Vec3::new(2.0, 2.0, 3.0),
            yaw: 0.0,
            tint: [0.2, 0.4, 0.6],
            variant: 3,
        };
        let chunks = foliage_chunks(&Foliage {
            protos,
            instances: vec![inst],
        });
        let chunk = chunks.iter().find(|c| !c.is_empty()).unwrap();
        assert_eq!(
            chunk.positions,
            vec![Vec3::new(12.0, 20.0, 5.0), Vec3::new(10.0, 20.0, 8.0)]
        );
        assert_eq!(chunk.colors[0], [0.1, 0.2, 0.3, 1.0]);
        assert_eq!(chunk.normals[1], Vec3::Z);
    }
}
