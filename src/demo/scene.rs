//! The static battlefield: ground, scenery, vehicles, light, haze and the
//! scenario camera, matching the Blender target renderer's setup.
//!
//! Everything is spawned under the map root in map coordinates (x east,
//! y north, z up, metres). Blender quantities are converted with
//! `blender_to_bevy()`, so values can be read across from the target script.

use super::camera::{self, Rig};
use super::capture::{CaptureTarget, render_target};
use super::convert;
use super::orders::SelectionRing;
use super::units::{Motion, Vehicle};
use super::{Battlefield, MapCamera, MapRoot};
use crate::scenery::{self, Layer, foliage};
use crate::worldgen::scenario::Condition;
use crate::worldgen::{World, bake};
use bevy::anti_alias::taa::TemporalAntiAliasing;
use bevy::camera::Exposure;
use bevy::core_pipeline::tonemapping::Tonemapping;
use bevy::ecs::system::SystemParam;
use bevy::image::ImageLoaderSettings;
use bevy::light::{
    CascadeShadowConfig, CascadeShadowConfigBuilder, NotShadowCaster, ShadowFilteringMethod,
};
use bevy::mesh::UvChannel;
use bevy::pbr::{ScreenSpaceAmbientOcclusion, ScreenSpaceAmbientOcclusionQualityLevel};
use bevy::platform::collections::HashMap;
use bevy::post_process::bloom::Bloom;
use bevy::prelude::*;
use bevy::render::view::ColorGrading;
use bevy::world_serialization::WorldInstanceReady;
use std::f32::consts::{FRAC_PI_2, PI};

/// Scale from a Blender lamp, sky or emission strength to Bevy's photometric
/// units. Blender displays scene radiance as is; Bevy multiplies luminance by
/// the camera's exposure first. Scaling by the inverse of the exposure the
/// camera uses makes a Blender value and its converted value display alike.
pub fn blender_to_bevy() -> f32 {
    1.0 / Exposure::BLENDER.exposure()
}

/// Where the sun shines from: south-west, 26 degrees up, as in the target.
const SUN_ELEVATION: f32 = 26.0 * PI / 180.0;
const SUN_AZIMUTH: f32 = 225.0 * PI / 180.0;

/// PCSS light size for the sun. See the sun's spawn.
const SOFT_SHADOW_SIZE: f32 = 40.0;

/// Farthest the first shadow cascade reaches, and any shadow, metres.
const FIRST_CASCADE: f32 = 520.0;
const SHADOW_DISTANCE: f32 = 1600.0;

/// Direction sunlight travels, in map coordinates.
pub fn sun_direction() -> Vec3 {
    let towards_sun = Vec3::new(
        SUN_AZIMUTH.cos() * SUN_ELEVATION.cos(),
        SUN_AZIMUTH.sin() * SUN_ELEVATION.cos(),
        SUN_ELEVATION.sin(),
    );
    -towards_sun
}

/// Grading that makes Bevy's AgX display a scene as Blender 5.2's AgX does.
/// The two differ: Bevy's spans 16.5 stops with the AgXc matrices, Blender's
/// 25 stops in E-Gamut with its own curve. Fitted with
/// `examples/tonemap_chart.rs` against the same chart rendered in Blender.
pub fn color_grading() -> ColorGrading {
    let mut grading = ColorGrading::default();
    grading.global.exposure = -0.2;
    grading.global.post_saturation = 1.18;
    grading
}

/// A vehicle's rotation on the map. The models face glTF `+Z` with `+Y` up;
/// Blender's import turns that into facing `-Y` with `+Z` up, and the target
/// then yaws by `heading + 90` degrees (heading anticlockwise from east),
/// tilts to the ground and applies any pitch and bank. The same chain here.
pub fn vehicle_rotation(heading: f32, ground_normal: Vec3, pitch: f32, bank: f32) -> Quat {
    let gltf_to_map = Quat::from_rotation_x(FRAC_PI_2);
    let tilt = Quat::from_rotation_arc(Vec3::Z, ground_normal.normalize_or(Vec3::Z));
    let yaw = Quat::from_rotation_z(heading + FRAC_PI_2);
    let attitude = Quat::from_rotation_y(bank) * Quat::from_rotation_x(pitch);
    tilt * yaw * attitude * gltf_to_map
}

