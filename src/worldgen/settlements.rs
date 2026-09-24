//! Buildings: Norman stone houses along the village streets, barns behind
//! them, a church at the heart of each village, and farmsteads round their
//! yards. The fighting has reached some of them.

use super::geom::SegIndex;
use super::hydro::Stream;
use super::rng::Rng;
use super::roads::{Road, RoadKind, Settlement};
use bevy::math::Vec2;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BuildingKind {
    House,
    Barn,
    Church,
    Tower,
    Shed,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Damage {
    Intact,
    /// Roof holed, walls scorched.
    Damaged,
    /// Roofless shell with broken walls.
    Ruined,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Roof {
    /// Slate, blue-grey.
    Slate,
    /// Weathered clay tile, dull red-brown.
    Tile,
    /// Thatch, on the older farm buildings.
    Thatch,
}

#[derive(Clone, Debug)]
pub struct Building {
    pub kind: BuildingKind,
    pub pos: Vec2,
    /// Heading of the local x axis (the long wall), radians anticlockwise
    /// from east.
    pub angle: f32,
    /// Length along the local x axis.
    pub w: f32,
    /// Depth along the local y axis.
    pub d: f32,
    pub wall_h: f32,
    /// Ridge height above the wall plate; a spire for a tower.
    pub roof_h: f32,
    pub roof: Roof,
    pub damage: Damage,
    /// Stone colour variation, 0-1.
    pub tone: f32,
    /// Ground height the building is seated on, filled in later.
    pub base: f32,
    pub seed: u32,
    pub smoking: bool,
}

impl Building {
    pub fn radius(&self) -> f32 {
        0.5 * (self.w * self.w + self.d * self.d).sqrt()
    }

    pub fn axes(&self) -> (Vec2, Vec2) {
        let x = Vec2::from_angle(self.angle);
        (x, x.perp())
    }

    /// Whether `p` is inside the footprint grown by `margin`.
    pub fn contains(&self, p: Vec2, margin: f32) -> bool {
        let (ax, ay) = self.axes();
        let r = p - self.pos;
        r.dot(ax).abs() <= self.w * 0.5 + margin && r.dot(ay).abs() <= self.d * 0.5 + margin
    }

    pub fn corners(&self) -> [Vec2; 4] {
        let (ax, ay) = self.axes();
        let (hx, hy) = (ax * self.w * 0.5, ay * self.d * 0.5);
        [
            self.pos - hx - hy,
            self.pos + hx - hy,
            self.pos + hx + hy,
            self.pos - hx + hy,
        ]
    }
}

/// A low dry-stone wall.
#[derive(Clone, Debug)]
pub struct Wall {
    pub a: Vec2,
    pub b: Vec2,
    pub h: f32,
}

pub struct Placement<'a> {
    pub roads: &'a [Road],
    pub road_index: &'a SegIndex,
    pub streams: &'a [Stream],
    pub buildings: Vec<Building>,
    pub walls: Vec<Wall>,
}

impl Placement<'_> {
    fn fits(&self, b: &Building) -> bool {
        let r = b.radius();
        if self
            .buildings
            .iter()
            .any(|o| o.pos.distance(b.pos) < (o.radius() + r) * 0.82 + 1.5)
        {
            return false;
        }
        for corner in b.corners().into_iter().chain([b.pos]) {
            let mut clear = true;
            self.road_index.for_each_near(corner, |owner, d, _| {
                if d < self.roads[owner as usize].width * 0.5 + 1.0 {
                    clear = false;
                }
            });
            if !clear {
                return false;
            }
        }
        self.streams
            .iter()
            .all(|s| s.line.closest(b.pos).0 > s.width * 0.5 + r + 4.0)
    }

    fn try_add(&mut self, b: Building) -> bool {
        if self.fits(&b) {
            self.buildings.push(b);
            true
        } else {
            false
        }
    }
}

