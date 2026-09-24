//! Everything scattered over the fields: hedgerow foliage, trees, shell
//! craters, tank tracks through the mud, and the rubble of the ruins.
//!
//! Foliage is emitted as explicit blobs rather than as tree parameters, so
//! every renderer draws exactly the same crowns.

use super::HALF;
use super::fields::{FieldKind, Fields, Hedge};
use super::geom::{Polyline, catmull_rom};
use super::hydro::Stream;
use super::rng::Rng;
use super::roads::{Road, RoadKind, Settlement};
use super::settlements::{Building, Damage};
use bevy::math::{Vec2, Vec3};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tint {
    Hedge,
    Oak,
    Apple,
    Poplar,
    /// Turning leaves, late in the year.
    Autumn,
    Willow,
    /// Scorched, stripped by shellfire.
    Dead,
}

/// One lump of foliage: an ellipsoid, `stretch` times as tall as it is wide.
#[derive(Clone, Copy, Debug)]
pub struct Blob {
    /// Map x, map y, height.
    pub c: Vec3,
    pub r: f32,
    pub stretch: f32,
    pub tint: Tint,
    /// Per-blob shade variation, 0-1.
    pub shade: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TreeKind {
    Oak,
    Apple,
    Poplar,
    Willow,
    /// A shattered stump, crown gone.
    Snag,
}

#[derive(Clone, Copy, Debug)]
pub struct Tree {
    pub kind: TreeKind,
    pub pos: Vec2,
    pub base: f32,
    pub height: f32,
    /// Trunk radius at the base.
    pub trunk: f32,
}

#[derive(Clone, Copy, Debug)]
pub struct Crater {
    pub pos: Vec2,
    pub r: f32,
    pub water: bool,
}

/// A pair of tank tracks across the fields.
#[derive(Clone, Debug)]
pub struct TrackMark {
    pub line: Polyline,
    pub gauge: f32,
}

/// Lumps of masonry and timber round a ruin.
#[derive(Clone, Copy, Debug)]
pub struct Rubble {
    pub c: Vec3,
    pub size: Vec3,
    pub yaw: f32,
    pub tone: f32,
    pub charred: bool,
}

pub struct Scatter {
    pub foliage: Vec<Blob>,
    pub trees: Vec<Tree>,
    pub craters: Vec<Crater>,
    pub tracks: Vec<TrackMark>,
    pub rubble: Vec<Rubble>,
}

/// What scattering has to consult.
pub struct Context<'a> {
    pub fields: &'a Fields,
    pub hedges: &'a [Hedge],
    pub roads: &'a [Road],
    pub streams: &'a [Stream],
    pub settlements: &'a [Settlement],
    pub buildings: &'a [Building],
    pub ground: &'a (dyn Fn(Vec2) -> f32 + Sync),
    pub clear: &'a (dyn Fn(Vec2, f32) -> bool + Sync),
}

fn autumn_or(rng: &mut Rng, tint: Tint, p_autumn: f32) -> Tint {
    if rng.chance(p_autumn) {
        Tint::Autumn
    } else {
        tint
    }
}

fn crown(rng: &mut Rng, out: &mut Vec<Blob>, tree: &Tree, tint: Tint) {
    let top = tree.base + tree.height;
    match tree.kind {
        TreeKind::Oak => {
            let spread = tree.height * 0.42;
            let core_z = top - spread * 0.8;
            out.push(Blob {
                c: tree.pos.extend(core_z),
                r: spread * 0.85,
                stretch: 0.8,
                tint,
                shade: rng.f32(),
            });
            for _ in 0..rng.range(5.0, 8.0) as usize {
                let off = rng.in_disc(spread * 0.75);
                let z = core_z + rng.range(-0.25, 0.45) * spread;
                let tint = autumn_or(rng, tint, 0.15);
                out.push(Blob {
                    c: (tree.pos + off).extend(z),
                    r: spread * rng.range(0.45, 0.65),
                    stretch: 0.85,
                    tint,
                    shade: rng.f32(),
                });
            }
        }
        TreeKind::Apple => {
            let spread = tree.height * 0.55;
            let z = tree.base + tree.height * 0.62;
            out.push(Blob {
                c: tree.pos.extend(z),
                r: spread * 0.7,
                stretch: 0.75,
                tint,
                shade: rng.f32(),
            });
            for _ in 0..3 {
                let off = rng.in_disc(spread * 0.5);
                out.push(Blob {
                    c: (tree.pos + off).extend(z + rng.range(-0.3, 0.5)),
                    r: spread * 0.45,
                    stretch: 0.8,
                    tint,
                    shade: rng.f32(),
                });
            }
        }
        TreeKind::Poplar => {
            let z = tree.base + tree.height * 0.55;
            out.push(Blob {
                c: tree.pos.extend(z),
                r: tree.height * 0.12,
                stretch: 3.6,
                tint,
                shade: rng.f32(),
            });
            out.push(Blob {
                c: tree.pos.extend(z + tree.height * 0.2),
                r: tree.height * 0.09,
                stretch: 3.0,
                tint,
                shade: rng.f32(),
            });
        }
        TreeKind::Willow => {
            let spread = tree.height * 0.5;
            let z = tree.base + tree.height * 0.6;
            for _ in 0..4 {
                let off = rng.in_disc(spread * 0.5);
                out.push(Blob {
                    c: (tree.pos + off).extend(z + rng.range(-0.4, 0.4)),
                    r: spread * 0.6,
                    stretch: 0.7,
                    tint,
                    shade: rng.f32(),
                });
            }
        }
        TreeKind::Snag => {}
    }
}

