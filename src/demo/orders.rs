//! Pointing, selecting and ordering vehicles.
//!
//! Clicking a vehicle selects its unit's live vehicles; Shift-click adds or
//! removes one vehicle; Escape clears. Selected vehicles are ringed. With
//! vehicles selected, clicking the ground sends them there, spread in a
//! small formation round the point clicked, and Shift-clicking adds a
//! waypoint after their current orders; routes steer clear of enemy guns
//! that could destroy them, and vehicles sent together keep to the slowest
//! one's pace. Clicking an enemy orders them to engage it; H makes them
//! hold their fire until the enemy is close. A ring briefly marks the point
//! clicked, and each selected vehicle on the move shows its remaining route.
//!
//! Vehicles are picked on screen, as the one nearest the pointer within a
//! few pixels, which keeps small, distant vehicles easy to hit. The ground
//! is picked by marching the pointer's ray over the heightfield: no mesh
//! ray casts against millions of foliage triangles.

use super::combat::{Gun, danger, threatens, weapon};
use super::fog::Concealed;
use super::force::MemberOf;
use super::minimap::BlocksPointer;
use super::news::News;
use super::side::Player;
use super::units::{Motion, Vehicle, pace_for};
use super::{Battlefield, MapCamera, MapRoot};
use crate::worldgen::NAV_CELL;
use crate::worldgen::nav::Mobility;
use crate::worldgen::scenario::{Condition, VehicleType};
use bevy::light::NotShadowCaster;
use bevy::prelude::*;
use bevy::ui::RelativeCursorPosition;
use bevy::window::PrimaryWindow;
use std::f32::consts::FRAC_PI_2;

/// How close to a vehicle the pointer must be to pick it, pixels.
const PICK_RADIUS: f32 = 24.0;
/// Spacing of a formation across and between its rows, metres.
const FORMATION_SPACING: f32 = 14.0;
const FORMATION_ROW: f32 = 16.0;
const FORMATION_WIDTH: usize = 3;

/// What the pointer is over this frame.
#[derive(Resource, Default)]
pub struct Pointer {
    pub vehicle: Option<Entity>,
    /// The map point under the pointer.
    pub ground: Option<Vec3>,
}

/// A vehicle the player has selected.
#[derive(Component)]
pub struct Selected;

/// The ring under a selected vehicle.
#[derive(Component)]
pub struct SelectionRing;

#[derive(Resource)]
struct RingMaterial(Handle<StandardMaterial>);

/// Points recently clicked as destinations, with seconds since each.
#[derive(Resource, Default)]
struct ClickMarks(Vec<(Vec3, f32)>);

/// How long a click mark lasts, seconds.
const MARK_LIFE: f32 = 1.5;
const ROUTE_COLOUR: Color = Color::srgba(1.0, 0.85, 0.35, 0.85);

pub fn plugin(app: &mut App) {
    app.init_resource::<Pointer>()
        .add_systems(Startup, setup)
        .init_resource::<ClickMarks>()
        .add_systems(Update, (point, select_and_order, draw_marks).chain())
        .add_observer(add_ring)
        .add_observer(remove_ring);
}

/// Where a ray from `origin` along `dir` first meets the ground, within
/// `reach` metres: marched in steps, then refined by bisection.
pub fn ray_ground(
    origin: Vec3,
    dir: Vec3,
    ground: impl Fn(Vec2) -> f32,
    reach: f32,
) -> Option<Vec3> {
    let dir = dir.normalize_or_zero();
    if dir == Vec3::ZERO {
        return None;
    }
    let above = |p: Vec3| p.z - ground(p.truncate());
    let step = 2.0;
    let mut t0 = 0.0;
    let mut t = 0.0;
    while t < reach {
        t += step;
        if above(origin + dir * t) <= 0.0 {
            let mut t1 = t;
            for _ in 0..16 {
                let mid = 0.5 * (t0 + t1);
                if above(origin + dir * mid) > 0.0 {
                    t0 = mid;
                } else {
                    t1 = mid;
                }
            }
            return Some(origin + dir * t1);
        }
        t0 = t;
    }
    None
}

