//! Stone: Norman houses, barns and churches, whole, holed or gutted; field
//! and churchyard walls; the bridges; and rubble.

use super::{Chunked, Layer, MeshData, mix, scale, srgb};
use crate::worldgen::World;
use crate::worldgen::rng::{Rng, hash01};
use crate::worldgen::settlements::{Building, BuildingKind, Damage, Roof};
use bevy::math::{Vec2, Vec3};

/// Linear-light colours for masonry.
struct Stone {
    walls: [[f32; 4]; 2],
    plaster: [f32; 4],
    field_wall: [f32; 4],
    bridge: [f32; 4],
    slate: [f32; 4],
    tile: [f32; 4],
    thatch: [f32; 4],
    window: [f32; 4],
    door: [f32; 4],
    char: [f32; 4],
    interior: [f32; 4],
    timber: [f32; 4],
    tarmac: [f32; 4],
}

fn stone() -> Stone {
    Stone {
        walls: [srgb(0xb0a58c), srgb(0x978f7c)],
        plaster: srgb(0xbdb39c),
        field_wall: srgb(0x827d6e),
        bridge: srgb(0x8a8475),
        slate: srgb(0x4a5055),
        tile: srgb(0x74493a),
        thatch: srgb(0x675a44),
        window: srgb(0x1c1d1d),
        door: srgb(0x352d25),
        char: srgb(0x2a2622),
        interior: srgb(0x3a352f),
        timber: srgb(0x2f2821),
        tarmac: srgb(0x55534e),
    }
}

/// A building's local frame: `u` along its length, `v` across it, `z` up
/// from its seated base.
struct Frame {
    origin: Vec3,
    ax: Vec3,
    ay: Vec3,
}

impl Frame {
    fn of(b: &Building) -> Self {
        let (ax, ay) = b.axes();
        Self {
            origin: b.pos.extend(b.base),
            ax: ax.extend(0.0),
            ay: ay.extend(0.0),
        }
    }

    fn at(&self, u: f32, v: f32, z: f32) -> Vec3 {
        self.origin + self.ax * u + self.ay * v + Vec3::Z * z
    }
}

/// The four walls, as (start, end, outward normal) in local (u, v).
fn wall_runs(b: &Building) -> [(Vec2, Vec2, Vec2); 4] {
    let (hw, hd) = (b.w * 0.5, b.d * 0.5);
    [
        (
            Vec2::new(-hw, -hd),
            Vec2::new(hw, -hd),
            Vec2::new(0.0, -1.0),
        ),
        (Vec2::new(hw, -hd), Vec2::new(hw, hd), Vec2::new(1.0, 0.0)),
        (Vec2::new(hw, hd), Vec2::new(-hw, hd), Vec2::new(0.0, 1.0)),
        (
            Vec2::new(-hw, hd),
            Vec2::new(-hw, -hd),
            Vec2::new(-1.0, 0.0),
        ),
    ]
}

fn wall_colour(b: &Building, s: &Stone) -> [f32; 4] {
    if b.kind == BuildingKind::House && b.tone > 0.72 {
        s.plaster
    } else {
        mix(s.walls[0], s.walls[1], b.tone)
    }
}

fn roof_colour(b: &Building, s: &Stone) -> [f32; 4] {
    let c = match b.roof {
        Roof::Slate => s.slate,
        Roof::Tile => s.tile,
        Roof::Thatch => s.thatch,
    };
    scale(c, 0.9 + 0.2 * hash01(b.seed as i32, 1, 2))
}

