//! Visual effects: fire and smoke pillars, flashes, tracers, dust, and the
//! frozen mid-battle moment the Blender target shows.
//!
//! Smoke in the target is a column of noisy volume puffs; here each puff is a
//! camera-facing billboard carrying a soft noise texture, which a rasteriser
//! draws for next to nothing. The shared meshes and materials live in
//! `EffectAssets`; short-lived effects carry `Fade` and despawn themselves.

use super::scene::blender_to_bevy;
use super::{Battlefield, Frozen, MapCamera, MapRoot};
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
    square_image(size, texels)
}

/// Tongues of flame rising from the bottom edge, as light to add: dull red
/// where they thin out, the full colour in the body.
fn flame_texture(size: u32, seed: u32) -> Image {
    let mut texels = Vec::with_capacity((size * size * 4) as usize);
    for y in 0..size {
        for x in 0..size {
            let p = Vec2::new(x as f32 + 0.5, y as f32 + 0.5) / size as f32;
            let (side, up) = (p.x * 2.0 - 1.0, 1.0 - p.y);
            // Noise drawn out upwards, swaying the tongues more the higher
            // they reach and splitting them apart at the top.
            let sway = 0.45 * up * fbm(Vec2::new(side * 1.2, p.y * 2.0), 4, seed);
            let licks = fbm(Vec2::new((side + sway) * 4.5, p.y * 2.2), 5, seed + 1);
            let width = 0.85 * (1.0 - up).sqrt();
            let across = 1.0 - ((side + sway).abs() / width.max(0.01)).powi(2);
            let foot = (up * 8.0).min(1.0);
            let border = ((1.0 - side.abs()).min(1.0 - up) * 6.0).min(1.0);
            let heat = (across.max(0.0) * (1.0 - 0.6 * up) + 0.9 * licks * up.sqrt())
                .clamp(0.0, 1.0)
                * foot
                * border;
            let level = |power: f32| (heat.powf(power) * 255.0) as u8;
            texels.extend_from_slice(&[level(1.3), level(1.7), level(2.2), 255]);
        }
    }
    square_image(size, texels)
}

