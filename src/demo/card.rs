//! The vehicle card: a panel at the bottom left with a picture of the
//! vehicle under the pointer, or failing that of the one vehicle selected,
//! its name, its side and what it is doing.
//!
//! The picture is a frame from the vehicle's sprite atlas: a three-quarter
//! view from the same light rig as the models. When the vehicle shown is
//! under the card, the card moves to the other bottom corner.

use super::MapCamera;
use super::combat::Gun;
use super::force::{MemberOf, Unit};
use super::orders::{Pointer, Selected};
use super::spotting::colour;
use super::units::{Motion, Vehicle, side, status};
use crate::worldgen::scenario::Condition;
use bevy::prelude::*;
use bevy::window::PrimaryWindow;

/// Atlas layout of every vehicle's sprite sheet, and the frame used as its
/// portrait: headings step 22.5 degrees clockwise from facing the viewer,
/// so frame 3 shows the front and one side.
const SHEET_COLUMNS: u32 = 4;
const SHEET_ROWS: u32 = 4;
const SHEET_CELL: u32 = 256;
const PORTRAIT_FRAME: usize = 3;

/// The card's parts, so one system can fill them in.
#[derive(Resource)]
struct Card {
    root: Entity,
    picture: Entity,
    name: Entity,
    side: Entity,
    doing: Entity,
    layout: Handle<TextureAtlasLayout>,
    /// Whether the card is in the bottom right corner rather than the left.
    on_right: bool,
    /// The vehicle the card showed last frame, if it was showing.
    showing: Option<Entity>,
    /// The card's size when last laid out, interface units. A hidden card
    /// measures zero, and waiting a frame to measure it again made it flash
    /// in the wrong corner before moving.
    size: Vec2,
}

/// The card's size before it has first been laid out: a 150 px picture and
/// a column of text, inside 12 px padding.
const CARD_ESTIMATE: Vec2 = Vec2::new(430.0, 175.0);

/// Gap between the card and the window edges, logical pixels.
const CARD_MARGIN: f32 = 16.0;
/// How near the card a vehicle may come before the card moves away.
const CARD_CLEARANCE: f32 = 24.0;

/// Which bottom corner the card belongs in, given where the vehicle it
/// shows is on screen: it moves only when that vehicle is under it, so it
/// does not flit back and forth. Returns whether it goes on the right. The
/// card starts each new vehicle from the left, its home corner.
pub fn card_corner(on_right: bool, vehicle: Vec2, card: Vec2, window: Vec2) -> bool {
    let top = window.y - CARD_MARGIN - card.y - CARD_CLEARANCE;
    let reach = CARD_MARGIN + card.x + CARD_CLEARANCE;
    let under_left = vehicle.x <= reach && vehicle.y >= top;
    let under_right = vehicle.x >= window.x - reach && vehicle.y >= top;
    if on_right { !under_right } else { under_left }
}

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup)
        .add_systems(Update, (match_display_scale, show));
}

/// The window keeps a scale factor of 1 so captures come out at the target's
/// pixel size; on a high-density display that would draw the interface at
/// half size, so the interface is scaled up to the display's own density.
fn match_display_scale(window: Single<&Window, With<PrimaryWindow>>, mut scale: ResMut<UiScale>) {
    let wanted = window.resolution.base_scale_factor();
    if scale.0 != wanted {
        scale.0 = wanted;
    }
}

fn text(size: f32) -> impl Bundle {
    (
        Text::new(""),
        TextFont {
            font_size: FontSize::Px(size),
            ..default()
        },
        TextColor(Color::srgb(0.95, 0.93, 0.86)),
    )
}

fn setup(mut commands: Commands, mut layouts: ResMut<Assets<TextureAtlasLayout>>) {
    let layout = layouts.add(TextureAtlasLayout::from_grid(
        UVec2::splat(SHEET_CELL),
        SHEET_COLUMNS,
        SHEET_ROWS,
        None,
        None,
    ));
    let picture = commands
        .spawn((
            ImageNode {
                texture_atlas: Some(TextureAtlas {
                    layout: layout.clone(),
                    index: PORTRAIT_FRAME,
                }),
                ..default()
            },
            Node {
                width: px(150.0),
                height: px(150.0),
                ..default()
            },
        ))
        .id();
    let name = commands.spawn(text(22.0)).id();
    let side = commands.spawn(text(17.0)).id();
    let doing = commands.spawn(text(17.0)).id();
    let words = commands
        .spawn(Node {
            flex_direction: FlexDirection::Column,
            row_gap: px(6.0),
            ..default()
        })
        .add_children(&[name, side, doing])
        .id();
    let root = commands
        .spawn((
            Node {
                position_type: PositionType::Absolute,
                left: px(CARD_MARGIN),
                bottom: px(CARD_MARGIN),
                padding: UiRect::all(px(12.0)),
                column_gap: px(14.0),
                align_items: AlignItems::Center,
                border_radius: BorderRadius::all(px(8.0)),
                display: Display::None,
                ..default()
            },
            BackgroundColor(Color::srgba(0.06, 0.06, 0.05, 0.85)),
        ))
        .add_children(&[picture, words])
        .id();
    commands.insert_resource(Card {
        root,
        picture,
        name,
        side,
        doing,
        layout,
        on_right: false,
        showing: None,
        size: CARD_ESTIMATE,
    });
}