fn roll_damage(rng: &mut Rng, share: f32) -> Damage {
    let r = rng.f32();
    if r < share * 0.55 {
        Damage::Ruined
    } else if r < share {
        Damage::Damaged
    } else {
        Damage::Intact
    }
}

fn house(rng: &mut Rng, pos: Vec2, angle: f32, damage: Damage) -> Building {
    Building {
        kind: BuildingKind::House,
        pos,
        angle,
        w: rng.range(8.0, 13.5),
        d: rng.range(6.0, 7.6),
        wall_h: rng.range(5.2, 7.4),
        roof_h: rng.range(3.4, 4.6),
        roof: if rng.chance(0.6) {
            Roof::Slate
        } else {
            Roof::Tile
        },
        damage,
        tone: rng.f32(),
        base: 0.0,
        seed: rng.next_u64() as u32,
        smoking: damage != Damage::Intact && rng.chance(0.45),
    }
}

fn barn(rng: &mut Rng, pos: Vec2, angle: f32, damage: Damage) -> Building {
    Building {
        kind: BuildingKind::Barn,
        pos,
        angle,
        w: rng.range(13.0, 19.0),
        d: rng.range(8.0, 10.0),
        wall_h: rng.range(4.0, 5.2),
        roof_h: rng.range(4.2, 5.5),
        roof: if rng.chance(0.35) {
            Roof::Thatch
        } else if rng.chance(0.5) {
            Roof::Slate
        } else {
            Roof::Tile
        },
        damage,
        tone: rng.f32(),
        base: 0.0,
        seed: rng.next_u64() as u32,
        smoking: damage == Damage::Ruined && rng.chance(0.5),
    }
}

fn village(rng: &mut Rng, place: &mut Placement, v: &Settlement) {
    // The church first, on open ground near the centre, nave east-west.
    'church: for _ in 0..200 {
        let pos = v.centre + rng.in_disc(40.0);
        let damage = if v.damage > 0.5 {
            Damage::Ruined
        } else {
            roll_damage(rng, v.damage)
        };
        let nave = Building {
            kind: BuildingKind::Church,
            pos,
            angle: rng.range(-0.15, 0.15),
            w: 24.0,
            d: 10.0,
            wall_h: 9.0,
            roof_h: 6.5,
            roof: Roof::Slate,
            damage,
            tone: rng.f32(),
            base: 0.0,
            seed: rng.next_u64() as u32,
            smoking: damage == Damage::Ruined,
        };
        let (ax, _) = nave.axes();
        let tower = Building {
            kind: BuildingKind::Tower,
            pos: pos - ax * (nave.w * 0.5 + 3.2),
            angle: nave.angle,
            w: 6.4,
            d: 6.4,
            wall_h: 19.0,
            roof_h: if damage == Damage::Ruined { 0.0 } else { 13.0 },
            roof: Roof::Slate,
            damage: if damage == Damage::Ruined {
                Damage::Damaged
            } else {
                damage
            },
            tone: nave.tone,
            base: 0.0,
            seed: rng.next_u64() as u32,
            smoking: false,
        };
        if place.fits(&nave) && place.fits(&tower) {
            // A churchyard wall round both.
            let (ax, ay) = nave.axes();
            let c = pos - ax * 3.0;
            let (hx, hy) = (ax * 22.0, ay * 12.0);
            let corners = [c - hx - hy, c + hx - hy, c + hx + hy, c - hx + hy];
            for k in 0..4 {
                place.walls.push(Wall {
                    a: corners[k],
                    b: corners[(k + 1) % 4],
                    h: 1.3,
                });
            }
            place.buildings.push(nave);
            place.buildings.push(tower);
            break 'church;
        }
    }

    // Houses shoulder to shoulder along every street through the village.
    let roads = place.roads;
    for road in roads.iter().filter(|r| r.kind != RoadKind::Track) {
        let mut s = 0.0;
        while s < road.line.length() {
            s += rng.range(10.0, 16.0);
            let p = road.line.point_at(s);
            let dist = p.distance(v.centre);
            if dist > v.radius {
                continue;
            }
            let t = road.line.tangent_at(s);
            for side in [-1.0f32, 1.0] {
                // Houses thin out towards the edge of the village.
                if !rng.chance(0.9 - 0.5 * dist / v.radius) {
                    continue;
                }
                let damage = roll_damage(rng, v.damage);
                let mut h = house(rng, p, t.to_angle(), damage);
                h.pos = p + t.perp() * side * (road.width * 0.5 + 1.6 + h.d * 0.5);
                if place.try_add(h.clone()) && rng.chance(0.45) {
                    let back = h.d * 0.5 + rng.range(9.0, 15.0);
                    let angle = if rng.chance(0.5) {
                        h.angle
                    } else {
                        h.angle + std::f32::consts::FRAC_PI_2
                    };
                    let damage = roll_damage(rng, v.damage);
                    let mut b = barn(rng, h.pos, angle, damage);
                    b.pos = h.pos + t.perp() * side * (back + b.d * 0.5);
                    place.try_add(b);
                }
            }
        }
    }
}

