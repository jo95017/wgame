//! Paints the ground: one albedo texel and one roughness texel per ~0.4 m
//! over the whole map.
//!
//! Late 1944, and it has rained for weeks. Pasture is dull olive and
//! trampled, ploughland is dark and wet with water standing in the furrows,
//! gateways and verges are churned to mud, and the shelling has left craters
//! half full of water. Fine relief (furrows, ruts, crater bowls, hedge banks)
//! is baked in as shading, so every renderer that uses the texture shows it.

use super::fields::FieldKind;
use super::geom::{PointIndex, SegIndex, smoothstep};
use super::noise::{fbm, value};
use super::roads::RoadKind;
use super::scatter::{Tree, TreeKind};
use super::settlements::Damage;
use super::{HALF, World};
use bevy::math::{Vec2, Vec3};
use rayon::prelude::*;

pub struct Baked {
    pub size: usize,
    /// sRGB, RGBA8, row 0 at the north edge.
    pub albedo: Vec<u8>,
    /// Linear roughness, one byte per texel, same layout.
    pub rough: Vec<u8>,
}

impl Baked {
    /// Maps a map point to texture coordinates in [0, 1], u east, v south.
    pub fn uv(p: Vec2) -> Vec2 {
        Vec2::new((p.x + HALF) / (2.0 * HALF), (HALF - p.y) / (2.0 * HALF))
    }
}

fn rgb(hex: u32) -> Vec3 {
    Vec3::new(
        ((hex >> 16) & 255) as f32,
        ((hex >> 8) & 255) as f32,
        (hex & 255) as f32,
    ) / 255.0
}

/// The ground palette, sRGB.
struct Palette {
    pasture: [Vec3; 2],
    pasture_dry: Vec3,
    soil: [Vec3; 2],
    stubble: Vec3,
    crop: Vec3,
    litter: Vec3,
    rushes: Vec3,
    water: Vec3,
    mud: Vec3,
    mud_wet: Vec3,
    tarmac: Vec3,
    gravel: Vec3,
    verge: Vec3,
    bank: Vec3,
    silt: Vec3,
    cobble: Vec3,
    garden: Vec3,
    ejecta: Vec3,
    scorch: Vec3,
}

fn palette() -> Palette {
    Palette {
        pasture: [rgb(0x566437), rgb(0x65703e)],
        pasture_dry: rgb(0x75744a),
        soil: [rgb(0x443a2f), rgb(0x57493a)],
        stubble: rgb(0x7a7152),
        crop: rgb(0x55673a),
        litter: rgb(0x3f3a28),
        rushes: rgb(0x55603f),
        water: rgb(0x3a3f3b),
        mud: rgb(0x5a4a38),
        mud_wet: rgb(0x3d3228),
        tarmac: rgb(0x55534e),
        gravel: rgb(0x6d6552),
        verge: rgb(0x5f6541),
        bank: rgb(0x3e3d2b),
        silt: rgb(0x40392d),
        cobble: rgb(0x5f5b52),
        garden: rgb(0x566236),
        ejecta: rgb(0x6c5b45),
        scorch: rgb(0x2d2923),
    }
}

struct Surface {
    colour: Vec3,
    rough: f32,
}

struct Lookups {
    trees: PointIndex,
    craters: PointIndex,
    buildings: PointIndex,
    tracks: SegIndex,
}

/// Radius of ground a tree's canopy shades.
fn canopy_radius(t: &Tree) -> f32 {
    1.2 * match t.kind {
        TreeKind::Oak => t.height * 0.45,
        TreeKind::Apple => t.height * 0.5,
        TreeKind::Poplar => t.height * 0.15,
        TreeKind::Willow => t.height * 0.45,
        TreeKind::Snag => 0.0,
    }
}

fn lookups(w: &World) -> Lookups {
    let trees = PointIndex::new(
        HALF + 50.0,
        16.0,
        w.scatter.trees.iter().map(|t| (t.pos, canopy_radius(t))),
    );
    let craters = PointIndex::new(
        HALF + 50.0,
        16.0,
        w.scatter.craters.iter().map(|c| (c.pos, c.r * 2.2)),
    );
    let buildings = PointIndex::new(
        HALF + 50.0,
        16.0,
        w.buildings.iter().map(|b| (b.pos, b.radius() + 5.0)),
    );
    let mut tracks = SegIndex::new(HALF + 200.0, 16.0, 3.0);
    for (k, t) in w.scatter.tracks.iter().enumerate() {
        tracks.insert_polyline(&t.line, k as u32);
    }
    Lookups {
        trees,
        craters,
        buildings,
        tracks,
    }
}