/// Destinations for `n` vehicles sent to `goal` while heading along
/// `facing`: rows of up to three abreast, the first row on the goal and
/// later rows behind it, ordered from left to right.
pub fn formation(goal: Vec2, facing: Vec2, n: usize) -> Vec<Vec2> {
    let forward = facing.normalize_or(Vec2::X);
    let right = Vec2::new(forward.y, -forward.x);
    (0..n)
        .map(|k| {
            let (row, col) = (k / FORMATION_WIDTH, k % FORMATION_WIDTH);
            let in_row = (n - row * FORMATION_WIDTH).min(FORMATION_WIDTH);
            let across = (col as f32 - (in_row as f32 - 1.0) / 2.0) * FORMATION_SPACING;
            goal + right * across - forward * row as f32 * FORMATION_ROW
        })
        .collect()
}

fn ring_radius(kind: VehicleType) -> f32 {
    match kind {
        VehicleType::Jeep => 3.2,
        VehicleType::Sdkfz251 | VehicleType::Bedford => 4.4,
        VehicleType::Firefly | VehicleType::PanzerIv => 5.2,
        VehicleType::Typhoon => 8.0,
    }
}

fn setup(mut commands: Commands, mut materials: ResMut<Assets<StandardMaterial>>) {
    commands.insert_resource(RingMaterial(materials.add(StandardMaterial {
        base_color: Color::BLACK,
        emissive: LinearRgba::rgb(1.0, 0.85, 0.35) * 300.0,
        ..default()
    })));
}

/// Works out what is under the pointer.
#[allow(clippy::type_complexity)]
fn point(
    mut pointer: ResMut<Pointer>,
    battlefield: Res<Battlefield>,
    window: Single<&Window, With<PrimaryWindow>>,
    camera: Single<(&Camera, &GlobalTransform), With<MapCamera>>,
    root: Single<&GlobalTransform, With<MapRoot>>,
    // What the fog hides cannot be picked.
    vehicles: Query<(Entity, &GlobalTransform), (With<Vehicle>, Without<Concealed>)>,
) {
    *pointer = Pointer::default();
    let Some(cursor) = window.cursor_position() else {
        return;
    };
    let (camera, eye) = *camera;
    pointer.vehicle = vehicles
        .iter()
        .filter_map(|(e, at)| {
            // Aim a little above the hull's base, at its middle.
            let centre = at.translation() + Vec3::Y * 1.2;
            let on_screen = camera.world_to_viewport(eye, centre).ok()?;
            let d = on_screen.distance(cursor);
            (d <= PICK_RADIUS).then_some((d, e))
        })
        .min_by(|a, b| a.0.total_cmp(&b.0))
        .map(|(_, e)| e);
    if let Ok(ray) = camera.viewport_to_world(eye, cursor) {
        let to_map = root.affine().inverse();
        let origin = to_map.transform_point3(ray.origin);
        let dir = to_map.transform_vector3(*ray.direction);
        pointer.ground = ray_ground(origin, dir, |p| battlefield.world.height.at(p), 5000.0);
    }
}