/// What a vehicle is doing, with its fire orders when it has any.
fn doing(
    vehicle: &Vehicle,
    motion: &Motion,
    gun: Option<&Gun>,
    vehicles: &Query<(&Vehicle, &Motion, Option<&Gun>)>,
) -> String {
    let mut words = status(vehicle, motion);
    if let Some(gun) = gun
        && vehicle.condition == Condition::Active
    {
        if let Some((target, _, _)) = gun.focus.and_then(|f| vehicles.get(f).ok()) {
            words += &format!("\nEngaging the {}", target.kind.name());
        } else if gun.hold {
            words += "\nHolding fire";
        }
    }
    words
}

/// Fills the card in for the vehicle under the pointer, or the one selected.
#[allow(clippy::too_many_arguments)]
fn show(
    mut card: ResMut<Card>,
    pointer: Res<Pointer>,
    window: Single<&Window, With<PrimaryWindow>>,
    camera: Single<(&Camera, &GlobalTransform), With<MapCamera>>,
    // Interface nodes have no GlobalTransform, only UiGlobalTransform, so
    // this must not ask for one or it matches nothing.
    sizes: Query<&ComputedNode>,
    ui_scale: Res<UiScale>,
    spots: Query<&GlobalTransform, With<Vehicle>>,
    assets: Res<AssetServer>,
    vehicles: Query<(&Vehicle, &Motion, Option<&Gun>)>,
    // The unit each vehicle belongs to, for its name.
    units: Query<&Unit>,
    membership: Query<&MemberOf>,
    selected: Query<Entity, With<Selected>>,
    mut nodes: Query<&mut Node>,
    mut images: Query<&mut ImageNode>,
    mut texts: Query<(&mut Text, &mut TextColor)>,
) {
    let only_selected = if selected.iter().count() == 1 {
        selected.iter().next()
    } else {
        None
    };
    let entity = pointer.vehicle.or(only_selected);
    let shown = entity.and_then(|e| vehicles.get(e).ok());
    let Ok(mut root) = nodes.get_mut(card.root) else {
        return;
    };
    let Some((vehicle, motion, gun)) = shown else {
        root.display = Display::None;
        card.showing = None;
        return;
    };
    // A different vehicle, or the card coming back: start from the home
    // corner. Only the same vehicle staying on the card keeps it where it
    // is, so it does not flit to and fro as that vehicle moves.
    if card.showing != entity {
        card.on_right = false;
        card.showing = entity;
    }
    root.display = Display::Flex;

    // Measure in interface units, which the margins are given in: the
    // window's own units are physical pixels (its scale factor is 1), and
    // the interface is scaled up to the display's density.
    let to_ui = 1.0 / ui_scale.0.max(0.1);
    if let Ok(computed) = sizes.get(card.root)
        && computed.size().min_element() > 0.0
    {
        card.size = computed.size() * to_ui;
    }
    let (cam, eye) = *camera;
    let on_screen = entity
        .and_then(|e| spots.get(e).ok())
        .and_then(|at| cam.world_to_viewport(eye, at.translation()).ok());
    if let Some(point) = on_screen {
        card.on_right = card_corner(
            card.on_right,
            point * to_ui,
            card.size,
            window.size() * to_ui,
        );
    }
    (root.left, root.right) = if card.on_right {
        (Val::Auto, px(CARD_MARGIN))
    } else {
        (px(CARD_MARGIN), Val::Auto)
    };

    if let Ok(mut picture) = images.get_mut(card.picture) {
        let sheet: Handle<Image> = assets.load(format!("sprites/{}.png", vehicle.kind.asset()));
        if picture.image != sheet {
            picture.image = sheet;
            picture.texture_atlas = Some(TextureAtlas {
                layout: card.layout.clone(),
                index: PORTRAIT_FRAME,
            });
        }
    }
    let unit = entity
        .and_then(|e| membership.get(e).ok())
        .and_then(|m| units.get(m.0).ok());
    let side = match unit {
        Some(u) => format!("{}, {}", side(vehicle.faction), u.name),
        None => side(vehicle.faction).to_string(),
    };
    for (part, words, tint) in [
        (card.name, vehicle.kind.name().to_string(), None),
        (card.side, side, Some(colour(vehicle))),
        (card.doing, doing(vehicle, motion, gun, &vehicles), None),
    ] {
        if let Ok((mut text, mut text_colour)) = texts.get_mut(part) {
            if text.0 != words {
                text.0 = words;
            }
            if let Some(tint) = tint {
                text_colour.0 = tint;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WINDOW: Vec2 = Vec2::new(1600.0, 900.0);
    const CARD: Vec2 = Vec2::new(420.0, 180.0);

    #[test]
    fn the_card_moves_off_the_vehicle_and_stays_put_otherwise() {
        let bottom_left = Vec2::new(100.0, 850.0);
        let middle = Vec2::new(800.0, 450.0);
        assert!(
            card_corner(false, bottom_left, CARD, WINDOW),
            "moves right off the vehicle"
        );
        assert!(!card_corner(false, middle, CARD, WINDOW), "stays left");
        assert!(
            card_corner(true, bottom_left, CARD, WINDOW),
            "stays right, no flitting back"
        );
        let bottom_right = Vec2::new(1500.0, 850.0);
        assert!(
            !card_corner(true, bottom_right, CARD, WINDOW),
            "moves left off the vehicle"
        );
    }
}
