//! Which side the player commands. `--side` picks it on the command line;
//! otherwise the battle opens paused on a screen asking for it: click a
//! side, or press B or G. The other side is left to the computer.

use super::MapCamera;
use super::camera::Rig;
use super::minimap::BlocksPointer;
use super::news::News;
use super::units::side;
use crate::worldgen::scenario::Faction;
use bevy::prelude::*;
use bevy::ui::RelativeCursorPosition;
use std::f32::consts::PI;

/// The side the player commands.
#[derive(Resource, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Player(pub Faction);

impl Player {
    pub fn enemy(self) -> Faction {
        other(self.0)
    }
}

/// The opposing side.
pub fn other(faction: Faction) -> Faction {
    match faction {
        Faction::British => Faction::German,
        Faction::German => Faction::British,
    }
}

/// The opening view's compass direction for a player of `faction`, from
/// the scenario's, which looks from behind the German lines towards the
/// British: a British player looks the other way, from behind their own.
pub fn view_yaw(faction: Faction, scenario_yaw: f32) -> f32 {
    match faction {
        Faction::British => scenario_yaw + PI,
        Faction::German => scenario_yaw,
    }
}

/// Parses `--side`.
pub fn parse(text: &str) -> Result<Faction, String> {
    match text.to_ascii_lowercase().as_str() {
        "british" | "b" => Ok(Faction::British),
        "german" | "g" => Ok(Faction::German),
        _ => Err(format!("--side wants british or german, not {text:?}")),
    }
}

/// Present while the opening screen waits for a choice.
#[derive(Resource)]
pub struct Choosing;

/// The opening screen.
#[derive(Component)]
struct Screen;

/// A button on it, for the side it picks.
#[derive(Component)]
struct Pick(Faction);

/// Shows the opening screen and waits for a side.
pub fn plugin(app: &mut App) {
    app.insert_resource(Choosing)
        .add_systems(Startup, setup)
        .add_systems(Update, choose.run_if(resource_exists::<Choosing>));
}

fn setup(mut commands: Commands) {
    let ink = TextColor(Color::srgb(0.96, 0.94, 0.86));
    let font = |size: f32| TextFont {
        font_size: FontSize::Px(size),
        ..default()
    };
    let button = |faction: Faction, key: &str| {
        (
            Pick(faction),
            Button,
            Node {
                width: px(240.0),
                padding: UiRect::all(px(14.0)),
                justify_content: JustifyContent::Center,
                border_radius: BorderRadius::all(px(6.0)),
                ..default()
            },
            BackgroundColor(Color::srgba(0.25, 0.25, 0.2, 0.95)),
            children![(
                Text::new(format!("{} ({key})", side(faction))),
                font(22.0),
                ink
            )],
        )
    };
    commands.spawn((
        Screen,
        // Covers the map, so no click on it reaches the battle.
        BlocksPointer,
        RelativeCursorPosition::default(),
        Node {
            position_type: PositionType::Absolute,
            width: percent(100.0),
            height: percent(100.0),
            flex_direction: FlexDirection::Column,
            justify_content: JustifyContent::Center,
            align_items: AlignItems::Center,
            row_gap: px(18.0),
            ..default()
        },
        BackgroundColor(Color::srgba(0.0, 0.0, 0.0, 0.55)),
        children![
            (Text::new("Choose your side"), font(30.0), ink),
            (
                Node {
                    column_gap: px(24.0),
                    ..default()
                },
                children![button(Faction::British, "B"), button(Faction::German, "G")],
            ),
            (
                Text::new("The British attack the village the Germans hold"),
                font(16.0),
                ink
            ),
        ],
    ));
}

/// Holds the game paused until a side is picked, then turns the view to
/// look from behind that side.
#[allow(clippy::too_many_arguments)]
fn choose(
    mut commands: Commands,
    keys: Res<ButtonInput<KeyCode>>,
    picks: Query<(&Pick, &Interaction), Changed<Interaction>>,
    screen: Single<Entity, With<Screen>>,
    mut time: ResMut<Time<Virtual>>,
    mut player: ResMut<Player>,
    mut rig: Single<&mut Rig, With<MapCamera>>,
    mut news: MessageWriter<News>,
) {
    time.pause();
    let clicked = picks
        .iter()
        .find(|(_, i)| **i == Interaction::Pressed)
        .map(|(p, _)| p.0);
    let keyed = if keys.just_pressed(KeyCode::KeyB) {
        Some(Faction::British)
    } else if keys.just_pressed(KeyCode::KeyG) {
        Some(Faction::German)
    } else {
        None
    };
    let Some(faction) = clicked.or(keyed) else {
        return;
    };
    player.0 = faction;
    rig.target.yaw = view_yaw(faction, rig.target.yaw);
    rig.current.yaw = view_yaw(faction, rig.current.yaw);
    commands.entity(*screen).despawn();
    commands.remove_resource::<Choosing>();
    time.unpause();
    news.write(News(format!("You command the {}", side(faction))));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sides_parse_and_oppose() {
        assert_eq!(parse("German"), Ok(Faction::German));
        assert_eq!(parse("b"), Ok(Faction::British));
        assert!(parse("french").is_err());
        assert_eq!(Player(Faction::German).enemy(), Faction::British);
        assert_eq!(other(other(Faction::British)), Faction::British);
        assert_eq!(view_yaw(Faction::German, 1.0), 1.0);
        assert!((view_yaw(Faction::British, 1.0) - (1.0 + PI)).abs() < 1e-6);
    }
}
