//! Game speed: Space or P pauses, `[` and `]` halve and double the speed.
//! A small label in the top right says when the game is not running at
//! normal speed. The camera and interface run on real time, so the view
//! can still be moved while paused.

use bevy::prelude::*;

/// Slowest and fastest the game may run, relative to real time.
pub const MIN_SPEED: f32 = 0.25;
pub const MAX_SPEED: f32 = 8.0;

#[derive(Component)]
struct Indicator;

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup)
        .add_systems(Update, (control, show).chain());
}

/// The speed after `faster` (true) or slower steps from `speed`, within
/// limits, in powers of two.
pub fn step_speed(speed: f32, faster: bool) -> f32 {
    let next = if faster { speed * 2.0 } else { speed / 2.0 };
    next.clamp(MIN_SPEED, MAX_SPEED)
}

/// What the indicator says, if anything.
pub fn label(paused: bool, speed: f32) -> Option<String> {
    if paused {
        Some("Paused".to_string())
    } else if (speed - 1.0).abs() > 1e-3 {
        Some(if speed >= 1.0 {
            format!("x{speed:.0}")
        } else {
            format!("x{speed}")
        })
    } else {
        None
    }
}

fn setup(mut commands: Commands) {
    commands.spawn((
        Indicator,
        Node {
            position_type: PositionType::Absolute,
            top: px(14.0),
            right: px(16.0),
            padding: UiRect::axes(px(10.0), px(4.0)),
            border_radius: BorderRadius::all(px(4.0)),
            display: Display::None,
            ..default()
        },
        BackgroundColor(Color::srgba(0.05, 0.05, 0.04, 0.75)),
        children![(
            Text::new(""),
            TextFont {
                font_size: FontSize::Px(18.0),
                ..default()
            },
            TextColor(Color::srgb(0.96, 0.94, 0.86))
        )],
    ));
}

fn control(keys: Res<ButtonInput<KeyCode>>, mut time: ResMut<Time<Virtual>>) {
    if keys.just_pressed(KeyCode::Space) || keys.just_pressed(KeyCode::KeyP) {
        if time.is_paused() {
            time.unpause();
        } else {
            time.pause();
        }
    }
    for (key, faster) in [(KeyCode::BracketRight, true), (KeyCode::BracketLeft, false)] {
        if keys.just_pressed(key) {
            let speed = step_speed(time.relative_speed(), faster);
            time.set_relative_speed(speed);
        }
    }
}

fn show(
    time: Res<Time<Virtual>>,
    mut node: Single<(&mut Node, &Children), With<Indicator>>,
    mut texts: Query<&mut Text>,
) {
    let (node, children) = &mut *node;
    match label(time.is_paused(), time.relative_speed()) {
        Some(words) => {
            node.display = Display::Flex;
            if let Some(mut text) = children.first().and_then(|&c| texts.get_mut(c).ok())
                && text.0 != words
            {
                text.0 = words;
            }
        }
        None => node.display = Display::None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn speed_steps_in_powers_of_two_within_limits() {
        assert_eq!(step_speed(1.0, true), 2.0);
        assert_eq!(step_speed(1.0, false), 0.5);
        assert_eq!(step_speed(MAX_SPEED, true), MAX_SPEED);
        assert_eq!(step_speed(MIN_SPEED, false), MIN_SPEED);
    }

    #[test]
    fn the_indicator_shows_only_when_not_at_normal_speed() {
        assert_eq!(label(false, 1.0), None);
        assert_eq!(label(true, 1.0).as_deref(), Some("Paused"));
        assert_eq!(label(false, 4.0).as_deref(), Some("x4"));
        assert_eq!(label(false, 0.25).as_deref(), Some("x0.25"));
    }
}