/// Clicks select vehicles or send the selection to the ground clicked.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn select_and_order(
    mut commands: Commands,
    pointer: Res<Pointer>,
    buttons: Res<ButtonInput<MouseButton>>,
    keys: Res<ButtonInput<KeyCode>>,
    battlefield: Res<Battlefield>,
    selected: Query<Entity, With<Selected>>,
    // Every vehicle, to read; and the selected ones, to give orders to.
    mut vehicles: ParamSet<(
        Query<(Entity, &Vehicle, &Motion)>,
        Query<(&Vehicle, &mut Motion), With<Selected>>,
    )>,
    mut guns: Query<&mut Gun, With<Selected>>,
    mut marks: ResMut<ClickMarks>,
    mut news: MessageWriter<News>,
    panels: Query<&RelativeCursorPosition, With<BlocksPointer>>,
    units: Query<&MemberOf>,
    player: Res<Player>,
) {
    if keys.just_pressed(KeyCode::Escape) {
        for e in &selected {
            commands.entity(e).remove::<Selected>();
        }
    }
    // H: the selection holds its fire, or opens fire again.
    if keys.just_pressed(KeyCode::KeyH) && !guns.is_empty() {
        let hold = guns.iter().any(|g| !g.hold);
        for mut gun in &mut guns {
            gun.hold = hold;
        }
        let words = if hold {
            "Holding fire until the enemy is close (H to open fire)"
        } else {
            "Firing at will"
        };
        news.write(News(words.to_string()));
    }
    // Option + pointer movement turns the camera; no clicks then.
    let option = keys.pressed(KeyCode::AltLeft) || keys.pressed(KeyCode::AltRight);
    // Nor clicks on an interface panel such as the minimap.
    let on_panel = panels.iter().any(|p| p.cursor_over());
    if !buttons.just_pressed(MouseButton::Left) || option || on_panel {
        return;
    }
    let shift = keys.pressed(KeyCode::ShiftLeft) || keys.pressed(KeyCode::ShiftRight);

    let everyone: Vec<(Entity, Vehicle, Vec2)> = vehicles
        .p0()
        .iter()
        .map(|(e, v, m)| (e, *v, m.pos))
        .collect();
    if let Some(hit) = pointer.vehicle
        && let Some(&(_, clicked, _)) = everyone.iter().find(|(e, _, _)| *e == hit)
    {
        // Clicking an enemy of the whole selection orders it engaged.
        let sides: Vec<_> = everyone
            .iter()
            .filter(|(e, _, _)| selected.contains(*e))
            .map(|(_, v, _)| v.faction)
            .collect();
        let hostile = !sides.is_empty() && sides.iter().all(|&f| f != clicked.faction);
        if hostile && !shift && clicked.condition == Condition::Active && !guns.is_empty() {
            for mut gun in &mut guns {
                gun.focus = Some(hit);
            }
            news.write(News(format!("Engaging the {}", clicked.kind.name())));
            return;
        }
        // Only the player's own vehicles take orders.
        if clicked.faction != player.0 {
            return;
        }
        if shift {
            if selected.contains(hit) {
                commands.entity(hit).remove::<Selected>();
            } else {
                commands.entity(hit).insert(Selected);
            }
        } else {
            // A click takes the vehicle's whole unit, its live vehicles.
            let unit = units.get(hit).ok().map(|m| m.0);
            let chosen: Vec<Entity> = match unit {
                Some(u) if clicked.condition == Condition::Active => everyone
                    .iter()
                    .filter(|(e, v, _)| {
                        v.condition == Condition::Active && units.get(*e).is_ok_and(|m| m.0 == u)
                    })
                    .map(|(e, _, _)| *e)
                    .collect(),
                _ => vec![hit],
            };
            for e in selected.iter().filter(|e| !chosen.contains(e)) {
                commands.entity(e).remove::<Selected>();
            }
            for &e in &chosen {
                commands.entity(e).insert(Selected);
            }
        }
        return;
    }

    let Some(goal) = pointer.ground.map(|g| g.truncate()) else {
        return;
    };
    let mut movers = vehicles.p1();
    let mut group: Vec<_> = movers.iter_mut().filter(|(v, _)| v.can_move()).collect();
    if group.is_empty() {
        return;
    }
    if let Some(clicked) = pointer.ground {
        marks.0.push((clicked, 0.0));
    }
    // Shift-clicking the ground queues a leg after the current orders.
    let queue = shift;
    let from = |m: &Motion| if queue { m.orders_end() } else { m.pos };
    let centroid = group.iter().map(|(_, m)| from(m)).sum::<Vec2>() / group.len() as f32;
    let facing = goal - centroid;
    let right = Vec2::new(facing.y, -facing.x);
    // Left-most vehicle to left-most slot, so routes do not cross.
    group.sort_by(|a, b| {
        (from(&a.1) - centroid)
            .dot(right)
            .total_cmp(&(from(&b.1) - centroid).dot(right))
    });
    let slots = formation(goal, facing, group.len());
    let kinds: Vec<VehicleType> = group.iter().map(|(v, _)| v.kind).collect();
    let pace = pace_for(&kinds);
    let world = &battlefield.world;
    // One route for the whole group: fit for its least mobile vehicle, and
    // clear of the enemy guns that could destroy any of them.
    let mobility = least_mobile(&kinds);
    let faction = group[0].0.faction;
    let threats: Vec<(Vec2, f32)> = everyone
        .iter()
        .filter(|(_, v, _)| {
            v.faction != faction
                && v.condition == Condition::Active
                && kinds.iter().any(|&k| threatens(v.kind, k))
        })
        .filter_map(|(_, v, p)| weapon(v.kind).map(|w| (*p, w.range)))
        .collect();
    let route = |a: Vec2, b: Vec2| {
        world
            .nav
            .find_path(a, b, mobility, &|p| danger(p, &threats))
    };
    let starts: Vec<Vec2> = group.iter().map(|(_, m)| from(m)).collect();
    let paths = plan_column(&starts, &slots, goal, route);
    for (((vehicle, motion), path), start) in group.iter_mut().zip(paths).zip(starts) {
        match path {
            Some(mut path) => {
                // The first waypoint is the cell the leg starts in.
                if path.len() > 1 && path[0].distance(start) < NAV_CELL * 1.5 {
                    path.remove(0);
                }
                motion.order(path, queue);
                motion.pace = pace;
            }
            None => warn!("no route for {:?} to {goal}", vehicle.kind),
        }
    }
}

