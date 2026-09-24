//! Tab shows where every vehicle is: a marker above each, in its side's
//! colour, drawn over everything and the same size on screen at any range.
//! The Typhoon, when over the battlefield, gets a hollow ring.
//! The haze and the scale of the map make the vehicles themselves hard to
//! pick out.

use super::MapCamera;
use super::fog::Concealed;
use super::scene::TyphoonModel;
use super::units::Vehicle;
use crate::worldgen::scenario::{Condition, Faction};
use bevy::prelude::*;
use bevy::window::PrimaryWindow;

/// Gizmos drawn on top of the scene.
#[derive(Default, Reflect, GizmoConfigGroup)]
struct Spotting;

/// Whether the markers are showing.
#[derive(Resource, Default)]
struct Showing(bool);

/// Marker proportions, in pixels on screen.
const STEM: f32 = 38.0;
const HEAD: f32 = 10.0;

pub fn plugin(app: &mut App) {
    app.init_gizmo_group::<Spotting>()
        .init_resource::<Showing>()
        .add_systems(Startup, setup)
        .add_systems(Update, (toggle, draw).chain());
}

fn setup(mut store: ResMut<GizmoConfigStore>) {
    let (config, _) = store.config_mut::<Spotting>();
    config.depth_bias = -1.0;
    config.line.width = 5.0;
}

fn toggle(keys: Res<ButtonInput<KeyCode>>, mut showing: ResMut<Showing>) {
    if keys.just_pressed(KeyCode::Tab) {
        showing.0 = !showing.0;
    }
}

/// The marker colour for a vehicle.
pub fn colour(v: &Vehicle) -> Color {
    match (v.condition, v.faction) {
        (Condition::Active, Faction::British) => Color::srgb(0.35, 0.75, 1.0),
        (Condition::Active, Faction::German) => Color::srgb(1.0, 0.35, 0.25),
        _ => Color::srgb(0.55, 0.55, 0.55),
    }
}

/// Metres per screen pixel at `distance` from a perspective camera with
/// vertical field of view `fov_y`, in a window `height` pixels tall.
pub fn metres_per_pixel(distance: f32, fov_y: f32, height: f32) -> f32 {
    2.0 * distance * (fov_y / 2.0).tan() / height.max(1.0)
}

fn draw(
    showing: Res<Showing>,
    mut gizmos: Gizmos<Spotting>,
    window: Single<&Window, With<PrimaryWindow>>,
    camera: Single<(&GlobalTransform, &Projection), With<MapCamera>>,
    vehicles: Query<(&Vehicle, &GlobalTransform), Without<Concealed>>,
    aircraft: Query<(&GlobalTransform, &Visibility), With<TyphoonModel>>,
) {
    if !showing.0 {
        return;
    }
    let (eye, projection) = *camera;
    let Projection::Perspective(perspective) = projection else {
        return;
    };
    let facing = eye.compute_transform().rotation;
    for (vehicle, at) in &vehicles {
        let base = at.translation();
        let scale = metres_per_pixel(
            base.distance(eye.translation()),
            perspective.fov,
            window.height(),
        );
        let top = base + Vec3::Y * STEM * scale;
        let colour = colour(vehicle);
        gizmos.line(base, top, colour);
        // Concentric rings fill the head in, so it reads as a solid dot.
        let head = Isometry3d::new(top + Vec3::Y * HEAD * scale, facing);
        for k in 1..=4 {
            gizmos.circle(head, HEAD * scale * k as f32 / 4.0, colour);
        }
    }
    // Aircraft: a hollow ring, no stem, so they read apart from the ground.
    for (at, visibility) in &aircraft {
        if *visibility == Visibility::Hidden {
            continue;
        }
        let centre = at.translation();
        let scale = metres_per_pixel(
            centre.distance(eye.translation()),
            perspective.fov,
            window.height(),
        );
        let ring = Isometry3d::new(centre, facing);
        let british = Color::srgb(0.35, 0.75, 1.0);
        gizmos.circle(ring, HEAD * 1.4 * scale, british);
        gizmos.circle(ring, HEAD * 1.1 * scale, british);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::worldgen::scenario::VehicleType;

    #[test]
    fn a_pixel_covers_more_ground_further_away() {
        let near = metres_per_pixel(100.0, 0.5, 900.0);
        let far = metres_per_pixel(1000.0, 0.5, 900.0);
        assert!((far / near - 10.0).abs() < 1e-4);
        // The whole frame height at 900 px.
        assert!((near * 900.0 - 2.0 * 100.0 * 0.25f32.tan()).abs() < 1e-3);
    }

    #[test]
    fn sides_and_wrecks_are_told_apart_by_colour() {
        let v = |faction, condition| Vehicle {
            kind: VehicleType::Firefly,
            faction,
            condition,
        };
        let british = colour(&v(Faction::British, Condition::Active));
        let german = colour(&v(Faction::German, Condition::Active));
        let wreck = colour(&v(Faction::German, Condition::Wreck));
        assert_ne!(british, german);
        assert_ne!(german, wreck);
        assert_eq!(wreck, colour(&v(Faction::British, Condition::Burning)));
    }
}
