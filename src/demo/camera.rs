//! The RTS camera: it orbits a focus point on the map.
//!
//! Controls: WASD or the arrow keys, the screen edge, or right-drag to pan;
//! Q/E or a trackpad twist to turn; R/F to tilt; middle-drag, Option +
//! one-finger swipe (just moving the pointer) or Command + two-finger swipe
//! to turn and tilt; the wheel, a two-finger scroll or a pinch to zoom.
//! Input moves a target pose and the camera eases towards it, so every
//! control feels the same. The camera always stays above the ground.

use super::{Battlefield, MapCamera};
use crate::worldgen::HALF;
use crate::worldgen::scenario::CameraPose;
use bevy::input::gestures::{PinchGesture, RotationGesture};
use bevy::input::mouse::{AccumulatedMouseMotion, AccumulatedMouseScroll, MouseScrollUnit};
use bevy::prelude::*;
use bevy::window::PrimaryWindow;
use std::f32::consts::{PI, TAU};

/// Closest and farthest the camera may be from its focus, metres.
pub const MIN_DISTANCE: f32 = 40.0;
pub const MAX_DISTANCE: f32 = 1400.0;
/// Shallowest and steepest look down, radians.
pub const MIN_PITCH: f32 = 20.0 * PI / 180.0;
pub const MAX_PITCH: f32 = 85.0 * PI / 180.0;
/// Least height of the camera above the ground beneath it, metres.
pub const MIN_CLEARANCE: f32 = 12.0;
/// How far inside the map edge the focus must stay, metres.
const EDGE_MARGIN: f32 = 60.0;

/// Pan speed as a fraction of the camera's distance per second, so a pan
/// crosses the same share of the screen whatever the zoom.
const PAN_RATE: f32 = 0.9;
/// Top speed of the edge pan, slower than the keys so the ramp across the
/// band gives fine control.
const EDGE_PAN_RATE: f32 = 0.35;
/// Turn rate for Q/E, radians per second.
const TURN_RATE: f32 = 1.4;
/// Distance factor per wheel step.
const ZOOM_STEP: f32 = 0.87;
/// Pixels from the window edge that pan the camera. The pan ramps up across
/// the band, so the cursor straying in and out of it does not jerk the view.
const EDGE_BAND: f32 = 48.0;
/// Tilt rate for R/F, radians per second.
const TILT_RATE: f32 = 0.8;
/// Command + two-finger swipe turning and tilting, radians per scroll pixel.
const SWIPE_TURN: f32 = 0.006;
const SWIPE_TILT: f32 = 0.004;
/// Mouse sensitivity for middle-drag turning and tilting, radians per pixel.
const DRAG_TURN: f32 = 0.005;
const DRAG_TILT: f32 = 0.004;
/// How quickly the camera closes on its target pose: the fraction of the
/// gap left after one second.
const EASE_LEFT_AFTER_1S: f32 = 1.0e-4;

/// The camera's target pose, which input moves, and the pose it shows,
/// which eases towards the target.
#[derive(Component, Clone, Copy, Debug)]
pub struct Rig {
    pub target: CameraPose,
    pub current: CameraPose,
}

impl Rig {
    pub fn new(pose: CameraPose) -> Self {
        let pose = clamp(pose);
        Rig {
            target: pose,
            current: pose,
        }
    }
}

/// Map-plane unit vectors: the way the camera faces, and screen right.
pub fn axes(yaw: f32) -> (Vec2, Vec2) {
    let forward = Vec2::new(yaw.cos(), yaw.sin());
    (forward, Vec2::new(forward.y, -forward.x))
}

/// Keeps a pose inside the camera's limits and the focus on the map.
pub fn clamp(mut pose: CameraPose) -> CameraPose {
    pose.distance = pose.distance.clamp(MIN_DISTANCE, MAX_DISTANCE);
    pose.pitch = pose.pitch.clamp(MIN_PITCH, MAX_PITCH);
    pose.yaw = pose.yaw.rem_euclid(TAU);
    let reach = HALF - EDGE_MARGIN;
    pose.focus = pose.focus.clamp(Vec2::splat(-reach), Vec2::splat(reach));
    pose
}

/// Moves the focus by `local` metres, x to screen right and y forward.
pub fn pan(pose: CameraPose, local: Vec2) -> CameraPose {
    let (forward, right) = axes(pose.yaw);
    clamp(CameraPose {
        focus: pose.focus + right * local.x + forward * local.y,
        ..pose
    })
}

/// Zooms by wheel steps; positive steps move in.
pub fn zoom(pose: CameraPose, steps: f32) -> CameraPose {
    clamp(CameraPose {
        distance: pose.distance * ZOOM_STEP.powf(steps),
        ..pose
    })
}

/// Turns by `yaw` and tilts by `pitch`, radians.
pub fn turn(pose: CameraPose, yaw: f32, pitch: f32) -> CameraPose {
    clamp(CameraPose {
        yaw: pose.yaw + yaw,
        pitch: pose.pitch + pitch,
        ..pose
    })
}