/// A wall panel from `a` to `b` (local u, v) between heights `z0` and `z1`,
/// offset `out` along the outward normal, darkened by rain splash at its foot
/// and soot at its head if `sooty`.
#[allow(clippy::too_many_arguments)]
fn panel(
    m: &mut MeshData,
    f: &Frame,
    a: Vec2,
    b: Vec2,
    n: Vec2,
    z0: f32,
    z1a: f32,
    z1b: f32,
    colour: [f32; 4],
    sooty: bool,
) {
    let p = |q: Vec2, z: f32| f.at(q.x, q.y, z);
    let foot = scale(colour, 0.72);
    let head = if sooty {
        mix(colour, [0.02, 0.018, 0.016, 1.0], 0.6)
    } else {
        colour
    };
    // Two bands: the damp foot, then the wall proper.
    let zs = (z0 + 1.6).min(z1a.min(z1b));
    let normal = (f.ax * n.x + f.ay * n.y).normalize();
    for (za, zb_a, zb_b, ca, cb) in [(z0, zs, zs, foot, colour), (zs, z1a, z1b, colour, head)] {
        if zb_a <= za + 1e-3 && zb_b <= za + 1e-3 {
            continue;
        }
        let i = m.vertex(p(a, za), normal, ca);
        m.vertex(p(b, za), normal, ca);
        m.vertex(p(b, zb_b), normal, cb);
        m.vertex(p(a, zb_a), normal, cb);
        m.indices
            .extend_from_slice(&[i, i + 1, i + 2, i, i + 2, i + 3]);
    }
}

/// A dark opening (window or door) just proud of a wall.
#[allow(clippy::too_many_arguments)]
fn opening(
    m: &mut MeshData,
    f: &Frame,
    along: Vec2,
    at: Vec2,
    n: Vec2,
    half_w: f32,
    z0: f32,
    z1: f32,
    colour: [f32; 4],
) {
    let out = n * 0.04;
    let a = at - along * half_w + out;
    let b = at + along * half_w + out;
    m.quad(
        f.at(a.x, a.y, z0),
        f.at(b.x, b.y, z0),
        f.at(b.x, b.y, z1),
        f.at(a.x, a.y, z1),
        colour,
    );
}

/// Windows and doors on the walls, in rows by floor.
fn openings(m: &mut MeshData, f: &Frame, b: &Building, s: &Stone, max_z: &dyn Fn(Vec2) -> f32) {
    let floors = (((b.wall_h - 0.8) / 2.7).floor() as usize).max(1);
    let (win_w, win_h) = match b.kind {
        BuildingKind::Church => (0.7, 3.4),
        BuildingKind::Tower => (0.6, 2.2),
        _ => (0.48, 0.7),
    };
    for (k, (a, e, n)) in wall_runs(b).into_iter().enumerate() {
        let len = a.distance(e);
        let along = (e - a) / len;
        let long_wall = k % 2 == 0;
        if b.kind == BuildingKind::Tower {
            // Belfry louvres high on every face.
            let at = (a + e) * 0.5;
            if b.wall_h - 3.8 < max_z(at) {
                opening(
                    m,
                    f,
                    along,
                    at,
                    n,
                    win_w,
                    b.wall_h - 3.8,
                    b.wall_h - 3.8 + win_h,
                    s.window,
                );
            }
            continue;
        }
        if !long_wall && b.kind != BuildingKind::Church {
            // One small window per floor in each gable end.
            for fl in 0..floors {
                let z = 1.3 + fl as f32 * 2.7;
                let at = (a + e) * 0.5;
                if z + win_h * 2.0 < max_z(at) {
                    opening(m, f, along, at, n, win_w, z, z + win_h * 2.0, s.window);
                }
            }
            continue;
        }
        if !long_wall {
            continue;
        }
        let bays = ((len - 1.6) / 2.9).floor().max(1.0) as usize;
        let door_bay = if k == 0 {
            (hash01(b.seed as i32, 3, 4) * bays as f32) as usize
        } else {
            usize::MAX
        };
        for bay in 0..bays {
            let t = (bay as f32 + 0.5) / bays as f32;
            let at = a.lerp(e, t);
            if b.kind == BuildingKind::Barn {
                if bay == door_bay || (bay == bays / 2 && k == 2) {
                    let top = (3.4f32).min(b.wall_h - 0.3);
                    if top < max_z(at) + 0.01 {
                        opening(m, f, along, at, n, 1.6, 0.25, top, s.door);
                    }
                }
                continue;
            }
            for fl in 0..floors {
                if bay == door_bay && fl == 0 {
                    opening(m, f, along, at, n, 0.5, 0.25, 2.2, s.door);
                    continue;
                }
                let z = if b.kind == BuildingKind::Church {
                    3.0
                } else {
                    1.25 + fl as f32 * 2.7
                };
                let z1 = z + win_h * 2.0;
                if z1 < max_z(at) && z1 < b.wall_h - 0.3 {
                    opening(m, f, along, at, n, win_w, z, z1, s.window);
                }
                if b.kind == BuildingKind::Church {
                    break;
                }
            }
        }
    }
}