fn field_surface(w: &World, pal: &Palette, p: Vec2, seed: u32) -> (Surface, f32) {
    let hit = w.fields.at(p);
    let kind = w.fields.kind[hit.site];
    let tone = w.fields.tone[hit.site];
    let dir = Vec2::from_angle(w.fields.angle[hit.site]);
    let across = p.dot(dir.perp());
    let mid = fbm(p / 11.0, 3, seed) * 0.5 + 0.5;
    let grain = value(p / 0.9, seed.wrapping_add(1));
    let damp = fbm(p / 150.0, 3, seed.wrapping_add(2)) * 0.5 + 0.5;

    let grass = |extra: f32| {
        let base = pal.pasture[0].lerp(pal.pasture[1], tone);
        let c = base.lerp(pal.pasture_dry, smoothstep(0.55, 0.85, mid) * 0.5)
            * (0.86 + 0.24 * grain + extra);
        // Trampled, muddy patches where the cattle stand.
        let trampled = smoothstep(
            0.62,
            0.8,
            fbm(p / 23.0, 3, seed.wrapping_add(3)) * 0.5 + 0.5,
        );
        c.lerp(pal.mud, trampled * 0.6)
    };

    let s = match kind {
        FieldKind::Pasture | FieldKind::Orchard => Surface {
            colour: grass(if kind == FieldKind::Orchard {
                -0.06
            } else {
                0.0
            }),
            rough: 0.92,
        },
        FieldKind::Ploughed => {
            let furrow = (across * std::f32::consts::TAU / 2.3).sin();
            let crest = smoothstep(-0.2, 0.9, furrow);
            let soil =
                pal.soil[0].lerp(pal.soil[1], crest * (0.6 + 0.4 * tone)) * (0.9 + 0.2 * grain);
            // Water lying in the troughs of the wettest fields.
            let pooled = smoothstep(0.62, 0.8, damp) * smoothstep(-0.55, -0.9, furrow);
            Surface {
                colour: soil.lerp(pal.water, pooled * 0.8),
                rough: 0.82 - pooled * 0.7,
            }
        }
        FieldKind::Stubble => {
            let row = (across * std::f32::consts::TAU / 1.6).sin() * 0.5 + 0.5;
            let c = pal.stubble.lerp(pal.mud, 0.25 + 0.3 * mid) * (0.88 + 0.12 * row + 0.1 * grain);
            Surface {
                colour: c,
                rough: 0.9,
            }
        }
        FieldKind::Crop => {
            let row = smoothstep(0.1, 0.7, (across * std::f32::consts::TAU / 1.4).sin());
            let c = pal.soil[0].lerp(pal.crop, 0.35 + 0.55 * row) * (0.92 + 0.14 * grain);
            Surface {
                colour: c,
                rough: 0.88,
            }
        }
        FieldKind::Wood => Surface {
            colour: pal.litter * (0.85 + 0.3 * grain),
            rough: 0.95,
        },
        FieldKind::Marsh => {
            let pools = smoothstep(
                0.62,
                0.7,
                fbm(p / 14.0, 3, seed.wrapping_add(4)) * 0.5 + 0.5,
            );
            let c = pal.rushes * (0.85 + 0.3 * grain);
            Surface {
                colour: c.lerp(pal.water, pools),
                rough: 0.9 - pools * 0.85,
            }
        }
        FieldKind::Yard => {
            let beds = smoothstep(0.45, 0.6, fbm(p / 8.0, 2, seed.wrapping_add(5)) * 0.5 + 0.5);
            let c =
                pal.garden.lerp(pal.mud, 0.35).lerp(pal.cobble, beds * 0.5) * (0.88 + 0.2 * grain);
            Surface {
                colour: c,
                rough: 0.85,
            }
        }
    };

    // A grassy, muddy headland round the edge of cultivated fields.
    let headland = matches!(
        kind,
        FieldKind::Ploughed | FieldKind::Crop | FieldKind::Stubble
    );
    let s = if headland && hit.edge < 4.5 {
        let t = 1.0 - smoothstep(2.5, 4.5, hit.edge);
        Surface {
            colour: s.colour.lerp(grass(-0.08).lerp(pal.mud, 0.35), t),
            rough: s.rough + (0.9 - s.rough) * t,
        }
    } else {
        s
    };
    (s, damp)
}

