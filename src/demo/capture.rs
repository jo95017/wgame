//! `--capture`: wait until the scene has fully spawned, time a run of
//! frames, save a screenshot and exit. The dream-loop harness.
//!
//! The camera renders into an off-screen image, not the window, and the
//! screenshot reads that image. macOS stops presenting a window it considers
//! hidden, such as one opened by a background process, and a window
//! screenshot then comes back black.

use bevy::camera::RenderTarget;
use bevy::prelude::*;
use bevy::render::render_resource::TextureFormat;
use bevy::render::view::screenshot::{Screenshot, ScreenshotCaptured};
use bevy::world_serialization::WorldInstanceReady;
use std::path::PathBuf;

/// Longest to wait for the scene to load before giving up, seconds.
const LOAD_DEADLINE: f32 = 60.0;

/// Bevy compiles new pipelines in the background and draws nothing until
/// they are ready, so a capture can come back entirely black. Such a frame is
/// retried after another run of frames, this many times at most.
const BLACK_FRAME_RETRIES: u32 = 5;

#[derive(Resource)]
pub struct Capture {
    pub path: PathBuf,
    /// Frames to time once everything is loaded, before the screenshot.
    pub frames: u32,
    /// Seconds of game time to let pass after loading before timing.
    pub after: f32,
    /// Size of the captured image, pixels.
    pub size: UVec2,
}

/// The off-screen image the camera renders into while capturing.
#[derive(Resource)]
pub struct CaptureTarget(pub Handle<Image>);

/// Where a camera should render: the capture image when capturing,
/// otherwise the window.
pub fn render_target(target: Option<&CaptureTarget>) -> RenderTarget {
    match target {
        Some(t) => RenderTarget::Image(t.0.clone().into()),
        None => RenderTarget::default(),
    }
}

#[derive(Resource, Default)]
struct Progress {
    scenes_ready: usize,
    frame_times: Vec<f32>,
    requested: bool,
    black_frames: u32,
    /// Game time when everything had loaded.
    loaded_at: Option<f32>,
}

/// Needs the `Capture` resource inserted first.
pub fn plugin(app: &mut App) {
    let size = app.world().resource::<Capture>().size;
    let image = Image::new_target_texture(
        size.x,
        size.y,
        TextureFormat::Rgba8Unorm,
        Some(TextureFormat::Rgba8UnormSrgb),
    );
    let handle = app.world_mut().resource_mut::<Assets<Image>>().add(image);
    app.insert_resource(CaptureTarget(handle))
        .init_resource::<Progress>()
        .add_observer(
            |_: On<WorldInstanceReady>, mut progress: ResMut<Progress>| progress.scenes_ready += 1,
        )
        .add_systems(Update, step);
}

#[allow(clippy::too_many_arguments)]
fn step(
    mut commands: Commands,
    capture: Res<Capture>,
    mut progress: ResMut<Progress>,
    time: Res<Time<Real>>,
    game: Res<Time<Virtual>>,
    scenes: Query<(), With<WorldAssetRoot>>,
    target: Res<CaptureTarget>,
    mut exit: MessageWriter<AppExit>,
) {
    if progress.requested {
        return;
    }
    let expected = scenes.iter().count();
    if progress.scenes_ready < expected {
        if time.elapsed_secs() > LOAD_DEADLINE {
            error!(
                "only {} of {expected} scenes loaded after {LOAD_DEADLINE} s; not capturing",
                progress.scenes_ready
            );
            progress.requested = true;
            exit.write(AppExit::error());
        }
        return;
    }
    let loaded_at = *progress.loaded_at.get_or_insert(game.elapsed_secs());
    if game.elapsed_secs() - loaded_at < capture.after {
        return;
    }
    progress.frame_times.push(time.delta_secs() * 1000.0);
    if progress.frame_times.len() < capture.frames as usize {
        return;
    }
    // The first frames after loading include shader compilation; skip them.
    let warm_up = progress.frame_times.len() / 4;
    let mut times = progress.frame_times.split_off(warm_up);
    times.sort_by(f32::total_cmp);
    let mean = times.iter().sum::<f32>() / times.len() as f32;
    let p95 = times[(times.len() * 95 / 100).min(times.len() - 1)];
    info!(
        "frame time over {} frames: mean {mean:.2} ms ({:.0} fps), 95th percentile {p95:.2} ms",
        times.len(),
        1000.0 / mean
    );
    progress.requested = true;
    let path = capture.path.clone();
    commands.spawn(Screenshot::image(target.0.clone())).observe(
        move |shot: On<ScreenshotCaptured>,
              mut exit: MessageWriter<AppExit>,
              mut progress: ResMut<Progress>| {
            let rgb = match shot.image.clone().try_into_dynamic() {
                Ok(img) => img.to_rgb8(),
                Err(e) => {
                    error!("cannot convert the screenshot: {e}");
                    exit.write(AppExit::error());
                    return;
                }
            };
            if rgb.as_raw().iter().all(|&v| v == 0) {
                progress.black_frames += 1;
                if progress.black_frames > BLACK_FRAME_RETRIES {
                    error!("every capture came back black; not saving");
                    exit.write(AppExit::error());
                } else {
                    warn!("black frame, pipelines still compiling; retrying");
                    progress.frame_times.clear();
                    progress.requested = false;
                }
                return;
            }
            let saved = rgb.save(&path).map_err(|e| e.to_string());
            match saved {
                Ok(()) => {
                    info!("saved {}", path.display());
                    exit.write(AppExit::Success);
                }
                Err(e) => {
                    error!("cannot save {}: {e}", path.display());
                    exit.write(AppExit::error());
                }
            }
        },
    );
}