fn vertex_colour_material(roughness: f32) -> StandardMaterial {
    StandardMaterial {
        base_color: Color::WHITE,
        perceptual_roughness: roughness,
        metallic: 0.0,
        reflectance: 0.4,
        ..default()
    }
}

/// The Typhoon's model, which the live game flies.
#[derive(Component)]
pub struct TyphoonModel;

/// Puts a ground vehicle on the map at `pos`, facing `heading` (radians
/// anticlockwise from east), sitting on the ground. A vehicle already
/// destroyed is charred when its model has loaded.
pub fn spawn_vehicle(
    commands: &mut Commands,
    assets: &AssetServer,
    root: Entity,
    world: &World,
    vehicle: Vehicle,
    pos: Vec2,
    heading: f32,
) -> Entity {
    let at = pos.extend(world.height.at(pos));
    let rotation = vehicle_rotation(heading, world.height.normal(pos), 0.0, 0.0);
    let scene = assets
        .load(GltfAssetLabel::Scene(0).from_asset(format!("gltf/{}.glb", vehicle.kind.asset())));
    let mut spawned = commands.spawn((
        WorldAssetRoot(scene),
        Transform::from_translation(at).with_rotation(rotation),
        vehicle,
        Motion::at_rest(pos, heading),
        // Fog of war hides and shows the whole vehicle.
        Visibility::Inherited,
        ChildOf(root),
    ));
    if vehicle.condition != Condition::Active {
        spawned.insert(Burnt).observe(burn);
    }
    spawned.id()
}

/// A vehicle that has burnt: every part of it is charred, when its glTF
/// scene spawns or, if it is already there, at once.
#[derive(Component)]
pub struct Burnt;

#[derive(Resource)]
pub struct BurntMaterial(Handle<StandardMaterial>);

/// The charred copy of each vehicle mesh, by the mesh it was made from. The
/// models carry their paint as vertex colours, which are shared by every
/// vehicle of a kind, so a burnt one needs a mesh of its own.
#[derive(Resource, Default)]
pub struct Charred(HashMap<AssetId<Mesh>, Handle<Mesh>>);

/// Soot, and the rust that comes through it where paint has burnt away.
fn char_colour(at: Vec3) -> [f32; 4] {
    let wave = (at.x * 4.3 + (at.z * 3.1).sin() * 1.7).sin() * (at.y * 5.1 + at.z * 2.3).cos();
    let fleck = (at.x * 23.0 + at.y * 17.0).sin() * (at.z * 19.0 - at.y * 11.0).sin();
    let rust = ((wave + 0.45 * fleck) * 0.9 + 0.1).clamp(0.0, 1.0);
    let colour = Vec3::new(0.030, 0.026, 0.023).lerp(Vec3::new(0.150, 0.066, 0.034), rust * 0.8);
    colour.extend(1.0).to_array()
}

/// Copies a mesh with its paint burnt off.
fn char_mesh(mesh: &Mesh) -> Option<Mesh> {
    let positions = mesh.attribute(Mesh::ATTRIBUTE_POSITION)?.as_float3()?;
    let colours: Vec<[f32; 4]> = positions
        .iter()
        .map(|&p| char_colour(Vec3::from_array(p)))
        .collect();
    let mut burnt = mesh.clone();
    burnt.insert_attribute(Mesh::ATTRIBUTE_COLOR, colours);
    Some(burnt)
}

