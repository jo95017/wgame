//! Binary little-endian PLY output, for handing meshes to Blender.
//!
//! Vertices carry position, normal, 8-bit sRGB colour and, when the mesh has
//! them, texture coordinates (`s`, `t`, with `t` flipped to Blender's
//! bottom-up convention).

use super::MeshData;
use std::io::{self, Write};

fn to_srgb_byte(c: f32) -> u8 {
    let v = if c <= 0.0031308 {
        c * 12.92
    } else {
        1.055 * c.powf(1.0 / 2.4) - 0.055
    };
    (v.clamp(0.0, 1.0) * 255.0).round() as u8
}

pub fn write(mesh: &MeshData, out: &mut impl Write) -> io::Result<()> {
    let has_uv = mesh.uvs.len() == mesh.positions.len() && !mesh.uvs.is_empty();
    let mut header = String::from("ply\nformat binary_little_endian 1.0\n");
    header += &format!("element vertex {}\n", mesh.positions.len());
    header += "property float x\nproperty float y\nproperty float z\n";
    header += "property float nx\nproperty float ny\nproperty float nz\n";
    header +=
        "property uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\n";
    if has_uv {
        header += "property float s\nproperty float t\n";
    }
    header += &format!("element face {}\n", mesh.indices.len() / 3);
    header += "property list uchar uint vertex_indices\nend_header\n";
    out.write_all(header.as_bytes())?;

    let mut buf = Vec::with_capacity(mesh.positions.len() * 36);
    for i in 0..mesh.positions.len() {
        for v in mesh.positions[i]
            .to_array()
            .into_iter()
            .chain(mesh.normals[i].to_array())
        {
            buf.extend_from_slice(&v.to_le_bytes());
        }
        let c = mesh.colors[i];
        buf.extend_from_slice(&[
            to_srgb_byte(c[0]),
            to_srgb_byte(c[1]),
            to_srgb_byte(c[2]),
            (c[3].clamp(0.0, 1.0) * 255.0) as u8,
        ]);
        if has_uv {
            buf.extend_from_slice(&mesh.uvs[i].x.to_le_bytes());
            buf.extend_from_slice(&(1.0 - mesh.uvs[i].y).to_le_bytes());
        }
    }
    for tri in mesh.indices.as_chunks::<3>().0 {
        buf.push(3);
        for &i in tri {
            buf.extend_from_slice(&i.to_le_bytes());
        }
    }
    out.write_all(&buf)
}

#[cfg(test)]
mod tests {
    use super::*;
    use bevy::math::Vec3;

    #[test]
    fn header_counts_match_the_body() {
        let mut m = MeshData::default();
        m.tri(Vec3::ZERO, Vec3::X, Vec3::Y, [0.5, 0.5, 0.5, 1.0]);
        let mut out = Vec::new();
        write(&m, &mut out).unwrap();
        let text = String::from_utf8_lossy(&out);
        assert!(text.contains("element vertex 3\n"));
        assert!(text.contains("element face 1\n"));
        let header_len = text.find("end_header\n").unwrap() + "end_header\n".len();
        // 3 vertices x (6 floats + 4 bytes) + 1 face x (1 + 3 x 4 bytes).
        assert_eq!(out.len() - header_len, 3 * 28 + 13);
    }
}