/// Moves `current` towards `target` over `dt` seconds, turning the short
/// way round.
pub fn ease(current: CameraPose, target: CameraPose, dt: f32) -> CameraPose {
    let k = 1.0 - EASE_LEFT_AFTER_1S.powf(dt.max(0.0));
    let yaw_gap = (target.yaw - current.yaw + PI).rem_euclid(TAU) - PI;
    CameraPose {
        focus: current.focus.lerp(target.focus, k),
        yaw: (current.yaw + yaw_gap * k).rem_euclid(TAU),
        pitch: current.pitch + (target.pitch - current.pitch) * k,
        // Zoom eases in log space, so it feels the same near and far.
        distance: (current.distance.ln() + (target.distance.ln() - current.distance.ln()) * k)
            .exp(),
        fov_y: target.fov_y,
    }
}

/// Where the camera sits for a pose, looking at the focus on the ground.
/// If that would put it within `MIN_CLEARANCE` of the ground beneath it,
/// it rises to clear it and still looks at the focus.
pub fn placement(pose: &CameraPose, ground: impl Fn(Vec2) -> f32) -> Transform {
    let focus = pose.focus.extend(ground(pose.focus));
    let (flat, _) = axes(pose.yaw);
    let forward = (flat * pose.pitch.cos()).extend(-pose.pitch.sin());
    let mut eye = focus - forward * pose.distance;
    eye.z = eye.z.max(ground(eye.truncate()) + MIN_CLEARANCE);
    Transform::from_translation(eye).looking_at(focus, Vec3::Z)
}

/// How hard the cursor at `at` pans along one axis of a window `size`
/// wide: -1 at the low edge, +1 at the high edge, ramping across the band.
pub fn edge_push(at: f32, size: f32) -> f32 {
    let low = (1.0 - at / EDGE_BAND).clamp(0.0, 1.0);
    let high = (1.0 - (size - at) / EDGE_BAND).clamp(0.0, 1.0);
    // Squared, so most of the band is slow and only the edge itself is fast.
    high * high - low * low
}

/// Reads the keyboard, mouse and trackpad into the rig's target pose.
#[allow(clippy::too_many_arguments)]
pub fn steer(
    keys: Res<ButtonInput<KeyCode>>,
    buttons: Res<ButtonInput<MouseButton>>,
    motion: Res<AccumulatedMouseMotion>,
    scroll: Res<AccumulatedMouseScroll>,
    mut pinches: MessageReader<PinchGesture>,
    mut twists: MessageReader<RotationGesture>,
    window: Single<&Window, With<PrimaryWindow>>,
    // Real time, so the camera still moves while the game is paused.
    time: Res<Time<Real>>,
    mut rig: Single<&mut Rig>,
) {
    let dt = time.delta_secs();
    let mut pose = rig.target;
    let key = |k: KeyCode| keys.pressed(k) as i32 as f32;
    let either = |a: KeyCode, b: KeyCode| key(a).max(key(b));

    let option = keys.pressed(KeyCode::AltLeft) || keys.pressed(KeyCode::AltRight);

    // Keys and the screen edge pan at a rate proportional to the distance.
    let keyed = Vec2::new(
        either(KeyCode::KeyD, KeyCode::ArrowRight) - either(KeyCode::KeyA, KeyCode::ArrowLeft),
        either(KeyCode::KeyW, KeyCode::ArrowUp) - either(KeyCode::KeyS, KeyCode::ArrowDown),
    );
    let mut edge = Vec2::ZERO;
    // Not while Option is held: the pointer is turning the camera then.
    if window.focused
        && !option
        && let Some(cursor) = window.cursor_position()
    {
        let size = window.size();
        // Screen y grows downwards; the top edge pans forward.
        edge = Vec2::new(edge_push(cursor.x, size.x), -edge_push(cursor.y, size.y));
    }
    let velocity =
        keyed.clamp_length_max(1.0) * PAN_RATE + edge.clamp_length_max(1.0) * EDGE_PAN_RATE;
    pose = pan(pose, velocity * pose.distance * dt);

    // Right-drag grabs the ground: it moves with the cursor.
    if buttons.pressed(MouseButton::Right) && motion.delta != Vec2::ZERO {
        let metres_per_pixel =
            2.0 * pose.distance * (pose.fov_y / 2.0).tan() / window.height().max(1.0);
        pose = pan(
            pose,
            Vec2::new(-motion.delta.x, motion.delta.y) * metres_per_pixel,
        );
    }
    // Middle-drag, or on a trackpad Option + one-finger swipe (the pointer
    // moving with no button down), turns and tilts.
    if buttons.pressed(MouseButton::Middle) || option {
        pose = turn(
            pose,
            -motion.delta.x * DRAG_TURN,
            motion.delta.y * DRAG_TILT,
        );
    }

    let turning = key(KeyCode::KeyQ) - key(KeyCode::KeyE);
    let tilting = key(KeyCode::KeyR) - key(KeyCode::KeyF);
    pose = turn(pose, turning * TURN_RATE * dt, tilting * TILT_RATE * dt);
    // A trackpad twist, reported in degrees anticlockwise, turns the map
    // with the fingers as map apps do, so the camera turns the other way.
    let twist: f32 = twists.read().map(|g| g.0).sum();
    pose = turn(pose, -twist.to_radians(), 0.0);

    let scrolled = match scroll.unit {
        MouseScrollUnit::Line => scroll.delta * 40.0,
        MouseScrollUnit::Pixel => scroll.delta,
    };
    let command = keys.pressed(KeyCode::SuperLeft) || keys.pressed(KeyCode::SuperRight);
    // A pinch reports the fractional change in magnification.
    let pinch: f32 = pinches.read().map(|g| (1.0 + g.0).max(0.1).ln()).sum();
    let mut steps = pinch / (1.0 / ZOOM_STEP).ln();
    if command {
        // Command + two-finger swipe: across turns, up and down tilts.
        pose = turn(pose, -scrolled.x * SWIPE_TURN, scrolled.y * SWIPE_TILT);
    } else {
        steps += scrolled.y / 40.0;
    }
    pose = zoom(pose, steps);
    rig.target = pose;
}

