//! The roster: the player's units, listed at the right under the minimap
//! with how many of their vehicles are still fighting. Clicking a unit, or
//! pressing its number 1-9, selects it; doing it again quickly centres the
//! camera on it. Units that have lost every vehicle are greyed out.

use super::MapCamera;
use super::camera::{Rig, clamp};
use super::force::{MemberOf, Unit};
use super::minimap::BlocksPointer;
use super::orders::Selected;
use super::side::Player;
use super::units::{Motion, Vehicle};
use crate::worldgen::scenario::{CameraPose, Condition, Faction};
use bevy::prelude::*;
use bevy::ui::RelativeCursorPosition;

/// A second press or click within this many seconds centres the camera.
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

/// The list.
#[derive(Component)]
struct List;

/// A row of the list, for the unit it names.
#[derive(Component)]
struct Row(Entity);

/// The unit last picked, and when (real seconds).
#[derive(Resource, Default)]
struct LastPick(Option<(Entity, f32)>);

pub fn plugin(app: &mut App) {
    app.init_resource::<LastPick>()
        .add_systems(Startup, setup)
        .add_systems(Update, (pick, show).chain());
}

/// Whether picking `unit` at `now` is the second of a quick pair.
pub fn double_tap(last: Option<(Entity, f32)>, unit: Entity, now: f32) -> bool {
    last.is_some_and(|(u, at)| u == unit && now - at <= DOUBLE_TAP)
}

/// A unit's row: its key and name, and its live strength.
pub fn row_text(key: usize, name: &str, alive: usize, total: usize) -> (String, String) {
    let key = if key <= 9 {
        key.to_string()
    } else {
        " ".to_string()
    };
    (format!("{key}  {name}"), format!("{alive}/{total}"))
}

fn setup(mut commands: Commands) {
    commands.spawn((
        List,
        BlocksPointer,
        RelativeCursorPosition::default(),
        Node {
            position_type: PositionType::Absolute,
            top: px(272.0),
            right: px(16.0),
            width: px(300.0),
            flex_direction: FlexDirection::Column,
            row_gap: px(3.0),
            ..default()
        },
    ));
}

/// A unit in the roster: the unit, its name, its live vehicles and where
/// they are, and its whole strength.
type Listed = (Entity, String, Vec<(Entity, Vec2)>, usize);

/// A side's units in the order they were formed, each with its live
/// vehicles and its whole strength.
fn listed(
    faction: Faction,
    units: &Query<(Entity, &Unit)>,
    members: &Query<(Entity, &MemberOf, &Vehicle, &Motion)>,
) -> Vec<Listed> {
    let mut list: Vec<(u32, Entity, String)> = units
        .iter()
        .filter(|(_, u)| u.faction == faction)
        .map(|(e, u)| (u.number, e, u.name.clone()))
        .collect();
    list.sort_by_key(|(n, _, _)| *n);
    list.into_iter()
        .map(|(_, e, name)| {
            let all: Vec<_> = members.iter().filter(|(_, m, _, _)| m.0 == e).collect();
            let alive = all
                .iter()
                .filter(|(_, _, v, _)| v.condition == Condition::Active)
                .map(|(ve, _, _, mo)| (*ve, mo.pos))
                .collect();
            (e, name, alive, all.len())
        })
        .collect()
}

/// Selects a unit on a click or its number key, and centres on a quick
/// second go.
#[allow(clippy::too_many_arguments)]
fn pick(
    mut commands: Commands,
    keys: Res<ButtonInput<KeyCode>>,
    buttons: Res<ButtonInput<MouseButton>>,
    time: Res<Time<Real>>,
    mut last: ResMut<LastPick>,
    rows: Query<(&Row, &Interaction)>,
    units: Query<(Entity, &Unit)>,
    members: Query<(Entity, &MemberOf, &Vehicle, &Motion)>,
    selected: Query<Entity, With<Selected>>,
    mut rig: Single<&mut Rig, With<MapCamera>>,
    player: Res<Player>,
) {
    let list = listed(player.0, &units, &members);
    let clicked = if buttons.just_pressed(MouseButton::Left) {
        rows.iter()
            .find(|(_, i)| **i == Interaction::Pressed)
            .map(|(r, _)| r.0)
    } else {
        None
    };
    let keyed = DIGITS
        .iter()
        .position(|&k| keys.just_pressed(k))
        .and_then(|i| list.get(i))
        .map(|u| u.0);
    let Some(unit) = clicked.or(keyed) else {
        return;
    };
    let Some((_, _, alive, _)) = list.iter().find(|u| u.0 == unit) else {
        return;
    };
    if alive.is_empty() {
        return;
    }
    for e in &selected {
        commands.entity(e).remove::<Selected>();
    }
    for &(e, _) in alive {
        commands.entity(e).insert(Selected);
    }
    let now = time.elapsed_secs();
    if double_tap(last.0, unit, now) {
        let centre = alive.iter().map(|(_, p)| *p).sum::<Vec2>() / alive.len() as f32;
        let pose = rig.target;
        rig.target = clamp(CameraPose {
            focus: centre,
            ..pose
        });
    }
    last.0 = Some((unit, now));
}