fn texel(w: &World, pal: &Palette, look: &Lookups, p: Vec2, seed: u32) -> Surface {
    let (mut s, damp) = field_surface(w, pal, p, seed);
    let grain = value(p / 0.7, seed.wrapping_add(9));
    let mut shade = 1.0f32;

    // Tank tracks: two churned ruts a track-gauge apart.
    if let Some(hit) = look.tracks.nearest(p) {
        let track = &w.scatter.tracks[hit.owner as usize];
        let rut = rut_strength(hit.dist, hit.s, track.line.length(), track.gauge);
        s.colour = s.colour.lerp(pal.mud_wet * (0.9 + 0.2 * grain), rut * 0.75);
        s.rough -= rut * 0.3;
    }

    // Shell craters: a dark bowl, often holding water, in a ring of spoil.
    for &id in look.craters.candidates(p) {
        let c = w.scatter.craters[id as usize];
        let d = c.pos.distance(p);
        let wobble = 1.0 + 0.18 * fbm(p / 1.7, 2, id);
        let rd = d / (c.r * wobble);
        if rd < 2.2 {
            let spoil = (1.0 - smoothstep(1.0, 2.2, rd)) * smoothstep(0.7, 1.0, rd);
            let speckle = smoothstep(0.35, 0.6, grain);
            s.colour = s
                .colour
                .lerp(pal.ejecta.lerp(pal.scorch, speckle * 0.4), spoil * 0.8);
            if rd < 1.0 {
                let bowl = 1.0 - rd * rd;
                s.colour = pal.mud_wet.lerp(pal.scorch, 0.3) * (0.75 + 0.35 * rd);
                // Rim catches the light, the bowl falls into shadow.
                shade *= 0.7 + 0.3 * rd;
                if c.water && rd < 0.72 {
                    s.colour = pal.water * 0.8;
                    s.rough = 0.05;
                } else {
                    s.rough = 0.6 - bowl * 0.2;
                }
            } else {
                shade *= 1.0 + 0.12 * (1.0 - smoothstep(1.0, 1.35, rd));
            }
        }
    }

    // Streams: silt bed under the water, raw muddy banks.
    if let Some(hit) = w.stream_index.nearest(p) {
        let stream = &w.streams[hit.owner as usize];
        let half = stream.width * 0.5;
        if hit.dist < half + 2.5 {
            let bank = smoothstep(half + 2.5, half + 0.3, hit.dist);
            s.colour = s.colour.lerp(pal.mud * (0.85 + 0.2 * grain), bank * 0.8);
            s.rough -= bank * 0.3;
            if hit.dist < half {
                s.colour = pal.silt;
                s.rough = 0.3;
            }
        }
    }

    // Roads: wet tarmac or gravel, puddled, with a muddy verge.
    if let Some(hit) = w.road_index.nearest(p) {
        let road = &w.roads[hit.owner as usize];
        let half = road.width * 0.5;
        let d = hit.dist;
        if d < half + 2.4 {
            let verge = smoothstep(half + 2.4, half + 0.4, d);
            let verge_c = pal.verge.lerp(pal.mud, 0.45 + 0.3 * grain);
            s.colour = s.colour.lerp(verge_c, verge * 0.8);
            s.rough = s.rough + (0.8 - s.rough) * verge;
            if d < half {
                let edge = smoothstep(half - 0.6, half, d);
                let puddle = smoothstep(
                    0.64,
                    0.72,
                    fbm(p / 3.2, 3, seed.wrapping_add(11)) * 0.5 + 0.5,
                );
                let (surface, rough) = match road.kind {
                    RoadKind::Main => (pal.tarmac * (0.92 + 0.12 * grain), 0.45),
                    RoadKind::Lane => (pal.gravel.lerp(pal.mud, 0.25) * (0.88 + 0.18 * grain), 0.6),
                    RoadKind::Track => {
                        // Two wheel ruts with grass down the crown.
                        let crown = 1.0 - smoothstep(0.3, 0.7, d);
                        (
                            pal.mud.lerp(pal.verge, crown * 0.7) * (0.85 + 0.2 * grain),
                            0.55,
                        )
                    }
                };
                // Wheel ruts, darker and wetter, a metre either side of centre.
                let rut = 1.0 - smoothstep(0.2, 0.6, (d - half * 0.5).abs());
                let c = surface.lerp(pal.mud_wet, rut * 0.35 + edge * 0.4);
                s.colour = c.lerp(pal.water, puddle * 0.75);
                s.rough = rough - rut * 0.15 - puddle * 0.45;
            }
        }
    }

    // Under and beside the hedgerows: the earth bank and deep shade.
    if let Some(hit) = w.hedge_index.nearest(p) {
        let bank = 1.0 - smoothstep(1.6, 2.8, hit.dist);
        s.colour = s.colour.lerp(pal.bank, bank);
        shade *= 0.72 + 0.28 * smoothstep(1.5, 9.0, hit.dist);
    }

    // Tree canopies cast soft shade even under an overcast sky.
    for &id in look.trees.candidates(p) {
        let t = &w.scatter.trees[id as usize];
        let r = canopy_radius(t);
        if r > 0.0 {
            let d = t.pos.distance(p);
            shade *= 0.8 + 0.2 * smoothstep(r * 0.2, r, d);
        }
    }

    // Around buildings: trodden yards, and the spill of the ruins.
    for &id in look.buildings.candidates(p) {
        let b = &w.buildings[id as usize];
        if b.contains(p, 3.5) {
            let inside = b.contains(p, 0.0);
            let c = if b.damage == Damage::Ruined {
                pal.scorch.lerp(pal.cobble, 0.35 + 0.3 * grain)
            } else {
                pal.cobble.lerp(pal.mud, 0.5)
            };
            s.colour = s.colour.lerp(c, if inside { 1.0 } else { 0.6 });
            s.rough = 0.75;
            shade *= if inside { 1.0 } else { 0.85 };
        }
        if b.damage != Damage::Intact && b.contains(p, 9.0) {
            let reach = 1.0 - smoothstep(b.radius() * 0.5, b.radius() + 9.0, b.pos.distance(p));
            let soot = reach * 0.35 * smoothstep(0.4, 0.8, fbm(p / 3.0, 2, id));
            s.colour = s.colour.lerp(pal.scorch, soot);
        }
    }

    // It has rained for weeks: everything darker and glossier in the damp hollows.
    let wet = smoothstep(0.55, 0.85, damp);
    s.colour *= shade * (1.0 - 0.15 * wet);
    s.rough = (s.rough - 0.12 * wet).clamp(0.04, 1.0);
    s
}

