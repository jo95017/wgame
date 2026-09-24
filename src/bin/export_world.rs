//! Writes a generated world out for the Blender target renderer.
//!
//! Usage: `export_world <out-dir> [seed] [texture-size]`
//!
//! Produces `layout.json` (everything placed on the map, in map coordinates:
//! x east, y north, z up, metres), `heights.bin` (little-endian f32 grid,
//! row 0 at the south edge), and the baked ground textures `albedo.png` and
//! `rough.png` (row 0 at the north edge), and one PLY mesh per scenery layer
//! (`terrain.ply`, `trunks.ply`, ...) in the same map coordinates. Foliage is
//! instanced: `foliage_proto_<n>.ply` are unit crowns, and `foliage.bin`
//! places them (record layout in `layout.json` under `foliage`).

use bevy::math::{Vec2, Vec3};
use serde_json::{Value, json};
use std::path::PathBuf;
use std::process::ExitCode;
use wgame::scenery::{self, foliage};
use wgame::worldgen::{self, World, bake, scenario};

fn v2(p: Vec2) -> Value {
    json!([p.x, p.y])
}

fn v3(p: Vec3) -> Value {
    json!([p.x, p.y, p.z])
}

fn proto_file(variant: u32) -> String {
    format!("foliage_proto_{variant}.ply")
}

