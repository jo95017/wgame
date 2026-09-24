//! The live battlefield demo in Bevy.
//!
//! Generates the world in-process from the same seed as `export_world`, so
//! it draws exactly what the Blender target renderer drew.

pub mod camera;
pub mod capture;
pub mod card;
pub mod combat;
pub mod convert;
pub mod effects;
pub mod orders;
pub mod scene;
pub mod spotting;
pub mod units;

use crate::worldgen::{self, World, scenario::Scenario};
use bevy::prelude::*;
use bevy::window::WindowResolution;
use std::f32::consts::FRAC_PI_2;
use std::path::PathBuf;

/// The target frame's size, pixels.
pub const WIDTH: u32 = 1600;
pub const HEIGHT: u32 = 900;

/// Command-line options.
#[derive(Debug, PartialEq)]
pub struct Options {
    pub seed: u64,
    pub texture_size: usize,
    pub capture: Option<PathBuf>,
    pub frames: u32,
}

pub const USAGE: &str = "usage: wgame [--seed N] [--texture SIZE] [--capture OUT.png [--frames N]]";

impl Options {
    pub fn parse(args: impl IntoIterator<Item = String>) -> Result<Self, String> {
        let mut o = Options {
            seed: 1944,
            texture_size: 4096,
            capture: None,
            frames: 120,
        };
        let mut args = args.into_iter();
        while let Some(flag) = args.next() {
            let mut value = || args.next().ok_or(format!("{flag} needs a value"));
            match flag.as_str() {
                "--seed" => o.seed = value()?.parse().map_err(|e| format!("bad seed: {e}"))?,
                "--texture" => {
                    o.texture_size = value()?
                        .parse()
                        .map_err(|e| format!("bad texture size: {e}"))?
                }
                "--capture" => o.capture = Some(PathBuf::from(value()?)),
                "--frames" => {
                    o.frames = value()?
                        .parse()
                        .map_err(|e| format!("bad frame count: {e}"))?
                }
                other => return Err(format!("unknown option {other}")),
            }
        }
        if !(256..=16384).contains(&o.texture_size) || !o.texture_size.is_power_of_two() {
            return Err(format!(
                "texture size {} must be a power of two between 256 and 16384",
                o.texture_size
            ));
        }
        if o.frames < 8 {
            return Err(format!(
                "--frames {} is too few to time; use at least 8",
                o.frames
            ));
        }
        Ok(o)
    }
}

/// The generated world and its opening scenario.
#[derive(Resource)]
pub struct Battlefield {
    pub world: World,
    pub scenario: Scenario,
    pub texture_size: usize,
}

/// Parent of everything on the map. Its rotation turns map coordinates
/// (z up) into Bevy's (y up), so every child is placed in map coordinates.
#[derive(Component)]
pub struct MapRoot;

/// Present when capturing: the scene holds the target's frozen moment
/// instead of fighting a live battle.
#[derive(Resource)]
pub struct Frozen;

/// The player's view.
#[derive(Component)]
pub struct MapCamera;

fn spawn_root(mut commands: Commands) {
    commands.spawn((
        MapRoot,
        Transform::from_rotation(Quat::from_rotation_x(-FRAC_PI_2)),
        Visibility::default(),
    ));
}

pub fn run(options: Options) -> AppExit {
    let world = worldgen::generate(options.seed);
    let scenario = worldgen::scenario::generate(&world, options.seed);
    let mut app = App::new();
    app.add_plugins(DefaultPlugins.set(WindowPlugin {
        primary_window: Some(Window {
            title: "wgame: Normandy 1944".into(),
            // The target frame's size, in physical pixels on any display.
            resolution: WindowResolution::new(WIDTH, HEIGHT).with_scale_factor_override(1.0),
            ..default()
        }),
        ..default()
    }))
    .insert_resource(Battlefield {
        world,
        scenario,
        texture_size: options.texture_size,
    })
    .add_systems(
        Startup,
        (
            spawn_root,
            effects::load_assets,
            (scene::setup, effects::setup),
        )
            .chain(),
    )
    .add_systems(
        Update,
        (
            units::drive,
            camera::follow,
            effects::face_camera,
            effects::animate,
        )
            .chain(),
    );
    // A capture shows the scenario's own view; nothing may move it.
    if options.capture.is_none() {
        app.add_systems(Update, camera::steer.before(camera::follow))
            .add_plugins((
                orders::plugin,
                spotting::plugin,
                card::plugin,
                combat::plugin,
            ))
            .add_systems(Update, scene::char_burnt);
    }
    if let Some(path) = options.capture {
        app.insert_resource(Frozen)
            .insert_resource(capture::Capture {
                path,
                frames: options.frames,
                size: UVec2::new(WIDTH, HEIGHT),
            })
            .add_plugins(capture::plugin);
    }
    app.run()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(args: &[&str]) -> Result<Options, String> {
        Options::parse(args.iter().map(|s| s.to_string()))
    }

    #[test]
    fn defaults_match_the_exporter() {
        let o = parse(&[]).unwrap();
        assert_eq!(
            (o.seed, o.texture_size, o.capture, o.frames),
            (1944, 4096, None, 120)
        );
    }

    #[test]
    fn capture_options_parse() {
        let o = parse(&["--capture", "out.png", "--frames", "30", "--seed", "7"]).unwrap();
        assert_eq!(o.capture, Some(PathBuf::from("out.png")));
        assert_eq!((o.frames, o.seed), (30, 7));
    }

    #[test]
    fn bad_options_are_errors_not_panics() {
        assert!(parse(&["--seed"]).is_err());
        assert!(parse(&["--seed", "x"]).is_err());
        assert!(parse(&["--texture", "1000"]).is_err());
        assert!(parse(&["--frames", "2"]).is_err());
        assert!(parse(&["--fly"]).is_err());
    }
}
