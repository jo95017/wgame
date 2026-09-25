//! Control groups: Cmd (or Ctrl) + 1-9 makes the selection a numbered
//! group; 1-9 selects the group again, and a quick second press centres
//! the camera on it. A strip at the bottom lists the groups. Given an
//! order together, a group's vehicles keep to its slowest one's pace.

use super::MapCamera;
use super::camera::{Rig, clamp};
use super::news::News;
use super::orders::Selected;
use super::units::{Motion, Vehicle};
use crate::worldgen::scenario::{CameraPose, Condition, VehicleType};
use bevy::prelude::*;

/// A second press within this many seconds centres the camera.
const DOUBLE_TAP: f32 = 0.4;

const DIGITS: [KeyCode; 9] = [
    KeyCode::Digit1,
    KeyCode::Digit2,
    KeyCode::Digit3,
    KeyCode::Digit4,
    KeyCode::Digit5,
    KeyCode::Digit6,
    KeyCode::Digit7,
    KeyCode::Digit8,
    KeyCode::Digit9,
];

/// The control group a vehicle belongs to, 1-9.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Group(pub u8);

/// The last group key pressed, and when (real seconds).
#[derive(Resource, Default)]
struct LastPress(Option<(u8, f32)>);

#[derive(Component)]
struct Strip;

pub fn plugin(app: &mut App) {
    app.init_resource::<LastPress>()
        .add_systems(Startup, setup)
        .add_systems(Update, (keys, show).chain());
}

/// Whether pressing group `n` at `now` is the second of a quick pair.
pub fn double_tap(last: Option<(u8, f32)>, n: u8, now: f32) -> bool {
    last.is_some_and(|(m, at)| m == n && now - at <= DOUBLE_TAP)
}

/// A group's line in the strip: "1: 2 Firefly, Jeep".
pub fn label(n: u8, kinds: &[VehicleType]) -> String {
    let mut counted: Vec<(VehicleType, usize)> = Vec::new();
    for &k in kinds {
        match counted.iter_mut().find(|(c, _)| *c == k) {
            Some(entry) => entry.1 += 1,
            None => counted.push((k, 1)),
        }
    }
    let members: Vec<String> = counted
        .iter()
        .map(|(k, c)| {
            if *c > 1 {
                format!("{c} {}", k.short_name())
            } else {
                k.short_name().to_string()
            }
        })
        .collect();
    format!("{n}: {}", members.join(", "))
}

fn setup(mut commands: Commands) {
    commands.spawn((
        Strip,
        Node {
            position_type: PositionType::Absolute,
            bottom: px(14.0),
            width: percent(100.0),
            justify_content: JustifyContent::Center,
            column_gap: px(8.0),
            ..default()
        },
    ));
}

#[allow(clippy::too_many_arguments)]
fn keys(
    mut commands: Commands,
    input: Res<ButtonInput<KeyCode>>,
    time: Res<Time<Real>>,
    mut last: ResMut<LastPress>,
    mut news: MessageWriter<News>,
    selected: Query<Entity, With<Selected>>,
    members: Query<(Entity, &Group, &Vehicle, &Motion)>,
    mut rig: Single<&mut Rig, With<MapCamera>>,
) {
    let command = [
        KeyCode::SuperLeft,
        KeyCode::SuperRight,
        KeyCode::ControlLeft,
        KeyCode::ControlRight,
    ]
    .iter()
    .any(|&k| input.pressed(k));
    for (i, &key) in DIGITS.iter().enumerate() {
        if !input.just_pressed(key) {
            continue;
        }
        let n = i as u8 + 1;
        if command {
            // Make the selection group n, taking it out of any other.
            for (e, g, _, _) in &members {
                if g.0 == n && !selected.contains(e) {
                    commands.entity(e).remove::<Group>();
                }
            }
            let chosen: Vec<Entity> = selected.iter().collect();
            for &e in &chosen {
                commands.entity(e).insert(Group(n));
            }
            if !chosen.is_empty() {
                news.write(News(format!("Group {n} formed")));
            }
            continue;
        }
        // Select group n: its live members only.
        for e in &selected {
            commands.entity(e).remove::<Selected>();
        }
        let group: Vec<(Entity, Vec2)> = members
            .iter()
            .filter(|(_, g, v, _)| g.0 == n && v.condition == Condition::Active)
            .map(|(e, _, _, m)| (e, m.pos))
            .collect();
        for &(e, _) in &group {
            commands.entity(e).insert(Selected);
        }
        let now = time.elapsed_secs();
        if double_tap(last.0, n, now) && !group.is_empty() {
            let centre = group.iter().map(|(_, p)| *p).sum::<Vec2>() / group.len() as f32;
            let pose = rig.target;
            rig.target = clamp(CameraPose {
                focus: centre,
                ..pose
            });
        }
        last.0 = Some((n, now));
    }
}

/// Lists the groups along the bottom, those selected picked out.
fn show(
    mut commands: Commands,
    strip: Single<(Entity, Option<&Children>), With<Strip>>,
    members: Query<(&Group, &Vehicle, Has<Selected>)>,
    mut shown: Local<Vec<(String, bool)>>,
) {
    let mut lines: Vec<(String, bool)> = Vec::new();
    for n in 1..=9u8 {
        let kinds: Vec<(VehicleType, bool)> = members
            .iter()
            .filter(|(g, v, _)| g.0 == n && v.condition == Condition::Active)
            .map(|(_, v, s)| (v.kind, s))
            .collect();
        if !kinds.is_empty() {
            let picked = kinds.iter().all(|(_, s)| *s);
            lines.push((
                label(n, &kinds.iter().map(|(k, _)| *k).collect::<Vec<_>>()),
                picked,
            ));
        }
    }
    // Rebuild only when something changed.
    if *shown == lines {
        return;
    }
    let (strip, children) = *strip;
    if let Some(children) = children {
        for &c in children {
            commands.entity(c).despawn();
        }
    }
    for (text, picked) in &lines {
        let (back, ink) = if *picked {
            (
                Color::srgba(0.9, 0.78, 0.35, 0.9),
                Color::srgb(0.08, 0.07, 0.05),
            )
        } else {
            (
                Color::srgba(0.05, 0.05, 0.04, 0.75),
                Color::srgb(0.96, 0.94, 0.86),
            )
        };
        commands.spawn((
            Node {
                padding: UiRect::axes(px(8.0), px(3.0)),
                border_radius: BorderRadius::all(px(4.0)),
                ..default()
            },
            BackgroundColor(back),
            children![(
                Text::new(text.clone()),
                TextFont {
                    font_size: FontSize::Px(15.0),
                    ..default()
                },
                TextColor(ink)
            )],
            ChildOf(strip),
        ));
    }
    *shown = lines;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_quick_second_press_of_the_same_group_is_a_double_tap() {
        assert!(double_tap(Some((2, 10.0)), 2, 10.3));
        assert!(!double_tap(Some((2, 10.0)), 2, 10.6), "too slow");
        assert!(!double_tap(Some((3, 10.0)), 2, 10.1), "another group");
        assert!(!double_tap(None, 2, 10.0));
    }

    #[test]
    fn a_group_label_counts_its_members() {
        use VehicleType::*;
        assert_eq!(label(1, &[Firefly, Jeep, Firefly]), "1: 2 Firefly, Jeep");
        assert_eq!(label(4, &[PanzerIv]), "4: Panzer IV");
    }
}