/// Bakes the ground textures at `size` x `size` texels.
pub fn bake(w: &World, size: usize) -> Baked {
    let pal = palette();
    let look = lookups(w);
    let seed = (w.seed as u32).wrapping_mul(2654435761);
    let texel_m = 2.0 * HALF / size as f32;
    let rows: Vec<(Vec<u8>, Vec<u8>)> = (0..size)
        .into_par_iter()
        .map(|row| {
            let mut albedo = Vec::with_capacity(size * 4);
            let mut rough = Vec::with_capacity(size);
            let y = HALF - (row as f32 + 0.5) * texel_m;
            for col in 0..size {
                let x = -HALF + (col as f32 + 0.5) * texel_m;
                let s = texel(w, &pal, &look, Vec2::new(x, y), seed);
                let c = (s.colour.clamp(Vec3::ZERO, Vec3::ONE) * 255.0).round();
                albedo.extend_from_slice(&[c.x as u8, c.y as u8, c.z as u8, 255]);
                rough.push((s.rough.clamp(0.0, 1.0) * 255.0).round() as u8);
            }
            (albedo, rough)
        })
        .collect();
    let mut albedo = Vec::with_capacity(size * size * 4);
    let mut rough = Vec::with_capacity(size * size);
    for (a, r) in rows {
        albedo.extend(a);
        rough.extend(r);
    }
    Baked {
        size,
        albedo,
        rough,
    }
}