/// Adds a tree whose height is drawn from `heights`, with its crown.
fn add_tree(
    rng: &mut Rng,
    ctx: &Context,
    s: &mut Scatter,
    kind: TreeKind,
    pos: Vec2,
    heights: (f32, f32),
    tint: Tint,
) {
    let height = rng.range(heights.0, heights.1);
    let base = (ctx.ground)(pos);
    let trunk = match kind {
        TreeKind::Oak => height * 0.035,
        TreeKind::Poplar => height * 0.022,
        TreeKind::Snag => height * 0.06,
        _ => height * 0.045,
    };
    let tree = Tree {
        kind,
        pos,
        base,
        height,
        trunk,
    };
    crown(rng, &mut s.foliage, &tree, tint);
    s.trees.push(tree);
}

/// Near a ruined building, trees have been shredded by the shelling.
fn battered(ctx: &Context, p: Vec2) -> bool {
    ctx.buildings
        .iter()
        .any(|b| b.damage == Damage::Ruined && b.pos.distance(p) < 45.0)
}

pub fn generate(rng: &mut Rng, ctx: &Context) -> Scatter {
    let mut s = Scatter {
        foliage: Vec::new(),
        trees: Vec::new(),
        craters: Vec::new(),
        tracks: Vec::new(),
        rubble: Vec::new(),
    };

    // Hedgerows: a continuous bank of shrubs with standard oaks along it.
    for hedge in ctx.hedges {
        let len = hedge.line.length();
        let mut d = rng.range(0.0, 1.0);
        while d < len {
            let p = hedge.line.point_at(d);
            let t = hedge.line.tangent_at(d);
            let side = t.perp() * rng.range(-0.45, 0.45);
            let g = (ctx.ground)(p);
            let r = rng.range(1.15, 1.75);
            let tint = if battered(ctx, p) && rng.chance(0.5) {
                Tint::Dead
            } else {
                autumn_or(rng, Tint::Hedge, 0.12)
            };
            s.foliage.push(Blob {
                c: (p + side).extend(g + 1.35 + rng.range(-0.2, 0.3)),
                r,
                stretch: 0.95,
                tint,
                shade: rng.f32(),
            });
            if rng.chance(0.3) {
                let up = t.perp() * rng.range(-0.3, 0.3);
                s.foliage.push(Blob {
                    c: (p + up).extend(g + 2.6 + rng.range(0.0, 0.6)),
                    r: r * 0.75,
                    stretch: 1.0,
                    tint,
                    shade: rng.f32(),
                });
            }
            d += rng.range(1.3, 1.9);
        }
        let mut d = rng.range(6.0, 20.0);
        while d < len - 3.0 {
            let p = hedge.line.point_at(d);
            if battered(ctx, p) {
                add_tree(rng, ctx, &mut s, TreeKind::Snag, p, (4.0, 8.0), Tint::Dead);
            } else {
                let tint = autumn_or(rng, Tint::Oak, 0.18);
                add_tree(rng, ctx, &mut s, TreeKind::Oak, p, (9.0, 15.0), tint);
            }
            d += rng.range(14.0, 34.0);
        }
    }

    // Poplars along the route nationale in open country.
    for road in ctx.roads.iter().filter(|r| r.kind == RoadKind::Main) {
        let mut d = 0.0;
        while d < road.line.length() {
            let p = road.line.point_at(d);
            let n = road.line.tangent_at(d).perp();
            let rural = ctx
                .settlements
                .iter()
                .all(|v| v.centre.distance(p) > v.radius + 10.0);
            if rural && (ctx.clear)(p, 0.0) {
                for side in [-1.0f32, 1.0] {
                    let q = p + n * side * (road.width * 0.5 + 1.2);
                    if rng.chance(0.85) {
                        add_tree(
                            rng,
                            ctx,
                            &mut s,
                            TreeKind::Poplar,
                            q,
                            (18.0, 24.0),
                            Tint::Poplar,
                        );
                    }
                }
            }
            d += rng.range(12.0, 16.0);
        }
    }

    // Willows and alders along the streams.
    for stream in ctx.streams {
        let mut d = 0.0;
        while d < stream.line.length() {
            let p = stream.line.point_at(d);
            let n = stream.line.tangent_at(d).perp();
            for side in [-1.0f32, 1.0] {
                let q = p + n * side * (stream.width * 0.5 + rng.range(2.0, 4.0));
                if rng.chance(0.55)
                    && (ctx.clear)(q, 3.0)
                    && q.x.abs() < HALF + 20.0
                    && q.y.abs() < HALF + 20.0
                {
                    add_tree(
                        rng,
                        ctx,
                        &mut s,
                        TreeKind::Willow,
                        q,
                        (7.0, 11.0),
                        Tint::Willow,
                    );
                }
            }
            d += rng.range(8.0, 14.0);
        }
    }

    // Orchards in rows, and the woods filled solid.
    let step = 3.0;
    let n = (2.0 * HALF / step) as i32;
    for j in 0..n {
        for i in 0..n {
            let p = Vec2::new(
                -HALF + (i as f32 + 0.5) * step,
                -HALF + (j as f32 + 0.5) * step,
            );
            let hit = ctx.fields.at(p);
            let kind = ctx.fields.kind[hit.site];
            match kind {
                FieldKind::Orchard => {
                    // Rows 9 m apart along the field's angle, trees 7 m apart.
                    let a = Vec2::from_angle(ctx.fields.angle[hit.site]);
                    let (u, v) = (p.dot(a), p.dot(a.perp()));
                    let (cu, cv) = ((u / 7.0).round() * 7.0, (v / 9.0).round() * 9.0);
                    if (u - cu).abs() < step * 0.5
                        && (v - cv).abs() < step * 0.5
                        && hit.edge > 4.0
                        && (ctx.clear)(p, 2.0)
                    {
                        let jitter = rng.in_disc(0.8);
                        let tint = autumn_or(rng, Tint::Apple, 0.1);
                        add_tree(
                            rng,
                            ctx,
                            &mut s,
                            TreeKind::Apple,
                            p + jitter,
                            (4.2, 5.6),
                            tint,
                        );
                    }
                }
                FieldKind::Wood
                    if hit.edge > 2.0 && rng.chance(step * step / 30.0) && (ctx.clear)(p, 2.0) =>
                {
                    let tint = autumn_or(rng, Tint::Oak, 0.25);
                    let pos = p + rng.in_disc(1.5);
                    add_tree(rng, ctx, &mut s, TreeKind::Oak, pos, (12.0, 19.0), tint);
                }
                _ => {}
            }
        }
    }

    // Shell craters: heaviest round the most damaged village, and along the
    // roads the gunners registered on.
    let mut centres: Vec<(Vec2, f32, usize)> = Vec::new();
    for v in ctx.settlements.iter().filter(|v| !v.is_farm) {
        let clusters = (v.damage * 8.0).round() as usize;
        for _ in 0..clusters {
            centres.push((
                v.centre + rng.in_disc(v.radius * 1.4),
                35.0,
                rng.range(6.0, 16.0) as usize,
            ));
        }
    }
    for _ in 0..9 {
        let p = Vec2::new(rng.range(-HALF, HALF), rng.range(-HALF, HALF));
        centres.push((p, 45.0, rng.range(4.0, 12.0) as usize));
    }
    for (c, spread, count) in centres {
        for _ in 0..count {
            let pos = c + rng.in_disc(spread);
            let r = if rng.chance(0.08) {
                rng.range(4.5, 7.0)
            } else {
                rng.range(1.3, 3.4)
            };
            if (ctx.clear)(pos, r) {
                s.craters.push(Crater {
                    pos,
                    r,
                    water: r > 2.2 && rng.chance(0.6),
                });
            }
        }
    }

    // Tank tracks: churned pairs of ruts leaving the roads across the fields.
    for _ in 0..16 {
        let road = &ctx.roads[rng.below(ctx.roads.len())];
        let start = road.line.point_at(rng.range(0.0, road.line.length()));
        let mut dir = Vec2::from_angle(rng.angle());
        let mut ctrl = vec![start];
        let mut p = start;
        for _ in 0..rng.range(3.0, 6.0) as usize {
            dir = Vec2::from_angle(dir.to_angle() + rng.range(-0.6, 0.6));
            p += dir * rng.range(30.0, 60.0);
            ctrl.push(p);
        }
        s.tracks.push(TrackMark {
            line: Polyline::new(catmull_rom(&ctrl, 2.0)),
            gauge: 2.6,
        });
    }

    // Rubble round the ruins, spilling into the street.
    for b in ctx.buildings.iter().filter(|b| b.damage != Damage::Intact) {
        let (ax, ay) = b.axes();
        let count = if b.damage == Damage::Ruined { 26 } else { 6 };
        for _ in 0..count {
            let u = rng.range(-0.75, 0.75) * b.w;
            let v = rng.range(-0.8, 0.8) * b.d;
            let pos = b.pos + ax * u + ay * v;
            let g = (ctx.ground)(pos);
            let size = Vec3::new(
                rng.range(0.8, 2.8),
                rng.range(0.8, 2.4),
                rng.range(0.3, 1.2),
            );
            s.rubble.push(Rubble {
                c: pos.extend(g + size.z * 0.3),
                size,
                yaw: rng.angle(),
                tone: rng.f32(),
                charred: rng.chance(0.35),
            });
        }
    }
    s
}