fn farm(rng: &mut Rng, place: &mut Placement, f: &Settlement) {
    // Three or four buildings round a yard, the classic cour normande.
    let angle = rng.angle();
    let x = Vec2::from_angle(angle);
    let y = x.perp();
    let damage = roll_damage(rng, f.damage);
    let mut farmhouse = house(rng, f.centre - y * 13.0, angle, damage);
    farmhouse.w = rng.range(12.0, 15.0);
    place.try_add(farmhouse);
    let damage = roll_damage(rng, f.damage);
    place.try_add(barn(rng, f.centre + y * 13.0, angle, damage));
    let damage = roll_damage(rng, f.damage);
    let mut side = barn(
        rng,
        f.centre + x * 15.0,
        angle + std::f32::consts::FRAC_PI_2,
        damage,
    );
    side.w = rng.range(10.0, 14.0);
    place.try_add(side);
    if rng.chance(0.6) {
        let shed = Building {
            kind: BuildingKind::Shed,
            pos: f.centre - x * 15.0,
            angle: angle + std::f32::consts::FRAC_PI_2,
            w: rng.range(6.0, 8.0),
            d: rng.range(4.0, 5.0),
            wall_h: 3.0,
            roof_h: 2.0,
            roof: Roof::Tile,
            damage: Damage::Intact,
            tone: rng.f32(),
            base: 0.0,
            seed: rng.next_u64() as u32,
            smoking: false,
        };
        place.try_add(shed);
    }
}

pub fn generate(
    rng: &mut Rng,
    settlements: &[Settlement],
    roads: &[Road],
    road_index: &SegIndex,
    streams: &[Stream],
) -> (Vec<Building>, Vec<Wall>) {
    let mut place = Placement {
        roads,
        road_index,
        streams,
        buildings: Vec::new(),
        walls: Vec::new(),
    };
    for s in settlements {
        if s.is_farm {
            farm(rng, &mut place, s);
        } else {
            village(rng, &mut place, s);
        }
    }
    (place.buildings, place.walls)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn footprint_containment_follows_rotation() {
        let mut rng = Rng::new(1);
        let mut b = house(
            &mut rng,
            Vec2::ZERO,
            std::f32::consts::FRAC_PI_2,
            Damage::Intact,
        );
        b.w = 10.0;
        b.d = 6.0;
        // Rotated a quarter turn, the long wall runs north-south.
        assert!(b.contains(Vec2::new(0.0, 4.5), 0.0));
        assert!(!b.contains(Vec2::new(4.5, 0.0), 0.0));
        let corners = b.corners();
        for c in corners {
            assert!((c.length() - b.radius()).abs() < 1e-4);
        }
    }
}
