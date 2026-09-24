//! The news: a few lines at the top of the screen saying what just
//! happened — vehicles destroyed, air strikes, reinforcements — each fading
//! after a few seconds.

use bevy::prelude::*;

/// Something worth telling the player.
#[derive(Message, Clone, Debug)]
pub struct News(pub String);

/// Most lines shown at once; older ones drop off the top.
const MAX_LINES: usize = 4;
/// Seconds a line stays up, the last of them fading.
const LINE_LIFE: f32 = 8.0;
const FADE_TIME: f32 = 1.5;

/// The lines showing, oldest first, each with its age in seconds.
#[derive(Resource, Default)]
pub struct Headlines(pub Vec<(String, f32)>);

impl Headlines {
    /// Adds a line and ages the rest by `dt`, dropping expired and excess
    /// lines.
    pub fn update(&mut self, arrivals: impl IntoIterator<Item = String>, dt: f32) {
        for line in &mut self.0 {
            line.1 += dt;
        }
        self.0.retain(|(_, age)| *age < LINE_LIFE);
        self.0.extend(arrivals.into_iter().map(|s| (s, 0.0)));
        let excess = self.0.len().saturating_sub(MAX_LINES);
        self.0.drain(..excess);
    }
}

/// How opaque a line of `age` seconds is.
pub fn opacity(age: f32) -> f32 {
    ((LINE_LIFE - age) / FADE_TIME).clamp(0.0, 1.0)
}

/// The column the lines are drawn in.
#[derive(Component)]
struct Board;

pub fn plugin(app: &mut App) {
    app.add_message::<News>()
        .init_resource::<Headlines>()
        .add_systems(Startup, setup)
        .add_systems(Update, (show, fade).chain());
}

fn setup(mut commands: Commands) {
    commands.spawn((
        Board,
        Node {
            position_type: PositionType::Absolute,
            top: px(14.0),
            width: percent(100.0),
            flex_direction: FlexDirection::Column,
            align_items: AlignItems::Center,
            row_gap: px(4.0),
            ..default()
        },
    ));
}

fn show(
    mut commands: Commands,
    time: Res<Time<Real>>,
    mut news: MessageReader<News>,
    mut headlines: ResMut<Headlines>,
    board: Single<(Entity, Option<&Children>), With<Board>>,
) {
    let arrivals: Vec<String> = news.read().map(|n| n.0.clone()).collect();
    let before = headlines.0.len();
    headlines.update(arrivals.iter().cloned(), time.delta_secs());
    // Rebuild the lines only when they change; otherwise just fade them.
    let (board, lines) = *board;
    let count = lines.map_or(0, |c| c.len());
    if !arrivals.is_empty() || headlines.0.len() != before || count != headlines.0.len() {
        if let Some(lines) = lines {
            for &line in lines {
                commands.entity(line).despawn();
            }
        }
        for (text, age) in &headlines.0 {
            commands.spawn((
                Node {
                    padding: UiRect::axes(px(10.0), px(3.0)),
                    border_radius: BorderRadius::all(px(4.0)),
                    ..default()
                },
                BackgroundColor(Color::srgba(0.05, 0.05, 0.04, 0.7 * opacity(*age))),
                children![(
                    Text::new(text.clone()),
                    TextFont {
                        font_size: FontSize::Px(17.0),
                        ..default()
                    },
                    TextColor(Color::srgba(0.96, 0.94, 0.86, opacity(*age)))
                )],
                ChildOf(board),
            ));
        }
    }
}

/// Fades each line as it ages.
fn fade(
    headlines: Res<Headlines>,
    board: Single<&Children, With<Board>>,
    mut backs: Query<(&mut BackgroundColor, &Children)>,
    mut texts: Query<&mut TextColor>,
) {
    for (line, (_, age)) in board.iter().zip(&headlines.0) {
        if let Ok((mut back, words)) = backs.get_mut(line) {
            back.0.set_alpha(0.7 * opacity(*age));
            for &w in words {
                if let Ok(mut colour) = texts.get_mut(w) {
                    colour.0.set_alpha(opacity(*age));
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lines_expire_and_the_oldest_drop_off() {
        let mut h = Headlines::default();
        h.update(["a".to_string()], 0.0);
        h.update((0..4).map(|i| i.to_string()), 1.0);
        assert_eq!(
            h.0.iter().map(|l| l.0.as_str()).collect::<Vec<_>>(),
            ["0", "1", "2", "3"]
        );
        h.update([], LINE_LIFE);
        assert!(h.0.is_empty());
    }

    #[test]
    fn a_line_fades_only_at_the_end() {
        assert_eq!(opacity(0.0), 1.0);
        assert_eq!(opacity(LINE_LIFE - FADE_TIME - 0.1), 1.0);
        assert!(opacity(LINE_LIFE - FADE_TIME / 2.0) < 1.0);
        assert_eq!(opacity(LINE_LIFE), 0.0);
    }
}