/// The mobility a group can all manage: wheels if any vehicle has them,
/// then half-tracks, else tracks.
pub fn least_mobile(kinds: &[VehicleType]) -> Mobility {
    let all: Vec<Mobility> = kinds.iter().map(|k| k.mobility()).collect();
    if all.contains(&Mobility::Wheeled) {
        Mobility::Wheeled
    } else if all.contains(&Mobility::HalfTracked) {
        Mobility::HalfTracked
    } else {
        Mobility::Tracked
    }
}

/// Paths for a group sent to `goal` together: in column along one route.
/// The vehicle furthest forward leads along the route to the goal; the
/// rest make their way to its start, follow it, and at its end each turns
/// off to its own slot, the leader to the first. A single vehicle, or a
/// group with no route, goes straight to its slot. `route(a, b)` finds a
/// way from `a` to `b`.
pub fn plan_column(
    starts: &[Vec2],
    slots: &[Vec2],
    goal: Vec2,
    route: impl Fn(Vec2, Vec2) -> Option<Vec<Vec2>>,
) -> Vec<Option<Vec<Vec2>>> {
    let alone = || {
        starts
            .iter()
            .zip(slots)
            .map(|(&s, &slot)| route(s, slot))
            .collect()
    };
    if starts.len() < 2 {
        return alone();
    }
    let centre = starts.iter().sum::<Vec2>() / starts.len() as f32;
    let ahead = (goal - centre).normalize_or(Vec2::X);
    let leader = (0..starts.len())
        .max_by(|&a, &b| {
            (starts[a] - centre)
                .dot(ahead)
                .total_cmp(&(starts[b] - centre).dot(ahead))
        })
        .unwrap_or(0);
    let Some(trunk) = route(starts[leader], goal).filter(|t| t.len() >= 2) else {
        return alone();
    };
    let joint = trunk[0];
    let fork = trunk[trunk.len() - 2];
    // Slots in the order vehicles reach the column: the leader first, then
    // whoever is nearest where it starts.
    let mut order: Vec<usize> = (0..starts.len()).collect();
    order.sort_by(|&a, &b| {
        let key = |i: usize| {
            if i == leader {
                -1.0
            } else {
                starts[i].distance(joint)
            }
        };
        key(a).total_cmp(&key(b))
    });
    let mut paths = vec![None; starts.len()];
    for (rank, &i) in order.iter().enumerate() {
        let slot = slots[rank];
        let mut path = if i == leader {
            vec![starts[i]]
        } else {
            route(starts[i], joint).unwrap_or_else(|| vec![starts[i], joint])
        };
        path.extend_from_slice(&trunk[1..trunk.len() - 1]);
        match route(fork, slot) {
            Some(branch) => path.extend(branch.into_iter().skip(1)),
            None => path.push(slot),
        }
        paths[i] = Some(path);
    }
    paths
}