/// Gable roof along the building's length, from the wall plate to the
/// ridge, with its gable-end triangles. Holes are punched in a damaged roof.
fn roof(m: &mut MeshData, f: &Frame, b: &Building, s: &Stone, wall: [f32; 4]) {
    let (hw, hd) = (b.w * 0.5, b.d * 0.5);
    let eave = if b.roof == Roof::Thatch { 0.55 } else { 0.35 };
    let gable_over = 0.25;
    let slope = b.roof_h / hd;
    let z_eave = b.wall_h - eave * slope;
    let z_ridge = b.wall_h + b.roof_h;
    let colour = roof_colour(b, s);
    let (cols, rows) = (6usize, 3usize);
    let holed = b.damage == Damage::Damaged;
    let hole_centre = Vec2::new(
        hash01(b.seed as i32, 5, 1) - 0.5,
        hash01(b.seed as i32, 5, 2),
    );
    for side in [-1.0f32, 1.0] {
        for c in 0..cols {
            for r in 0..rows {
                let u0 = -hw - gable_over + (b.w + 2.0 * gable_over) * c as f32 / cols as f32;
                let u1 = -hw - gable_over + (b.w + 2.0 * gable_over) * (c + 1) as f32 / cols as f32;
                // r = 0 at the eave, rising to the ridge.
                let v_at = |k: usize| side * (hd + eave) * (1.0 - k as f32 / rows as f32);
                let z_at = |k: usize| z_eave + (z_ridge - z_eave) * k as f32 / rows as f32;
                if holed {
                    let cell = Vec2::new(
                        (c as f32 + 0.5) / cols as f32 - 0.5,
                        (r as f32 + 0.5) / rows as f32,
                    );
                    let near = cell.distance(hole_centre) < 0.32;
                    if near && (side > 0.0) == (hash01(b.seed as i32, 6, 0) > 0.5) {
                        continue;
                    }
                }
                let (va, vb) = (v_at(r), v_at(r + 1));
                let (za, zb) = (z_at(r), z_at(r + 1));
                let shade =
                    0.93 + 0.14 * hash01(b.seed as i32, (c * 7 + r) as i32, (side + 5.0) as u32);
                let col = scale(colour, shade);
                if side < 0.0 {
                    m.quad(
                        f.at(u0, va, za),
                        f.at(u1, va, za),
                        f.at(u1, vb, zb),
                        f.at(u0, vb, zb),
                        col,
                    );
                } else {
                    m.quad(
                        f.at(u1, va, za),
                        f.at(u0, va, za),
                        f.at(u0, vb, zb),
                        f.at(u1, vb, zb),
                        col,
                    );
                }
                // The underside, so the roof has substance seen through a hole.
                if holed {
                    let under = s.timber;
                    if side < 0.0 {
                        m.quad(
                            f.at(u1, va, za - 0.15),
                            f.at(u0, va, za - 0.15),
                            f.at(u0, vb, zb - 0.15),
                            f.at(u1, vb, zb - 0.15),
                            under,
                        );
                    } else {
                        m.quad(
                            f.at(u0, va, za - 0.15),
                            f.at(u1, va, za - 0.15),
                            f.at(u1, vb, zb - 0.15),
                            f.at(u0, vb, zb - 0.15),
                            under,
                        );
                    }
                }
            }
        }
    }
    // Gable ends.
    for u in [-hw, hw] {
        let a = f.at(u, -hd, b.wall_h);
        let bb = f.at(u, hd, b.wall_h);
        let top = f.at(u, 0.0, z_ridge);
        if u < 0.0 {
            m.tri(bb, a, top, wall);
        } else {
            m.tri(a, bb, top, wall);
        }
    }
    // A chimney stack at one gable.
    if matches!(b.kind, BuildingKind::House) {
        let u = if hash01(b.seed as i32, 8, 8) > 0.5 {
            hw - 0.6
        } else {
            -hw + 0.6
        };
        let c = f.at(u, 0.0, z_ridge - 0.2);
        m.cuboid(
            c + Vec3::Z * 0.7,
            [f.ax, f.ay, Vec3::Z],
            Vec3::new(0.45, 0.35, 0.9),
            scale(wall, 0.8),
        );
    }
}

