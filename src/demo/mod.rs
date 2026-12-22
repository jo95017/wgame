//! The live battlefield demo in Bevy.
//!
//! Generates the world in-process from the same seed as `export_world`, so
//! it draws exactly what the Blender target renderer drew.

pub mod air;
pub mod camera;
pub mod capture;
pub mod card;
pub mod clock;
pub mod combat;
pub mod convert;
pub mod effects;
pub mod fog;
pub mod force;
pub mod help;
pub mod minimap;
pub mod news;
pub mod objective;
pub mod orders;
pub mod reinforce;
pub mod roster;
pub mod scene;
pub mod side;
pub mod spotting;
pub mod units;

use crate::worldgen::{
    self, World,
    scenario::{Faction, Scenario},
};
use bevy::asset::AssetEventSystems;
use bevy::prelude::*;
use bevy::window::WindowResolution;
use std::f32::consts::FRAC_PI_2;
use std::path::PathBuf;

/// The target frame's size, pixels.
pub const WIDTH: u32 = 1600;
pub const HEIGHT: u32 = 900;

/// Where `--view` starts the camera. Angles are in degrees, and left out
/// they stay as the scenario has them.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct View {
    pub focus: Vec2,
    pub distance: f32,
    pub pitch: Option<f32>,
    pub yaw: Option<f32>,
}

/// Parses `X,Y,DISTANCE[,PITCH[,YAW]]` (metres and degrees) for `--view`.
fn parse_view(text: &str) -> Result<View, String> {
    let parts: Vec<f32> = text
        .split(',')
        .map(|p| p.trim().parse::<f32>())
        .collect::<Result<_, _>>()
        .map_err(|e| format!("bad view {text:?}: {e}"))?;
    match parts[..] {
        [x, y, distance, ref angles @ ..]
            if x.abs() <= worldgen::HALF
                && y.abs() <= worldgen::HALF
                && distance > 0.0
                && angles.len() <= 2
                && angles.iter().all(|a| a.is_finite()) =>
        {
            Ok(View {
                focus: Vec2::new(x, y),
                distance,
                pitch: angles.first().copied(),
                yaw: angles.get(1).copied(),
            })
        }
        _ => Err(format!(
            "--view wants X,Y,DISTANCE[,PITCH[,YAW]] on the map, not {text:?}"
        )),
    }
}

/// Command-line options.
#[derive(Debug, PartialEq)]
pub struct Options {
    pub seed: u64,
    pub texture_size: usize,
    pub capture: Option<PathBuf>,
    pub frames: u32,
    /// Capture a running battle rather than the target's frozen moment.
    pub live: bool,
    /// Seconds of game time to let pass before capturing.
    pub after: f32,
    /// Game speed relative to real time.
    pub speed: f32,
    /// Keep the camera on the Typhoon's sorties.
    pub follow_air: bool,
    /// Start looking at this map point from this distance, instead of the
    /// scenario's view.
    pub view: Option<View>,
    /// The side to command; asked for at the start when not given.
    pub side: Option<Faction>,
    /// Render for a small GPU such as the Raspberry Pi 5's: hard shadows
    /// over two cascades, MSAA, and no bloom, TAA or ambient occlusion.
    pub low: bool,
}

pub const USAGE: &str = "usage: wgame [--seed N] [--texture SIZE] [--speed X] \
    [--side british|german] [--low] \
    [--capture OUT.png [--frames N] [--live [--after SECONDS] [--follow-air]]] [--view X,Y,DISTANCE[,PITCH[,YAW]]]";