fn square_image(size: u32, texels: Vec<u8>) -> Image {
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

pub fn glow(colour: Vec3, strength: f32) -> StandardMaterial {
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
pub fn emitter_light(colour: Vec3, strength: f32, area: f32, range: f32) -> PointLight {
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
pub fn rod(dir: Vec3, centre: Vec3) -> Transform {
    Transform::from_translation(centre)
        .with_rotation(Quat::from_rotation_arc(Vec3::Y, dir.normalize()))
}

/// Meshes and materials shared by every effect.
#[derive(Resource)]
pub struct EffectAssets {
    pub quad: Handle<Mesh>,
    /// A unit cylinder along Y, for tracers, trails and sparks.
    pub rod: Handle<Mesh>,
    /// A unit cone along Y, for muzzle flashes.
    pub cone: Handle<Mesh>,
    pub ball: Handle<Mesh>,
    pub smoke_textures: Vec<Handle<Image>>,
    pub smoke: Vec<Handle<StandardMaterial>>,
    pub fire: Handle<StandardMaterial>,
    pub spark: Handle<StandardMaterial>,
    pub tracer: Handle<StandardMaterial>,
    pub trail: Handle<StandardMaterial>,
    pub flash: Handle<StandardMaterial>,
    pub motor: Handle<StandardMaterial>,
}

/// An effect that scales from `start` to `end` times its size over `life`
/// seconds and then despawns. With `fade_alpha` its own material fades out
/// too, so it must not share that material.
#[derive(Component)]
pub struct Fade {
    pub age: f32,
    pub life: f32,
    pub start: f32,
    pub end: f32,
    pub fade_alpha: bool,
}

impl Fade {
    pub fn new(life: f32, start: f32, end: f32) -> Self {
        Fade {
            age: 0.0,
            life,
            start,
            end,
            fade_alpha: false,
        }
    }
}

/// The size an effect has reached at `age`, and how opaque it still is.
pub fn fade_at(f: &Fade) -> (f32, f32) {
    let t = (f.age / f.life.max(1e-3)).clamp(0.0, 1.0);
    (f.start + (f.end - f.start) * t, 1.0 - t)
}

pub fn load_assets(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut images: ResMut<Assets<Image>>,
) {
    // Several noise variants, so neighbouring puffs never repeat.
    let smoke_textures: Vec<Handle<Image>> = (0..4)
        .map(|v| images.add(smoke_texture(128, 77 + v * 31)))
        .collect();
    let smoke = smoke_textures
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
        emissive_texture: Some(images.add(flame_texture(256, 401))),
        alpha_mode: AlphaMode::Add,
        // Otherwise the fire's own lamp glints off the whole square.
        reflectance: 0.0,
        fog_enabled: false,
        ..default()
    });
    commands.insert_resource(EffectAssets {
        quad: meshes.add(Rectangle::new(1.0, 1.0)),
        rod: meshes.add(Cylinder::new(1.0, 1.0)),
        cone: meshes.add(Cone::new(1.0, 1.0)),
        ball: meshes.add(Sphere::new(1.0)),
        smoke_textures,
        smoke,
        fire,
        spark: materials.add(glow(Vec3::new(1.0, 0.6, 0.2), 60.0)),
        tracer: materials.add(glow(Vec3::new(1.0, 0.55, 0.16), 120.0)),
        trail: materials.add(glow(Vec3::new(1.0, 0.5, 0.2), 6.0)),
        flash: materials.add(glow(Vec3::new(1.0, 0.75, 0.35), 200.0)),
        motor: materials.add(glow(Vec3::new(1.0, 0.7, 0.35), 300.0)),
    });
}

/// A camera-facing quad `size` metres across.
pub fn spawn_billboard(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    material: &Handle<StandardMaterial>,
    at: Vec3,
    size: f32,
    spin: f32,
) -> Entity {
    commands
        .spawn((
            Mesh3d(fx.quad.clone()),
            MeshMaterial3d(material.clone()),
            Transform::from_translation(at).with_scale(Vec3::splat(size)),
            Billboard { spin },
            NotShadowCaster,
            ChildOf(root),
        ))
        .id()
}

/// A vehicle brewing up: flames at `base` lighting the ground round it, and
/// a pillar of black smoke bent over by the wind. Returns the flames and
/// their light, which go out when the fire does; the smoke stays.
pub fn spawn_burning(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    base: Vec3,
    seed: u64,
) -> Vec<Entity> {
    let flames = spawn_billboard(commands, fx, root, &fx.fire, base + Vec3::Z, 2.6 * 2.4, 0.0);
    for (k, (centre, r)) in column(base, 110.0, 3.5, 22.0, 18, seed)
        .into_iter()
        .enumerate()
    {
        let spin = hash01(k as i32, seed as i32, 9) * std::f32::consts::TAU;
        spawn_billboard(
            commands,
            fx,
            root,
            &fx.smoke[k % fx.smoke.len()],
            centre,
            r * 3.2,
            spin,
        );
    }
    let light = commands
        .spawn((
            PointLight {
                color: Color::srgb(1.0, 0.5, 0.2),
                intensity: 4.0e6,
                range: 120.0,
                ..default()
            },
            Transform::from_translation(base + Vec3::Z * 3.0),
            ChildOf(root),
        ))
        .id();
    vec![flames, light]
}

/// Debris sparks thrown out of an explosion at `base`. Given a `life` they
/// fly outwards and burn out; without one they hang still, as in the
/// target's frozen moment.
pub fn spawn_sparks(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    base: Vec3,
    life: Option<f32>,
) {
    for k in 0..10 {
        let a = k as f32 * 0.63;
        let v = Vec3::new(a.cos(), a.sin(), 1.2 + 0.2 * (k % 3) as f32).normalize();
        let p = base + v * (8.0 + 3.0 * (k % 4) as f32);
        let mut spark = commands.spawn((
            Mesh3d(fx.rod.clone()),
            MeshMaterial3d(fx.spark.clone()),
            rod(v, p).with_scale(Vec3::new(0.12, 3.0, 0.12)),
            NotShadowCaster,
            ChildOf(root),
        ));
        if let Some(life) = life {
            spark.insert((Fade::new(life, 1.0, 0.0), Flying(v * 22.0)));
        }
    }
}

/// Moves an effect at a fixed velocity, metres per second.
#[derive(Component)]
pub struct Flying(pub Vec3);

/// What `animate` reads and changes on each short-lived effect.
type FadingEffect<'a> = (
    Entity,
    &'a mut Fade,
    &'a mut Transform,
    Option<&'a Flying>,
    Option<&'a MeshMaterial3d<StandardMaterial>>,
);

/// Grows, shrinks, fades and flies the short-lived effects, and despawns
/// them when they are done.
pub fn animate(
    time: Res<Time>,
    mut commands: Commands,
    mut effects: Query<FadingEffect>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let dt = time.delta_secs();
    for (entity, mut fade, mut transform, flying, material) in &mut effects {
        fade.age += dt;
        if fade.age >= fade.life {
            commands.entity(entity).despawn();
            continue;
        }
        let before = fade_at(&Fade {
            age: fade.age - dt,
            ..*fade
        });
        let (size, alpha) = fade_at(&fade);
        // Scale relative to last frame, so each effect keeps its own size.
        if before.0 > 1e-4 {
            transform.scale *= size / before.0;
        }
        if let Some(v) = flying {
            transform.translation += v.0 * dt;
        }
        if fade.fade_alpha
            && let Some(mut m) = material.and_then(|m| materials.get_mut(&m.0))
        {
            m.base_color.set_alpha(alpha);
        }
    }
}