fn spire(m: &mut MeshData, f: &Frame, b: &Building, s: &Stone) {
    let (hw, hd) = (b.w * 0.5 + 0.2, b.d * 0.5 + 0.2);
    let base = [
        f.at(-hw, -hd, b.wall_h),
        f.at(hw, -hd, b.wall_h),
        f.at(hw, hd, b.wall_h),
        f.at(-hw, hd, b.wall_h),
    ];
    let apex = f.at(0.0, 0.0, b.wall_h + b.roof_h);
    for k in 0..4 {
        m.tri(
            base[k],
            base[(k + 1) % 4],
            apex,
            scale(s.slate, 0.95 + 0.1 * (k % 2) as f32),
        );
    }
}

fn intact_or_damaged(m: &mut MeshData, b: &Building, s: &Stone) {
    let f = Frame::of(b);
    let wall = wall_colour(b, s);
    let sooty = b.damage == Damage::Damaged;
    for (a, e, n) in wall_runs(b) {
        panel(m, &f, a, e, n, 0.0, b.wall_h, b.wall_h, wall, sooty);
    }
    let full = |_: Vec2| f32::INFINITY;
    openings(m, &f, b, s, &full);
    match b.kind {
        BuildingKind::Tower => {
            if b.roof_h > 0.0 {
                spire(m, &f, b, s);
            } else {
                let (hw, hd) = (b.w * 0.5, b.d * 0.5);
                m.quad(
                    f.at(-hw, -hd, b.wall_h),
                    f.at(hw, -hd, b.wall_h),
                    f.at(hw, hd, b.wall_h),
                    f.at(-hw, hd, b.wall_h),
                    s.char,
                );
            }
        }
        _ => roof(m, &f, b, s, wall),
    }
    if b.damage == Damage::Damaged {
        // A charred interior and floor, seen through the holed roof.
        let (hw, hd) = (b.w * 0.5 - 0.05, b.d * 0.5 - 0.05);
        m.quad(
            f.at(-hw, -hd, 0.4),
            f.at(hw, -hd, 0.4),
            f.at(hw, hd, 0.4),
            f.at(-hw, hd, 0.4),
            s.char,
        );
        for (a, e, n) in wall_runs(b) {
            let inset = |q: Vec2| q - n * 0.06;
            panel(
                m,
                &f,
                inset(e),
                inset(a),
                -n,
                0.0,
                b.wall_h,
                b.wall_h,
                s.interior,
                true,
            );
        }
    }
}

