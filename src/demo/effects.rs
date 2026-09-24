//! The frozen mid-battle moment: tracers, muzzle flashes, rockets, the fire
//! and black smoke pillar of the tank brewing up.
//!
//! Ported from the Blender target script. Smoke there is a column of noisy
//! volume puffs; here each puff is a camera-facing billboard carrying a soft
//! noise texture, which a rasteriser draws for next to nothing.

use super::scene::blender_to_bevy;
use super::{Battlefield, MapCamera, MapRoot};
use crate::worldgen::noise::fbm;
use crate::worldgen::rng::hash01;
use crate::worldgen::scenario::Condition;
use bevy::asset::RenderAssetUsages;
use bevy::light::NotShadowCaster;
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};

/// The smoke drifts to the north-east.
fn wind() -> Vec3 {
    Vec3::new(0.82, 0.5, 0.0).normalize()
}

/// Faces the camera every frame, turned `spin` radians about the view axis.
#[derive(Component)]
pub struct Billboard {
    pub spin: f32,
}

/// Centres of the puffs of a rising smoke column bent over by the wind:
/// `(centre, radius)`, bottom first. The same arithmetic as the target.
pub fn column(
    base: Vec3,
    height: f32,
    r0: f32,
    r1: f32,
    puffs: usize,
    seed: u64,
) -> Vec<(Vec3, f32)> {
    let rnd = (seed.wrapping_mul(2_654_435_761) % 1000) as f32 / 1000.0;
    (0..puffs)
        .map(|k| {
            let t = k as f32 / (puffs.max(2) - 1) as f32;
            let h = height * t;
            let r = r0 + (r1 - r0) * t;
            let drift = wind() * (h * h / height) * 0.9;
            let wobble = Vec3::new(
                (k as f32 * 1.7 + rnd * 6.0).sin(),
                (k as f32 * 1.3 + rnd * 4.0).cos(),
                0.0,
            ) * r
                * 0.3;
            (base + Vec3::new(0.0, 0.0, h + r0) + drift + wobble, r)
        })
        .collect()
}

/// A soft puff: opaque-ish in the middle, fading to nothing at the rim,
/// broken up by noise so no two parts of a column look alike.
fn smoke_texture(size: u32, seed: u32) -> Image {
    let mut texels = Vec::with_capacity((size * size * 4) as usize);
    for y in 0..size {
        for x in 0..size {
            let p = Vec2::new(x as f32 + 0.5, y as f32 + 0.5) / size as f32 * 2.0 - Vec2::ONE;
            let rim = (1.0 - p.length()).clamp(0.0, 1.0);
            let body = rim * rim * (3.0 - 2.0 * rim);
            let n = 0.5 + 0.5 * fbm(p * 2.6, 6, seed);
            // A dense core that breaks into wisps towards the rim.
            let alpha = (body * (1.0 + 2.4 * n * n)).clamp(0.0, 1.0);
            // Falloff in colour as well as alpha, so the same texture fades
            // an emissive (additive) puff as well as a blended one.
            let a = (alpha * 255.0) as u8;
            texels.extend_from_slice(&[a, a, a, a]);
        }
    }
    let extent = Extent3d {
        width: size,
        height: size,
        depth_or_array_layers: 1,
    };
    Image::new(
        extent,
        TextureDimension::D2,
        texels,
        TextureFormat::Rgba8UnormSrgb,
        RenderAssetUsages::RENDER_WORLD,
    )
}

fn glow(colour: Vec3, strength: f32) -> StandardMaterial {
    let c = colour * strength * blender_to_bevy();
    // Lit, not unlit: Bevy's unlit path outputs the base colour alone and
    // drops the emission.
    StandardMaterial {
        base_color: Color::BLACK,
        emissive: LinearRgba::rgb(c.x, c.y, c.z),
        fog_enabled: false,
        ..default()
    }
}

/// The light a Blender emitter of `strength` and surface `area` (m²) casts on
/// its surroundings, which Cycles does and a rasteriser does not. Emitted
/// power is pi x radiance x area, converted like every other Blender value.
fn emitter_light(colour: Vec3, strength: f32, area: f32, range: f32) -> PointLight {
    PointLight {
        color: Color::linear_rgb(colour.x, colour.y, colour.z),
        // Doubled: in the target the haze scatters this light into a wider
        // pool on the ground than a point light alone lights.
        intensity: 2.0 * std::f32::consts::PI * strength * area * blender_to_bevy(),
        range,
        ..default()
    }
}