/// The initial fires, and in a capture the target's frozen battle moment:
/// tracers in flight, muzzle flashes and the Typhoon's rockets. The live
/// game fights its own battle instead, so shows none of those.
pub fn setup(
    mut commands: Commands,
    battlefield: Res<Battlefield>,
    root: Single<Entity, With<MapRoot>>,
    fx: Res<EffectAssets>,
    frozen: Option<Res<Frozen>>,
) {
    let root = *root;
    let world = &battlefield.world;
    let sc = &battlefield.scenario;
    let ground = |p: Vec2| world.height.at(p);
    if frozen.is_none() {
        return;
    }

    // The pillar of black smoke from the vehicle brewing up.
    for (i, d) in sc.deployments.iter().enumerate() {
        if d.condition == Condition::Burning {
            let base = d.pos.extend(ground(d.pos) + 2.0);
            spawn_burning(&mut commands, &fx, root, base, i as u64 * 13 + 5);
            spawn_sparks(&mut commands, &fx, root, base, None);
        }
    }

    // Tracers in flight and muzzle flashes.
    for s in &sc.tableau.shots {
        let (a, b) = (&sc.deployments[s.from], &sc.deployments[s.to]);
        let pa = a.pos.extend(ground(a.pos) + 2.2);
        let pb = b.pos.extend(ground(b.pos) + 1.6);
        let head = pa.lerp(pb, s.progress);
        let dir = (pb - pa).normalize_or(Vec3::X);
        if s.progress < 1.0 {
            spawn_tracer(
                &mut commands,
                &fx,
                root,
                head,
                dir,
                (head - pa).length().min(28.0),
            );
        }
        if s.progress < 0.6 {
            spawn_flash(&mut commands, &fx, root, pa + dir * 5.5, dir);
        }
    }

    // Rockets streaking from the Typhoon.
    for &(from, to, progress) in &sc.tableau.typhoon.rockets {
        let at = from.lerp(to, progress);
        commands.spawn((
            Mesh3d(fx.ball.clone()),
            MeshMaterial3d(fx.motor.clone()),
            Transform::from_translation(at).with_scale(Vec3::splat(0.35)),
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

/// A tracer round with its head at `head`, travelling along `dir`, trailing a
/// faint streak `tail` metres long. Returns the round; the streak and its
/// light are its children, so they move with it.
pub fn spawn_tracer(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    head: Vec3,
    dir: Vec3,
    tail: f32,
) -> Entity {
    let dir = dir.normalize_or(Vec3::X);
    commands
        .spawn((
            Transform::from_translation(head),
            Visibility::default(),
            ChildOf(root),
        ))
        .with_children(|round| {
            round.spawn((
                Mesh3d(fx.rod.clone()),
                MeshMaterial3d(fx.tracer.clone()),
                rod(dir, -dir * 2.0).with_scale(Vec3::new(0.22, 4.0, 0.22)),
                NotShadowCaster,
            ));
            if tail > 0.1 {
                round.spawn((
                    Mesh3d(fx.rod.clone()),
                    MeshMaterial3d(fx.trail.clone()),
                    rod(dir, -dir * (tail / 2.0 + 4.0)).with_scale(Vec3::new(0.07, tail, 0.07)),
                    NotShadowCaster,
                ));
            }
            // A 0.22 m x 4 m rod at strength 120.
            round.spawn(emitter_light(Vec3::new(1.0, 0.55, 0.16), 120.0, 5.5, 40.0));
        })
        .id()
}

/// A muzzle flash at `muzzle` firing along `dir`, and the light it throws.
/// Returns both so a live flash can be put out.
pub fn spawn_flash(
    commands: &mut Commands,
    fx: &EffectAssets,
    root: Entity,
    muzzle: Vec3,
    dir: Vec3,
) -> [Entity; 2] {
    let cone = commands
        .spawn((
            Mesh3d(fx.cone.clone()),
            MeshMaterial3d(fx.flash.clone()),
            // Bevy's cone has its tip up +Y; as in the target, the tip
            // points down the line of fire and the base sits at the muzzle.
            rod(dir, muzzle + dir * 1.4).with_scale(Vec3::new(0.9, 3.0, 0.9)),
            NotShadowCaster,
            ChildOf(root),
        ))
        .id();
    // The cone's surface is about 8.8 m², at strength 200.
    let light = commands
        .spawn((
            emitter_light(Vec3::new(1.0, 0.75, 0.35), 200.0, 8.8, 60.0),
            Transform::from_translation(muzzle),
            ChildOf(root),
        ))
        .id();
    [cone, light]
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

    #[test]
    fn flames_are_black_at_every_edge_but_not_empty() {
        let size = 64;
        let img = flame_texture(size, 401);
        let data = img.data.unwrap();
        let red = |x: u32, y: u32| data[((y * size + x) * 4) as usize];
        for i in 0..size {
            for (x, y) in [(i, 0), (0, i), (size - 1, i)] {
                assert!(red(x, y) < 30, "{x},{y} is {}", red(x, y));
            }
        }
        assert!((0..size).any(|x| red(x, size * 3 / 4) > 200));
    }

    #[test]
    fn a_fade_grows_from_start_to_end_and_clears() {
        let f = Fade {
            age: 0.5,
            ..Fade::new(1.0, 2.0, 4.0)
        };
        assert_eq!(fade_at(&f), (3.0, 0.5));
        assert_eq!(fade_at(&Fade { age: 5.0, ..f }), (4.0, 0.0));
    }
}
