//! The order of battle: every vehicle belongs to a unit with a plausible
//! structure and name. British tanks come in troops of up to four, named
//! within a squadron ("2 Troop, B Squadron"); German tanks and half-tracks
//! in platoons ("2. Zug, 5. Kompanie"); Jeeps and lorries in sections. The
//! names follow the real structures but no real regiment, so a fictional
//! battle is not pinned on a real unit. Reinforcements arrive as the next
//! unit of their kind.

use super::units::{Motion, Vehicle};
use crate::worldgen::scenario::{Faction, VehicleType};
use bevy::prelude::*;

/// Most vehicles in a unit: a troop or platoon of tanks, else a section.
fn unit_size(kind: VehicleType) -> usize {
    match kind {
        VehicleType::Firefly | VehicleType::PanzerIv => 4,
        _ => 3,
    }
}

/// A unit: its name, side, and its place in the order of battle.
#[derive(Component, Clone, Debug, PartialEq)]
pub struct Unit {
    pub name: String,
    pub faction: Faction,
    /// Order in which the side's units were formed, from 1.
    pub number: u32,
}

/// The unit a vehicle belongs to.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct MemberOf(pub Entity);

/// How many units of each kind each side has formed, for naming the next.
#[derive(Resource, Default)]
pub struct Roll {
    formed: Vec<(Faction, VehicleType, u32)>,
    per_side: Vec<(Faction, u32)>,
}

impl Roll {
    /// The name of the next unit of `kind` for `faction`, and its number in
    /// the side's order of battle.
    pub fn next(&mut self, faction: Faction, kind: VehicleType) -> (String, u32) {
        let n = match self
            .formed
            .iter_mut()
            .find(|(f, k, _)| *f == faction && *k == kind)
        {
            Some(entry) => {
                entry.2 += 1;
                entry.2
            }
            None => {
                self.formed.push((faction, kind, 1));
                1
            }
        };
        let number = match self.per_side.iter_mut().find(|(f, _)| *f == faction) {
            Some(entry) => {
                entry.1 += 1;
                entry.1
            }
            None => {
                self.per_side.push((faction, 1));
                1
            }
        };
        (name(faction, kind, n), number)
    }
}

/// The `n`th unit of `kind` on `faction`'s side, by the structures of the
/// time: four troops to a British squadron, three Züge to a German
/// Kompanie.
pub fn name(faction: Faction, kind: VehicleType, n: u32) -> String {
    let within = |per: u32| ((n - 1) % per + 1, (n - 1) / per);
    match (faction, kind) {
        (Faction::British, VehicleType::Firefly) => {
            let (troop, squadron) = within(4);
            format!(
                "{troop} Troop, {} Squadron",
                ["B", "C", "A"][squadron as usize % 3]
            )
        }
        (Faction::British, VehicleType::Jeep) => format!("Recce Section {n}"),
        (Faction::British, _) => format!("Supply Section {n}, B Echelon"),
        (Faction::German, VehicleType::PanzerIv) => {
            let (zug, kompanie) = within(3);
            format!("{zug}. Zug, {}. Kompanie", 5 + kompanie)
        }
        (Faction::German, VehicleType::Sdkfz251) => {
            let (zug, kompanie) = within(3);
            format!("{zug}. Zug, {}. Kompanie (SPW)", 9 + kompanie)
        }
        (Faction::German, _) => format!("Trupp {n}"),
    }
}

/// Gathers vehicles into units: by side and kind, each unit the nearest
/// vehicles to one another up to the unit's size. Takes `(faction, kind,
/// position)` and returns units as indices into it, in the order formed.
pub fn organise(vehicles: &[(Faction, VehicleType, Vec2)]) -> Vec<Vec<usize>> {
    let mut left: Vec<usize> = (0..vehicles.len()).collect();
    let mut units = Vec::new();
    while let Some(&seed) = left.first() {
        let (faction, kind, at) = vehicles[seed];
        let mut kin: Vec<usize> = left
            .iter()
            .copied()
            .filter(|&i| vehicles[i].0 == faction && vehicles[i].1 == kind)
            .collect();
        kin.sort_by(|&a, &b| {
            vehicles[a]
                .2
                .distance(at)
                .total_cmp(&vehicles[b].2.distance(at))
        });
        kin.truncate(unit_size(kind));
        left.retain(|i| !kin.contains(i));
        units.push(kin);
    }
    units
}