#[allow(clippy::too_many_arguments)]
pub fn setup(
    mut commands: Commands,
    battlefield: Res<Battlefield>,
    root: Single<Entity, With<MapRoot>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut images: ResMut<Assets<Image>>,
    assets: Res<AssetServer>,
    capture_target: Option<Res<CaptureTarget>>,
) {
    let root = *root;
    let world = &battlefield.world;
    let sc = &battlefield.scenario;

    // Ground: the baked albedo and roughness over the terrain mesh.
    let baked = bake::bake(world, battlefield.texture_size);
    // Turf, repeated every few metres over that, for the camera close in.
    let turf = |name: &str| {
        assets
            .load_builder()
            .with_settings(|s: &mut ImageLoaderSettings| s.is_srgb = false)
            .load::<Image>(format!("gltf/textures/ground_{name}.png"))
    };
    let ground = materials.add(StandardMaterial {
        occlusion_texture: Some(turf("colour")),
        occlusion_channel: UvChannel::Uv1,
        normal_map_texture: Some(turf("normal")),
        normal_map_channel: UvChannel::Uv1,
        base_color_texture: Some(images.add(convert::albedo_image(&baked))),
        metallic_roughness_texture: Some(images.add(convert::roughness_image(&baked))),
        perceptual_roughness: 1.0,
        metallic: 0.0,
        reflectance: 0.35,
        ..default()
    });
    let layer_material = |layer: Layer, materials: &mut Assets<StandardMaterial>| match layer {
        Layer::Terrain => ground.clone(),
        Layer::Trunks => materials.add(vertex_colour_material(0.9)),
        Layer::Masonry => materials.add(vertex_colour_material(0.82)),
        Layer::Water => materials.add(StandardMaterial {
            base_color: LinearRgba::rgb(0.022, 0.026, 0.021).into(),
            perceptual_roughness: 0.06,
            reflectance: 0.5,
            ..default()
        }),
    };
    for layer in scenery::build(world) {
        let material = layer_material(layer.layer, &mut materials);
        let to_mesh = match layer.layer {
            Layer::Terrain => convert::terrain_mesh,
            _ => convert::mesh,
        };
        for chunk in layer.chunks.iter().filter(|c| !c.is_empty()) {
            commands.spawn((
                Mesh3d(meshes.add(to_mesh(chunk))),
                MeshMaterial3d(material.clone()),
                ChildOf(root),
            ));
        }
    }

    let leaves = materials.add(vertex_colour_material(0.8));
    for chunk in convert::foliage_chunks(&foliage::foliage(world))
        .iter()
        .filter(|c| !c.is_empty())
    {
        commands.spawn((
            Mesh3d(meshes.add(convert::mesh(chunk))),
            MeshMaterial3d(leaves.clone()),
            // Under the target's 18 degree sun a crown more than a few radii
            // above the ground casts no umbra, only a penumbra too wide to
            // see; PCSS still draws it as a detached blob. The darkening at
            // the foot of hedges and trees comes from SSAO instead.
            NotShadowCaster,
            ChildOf(root),
        ));
    }

    // Vehicles, and the Typhoon diving on its rocket run.
    commands.insert_resource(BurntMaterial(materials.add(StandardMaterial {
        // The charred meshes carry the colour; this pits it.
        base_color_texture: Some(assets.load("gltf/textures/metal_colour.png")),
        perceptual_roughness: 0.95,
        ..default()
    })));
    for d in &sc.deployments {
        let vehicle = Vehicle {
            kind: d.vehicle,
            faction: d.faction,
            condition: d.condition,
        };
        spawn_vehicle(
            &mut commands,
            &assets,
            root,
            world,
            vehicle,
            d.pos,
            d.heading,
        );
    }
    let ty = &sc.tableau.typhoon;
    let rotation = vehicle_rotation(ty.heading, Vec3::Z, -6f32.to_radians(), 8f32.to_radians());
    commands.spawn((
        WorldAssetRoot(assets.load(GltfAssetLabel::Scene(0).from_asset("gltf/typhoon.glb"))),
        Transform::from_translation(ty.pos).with_rotation(rotation),
        TyphoonModel,
        Visibility::Visible,
        ChildOf(root),
    ));

    // Late autumn afternoon behind thin cloud: a low, soft sun from the
    // south-west and a bright overcast sky. The sun is stronger and the sky
    // weaker than the target's (1.4 and 1.6), so the battle reads (FDR-003).
    commands.spawn((
        DirectionalLight {
            color: Color::srgb(1.0, 0.95, 0.86),
            illuminance: 3.2 * blender_to_bevy(),
            shadow_maps_enabled: true,
            // The target's sun is 18 degrees across, which blurs a tree's
            // long evening shadow almost away. PCSS widens the penumbra with
            // distance from the caster; the size is in shadow-map terms, set
            // by eye against the target.
            // Low quality keeps hard-edged filtered shadows: PCSS costs
            // many shadow-map samples per pixel.
            soft_shadow_size: (!battlefield.low).then_some(SOFT_SHADOW_SIZE),
            ..default()
        },
        Transform::default().looking_to(sun_direction(), Vec3::Z),
        cascades(sc.camera.distance, battlefield.low),
        ChildOf(root),
    ));
    // The target's sky is a gradient from (0.30, 0.31, 0.31) at the horizon
    // to (0.36, 0.39, 0.42) at the zenith. Upward-facing ground sees it
    // cosine-weighted, which favours the zenith: this is that average.
    commands.insert_resource(GlobalAmbientLight {
        color: Color::linear_rgb(0.342, 0.366, 0.387),
        brightness: 1.5 * blender_to_bevy(),
        ..default()
    });

    // The scenario camera, with the target's haze as distance fog.
    let rig = Rig::new(sc.camera);
    let mut view = commands.spawn((
        Camera3d::default(),
        render_target(capture_target.as_deref()),
        // Shadow detail is judged from this camera even when it renders
        // off-screen for a capture, where Bevy cannot find it itself.
        bevy::camera::ShadowLodOrigin,
        // The interface draws through this camera, so it appears in
        // off-screen captures too.
        bevy::ui::IsDefaultUiCamera,
        Camera {
            clear_color: ClearColorConfig::Custom(Color::linear_rgb(0.33, 0.35, 0.37)),
            ..default()
        },
        Projection::Perspective(PerspectiveProjection {
            fov: sc.camera.fov_y,
            near: camera::near_plane(sc.camera.distance),
            far: 5000.0,
            ..default()
        }),
        camera::placement(&rig.current, |p| world.height.at(p)),
        rig,
        MapCamera,
        ChildOf(root),
    ));
    if battlefield.low {
        // For a small GPU such as the Raspberry Pi 5's: no post-processing
        // passes, and MSAA, which a tiled GPU resolves cheaply on chip.
        view.insert((Msaa::Sample4, ShadowFilteringMethod::Gaussian));
    } else {
        view.insert((
            // Stronger than natural: the target's glows are widened by the haze
            // scattering their light, which fog cannot do.
            Bloom {
                intensity: 0.22,
                ..Bloom::NATURAL
            },
            // Soft shadows are noisy per frame; temporal filtering with TAA
            // settles them. Both TAA and SSAO need MSAA off.
            Msaa::Off,
            TemporalAntiAliasing::default(),
            ShadowFilteringMethod::Temporal,
            // The darkening along hedge bases and under crowns.
            ScreenSpaceAmbientOcclusion {
                quality_level: ScreenSpaceAmbientOcclusionQualityLevel::High,
                ..default()
            },
        ));
    }
    view.insert((
        Exposure::BLENDER,
        Tonemapping::AgX,
        color_grading(),
        DistanceFog {
            // Fitted to the target, which is this frame without fog blended
            // about 30-40% towards sRGB (118, 122, 118): measured by regressing
            // the target on a fog-free capture, then converted to scene
            // values through the tone-mapping chart. Not derived from the
            // haze box's albedo, which the overcast light scales down. The
            // fitted density, 0.0006, is cut to a third so the battle reads.
            color: Color::linear_rgb(0.15, 0.165, 0.16),
            directional_light_color: Color::NONE,
            falloff: FogFalloff::Exponential { density: 0.0002 },
            ..default()
        },
    ));
}