/// Rebuilds the list when it changes, the selected units picked out.
fn show(
    mut commands: Commands,
    list_node: Single<(Entity, Option<&Children>), With<List>>,
    units: Query<(Entity, &Unit)>,
    members: Query<(Entity, &MemberOf, &Vehicle, &Motion)>,
    selected: Query<(), With<Selected>>,
    player: Res<Player>,
    mut shown: Local<Vec<((String, String), u8)>>,
) {
    // Each row's text and state: 0 plain, 1 selected, 2 destroyed.
    let rows: Vec<(Entity, (String, String), u8)> = listed(player.0, &units, &members)
        .into_iter()
        .enumerate()
        .map(|(i, (e, name, alive, total))| {
            let state = if alive.is_empty() {
                2
            } else if alive.iter().all(|(v, _)| selected.contains(*v)) {
                1
            } else {
                0
            };
            (e, row_text(i + 1, &name, alive.len(), total), state)
        })
        .collect();
    let now: Vec<((String, String), u8)> = rows.iter().map(|(_, t, s)| (t.clone(), *s)).collect();
    if *shown == now {
        return;
    }
    let (list, children) = *list_node;
    if let Some(children) = children {
        for &c in children {
            commands.entity(c).despawn();
        }
    }
    for (unit, text, state) in rows {
        let (back, ink) = match state {
            1 => (
                Color::srgba(0.9, 0.78, 0.35, 0.9),
                Color::srgb(0.08, 0.07, 0.05),
            ),
            2 => (
                Color::srgba(0.05, 0.05, 0.04, 0.5),
                Color::srgba(0.96, 0.94, 0.86, 0.4),
            ),
            _ => (
                Color::srgba(0.05, 0.05, 0.04, 0.75),
                Color::srgb(0.96, 0.94, 0.86),
            ),
        };
        commands.spawn((
            Row(unit),
            Button,
            Node {
                padding: UiRect::axes(px(8.0), px(3.0)),
                justify_content: JustifyContent::SpaceBetween,
                border_radius: BorderRadius::all(px(4.0)),
                ..default()
            },
            BackgroundColor(back),
            children![
                (
                    Text::new(text.0),
                    TextFont {
                        font_size: FontSize::Px(13.0),
                        ..default()
                    },
                    TextColor(ink)
                ),
                (
                    Text::new(text.1),
                    TextFont {
                        font_size: FontSize::Px(13.0),
                        ..default()
                    },
                    TextColor(ink)
                ),
            ],
            ChildOf(list),
        ));
    }
    *shown = now;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_quick_second_pick_of_the_same_unit_is_a_double_tap() {
        let unit = Entity::from_raw_u32(7).unwrap();
        let other = Entity::from_raw_u32(8).unwrap();
        assert!(double_tap(Some((unit, 10.0)), unit, 10.3));
        assert!(!double_tap(Some((unit, 10.0)), unit, 10.6), "too slow");
        assert!(!double_tap(Some((other, 10.0)), unit, 10.1), "another unit");
        assert!(!double_tap(None, unit, 10.0));
    }

    #[test]
    fn a_row_gives_the_key_name_and_strength() {
        assert_eq!(
            row_text(2, "1 Troop, B Squadron", 3, 4),
            ("2  1 Troop, B Squadron".to_string(), "3/4".to_string())
        );
        assert!(
            row_text(12, "Recce Section 1", 1, 2)
                .0
                .starts_with("   Recce")
        );
    }
}