/// Samples the ground along a route every few metres, just above it, so the
/// line drawn along it follows the lie of the land.
pub fn route_line(start: Vec2, path: &[Vec2], ground: impl Fn(Vec2) -> f32) -> Vec<Vec3> {
    const SPACING: f32 = 6.0;
    const LIFT: f32 = 1.0;
    let mut out = vec![start.extend(ground(start) + LIFT)];
    let mut from = start;
    for &to in path {
        let pieces = (from.distance(to) / SPACING).ceil().max(1.0) as usize;
        for k in 1..=pieces {
            let p = from.lerp(to, k as f32 / pieces as f32);
            out.push(p.extend(ground(p) + LIFT));
        }
        from = to;
    }
    out
}

/// Draws the fading rings where destinations were clicked, and the routes
/// and destinations of the selected vehicles.
fn draw_marks(
    mut gizmos: Gizmos,
    time: Res<Time>,
    battlefield: Res<Battlefield>,
    root: Single<&GlobalTransform, With<MapRoot>>,
    mut marks: ResMut<ClickMarks>,
    routes: Query<&Motion, With<Selected>>,
) {
    let to_world = root.affine();
    let flat = root.compute_transform().rotation;
    let ground = |p: Vec2| battlefield.world.height.at(p);
    let ring = |gizmos: &mut Gizmos, at: Vec3, radius: f32, colour: Color| {
        let centre = to_world.transform_point3(at + Vec3::Z * 0.6);
        gizmos
            .circle(Isometry3d::new(centre, flat), radius, colour)
            .resolution(48);
    };

    for (at, age) in &mut marks.0 {
        *age += time.delta_secs();
        let t = (*age / MARK_LIFE).min(1.0);
        ring(
            &mut gizmos,
            *at,
            2.0 + 8.0 * t,
            ROUTE_COLOUR.with_alpha(1.0 - t),
        );
    }
    marks.0.retain(|(_, age)| *age < MARK_LIFE);

    for motion in &routes {
        let Some(&end) = motion.path.last() else {
            continue;
        };
        let line = route_line(motion.pos, &motion.path, ground);
        gizmos.linestrip(
            line.into_iter().map(|p| to_world.transform_point3(p)),
            ROUTE_COLOUR,
        );
        // A small ring at each waypoint, a double ring at the destination.
        for &leg in motion.legs.iter().filter(|&&leg| leg != end) {
            ring(&mut gizmos, leg.extend(ground(leg)), 1.6, ROUTE_COLOUR);
        }
        let at = end.extend(ground(end));
        ring(&mut gizmos, at, 2.5, ROUTE_COLOUR);
        ring(&mut gizmos, at, 1.2, ROUTE_COLOUR);
    }
}

fn add_ring(
    add: On<Add, Selected>,
    mut commands: Commands,
    vehicles: Query<&Vehicle>,
    material: Res<RingMaterial>,
    mut meshes: ResMut<Assets<Mesh>>,
) {
    let Ok(v) = vehicles.get(add.entity) else {
        return;
    };
    let r = ring_radius(v.kind);
    commands.spawn((
        SelectionRing,
        Mesh3d(meshes.add(Annulus::new(r - 0.35, r))),
        MeshMaterial3d(material.0.clone()),
        // The vehicle's own frame is glTF's, +Y up: lay the ring flat on
        // the ground just above it.
        Transform::from_xyz(0.0, 0.25, 0.0).with_rotation(Quat::from_rotation_x(-FRAC_PI_2)),
        NotShadowCaster,
        ChildOf(add.entity),
    ));
}