/// What charring a vehicle's parts needs.
#[derive(SystemParam)]
pub struct Charrer<'w, 's> {
    material: Res<'w, BurntMaterial>,
    charred: ResMut<'w, Charred>,
    meshes: ResMut<'w, Assets<Mesh>>,
    children: Query<'w, 's, &'static Children>,
    // The selection ring is a child of the vehicle too, and is left alone.
    parts: Query<
        'w,
        's,
        (
            &'static mut Mesh3d,
            &'static mut MeshMaterial3d<StandardMaterial>,
        ),
        Without<SelectionRing>,
    >,
}

impl Charrer<'_, '_> {
    /// Chars every mesh in a vehicle whose model has spawned.
    fn char(&mut self, vehicle: Entity) {
        for part in self.children.iter_descendants(vehicle) {
            let Ok((mut mesh, mut material)) = self.parts.get_mut(part) else {
                continue;
            };
            material.0 = self.material.0.clone();
            let id = mesh.0.id();
            if !self.charred.0.contains_key(&id) {
                let Some(burnt) = self.meshes.get(id).and_then(char_mesh) else {
                    continue;
                };
                let burnt = self.meshes.add(burnt);
                // Charring it again must not char the copy.
                self.charred.0.insert(burnt.id(), burnt.clone());
                self.charred.0.insert(id, burnt);
            }
            mesh.0 = self.charred.0[&id].clone();
        }
    }
}