/// Appends successively halved 2x2 box-filtered levels to a square RGBA8
/// image, down to 1x1, returning the chain and the level count. sRGB data is
/// averaged in linear space so the distant fields do not darken.
pub fn mip_chain_rgba(level0: &[u8], size: usize, srgb: bool) -> (Vec<u8>, u32) {
    let to_lin = |v: u8| {
        let c = v as f32 / 255.0;
        if srgb {
            if c <= 0.04045 {
                c / 12.92
            } else {
                ((c + 0.055) / 1.055).powf(2.4)
            }
        } else {
            c
        }
    };
    let to_byte = |c: f32| {
        let v = if srgb {
            if c <= 0.0031308 {
                c * 12.92
            } else {
                1.055 * c.powf(1.0 / 2.4) - 0.055
            }
        } else {
            c
        };
        (v.clamp(0.0, 1.0) * 255.0).round() as u8
    };
    let mut out = level0.to_vec();
    let mut prev = level0.to_vec();
    let mut s = size;
    let mut levels = 1;
    while s > 1 {
        let ns = s / 2;
        let mut next = vec![0u8; ns * ns * 4];
        next.par_chunks_mut(ns * 4)
            .enumerate()
            .for_each(|(y, row)| {
                for x in 0..ns {
                    for ch in 0..4 {
                        let srgb_ch = ch < 3;
                        let px = |xx: usize, yy: usize| prev[(yy * s + xx) * 4 + ch];
                        let vals = [
                            px(2 * x, 2 * y),
                            px(2 * x + 1, 2 * y),
                            px(2 * x, 2 * y + 1),
                            px(2 * x + 1, 2 * y + 1),
                        ];
                        row[x * 4 + ch] = if srgb_ch {
                            to_byte(vals.iter().map(|&v| to_lin(v)).sum::<f32>() / 4.0)
                        } else {
                            (vals.iter().map(|&v| v as u32).sum::<u32>() / 4) as u8
                        };
                    }
                }
            });
        out.extend_from_slice(&next);
        prev = next;
        s = ns;
        levels += 1;
    }
    (out, levels)
}

/// How strongly a point `dist` from a track's centreline, `s` metres along
/// it, lies in one of its two ruts. The ruts fade out over the last few
/// metres of each end. A point beyond an end measures its distance to the
/// end point, and without the fade the two ruts would join in a semicircle
/// there, as if the tank had pivoted on one track.
fn rut_strength(dist: f32, s: f32, length: f32, gauge: f32) -> f32 {
    let across = 1.0 - smoothstep(0.25, 0.55, (dist - gauge * 0.5).abs());
    let from_end = s.min(length - s);
    across * smoothstep(0.0, 4.0, from_end)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mip_chain_has_every_level_and_preserves_flat_colour() {
        let size = 8;
        let level0: Vec<u8> = std::iter::repeat_n([120u8, 60, 30, 255], size * size)
            .flatten()
            .collect();
        let (chain, levels) = mip_chain_rgba(&level0, size, true);
        assert_eq!(levels, 4);
        assert_eq!(chain.len(), (64 + 16 + 4 + 1) * 4);
        let last = &chain[chain.len() - 4..];
        for (a, b) in last.iter().zip([120u8, 60, 30, 255]) {
            assert!((*a as i32 - b as i32).abs() <= 1);
        }
    }

    #[test]
    fn srgb_averaging_is_done_in_linear_light() {
        // Black and white average to linear 0.5, which is sRGB ~188, not 128.
        let level0 = [
            0u8, 0, 0, 255, 255, 255, 255, 255, 0, 0, 0, 255, 255, 255, 255, 255,
        ];
        let (chain, _) = mip_chain_rgba(&level0, 2, true);
        assert!((chain[16] as i32 - 188).abs() <= 1, "{}", chain[16]);
    }

    #[test]
    fn uv_maps_the_map_square_to_the_unit_square() {
        assert_eq!(Baked::uv(Vec2::new(-HALF, HALF)), Vec2::ZERO);
        assert_eq!(Baked::uv(Vec2::new(HALF, -HALF)), Vec2::ONE);
    }

    #[test]
    fn ruts_run_a_gauge_apart_along_a_track() {
        assert!(rut_strength(1.3, 50.0, 100.0, 2.6) > 0.99);
        assert!(
            rut_strength(0.0, 50.0, 100.0, 2.6) < 0.01,
            "grass between the ruts"
        );
    }

    #[test]
    fn ruts_do_not_wrap_round_a_track_end() {
        // Beyond either end the nearest point is the end point itself.
        assert_eq!(rut_strength(1.3, 0.0, 100.0, 2.6), 0.0);
        assert_eq!(rut_strength(1.3, 100.0, 100.0, 2.6), 0.0);
        assert!(rut_strength(1.3, 2.0, 100.0, 2.6) < rut_strength(1.3, 10.0, 100.0, 2.6));
    }
}