/// Places a unit Y-axis mesh (cylinder, cone) at `centre`, pointing along `dir`.
fn rod(dir: Vec3, centre: Vec3) -> Transform {
    Transform::from_translation(centre)
        .with_rotation(Quat::from_rotation_arc(Vec3::Y, dir.normalize()))
}

pub fn setup(
    mut commands: Commands,
    battlefield: Res<Battlefield>,
    root: Single<Entity, With<MapRoot>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut images: ResMut<Assets<Image>>,
) {
    let root = *root;
    let world = &battlefield.world;
    let sc = &battlefield.scenario;
    let ground = |p: Vec2| world.height.at(p);

    // Several noise variants, so neighbouring puffs never repeat.
    let smokes: Vec<Handle<Image>> = (0..4)
        .map(|v| images.add(smoke_texture(128, 77 + v * 31)))
        .collect();
    let quad = meshes.add(Rectangle::new(1.0, 1.0));
    let black_smoke: Vec<Handle<StandardMaterial>> = smokes
        .iter()
        .map(|t| {
            materials.add(StandardMaterial {
                // Darker than the target's 0.035 albedo, tuned so that after
                // distance fog the core lands on the target's: its column rises
                // out of the haze box, so it is hazed less than ground at the
                // same distance.
                base_color: Color::linear_rgb(0.018, 0.017, 0.016),
                base_color_texture: Some(t.clone()),
                alpha_mode: AlphaMode::Blend,
                unlit: true,
                ..default()
            })
        })
        .collect();
    let fire = materials.add(StandardMaterial {
        base_color: Color::BLACK,
        // Hot enough that the tone mapping bleaches the core towards the
        // target's pink-white.
        emissive: LinearRgba::rgb(1.0, 0.36, 0.08) * 25.0 * blender_to_bevy(),
        emissive_texture: Some(smokes[0].clone()),
        alpha_mode: AlphaMode::Add,
        fog_enabled: false,
        ..default()
    });
    let billboard = |commands: &mut Commands,
                     material: &Handle<StandardMaterial>,
                     at: Vec3,
                     size: f32,
                     spin: f32| {
        commands.spawn((
            Mesh3d(quad.clone()),
            MeshMaterial3d(material.clone()),
            Transform::from_translation(at).with_scale(Vec3::splat(size)),
            Billboard { spin },
            NotShadowCaster,
            ChildOf(root),
        ));
    };

    // One pillar of black smoke, from the vehicle brewing up.
    let rod_mesh = meshes.add(Cylinder::new(1.0, 1.0));
    for (i, d) in sc.deployments.iter().enumerate() {
        if d.condition != Condition::Burning {
            continue;
        }
        let base = d.pos.extend(ground(d.pos) + 2.0);
        billboard(&mut commands, &fire, base + Vec3::Z, 2.6 * 2.4, 0.0);
        for (k, (centre, r)) in column(base, 110.0, 3.5, 22.0, 18, i as u64 * 13 + 5)
            .into_iter()
            .enumerate()
        {
            let spin = hash01(k as i32, i as i32, 9) * std::f32::consts::TAU;
            billboard(
                &mut commands,
                &black_smoke[k % black_smoke.len()],
                centre,
                r * 3.2,
                spin,
            );
        }
        commands.spawn((
            PointLight {
                color: Color::srgb(1.0, 0.5, 0.2),
                intensity: 4.0e6,
                range: 120.0,
                ..default()
            },
            Transform::from_translation(base + Vec3::Z * 3.0),
            ChildOf(root),
        ));
        let spark = materials.add(glow(Vec3::new(1.0, 0.6, 0.2), 60.0));
        for k in 0..10 {
            let a = k as f32 * 0.63;
            let v = Vec3::new(a.cos(), a.sin(), 1.2 + 0.2 * (k % 3) as f32).normalize();
            let p = base + v * (8.0 + 3.0 * (k % 4) as f32);
            commands.spawn((
                Mesh3d(rod_mesh.clone()),
                MeshMaterial3d(spark.clone()),
                rod(v, p).with_scale(Vec3::new(0.12, 3.0, 0.12)),
                NotShadowCaster,
                ChildOf(root),
            ));
        }
    }

    // Tracers in flight and muzzle flashes.
    let tracer = materials.add(glow(Vec3::new(1.0, 0.55, 0.16), 120.0));
    let trail = materials.add(glow(Vec3::new(1.0, 0.5, 0.2), 6.0));
    let flash = materials.add(glow(Vec3::new(1.0, 0.75, 0.35), 200.0));
    let cone = meshes.add(Cone::new(1.0, 1.0));
    for s in &sc.tableau.shots {
        let (a, b) = (&sc.deployments[s.from], &sc.deployments[s.to]);
        let pa = a.pos.extend(ground(a.pos) + 2.2);
        let pb = b.pos.extend(ground(b.pos) + 1.6);
        let head = pa.lerp(pb, s.progress);
        let dir = (pb - pa).normalize_or(Vec3::X);
        if s.progress < 1.0 {
            let tail = (head - pa).length().min(28.0);
            let spawn_rod =
                |commands: &mut Commands, material: &Handle<StandardMaterial>, t: Transform| {
                    commands.spawn((
                        Mesh3d(rod_mesh.clone()),
                        MeshMaterial3d(material.clone()),
                        t,
                        NotShadowCaster,
                        ChildOf(root),
                    ));
                };
            spawn_rod(
                &mut commands,
                &tracer,
                rod(dir, head - dir * 2.0).with_scale(Vec3::new(0.22, 4.0, 0.22)),
            );
            spawn_rod(
                &mut commands,
                &trail,
                rod(dir, head - dir * (tail / 2.0 + 4.0)).with_scale(Vec3::new(0.07, tail, 0.07)),
            );
            // A 0.22 m x 4 m rod at strength 120.
            commands.spawn((
                emitter_light(Vec3::new(1.0, 0.55, 0.16), 120.0, 5.5, 40.0),
                Transform::from_translation(head),
                ChildOf(root),
            ));
        }
        if s.progress < 0.6 {
            let muzzle = pa + dir * 5.5;
            commands.spawn((
                Mesh3d(cone.clone()),
                MeshMaterial3d(flash.clone()),
                // Bevy's cone has its tip up +Y; as in the target, the tip
                // points down the line of fire and the base sits at the muzzle.
                rod(dir, muzzle + dir * 1.4).with_scale(Vec3::new(0.9, 3.0, 0.9)),
                NotShadowCaster,
                ChildOf(root),
            ));
            // The cone's surface is about 8.8 m², at strength 200.
            commands.spawn((
                emitter_light(Vec3::new(1.0, 0.75, 0.35), 200.0, 8.8, 60.0),
                Transform::from_translation(muzzle),
                ChildOf(root),
            ));
        }
    }

    // Rockets streaking from the Typhoon.
    let motor = materials.add(glow(Vec3::new(1.0, 0.7, 0.35), 300.0));
    let ball = meshes.add(Sphere::new(0.35));
    for &(from, to, progress) in &sc.tableau.typhoon.rockets {
        let at = from.lerp(to, progress);
        commands.spawn((
            Mesh3d(ball.clone()),
            MeshMaterial3d(motor.clone()),
            Transform::from_translation(at),
            NotShadowCaster,
            ChildOf(root),
        ));
        // A 0.35 m sphere, 1.54 m², at strength 300.
        commands.spawn((
            emitter_light(Vec3::new(1.0, 0.7, 0.35), 300.0, 1.54, 60.0),
            Transform::from_translation(at),
            ChildOf(root),
        ));
    }
}

/// Turns every billboard to face the camera.
pub fn face_camera(
    camera: Single<&Transform, (With<MapCamera>, Without<Billboard>)>,
    mut boards: Query<(&mut Transform, &Billboard)>,
) {
    for (mut t, board) in &mut boards {
        t.rotation = camera.rotation * Quat::from_rotation_z(board.spin);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_column_rises_widens_and_leans_downwind() {
        let puffs = column(Vec3::ZERO, 100.0, 3.0, 20.0, 10, 5);
        assert_eq!(puffs.len(), 10);
        let (bottom, top) = (puffs[0], puffs[9]);
        assert!(top.0.z > bottom.0.z + 90.0);
        assert!(top.1 > bottom.1);
        assert!(top.0.truncate().dot(wind().truncate()) > 50.0);
    }

    #[test]
    fn smoke_texture_fades_to_clear_at_the_rim() {
        let img = smoke_texture(32, 77);
        let data = img.data.as_ref().unwrap();
        let alpha = |x: usize, y: usize| data[(y * 32 + x) * 4 + 3];
        assert_eq!(alpha(0, 0), 0);
        assert!(alpha(16, 16) > 60);
    }
}
