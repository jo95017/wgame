//! The controls, on a panel that `?` or F1 shows and hides. A hint at the
//! bottom right says how to open it.

use bevy::prelude::*;

/// Every control, as `(what, how)`.
pub const CONTROLS: &[(&str, &str)] = &[
    ("Pan", "WASD or arrows, window edge, right-drag"),
    (
        "Turn",
        "Q / E, trackpad twist, Command + two-finger swipe, Option + swipe",
    ),
    ("Tilt", "R / F, Command + two-finger swipe, Option + swipe"),
    ("Zoom", "wheel, two-finger scroll, pinch"),
    (
        "Select",
        "click a vehicle for its unit; Shift-click adds or removes one; Escape clears",
    ),
    ("Move", "click the ground; Shift-click adds a waypoint"),
    ("Engage", "with vehicles selected, click an enemy"),
    (
        "Units",
        "click one in the list at the right, or press 1-9; twice centres it",
    ),
    ("Hold fire", "H: silent until the enemy is within 250 m"),
    ("Spot vehicles", "Tab"),
    ("Fog of war", "V"),
    ("Follow the Typhoon", "T"),
    ("Pause", "Space or P"),
    ("Game speed", "[ and ]"),
    ("This help", "? or F1"),
];

#[derive(Component)]
struct Panel;

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup).add_systems(Update, toggle);
}

/// The panel's text: one control to a line.
pub fn text() -> String {
    CONTROLS
        .iter()
        .map(|(what, how)| format!("{what:<20}{how}"))
        .collect::<Vec<_>>()
        .join("\n")
}

fn setup(mut commands: Commands) {
    let font = |size: f32| TextFont {
        font_size: FontSize::Px(size),
        ..default()
    };
    let ink = TextColor(Color::srgb(0.96, 0.94, 0.86));
    commands.spawn((
        Panel,
        Node {
            position_type: PositionType::Absolute,
            left: percent(50.0),
            top: percent(50.0),
            // Centred on the screen whatever its size.
            margin: UiRect {
                left: px(-330.0),
                top: px(-190.0),
                ..default()
            },
            width: px(660.0),
            padding: UiRect::all(px(18.0)),
            flex_direction: FlexDirection::Column,
            row_gap: px(10.0),
            border_radius: BorderRadius::all(px(8.0)),
            display: Display::None,
            ..default()
        },
        BackgroundColor(Color::srgba(0.05, 0.05, 0.04, 0.9)),
        children![
            (Text::new("Controls"), font(22.0), ink),
            (Text::new(text()), font(15.0), ink)
        ],
    ));
    commands.spawn((
        Node {
            position_type: PositionType::Absolute,
            right: px(16.0),
            bottom: px(12.0),
            ..default()
        },
        children![(
            Text::new("? for controls"),
            font(14.0),
            TextColor(Color::srgba(0.96, 0.94, 0.86, 0.6))
        )],
    ));
}

fn toggle(keys: Res<ButtonInput<KeyCode>>, mut panel: Single<&mut Node, With<Panel>>) {
    // `?` is Shift + slash on the keyboards this is played on.
    let shift = keys.pressed(KeyCode::ShiftLeft) || keys.pressed(KeyCode::ShiftRight);
    if keys.just_pressed(KeyCode::F1) || (shift && keys.just_pressed(KeyCode::Slash)) {
        panel.display = if panel.display == Display::None {
            Display::Flex
        } else {
            Display::None
        };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_control_gets_a_line() {
        assert_eq!(text().lines().count(), CONTROLS.len());
        assert!(text().contains("Hold fire"));
    }
}