/// Chars a vehicle destroyed in play, whose model has already spawned.
pub fn char_burnt(added: Query<Entity, Added<Burnt>>, mut charrer: Charrer) {
    for vehicle in &added {
        charrer.char(vehicle);
    }
}

/// Chars a burnt vehicle when its model spawns.
fn burn(ready: On<WorldInstanceReady>, mut charrer: Charrer) {
    charrer.char(ready.entity);
}

/// How far the first shadow cascade reaches with the camera this far from its
/// focus, metres. It covers what is in view: near a vehicle, a cascade sized
/// for the whole field would draw its shadow in blocks. In steps, because
/// refitting makes shadow edges crawl.
fn first_cascade(distance: f32) -> f32 {
    let reach = (distance * 1.6).clamp(14.0, FIRST_CASCADE);
    FIRST_CASCADE * 2f32.powf((reach / FIRST_CASCADE).log2().ceil())
}

fn cascades(distance: f32, low: bool) -> CascadeShadowConfig {
    let first = first_cascade(distance);
    CascadeShadowConfigBuilder {
        num_cascades: if low { 2 } else { 4 },
        first_cascade_far_bound: first,
        maximum_distance: (first * if low { 12.0 } else { 40.0 }).clamp(300.0, SHADOW_DISTANCE),
        ..default()
    }
    .build()
}

/// Refits the sun's shadow cascades as the camera moves in and out.
pub fn fit_shadows(
    battlefield: Res<Battlefield>,
    rig: Single<&Rig, With<MapCamera>>,
    mut sun: Single<&mut CascadeShadowConfig, With<DirectionalLight>>,
    mut fitted: Local<f32>,
) {
    let first = first_cascade(rig.current.distance);
    if *fitted != first {
        *fitted = first;
        **sun = cascades(rig.current.distance, battlefield.low);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sun_shines_down_towards_the_north_east() {
        let d = sun_direction();
        assert!(d.x > 0.0 && d.y > 0.0 && d.z < 0.0);
        assert!((d.z + SUN_ELEVATION.sin()).abs() < 1e-6);
        assert!((d.length() - 1.0).abs() < 1e-6);
    }

    #[test]
    fn vehicles_face_their_heading_and_stand_up() {
        // glTF forward is +Z and up is +Y.
        let r = vehicle_rotation(0.0, Vec3::Z, 0.0, 0.0);
        assert!(
            (r * Vec3::Z - Vec3::X).length() < 1e-5,
            "heading 0 should face east"
        );
        assert!(
            (r * Vec3::Y - Vec3::Z).length() < 1e-5,
            "model up should be map up"
        );
        let north = vehicle_rotation(FRAC_PI_2, Vec3::Z, 0.0, 0.0);
        assert!(
            (north * Vec3::Z - Vec3::Y).length() < 1e-5,
            "heading 90 degrees should face north"
        );
    }

    #[test]
    fn shadows_sharpen_close_in_and_reach_across_the_field_from_afar() {
        assert_eq!(first_cascade(1400.0), FIRST_CASCADE);
        assert!(first_cascade(7.0) < 20.0);
        // Every distance is covered by a cascade a little longer than it.
        for d in [7.0, 20.0, 60.0, 200.0] {
            assert!(first_cascade(d) >= d * 1.6 - 1e-3 && first_cascade(d) <= d * 3.3);
        }
    }

    #[test]
    fn charring_darkens_a_mesh_and_leaves_the_original() {
        let painted = Mesh::from(Cuboid::default())
            .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, vec![[0.8, 0.7, 0.4, 1.0]; 24]);
        let burnt = char_mesh(&painted).unwrap();
        let brightest = |m: &Mesh| match m.attribute(Mesh::ATTRIBUTE_COLOR) {
            Some(bevy::mesh::VertexAttributeValues::Float32x4(c)) => {
                c.iter().map(|c| c[0].max(c[1])).fold(0.0, f32::max)
            }
            other => panic!("no colours: {other:?}"),
        };
        assert!(brightest(&burnt) < 0.2);
        assert_eq!(brightest(&painted), 0.8);
    }

    #[test]
    fn vehicles_tilt_with_the_ground() {
        let slope = Vec3::new(0.3, 0.0, 1.0).normalize();
        let r = vehicle_rotation(1.0, slope, 0.0, 0.0);
        assert!((r * Vec3::Y - slope).length() < 1e-5);
    }
}
