//! Renders the tone-mapping chart in `tools/tonemap_chart.json` through the
//! demo camera's display transform, for calibrating it against Blender's.
//!
//!     cargo run --release --example tonemap_chart -- out.png
//!
//! Each patch is an unlit quad of the chart's linear value. Unlit output
//! skips exposure and fog, so each pixel is exactly the display transform
//! of the value.

use bevy::camera::Hdr;
use bevy::camera::ScalingMode;
use bevy::core_pipeline::tonemapping::Tonemapping;
use bevy::prelude::*;
use bevy::window::WindowResolution;
use std::path::PathBuf;
use std::process::ExitCode;
use wgame::demo::capture::{self, Capture, CaptureTarget, render_target};

#[derive(serde::Deserialize, Resource)]
struct Chart {
    cols: usize,
    cell: u32,
    patches: Vec<[f32; 3]>,
}

impl Chart {
    fn rows(&self) -> usize {
        self.patches.len().div_ceil(self.cols)
    }
}

fn setup(
    mut commands: Commands,
    chart: Res<Chart>,
    target: Res<CaptureTarget>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let (cols, rows) = (chart.cols as f32, chart.rows() as f32);
    let quad = meshes.add(Rectangle::new(1.0, 1.0));
    for (i, v) in chart.patches.iter().enumerate() {
        let (x, y) = ((i % chart.cols) as f32, (i / chart.cols) as f32);
        commands.spawn((
            Mesh3d(quad.clone()),
            MeshMaterial3d(materials.add(StandardMaterial {
                base_color: Color::linear_rgb(v[0], v[1], v[2]),
                unlit: true,
                ..default()
            })),
            Transform::from_xyz(x + 0.5, -(y + 0.5), 0.0),
        ));
    }
    commands.spawn((
        Camera3d::default(),
        render_target(Some(&target)),
        Camera {
            clear_color: ClearColorConfig::Custom(Color::BLACK),
            ..default()
        },
        Hdr,
        Msaa::Off,
        Projection::from(OrthographicProjection {
            scaling_mode: ScalingMode::Fixed {
                width: cols,
                height: rows,
            },
            ..OrthographicProjection::default_3d()
        }),
        Tonemapping::AgX,
        wgame::demo::scene::color_grading(),
        Transform::from_xyz(cols / 2.0, -rows / 2.0, 10.0)
            .looking_at(Vec3::new(cols / 2.0, -rows / 2.0, 0.0), Vec3::Y),
    ));
}

fn main() -> ExitCode {
    let Some(out) = std::env::args().nth(1) else {
        eprintln!("usage: tonemap_chart OUT.png");
        return ExitCode::FAILURE;
    };
    let chart: Chart = match std::fs::read_to_string("tools/tonemap_chart.json")
        .map_err(|e| e.to_string())
        .and_then(|s| serde_json::from_str(&s).map_err(|e| e.to_string()))
    {
        Ok(c) => c,
        Err(e) => {
            eprintln!("tonemap_chart: cannot read tools/tonemap_chart.json: {e}");
            return ExitCode::FAILURE;
        }
    };
    let (w, h) = (
        chart.cols as u32 * chart.cell,
        chart.rows() as u32 * chart.cell,
    );
    let exit = App::new()
        .add_plugins(DefaultPlugins.set(WindowPlugin {
            primary_window: Some(Window {
                resolution: WindowResolution::new(w, h).with_scale_factor_override(1.0),
                ..default()
            }),
            ..default()
        }))
        .insert_resource(chart)
        .insert_resource(Capture {
            path: PathBuf::from(out),
            frames: 16,
            after: 0.0,
            size: UVec2::new(w, h),
        })
        .add_plugins(capture::plugin)
        .add_systems(Startup, setup)
        .run();
    if exit.is_success() {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    }
}
