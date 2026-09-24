//! The minimap: the whole battlefield at the top right, north up, with
//! every vehicle as a dot, the objective ringed and a square for where the
//! camera looks. Clicking it moves the camera there.

use super::camera::{Rig, clamp};
use super::convert;
use super::fog::Concealed;
use super::objective::Village;
use super::spotting::colour;
use super::units::{Motion, Vehicle};
use super::{Battlefield, MapCamera};
use crate::worldgen::HALF;
use crate::worldgen::bake;
use bevy::prelude::*;
use bevy::ui::RelativeCursorPosition;

/// Side of the minimap, interface pixels; of its dots; and of the ground
/// texture baked for it.
const SIZE: f32 = 200.0;
const DOT: f32 = 5.0;
const TEXTURE: usize = 256;
/// Dots made ready, one per vehicle; more than a battle ever has.
const MAX_DOTS: usize = 96;

/// An interface panel that takes the pointer: clicks on it are not orders.
#[derive(Component)]
pub struct BlocksPointer;

#[derive(Component)]
struct Minimap;

#[derive(Component)]
struct Dot(usize);

#[derive(Component)]
struct ViewSquare;

#[derive(Component)]
struct ObjectiveRing;

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup)
        .add_systems(Update, (update, jump));
}

/// Where map point `p` falls on the minimap, pixels from its top left.
pub fn to_minimap(p: Vec2) -> Vec2 {
    Vec2::new((p.x + HALF) / (2.0 * HALF), (HALF - p.y) / (2.0 * HALF)) * SIZE
}

/// The map point under a position on the minimap given relative to its
/// centre, as Bevy reports it: (-0.5, -0.5) top left to (0.5, 0.5) bottom
/// right.
pub fn from_minimap(normalized: Vec2) -> Vec2 {
    Vec2::new(normalized.x, -normalized.y) * 2.0 * HALF
}

fn setup(mut commands: Commands, battlefield: Res<Battlefield>, mut images: ResMut<Assets<Image>>) {
    let ground = images.add(convert::albedo_image(&bake::bake(
        &battlefield.world,
        TEXTURE,
    )));
    let map = commands
        .spawn((
            Minimap,
            BlocksPointer,
            Interaction::default(),
            RelativeCursorPosition::default(),
            ImageNode::new(ground),
            Node {
                position_type: PositionType::Absolute,
                top: px(56.0),
                right: px(16.0),
                width: px(SIZE),
                height: px(SIZE),
                border: UiRect::all(px(2.0)),
                overflow: Overflow::clip(),
                ..default()
            },
            BorderColor::all(Color::srgba(0.05, 0.05, 0.04, 0.9)),
        ))
        .id();
    commands.spawn((
        ObjectiveRing,
        Node {
            position_type: PositionType::Absolute,
            border: UiRect::all(px(1.5)),
            border_radius: BorderRadius::MAX,
            ..default()
        },
        BorderColor::all(Color::srgb(1.0, 0.35, 0.25)),
        ChildOf(map),
    ));
    for k in 0..MAX_DOTS {
        commands.spawn((
            Dot(k),
            Node {
                position_type: PositionType::Absolute,
                width: px(DOT),
                height: px(DOT),
                border_radius: BorderRadius::MAX,
                display: Display::None,
                ..default()
            },
            BackgroundColor(Color::WHITE),
            ChildOf(map),
        ));
    }
    commands.spawn((
        ViewSquare,
        Node {
            position_type: PositionType::Absolute,
            border: UiRect::all(px(1.0)),
            ..default()
        },
        BorderColor::all(Color::srgba(1.0, 1.0, 1.0, 0.8)),
        ChildOf(map),
    ));
}

#[allow(clippy::type_complexity)]
fn update(
    village: Res<Village>,
    vehicles: Query<(&Vehicle, &Motion), Without<Concealed>>,
    rig: Single<&Rig, With<MapCamera>>,
    mut dots: Query<
        (&Dot, &mut Node, &mut BackgroundColor),
        (Without<ViewSquare>, Without<ObjectiveRing>),
    >,
    mut square: Single<&mut Node, (With<ViewSquare>, Without<Dot>, Without<ObjectiveRing>)>,
    mut ring: Single<
        (&mut Node, &mut BorderColor),
        (With<ObjectiveRing>, Without<Dot>, Without<ViewSquare>),
    >,
) {
    let shown: Vec<(Vec2, Color)> = vehicles
        .iter()
        .map(|(v, m)| (to_minimap(m.pos), colour(v)))
        .collect();
    for (dot, mut node, mut fill) in &mut dots {
        match shown.get(dot.0) {
            Some(&(at, c)) => {
                node.display = Display::Flex;
                node.left = px(at.x - DOT / 2.0);
                node.top = px(at.y - DOT / 2.0);
                fill.0 = c;
            }
            None => node.display = Display::None,
        }
    }
    // The camera's footprint, roughly: the ground a frame's height covers.
    let pose = rig.current;
    let across = (2.0 * pose.distance * (pose.fov_y / 2.0).tan() / (2.0 * HALF) * SIZE).max(4.0);
    let at = to_minimap(pose.focus);
    square.left = px(at.x - across / 2.0);
    square.top = px(at.y - across / 2.0);
    square.width = px(across);
    square.height = px(across);

    let (ring_node, ring_colour) = &mut *ring;
    let r = village.zone / (2.0 * HALF) * SIZE;
    let c = to_minimap(village.centre);
    ring_node.left = px(c.x - r);
    ring_node.top = px(c.y - r);
    ring_node.width = px(2.0 * r);
    ring_node.height = px(2.0 * r);
    let red = village.hold == super::objective::Hold::German && !village.taken;
    **ring_colour = BorderColor::all(if red {
        Color::srgb(1.0, 0.35, 0.25)
    } else {
        Color::srgb(1.0, 0.85, 0.35)
    });
}

/// Clicking or dragging on the minimap moves the camera there.
fn jump(
    buttons: Res<ButtonInput<MouseButton>>,
    map: Single<&RelativeCursorPosition, With<Minimap>>,
    mut rig: Single<&mut Rig, With<MapCamera>>,
) {
    if !buttons.pressed(MouseButton::Left) || !map.cursor_over() {
        return;
    }
    if let Some(n) = map.normalized {
        let pose = rig.target;
        rig.target = clamp(crate::worldgen::scenario::CameraPose {
            focus: from_minimap(n),
            ..pose
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn north_is_up_and_the_corners_meet_the_map_edges() {
        assert_eq!(to_minimap(Vec2::new(-HALF, HALF)), Vec2::ZERO);
        assert_eq!(to_minimap(Vec2::new(HALF, -HALF)), Vec2::splat(SIZE));
        assert_eq!(to_minimap(Vec2::ZERO), Vec2::splat(SIZE / 2.0));
    }

    #[test]
    fn a_click_lands_where_the_map_shows() {
        for p in [Vec2::new(300.0, -200.0), Vec2::new(-700.0, 650.0)] {
            let normalized = to_minimap(p) / SIZE - Vec2::splat(0.5);
            assert!((from_minimap(normalized) - p).length() < 1e-3);
        }
    }
}