fn layout(w: &World, sc: &scenario::Scenario, tex: usize) -> Value {
    let protos: Vec<String> = (0..foliage::VARIANTS).map(proto_file).collect();
    let trees: Vec<Value> = w
        .scatter
        .trees
        .iter()
        .map(|t| json!({"kind": format!("{:?}", t.kind), "pos": v2(t.pos), "base": t.base, "height": t.height, "trunk": t.trunk}))
        .collect();
    let buildings: Vec<Value> = w
        .buildings
        .iter()
        .map(|b| {
            json!({
                "kind": format!("{:?}", b.kind), "pos": v2(b.pos), "angle": b.angle, "w": b.w, "d": b.d,
                "wall_h": b.wall_h, "roof_h": b.roof_h, "roof": format!("{:?}", b.roof),
                "damage": format!("{:?}", b.damage), "tone": b.tone, "base": b.base, "seed": b.seed, "smoking": b.smoking,
            })
        })
        .collect();
    let streams: Vec<Value> = w
        .streams
        .iter()
        .map(|s| json!({"name": s.name, "width": s.width, "pts": s.line.pts.iter().map(|&p| v2(p)).collect::<Vec<_>>(), "level": s.level}))
        .collect();
    let roads: Vec<Value> = w
        .roads
        .iter()
        .map(|r| json!({"kind": format!("{:?}", r.kind), "width": r.width, "pts": r.line.pts.iter().map(|&p| v2(p)).collect::<Vec<_>>(), "level": r.level}))
        .collect();
    let bridges: Vec<Value> = w
        .bridges
        .iter()
        .map(|b| json!({"pos": v2(b.pos), "dir": v2(b.dir), "length": b.length, "width": b.width, "deck": b.deck}))
        .collect();
    let walls: Vec<Value> = w
        .walls
        .iter()
        .map(|wl| json!({"a": v2(wl.a), "b": v2(wl.b), "h": wl.h, "base_a": w.height.at(wl.a), "base_b": w.height.at(wl.b)}))
        .collect();
    let rubble: Vec<Value> = w
        .scatter
        .rubble
        .iter()
        .map(|r| json!({"c": v3(r.c), "size": v3(r.size), "yaw": r.yaw, "tone": r.tone, "charred": r.charred}))
        .collect();
    let settlements: Vec<Value> = w
        .settlements
        .iter()
        .map(|s| json!({"name": s.name, "centre": v2(s.centre), "radius": s.radius, "farm": s.is_farm}))
        .collect();
    let deployments: Vec<Value> = sc
        .deployments
        .iter()
        .map(|d| {
            json!({
                "vehicle": d.vehicle.asset(), "faction": format!("{:?}", d.faction), "pos": v2(d.pos),
                "ground": w.height.at(d.pos), "normal": v3(w.height.normal(d.pos)),
                "heading": d.heading, "condition": format!("{:?}", d.condition),
            })
        })
        .collect();
    let shots: Vec<Value> = sc
        .tableau
        .shots
        .iter()
        .map(|s| json!({"from": s.from, "to": s.to, "progress": s.progress}))
        .collect();
    let t = &sc.tableau.typhoon;
    let cam = sc.camera;
    json!({
        "seed": w.seed,
        "half": worldgen::HALF,
        "heights": {"file": "heights.bin", "n": w.height.n, "cell": w.height.cell, "origin": v2(w.height.origin)},
        "textures": {"albedo": "albedo.png", "rough": "rough.png", "size": tex},
        "streams": streams,
        "roads": roads,
        "bridges": bridges,
        "settlements": settlements,
        "buildings": buildings,
        "walls": walls,
        "rubble": rubble,
        "trees": trees,
        "foliage": {
            "instances": "foliage.bin", "count": w.scatter.foliage.len(), "stride": foliage::INSTANCE_STRIDE,
            "record": "pos f32x3, scale f32x3, yaw f32, tint linear f32x3, variant u32", "protos": protos,
        },
        "deployments": deployments,
        "shots": shots,
        "typhoon": {"pos": v3(t.pos), "heading": t.heading, "rockets": t.rockets.iter().map(|(a, b, p)| json!({"from": v3(*a), "to": v3(*b), "progress": p})).collect::<Vec<_>>()},
        "camera": {"focus": v2(cam.focus), "focus_h": w.height.at(cam.focus), "yaw": cam.yaw, "pitch": cam.pitch, "distance": cam.distance, "fov_y": cam.fov_y},
    })
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    let out = PathBuf::from(
        args.get(1)
            .ok_or("usage: export_world <out-dir> [seed] [texture-size]")?,
    );
    let seed: u64 = args
        .get(2)
        .map(|s| s.parse())
        .transpose()
        .map_err(|e| format!("bad seed: {e}"))?
        .unwrap_or(1944);
    let tex: usize = args
        .get(3)
        .map(|s| s.parse())
        .transpose()
        .map_err(|e| format!("bad size: {e}"))?
        .unwrap_or(4096);
    if !(256..=16384).contains(&tex) || !tex.is_power_of_two() {
        return Err(format!(
            "texture size {tex} must be a power of two between 256 and 16384"
        ));
    }
    std::fs::create_dir_all(&out).map_err(|e| format!("cannot create {}: {e}", out.display()))?;

    let t0 = std::time::Instant::now();
    let world = worldgen::generate(seed);
    let sc = scenario::generate(&world, seed);
    eprintln!(
        "generated in {:.2}s: {} buildings, {} hedges, {} trees, {} foliage blobs, {} craters, {} bridges",
        t0.elapsed().as_secs_f32(),
        world.buildings.len(),
        world.hedges.len(),
        world.scatter.trees.len(),
        world.scatter.foliage.len(),
        world.scatter.craters.len(),
        world.bridges.len()
    );

    let t1 = std::time::Instant::now();
    let baked = bake::bake(&world, tex);
    eprintln!("baked {tex}^2 in {:.2}s", t1.elapsed().as_secs_f32());

    let write_err = |what: &str, e: &dyn std::fmt::Display| format!("cannot write {what}: {e}");
    image::save_buffer(
        out.join("albedo.png"),
        &baked.albedo,
        tex as u32,
        tex as u32,
        image::ExtendedColorType::Rgba8,
    )
    .map_err(|e| write_err("albedo.png", &e))?;
    image::save_buffer(
        out.join("rough.png"),
        &baked.rough,
        tex as u32,
        tex as u32,
        image::ExtendedColorType::L8,
    )
    .map_err(|e| write_err("rough.png", &e))?;
    let heights: Vec<u8> = world
        .height
        .h
        .iter()
        .flat_map(|h| h.to_le_bytes())
        .collect();
    std::fs::write(out.join("heights.bin"), heights).map_err(|e| write_err("heights.bin", &e))?;
    let t2 = std::time::Instant::now();
    let write_ply = |name: &str, mesh: &scenery::MeshData| -> Result<(), String> {
        let file = std::fs::File::create(out.join(name)).map_err(|e| write_err(name, &e))?;
        scenery::ply::write(mesh, &mut std::io::BufWriter::new(file))
            .map_err(|e| write_err(name, &e))
    };
    for layer in scenery::build(&world) {
        let mesh = layer.merged();
        let name = format!("{}.ply", layer.layer.name());
        write_ply(&name, &mesh)?;
        eprintln!("{name}: {} triangles", mesh.triangle_count());
    }
    let crowns = foliage::foliage(&world);
    for (v, proto) in (0..).zip(&crowns.protos) {
        write_ply(&proto_file(v), proto)?;
    }
    let file =
        std::fs::File::create(out.join("foliage.bin")).map_err(|e| write_err("foliage.bin", &e))?;
    foliage::write_instances(&crowns.instances, &mut std::io::BufWriter::new(file))
        .map_err(|e| write_err("foliage.bin", &e))?;
    eprintln!(
        "foliage.bin: {} instances of {} crowns",
        crowns.instances.len(),
        crowns.protos.len()
    );
    eprintln!("meshes in {:.2}s", t2.elapsed().as_secs_f32());
    let json = serde_json::to_string(&layout(&world, &sc, tex))
        .map_err(|e| write_err("layout.json", &e))?;
    std::fs::write(out.join("layout.json"), json).map_err(|e| write_err("layout.json", &e))?;
    eprintln!("wrote {}", out.display());
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("export_world: {e}");
            ExitCode::FAILURE
        }
    }
}