/// Eases the camera towards its target and places it.
pub fn follow(
    time: Res<Time<Real>>,
    battlefield: Res<Battlefield>,
    mut camera: Single<(&mut Rig, &mut Transform), With<MapCamera>>,
) {
    let (rig, transform) = &mut *camera;
    rig.current = ease(rig.current, rig.target, time.delta_secs());
    **transform = placement(&rig.current, |p| battlefield.world.height.at(p));
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pose() -> CameraPose {
        CameraPose {
            focus: Vec2::ZERO,
            yaw: 0.0,
            pitch: 0.8,
            distance: 500.0,
            fov_y: 0.5,
        }
    }

    fn flat(_: Vec2) -> f32 {
        10.0
    }

    #[test]
    fn placement_looks_at_the_focus_from_the_pose() {
        let t = placement(&pose(), flat);
        let focus = Vec3::new(0.0, 0.0, 10.0);
        assert!(((t.translation - focus).length() - 500.0).abs() < 1e-3);
        assert!((t.forward().dot((focus - t.translation).normalize()) - 1.0).abs() < 1e-5);
        // Yaw 0 faces east, so the camera sits to the west.
        assert!(t.translation.x < 0.0 && t.translation.y.abs() < 1e-3);
    }

    #[test]
    fn the_camera_never_goes_under_the_ground() {
        let hill = |p: Vec2| if p.x < -50.0 { 400.0 } else { 0.0 };
        let low = CameraPose {
            pitch: MIN_PITCH,
            distance: 300.0,
            ..pose()
        };
        let t = placement(&low, hill);
        assert!(t.translation.z >= 400.0 + MIN_CLEARANCE - 1e-3);
    }

    #[test]
    fn panning_forward_follows_the_yaw() {
        let north = CameraPose {
            yaw: PI / 2.0,
            ..pose()
        };
        let moved = pan(north, Vec2::new(0.0, 100.0));
        assert!((moved.focus - Vec2::new(0.0, 100.0)).length() < 1e-3);
        let right = pan(north, Vec2::new(100.0, 0.0));
        assert!(
            (right.focus - Vec2::new(100.0, 0.0)).length() < 1e-3,
            "facing north, right is east"
        );
    }

    #[test]
    fn limits_hold() {
        let far = zoom(pose(), -100.0);
        assert_eq!(far.distance, MAX_DISTANCE);
        let near = zoom(pose(), 100.0);
        assert_eq!(near.distance, MIN_DISTANCE);
        assert_eq!(turn(pose(), 0.0, 10.0).pitch, MAX_PITCH);
        assert_eq!(turn(pose(), 0.0, -10.0).pitch, MIN_PITCH);
        let off_map = pan(pose(), Vec2::new(0.0, 1.0e6));
        assert_eq!(off_map.focus.x, HALF - EDGE_MARGIN);
    }

    #[test]
    fn easing_turns_the_short_way_and_converges() {
        let from = CameraPose { yaw: 0.1, ..pose() };
        let to = CameraPose {
            yaw: TAU - 0.1,
            ..pose()
        };
        let step = ease(from, to, 0.01);
        assert!(
            step.yaw < 0.1 || step.yaw > TAU - 0.2,
            "turned the long way: {}",
            step.yaw
        );
        let settled = (0..300).fold(from, |p, _| ease(p, to, 1.0 / 60.0));
        assert!((settled.yaw - to.yaw).abs() < 1e-3);
    }

    #[test]
    fn edge_push_ramps_across_the_band_and_is_zero_inside() {
        assert_eq!(edge_push(800.0, 1600.0), 0.0);
        assert_eq!(edge_push(0.0, 1600.0), -1.0);
        assert_eq!(edge_push(1600.0, 1600.0), 1.0);
        let part = edge_push(EDGE_BAND / 2.0, 1600.0);
        assert!(
            part < 0.0 && part > -1.0,
            "half way into the band pushes part way: {part}"
        );
    }
}