/// A gutted shell: walls broken off at ragged heights, perhaps a gable
/// still standing, no roof, charred beams fallen inside.
fn ruin(m: &mut MeshData, b: &Building, s: &Stone) {
    let f = Frame::of(b);
    let wall = wall_colour(b, s);
    let seed = b.seed as i32;
    let keep_gable = hash01(seed, 9, 9) > 0.45;
    let thick = 0.5;
    let mut rng = Rng::new(b.seed as u64);
    // Height of what still stands at local point q.
    let standing = |q: Vec2, k: usize| {
        let along = q.x * 0.9 + q.y * 1.3;
        let n1 = hash01((along * 0.8).floor() as i32, seed, k as u32);
        let n2 = hash01((along * 0.35).floor() as i32, seed + 17, k as u32);
        let breach = n2 < 0.18;
        let mut h = b.wall_h * (0.35 + 0.65 * n1 * n1.sqrt());
        if breach {
            h = b.wall_h * 0.12 * n1;
        }
        // Gable ends may still stand to near the old ridge.
        if keep_gable && k % 2 == 1 && !breach {
            let peak = b.wall_h + b.roof_h * (1.0 - 2.0 * q.y.abs() / b.d).max(0.0);
            h = h.max(peak * (0.75 + 0.2 * n1));
        }
        h
    };
    for (k, (a, e, n)) in wall_runs(b).into_iter().enumerate() {
        let len = a.distance(e);
        let strips = (len / 0.9).ceil() as usize;
        for i in 0..strips {
            let qa = a.lerp(e, i as f32 / strips as f32);
            let qb = a.lerp(e, (i + 1) as f32 / strips as f32);
            let ha = standing(qa, k);
            let hb = standing(qb, k);
            let h = ha.min(hb);
            // Outer face, soot-streaked from the fire.
            panel(m, &f, qa, qb, n, 0.0, h, h, wall, true);
            // Inner face, blackened.
            let ia = qa - n * thick;
            let ib = qb - n * thick;
            panel(m, &f, ib, ia, -n, 0.0, h, h, s.char, false);
            // The broken top of the wall.
            let top = scale(mix(wall, s.char, 0.4), 0.9);
            m.quad(
                f.at(ia.x, ia.y, h),
                f.at(ib.x, ib.y, h),
                f.at(qb.x, qb.y, h),
                f.at(qa.x, qa.y, h),
                top,
            );
        }
    }
    // Empty window holes in what remains.
    let wall_top = |q: Vec2| {
        let k = if q.y.abs() > b.d * 0.5 - 0.01 { 0 } else { 1 };
        standing(q, k)
    };
    openings(m, &f, b, s, &wall_top);
    // Burnt floor and fallen roof timbers.
    let (hw, hd) = (b.w * 0.5 - thick, b.d * 0.5 - thick);
    m.quad(
        f.at(-hw, -hd, 0.35),
        f.at(hw, -hd, 0.35),
        f.at(hw, hd, 0.35),
        f.at(-hw, hd, 0.35),
        s.char,
    );
    for _ in 0..(b.w / 3.0) as usize {
        let c = Vec2::new(rng.range(-hw, hw), rng.range(-hd, hd));
        let yaw = rng.angle();
        let tilt = rng.range(0.1, 0.6);
        let len = rng.range(3.0, b.d.max(4.0));
        let dir = Vec3::new(yaw.cos() * tilt.cos(), yaw.sin() * tilt.cos(), tilt.sin());
        let side = dir.cross(Vec3::Z).normalize_or(Vec3::X);
        let up = side.cross(dir);
        let centre = f.at(c.x, c.y, 0.6 + len * 0.5 * tilt.sin());
        m.cuboid(
            centre,
            [dir, side, up],
            Vec3::new(len * 0.5, 0.14, 0.14),
            s.timber,
        );
    }
}

fn field_wall(
    m: &mut MeshData,
    a: Vec2,
    b: Vec2,
    h: f32,
    base_a: f32,
    base_b: f32,
    colour: [f32; 4],
) {
    let dir = (b - a).normalize_or(Vec2::X);
    let side = dir.perp() * 0.3;
    let (za0, zb0) = (base_a - 0.4, base_b - 0.4);
    let (za1, zb1) = (base_a + h, base_b + h);
    let p = |q: Vec2, z: f32| q.extend(z);
    let (a0, a1, b0, b1) = (a - side, a + side, b - side, b + side);
    m.quad(p(a0, za0), p(b0, zb0), p(b0, zb1), p(a0, za1), colour);
    m.quad(p(b1, zb0), p(a1, za0), p(a1, za1), p(b1, zb1), colour);
    m.quad(
        p(a0, za1),
        p(b0, zb1),
        p(b1, zb1),
        p(a1, za1),
        scale(colour, 1.08),
    );
    m.quad(p(a1, za0), p(a0, za0), p(a0, za1), p(a1, za1), colour);
    m.quad(p(b0, zb0), p(b1, zb0), p(b1, zb1), p(b0, zb1), colour);
}