fn remove_ring(
    remove: On<Remove, Selected>,
    mut commands: Commands,
    children: Query<&Children>,
    rings: Query<(), With<SelectionRing>>,
) {
    for child in children.iter_descendants(remove.entity) {
        if rings.contains(child) {
            commands.entity(child).despawn();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_ray_meets_the_ground_where_it_crosses() {
        let hill = |p: Vec2| if p.x > 50.0 { 20.0 } else { 0.0 };
        let hit = ray_ground(
            Vec3::new(0.0, 0.0, 100.0),
            Vec3::new(1.0, 0.0, -1.0),
            hill,
            1000.0,
        )
        .unwrap();
        assert!(
            (hit.z - 20.0).abs() < 0.1 && (hit.x - 80.0).abs() < 0.1,
            "hit at {hit:?}"
        );
        assert!(
            ray_ground(Vec3::new(0.0, 0.0, 100.0), Vec3::Z, hill, 1000.0).is_none(),
            "looking up"
        );
    }

    #[test]
    fn a_formation_spreads_its_vehicles_and_keeps_the_front_row_on_the_goal() {
        let slots = formation(Vec2::new(100.0, 0.0), Vec2::X, 5);
        assert_eq!(slots.len(), 5);
        for (i, a) in slots.iter().enumerate() {
            for b in &slots[i + 1..] {
                assert!(
                    a.distance(*b) >= FORMATION_SPACING - 1e-3,
                    "{a} and {b} too close"
                );
            }
        }
        assert!(
            slots[..3].iter().all(|s| (s.x - 100.0).abs() < 1e-3),
            "first row on the goal"
        );
        assert!(slots[3..].iter().all(|s| s.x < 100.0), "second row behind");
        assert_eq!(formation(Vec2::ZERO, Vec2::X, 1), vec![Vec2::ZERO]);
    }

    #[test]
    fn a_route_line_hugs_the_ground_and_ends_at_the_destination() {
        let slope = |p: Vec2| p.x * 0.1;
        let line = route_line(
            Vec2::ZERO,
            &[Vec2::new(30.0, 0.0), Vec2::new(30.0, 30.0)],
            slope,
        );
        assert_eq!(line.first().unwrap().truncate(), Vec2::ZERO);
        assert_eq!(line.last().unwrap().truncate(), Vec2::new(30.0, 30.0));
        for p in &line {
            assert!((p.z - slope(p.truncate()) - 1.0).abs() < 1e-4);
        }
        assert!(
            line.windows(2)
                .all(|w| w[0].truncate().distance(w[1].truncate()) <= 6.0 + 1e-3)
        );
    }

    #[test]
    fn a_group_follows_one_route_in_column_and_fans_out_at_the_end() {
        let straight = |a: Vec2, b: Vec2| Some(vec![a, a.lerp(b, 0.5), b]);
        let starts = [
            Vec2::new(0.0, 0.0),
            Vec2::new(0.0, 20.0),
            Vec2::new(5.0, -15.0),
        ];
        let goal = Vec2::new(400.0, 0.0);
        let slots = formation(goal, goal - Vec2::ZERO, 3);
        let paths: Vec<Vec<Vec2>> = plan_column(&starts, &slots, goal, straight)
            .into_iter()
            .map(Option::unwrap)
            .collect();
        // The one furthest forward leads; everyone passes the route's middle.
        let mid = starts[2].lerp(goal, 0.5);
        for p in &paths {
            assert!(
                p.iter().any(|q| q.distance(mid) < 1e-3),
                "left the column: {p:?}"
            );
        }
        // Each ends on its own slot, the leader on the first.
        assert_eq!(*paths[2].last().unwrap(), slots[0]);
        let ends: Vec<Vec2> = paths.iter().map(|p| *p.last().unwrap()).collect();
        for s in &slots {
            assert!(ends.contains(s));
        }
    }

    #[test]
    fn a_group_no_route_serves_goes_each_its_own_way() {
        let nowhere = |_: Vec2, _: Vec2| None;
        assert!(
            plan_column(
                &[Vec2::ZERO, Vec2::X],
                &[Vec2::Y, Vec2::ONE],
                Vec2::Y,
                nowhere
            )
            .iter()
            .all(Option::is_none)
        );
        let straight = |a: Vec2, b: Vec2| Some(vec![a, b]);
        assert_eq!(
            plan_column(&[Vec2::ZERO], &[Vec2::Y], Vec2::Y, straight),
            vec![Some(vec![Vec2::ZERO, Vec2::Y])]
        );
    }

    #[test]
    fn a_mixed_group_moves_as_its_least_mobile_can() {
        use VehicleType::*;
        assert_eq!(least_mobile(&[Firefly, Jeep]), Mobility::Wheeled);
        assert_eq!(least_mobile(&[Firefly, Sdkfz251]), Mobility::HalfTracked);
        assert_eq!(least_mobile(&[Firefly, PanzerIv]), Mobility::Tracked);
    }
}