pub fn plugin(app: &mut App) {
    app.init_resource::<Roll>()
        .add_systems(Startup, organise_opening.after(super::scene::setup));
}

/// Forms the opening forces into units.
fn organise_opening(
    mut commands: Commands,
    mut roll: ResMut<Roll>,
    vehicles: Query<(Entity, &Vehicle, &Motion)>,
) {
    let listed: Vec<(Entity, Vehicle, Vec2)> =
        vehicles.iter().map(|(e, v, m)| (e, *v, m.pos)).collect();
    let keys: Vec<(Faction, VehicleType, Vec2)> = listed
        .iter()
        .map(|(_, v, p)| (v.faction, v.kind, *p))
        .collect();
    for members in organise(&keys) {
        let (_, first, _) = listed[members[0]];
        let entities: Vec<Entity> = members.iter().map(|&i| listed[i].0).collect();
        form(
            &mut commands,
            &mut roll,
            first.faction,
            first.kind,
            &entities,
        );
    }
}

/// Makes a unit of `members`; returns it and its name.
pub fn form(
    commands: &mut Commands,
    roll: &mut Roll,
    faction: Faction,
    kind: VehicleType,
    members: &[Entity],
) -> (Entity, String) {
    let (name, number) = roll.next(faction, kind);
    let unit = commands
        .spawn(Unit {
            name: name.clone(),
            faction,
            number,
        })
        .id();
    for &m in members {
        commands.entity(m).insert(MemberOf(unit));
    }
    (unit, name)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names_follow_troops_squadrons_zuge_and_kompanien() {
        assert_eq!(
            name(Faction::British, VehicleType::Firefly, 1),
            "1 Troop, B Squadron"
        );
        assert_eq!(
            name(Faction::British, VehicleType::Firefly, 5),
            "1 Troop, C Squadron"
        );
        assert_eq!(
            name(Faction::German, VehicleType::PanzerIv, 4),
            "1. Zug, 6. Kompanie"
        );
        assert_eq!(
            name(Faction::German, VehicleType::Sdkfz251, 2),
            "2. Zug, 9. Kompanie (SPW)"
        );
        assert_eq!(
            name(Faction::British, VehicleType::Jeep, 2),
            "Recce Section 2"
        );
    }

    #[test]
    fn the_roll_numbers_each_kind_and_each_side_separately() {
        let mut roll = Roll::default();
        assert_eq!(
            roll.next(Faction::British, VehicleType::Firefly),
            ("1 Troop, B Squadron".to_string(), 1)
        );
        assert_eq!(
            roll.next(Faction::British, VehicleType::Jeep),
            ("Recce Section 1".to_string(), 2)
        );
        assert_eq!(
            roll.next(Faction::British, VehicleType::Firefly),
            ("2 Troop, B Squadron".to_string(), 3)
        );
        assert_eq!(roll.next(Faction::German, VehicleType::PanzerIv).1, 1);
    }

    #[test]
    fn units_gather_neighbours_of_one_kind_and_side_up_to_their_size() {
        let t = |x: f32| (Faction::British, VehicleType::Firefly, Vec2::new(x, 0.0));
        let vehicles = [
            t(0.0),
            t(10.0),
            t(1000.0),
            t(20.0),
            t(30.0),
            (Faction::British, VehicleType::Jeep, Vec2::new(5.0, 0.0)),
            (Faction::German, VehicleType::Firefly, Vec2::new(1.0, 0.0)),
        ];
        let units = organise(&vehicles);
        assert_eq!(units[0], vec![0, 1, 3, 4], "the four nearest tanks");
        assert!(units.contains(&vec![2]), "the far tank on its own");
        assert!(
            units.contains(&vec![5]) && units.contains(&vec![6]),
            "other kinds and sides apart"
        );
        assert_eq!(units.iter().map(|u| u.len()).sum::<usize>(), vehicles.len());
    }
}