pub fn build(world: &World) -> Chunked {
    let s = stone();
    let mut out = Chunked::new(Layer::Masonry);
    for b in &world.buildings {
        let m = out.at(b.pos);
        match b.damage {
            Damage::Ruined => ruin(m, b, &s),
            _ => intact_or_damaged(m, b, &s),
        }
    }
    for w in &world.walls {
        let m = out.at((w.a + w.b) * 0.5);
        field_wall(
            m,
            w.a,
            w.b,
            w.h,
            world.height.at(w.a),
            world.height.at(w.b),
            s.field_wall,
        );
    }
    for br in &world.bridges {
        let m = out.at(br.pos);
        let dir = br.dir.extend(0.0);
        let side = br.dir.perp().extend(0.0);
        let axes = [dir, side, Vec3::Z];
        let half_len = br.length * 0.5 + 1.5;
        let centre = br.pos.extend(br.deck - 0.4);
        m.cuboid(
            centre,
            axes,
            Vec3::new(half_len, br.width * 0.5, 0.4),
            s.bridge,
        );
        // The roadway on top of the deck.
        let top = br.deck + 0.01;
        let (hl, hw) = (half_len, br.width * 0.5 - 0.45);
        let q = |u: f32, v: f32| (br.pos + br.dir * u + br.dir.perp() * v).extend(top);
        m.quad(q(-hl, -hw), q(hl, -hw), q(hl, hw), q(-hl, hw), s.tarmac);
        for v in [-1.0f32, 1.0] {
            let c = br.pos + br.dir.perp() * v * (br.width * 0.5 - 0.22);
            m.cuboid(
                c.extend(br.deck + 0.45),
                axes,
                Vec3::new(half_len, 0.22, 0.45),
                scale(s.bridge, 1.05),
            );
        }
        // Abutments down into the stream banks.
        for u in [-1.0f32, 1.0] {
            let c = br.pos + br.dir * u * (br.length * 0.5 - 0.8);
            m.cuboid(
                c.extend(br.deck - 2.6),
                axes,
                Vec3::new(1.0, br.width * 0.5, 2.6),
                scale(s.bridge, 0.85),
            );
        }
    }
    for r in &world.scatter.rubble {
        let m = out.at(r.c.truncate());
        let yaw = Vec2::from_angle(r.yaw);
        let tilt = (r.tone - 0.5) * 0.5;
        let ax = Vec3::new(yaw.x, yaw.y, tilt).normalize();
        let ay = Vec3::Z.cross(ax).normalize();
        let az = ax.cross(ay);
        let c = if r.charred {
            s.char
        } else {
            mix(s.walls[0], s.walls[1], r.tone)
        };
        m.cuboid(
            r.c,
            [ax, ay, az],
            r.size * 0.5,
            scale(c, 0.85 + 0.2 * r.tone),
        );
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::worldgen::settlements::BuildingKind;

    fn house(damage: Damage) -> Building {
        Building {
            kind: BuildingKind::House,
            pos: Vec2::new(10.0, 20.0),
            angle: 0.4,
            w: 10.0,
            d: 7.0,
            wall_h: 6.0,
            roof_h: 4.0,
            roof: Roof::Slate,
            damage,
            tone: 0.3,
            base: 50.0,
            seed: 99,
            smoking: false,
        }
    }

    #[test]
    fn an_intact_house_rises_to_its_ridge_and_no_higher() {
        let mut m = MeshData::default();
        intact_or_damaged(&mut m, &house(Damage::Intact), &stone());
        let top = m.positions.iter().map(|p| p.z).fold(f32::MIN, f32::max);
        // Ridge at base + wall + roof; the chimney stands a little above it.
        assert!(
            top > 50.0 + 10.0 - 0.01 && top < 50.0 + 10.0 + 1.8,
            "top {top}"
        );
        let bottom = m.positions.iter().map(|p| p.z).fold(f32::MAX, f32::min);
        assert!((bottom - 50.0).abs() < 1e-3);
    }

    #[test]
    fn a_ruin_has_no_roof_and_is_lower_than_the_house() {
        let mut whole = MeshData::default();
        intact_or_damaged(&mut whole, &house(Damage::Intact), &stone());
        let mut shell = MeshData::default();
        ruin(&mut shell, &house(Damage::Ruined), &stone());
        let mean_z =
            |m: &MeshData| m.positions.iter().map(|p| p.z).sum::<f32>() / m.positions.len() as f32;
        assert!(mean_z(&shell) < mean_z(&whole));
        // No roof: nothing above the old ridge.
        assert!(shell.positions.iter().all(|p| p.z <= 50.0 + 10.0 + 1e-3));
    }

    #[test]
    fn walls_face_outwards() {
        let b = house(Damage::Intact);
        let mut m = MeshData::default();
        let f = Frame::of(&b);
        for (a, e, n) in wall_runs(&b) {
            panel(&mut m, &f, a, e, n, 0.0, 5.0, 5.0, [1.0; 4], false);
        }
        let centre = b.pos.extend(b.base + 2.5);
        for (p, n) in m.positions.iter().zip(&m.normals) {
            assert!((*p - centre).truncate().dot(n.truncate()) > 0.0);
        }
    }
}