impl Options {
    pub fn parse(args: impl IntoIterator<Item = String>) -> Result<Self, String> {
        let mut o = Options {
            seed: 1944,
            texture_size: 4096,
            capture: None,
            frames: 120,
            live: false,
            after: 0.0,
            speed: 1.0,
            follow_air: false,
            view: None,
            side: None,
            low: false,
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
                "--live" => o.live = true,
                "--low" => o.low = true,
                "--follow-air" => o.follow_air = true,
                "--view" => o.view = Some(parse_view(&value()?)?),
                "--side" => o.side = Some(side::parse(&value()?)?),
                "--after" => o.after = value()?.parse().map_err(|e| format!("bad time: {e}"))?,
                "--speed" => o.speed = value()?.parse().map_err(|e| format!("bad speed: {e}"))?,
                other => return Err(format!("unknown option {other}")),
            }
        }
        if !(256..=16384).contains(&o.texture_size) || !o.texture_size.is_power_of_two() {
            return Err(format!(
                "texture size {} must be a power of two between 256 and 16384",
                o.texture_size
            ));
        }
        if !(clock::MIN_SPEED..=clock::MAX_SPEED).contains(&o.speed) {
            return Err(format!(
                "--speed {} must be between {} and {}",
                o.speed,
                clock::MIN_SPEED,
                clock::MAX_SPEED
            ));
        }
        if !(0.0..=3600.0).contains(&o.after) {
            return Err(format!(
                "--after {} must be between 0 and 3600 seconds",
                o.after
            ));
        }
        if (o.live || o.after > 0.0) && o.capture.is_none() {
            return Err("--live and --after only apply with --capture".to_string());
        }
        if o.follow_air && !o.live {
            return Err("--follow-air needs --live".to_string());
        }
        if o.after > 0.0 && !o.live {
            return Err("--after needs --live: the frozen moment does not change".to_string());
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
    /// Render for a small GPU: see `Options::low`.
    pub low: bool,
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
    let mut scenario = worldgen::scenario::generate(&world, options.seed);
    if let Some(view) = options.view {
        let camera = &mut scenario.camera;
        camera.focus = view.focus;
        camera.distance = view.distance;
        camera.pitch = view.pitch.map_or(camera.pitch, f32::to_radians);
        camera.yaw = view.yaw.map_or(camera.yaw, f32::to_radians);
    }
    // A capture keeps the scenario's view, which the target frame shares.
    let player = options.side.unwrap_or(Faction::British);
    if options.side.is_some() && options.capture.is_none() {
        scenario.camera.yaw = side::view_yaw(player, scenario.camera.yaw);
    }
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
        low: options.low,
    })
    .insert_resource(side::Player(player))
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
            scene::fit_shadows,
            effects::face_camera,
            effects::animate,
        )
            .chain(),
    );
    app.init_resource::<scene::Charred>()
        // Between an image arriving and the renderer taking its copy: later
        // than this and materials keep the unfinished one.
        .add_systems(
            PostUpdate,
            convert::finish_textures.after(AssetEventSystems),
        );
    let speed = options.speed;
    app.add_systems(Startup, move |mut time: ResMut<Time<Virtual>>| {
        time.set_relative_speed(speed)
    });
    let frozen = options.capture.is_some() && !options.live;
    if frozen {
        app.insert_resource(Frozen);
    } else {
        // The battle itself.
        app.add_plugins((
            combat::plugin,
            air::plugin,
            reinforce::plugin,
            news::plugin,
            objective::plugin,
            minimap::plugin,
            fog::plugin,
            force::plugin,
            roster::plugin,
        ))
        .add_systems(Update, scene::char_burnt);
    }
    // Only a person at the controls; a capture shows the scenario's own view
    // and nothing may move it.
    if options.capture.is_none() {
        app.add_systems(Update, camera::steer.before(camera::follow))
            .add_plugins((
                orders::plugin,
                spotting::plugin,
                card::plugin,
                clock::plugin,
                help::plugin,
            ))
            .add_systems(Update, air::toggle_follow);
        if options.side.is_none() {
            app.add_plugins(side::plugin);
        }
    }
    if options.follow_air {
        app.insert_resource(air::FollowAir(true));
    }
    if let Some(path) = options.capture {
        app.insert_resource(capture::Capture {
            path,
            frames: options.frames,
            after: options.after,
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
        assert!(!o.live && o.after == 0.0 && o.speed == 1.0);
        assert_eq!(o.side, None, "asked for at the start");
        assert_eq!(
            parse(&["--side", "german"]).unwrap().side,
            Some(Faction::German)
        );
        assert!(parse(&["--side", "french"]).is_err());
        assert!(!o.low && parse(&["--low"]).unwrap().low);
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
        assert!(parse(&["--speed", "100"]).is_err());
        assert!(parse(&["--view", "1,2"]).is_err());
        assert!(parse(&["--view", "99999,0,100"]).is_err());
        assert_eq!(
            parse(&["--view", "10,-20,150"]).unwrap().view,
            Some(View {
                focus: Vec2::new(10.0, -20.0),
                distance: 150.0,
                pitch: None,
                yaw: None,
            })
        );
        let angled = parse(&["--view", "10,-20,8,12,-90"]).unwrap().view.unwrap();
        assert_eq!((angled.pitch, angled.yaw), (Some(12.0), Some(-90.0)));
        assert!(parse(&["--view", "10,-20,8,12,-90,1"]).is_err());
        assert!(parse(&["--view", "10,-20,8,NaN"]).is_err());
        assert!(parse(&["--live"]).is_err(), "--live without --capture");
        assert!(
            parse(&["--capture", "a.png", "--after", "30"]).is_err(),
            "--after without --live"
        );
    }

    #[test]
    fn a_live_capture_parses() {
        let o = parse(&[
            "--capture",
            "a.png",
            "--live",
            "--after",
            "90",
            "--speed",
            "8",
        ])
        .unwrap();
        assert!(o.live);
        assert_eq!((o.after, o.speed), (90.0, 8.0));
    }
}
