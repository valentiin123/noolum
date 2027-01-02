//! A change of tier moves plants and village a little each frame: nothing
//! appears, leaves or changes at once. Its own process: the village is
//! installed when `NOOLUME_VILLAGE` names a cooked one, and the scanned kits
//! of `NOOLUME_KITS` (`scripts/kits_txt.py`) replace plants when it is set.
use lueur_core::math::{look_at, mul, orthographic, perspective_reversed, M4};
use lueur_core::planner::{Plan, Planner};
use lueur_core::village::{self, LEVEL, ORIGIN};
use lueur_core::world::nature::Kit;
use lueur_core::world::terrain::World;
use std::collections::HashMap;
use std::time::Instant;

const W: World = World { seed: 7 };
const DT: f32 = 1.0 / 60.0;

struct View {
    eye: [f32; 3],
    vp: M4,
    lights: [M4; 2],
}

/// Looking north at the village from the south, `z` metres from its origin.
fn view(z: f32) -> View {
    let eye = [ORIGIN.0, LEVEL + 3.0, ORIGIN.1 + z];
    let at = [eye[0], LEVEL + 1.0, eye[2] - 12.0];
    let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, at));
    let light = |half: f32| {
        let sun = lueur_core::game::sun();
        let from = [at[0] + sun[0] * 400.0, at[1] + sun[1] * 400.0, at[2] + sun[2] * 400.0];
        mul(&orthographic(half, 1.0, 900.0), &look_at(from, at))
    };
    View { eye, vp, lights: [light(30.0), light(180.0)] }
}

fn step(p: &mut Planner, out: &mut Plan, tier: u32, v: &View) -> f64 {
    out.hero = [v.eye[0], v.eye[2] - 5.0];
    out.village.step = DT / 0.35;
    let start = Instant::now();
    p.plan(&W, out, tier, v.eye, &v.vp, &v.lights[0], &v.lights[1], &v.lights[0], true);
    let spent = start.elapsed().as_secs_f64() * 1e3;
    for g in out.grass.iter().filter(|g| g.segments > 0) {
        p.record_sown(g.cx, g.cz, g.level, lueur_core::world::meadow::capacity(g.level));
    }
    spent
}

/// Share of pixels of everything well inside the view: plants by place,
/// village by mesh and place.
fn shown(out: &Plan, v: &View, full: &HashMap<(u32, u64), f32>) -> HashMap<(u32, u64), f32> {
    let m = &v.vp;
    let inside = |x: f32, y: f32, z: f32| {
        let c = |r: usize| m[r] * x + m[4 + r] * y + m[8 + r] * z + m[12 + r];
        c(3) > 1.0 && c(0).abs() < 0.9 * c(3) && c(1).abs() < 0.9 * c(3)
    };
    let mut now = HashMap::new();
    for d in &out.props {
        for p in &out.instances[d.first as usize..(d.first + d.count) as usize] {
            let [x, y, z] = [p.rows[0][3], p.rows[1][3], p.rows[2][3]];
            if inside(x, y, z) {
                let f = p.info[2];
                // A negative value keeps the rest of the pattern.
                let at = place(&[x, z]);
                // The last level of some plants leaves by shrinking, its
                // share kept at one: what shows is its size.
                let grown = full.get(&(d.species, at)).map_or(1.0, |&all| (size(p.rows) / all).min(1.0));
                *now.entry((u32::MAX, at)).or_insert(0.0) += grown * if f < 0.0 { 1.0 + f } else { f };
            }
        }
    }
    for d in &out.village.draws {
        for p in &out.village.instances[d.first as usize..(d.first + d.count) as usize] {
            let [x, y, z] = [p.rows[0][3], p.rows[1][3], p.rows[2][3]];
            if inside(x, y, z) {
                let f = p.info[1];
                let share = now.entry((d.mesh, place(p.rows.as_flattened()))).or_insert(0.0);
                *share = f32::max(*share, if f < 0.0 { 1.0 + f } else { f });
            }
        }
    }
    now
}

fn size(rows: [[f32; 4]; 3]) -> f32 {
    rows.iter().map(|r| r[0] * r[0]).sum::<f32>().sqrt()
}

/// The unshrunk size of every plant the walk comes near.
fn full_sizes() -> HashMap<(u32, u64), f32> {
    let (mut p, mut out) = (planner(), Plan::default());
    let mut full = HashMap::new();
    for i in 0..=25 {
        p.cut_to(2);
        step(&mut p, &mut out, 2, &view(40.0 - 4.0 * i as f32));
        for d in &out.props {
            for q in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                let all = full.entry((d.species, place(&[q.rows[0][3], q.rows[2][3]]))).or_insert(0.0);
                *all = f32::max(*all, size(q.rows));
            }
        }
    }
    full
}

fn place(values: &[f32]) -> u64 {
    values.iter().fold(0, |h, v| (h ^ u64::from(v.to_bits())).wrapping_mul(0x100_0000_01b3))
}

fn picture(out: &Plan) -> String {
    let lists = |draws: &[lueur_core::planner::PropDraw]| {
        draws.iter().map(|d| {
            let items = &out.instances[d.first as usize..(d.first + d.count) as usize];
            format!("{} {} {:?}", d.species, d.lod, items.iter().map(|p| (p.rows, p.info)).collect::<Vec<_>>())
        }).collect::<String>()
    };
    let town = out.village.draws.iter().map(|d| {
        let items = &out.village.instances[d.first as usize..(d.first + d.count) as usize];
        format!("{} {:?}", d.mesh, items.iter().map(|p| (p.rows, p.info)).collect::<Vec<_>>())
    }).collect::<String>();
    lists(&out.props) + &lists(&out.near_shadow) + &town
}

/// A planner with the scanned kits, if given.
fn planner() -> Planner {
    let mut p = Planner::new();
    if let Ok(path) = std::env::var("NOOLUME_KITS") {
        let kits: Vec<Kit> = std::fs::read_to_string(path).unwrap().lines().map(kit).collect();
        assert!(!kits.is_empty(), "no scanned kit");
        p.set_kits(&kits);
    }
    p
}

fn kit(line: &str) -> Kit {
    let v: Vec<f32> = line.split_whitespace().map(|x| x.parse().unwrap()).collect();
    let n = |i: usize| v[i] as u32;
    Kit {
        class: n(0),
        meshes: n(1),
        impostor: n(2),
        triangles: [n(3), n(4), n(5)],
        distances: [v[6], v[7]],
        far: v[8],
        height: v[9],
        radius: v[10],
        vertices: [n(11), n(12), n(13)],
        reach: v[14],
        low: [v[15], v[16], v[17]],
        high: [v[18], v[19], v[20]],
    }
}

#[test]
fn a_change_of_tier_never_steps_plants_or_village() {
    if let Ok(path) = std::env::var("NOOLUME_VILLAGE") {
        assert!(village::install(&std::fs::read(path).unwrap()));
    }
    let full = full_sizes();
    let mut failures = Vec::new();
    for (from, to) in [(2, 0), (0, 2), (2, 1), (1, 2), (1, 0), (0, 1)] {
        for walk in [0.0f32, 0.02] {
            let (mut p, mut out) = (planner(), Plan::default());
            let mut z = 40.0;
            for _ in 0..20 {
                step(&mut p, &mut out, from, &view(z));
            }
            let mut last = shown(&out, &view(z), &full);
            // Walking alone hides and shows things (what a house now stands in
            // front of). Two walkers that keep their tier say which.
            let mut held: Vec<_> = [from, to]
                .into_iter()
                .filter(|_| walk > 0.0)
                .map(|tier| {
                    let (mut p, mut out) = (planner(), Plan::default());
                    for _ in 0..20 {
                        step(&mut p, &mut out, tier, &view(z));
                    }
                    let last = shown(&out, &view(z), &full);
                    (tier, p, out, last)
                })
                .collect();
            let start = out.triangles + out.shadow_triangles;
            let (mut ceiling, mut excess) = (start, Vec::new());
            let before = (out.instances.len(), out.village.triangles);
            let (mut worst, mut worst_at, mut moved) = (0.0f32, 0, 0);
            let (mut peak, mut cpu) = (out.triangles + out.shadow_triangles, Vec::new());
            let mut frame = picture(&out);
            for n in 1..=300 {
                z -= walk;
                let v = view(z);
                cpu.push(step(&mut p, &mut out, to, &v));
                let now = shown(&out, &v, &full);
                let mut alone = Vec::new();
                for (tier, p, out, last) in &mut held {
                    step(p, out, *tier, &v);
                    if *tier == from {
                        ceiling = ceiling.max(out.triangles + out.shadow_triangles);
                    }
                    let now = shown(out, &v, &full);
                    alone.push((std::mem::replace(last, now.clone()), now));
                }
                for key in last.keys().chain(now.keys()) {
                    let delta = (now.get(key).unwrap_or(&0.0) - last.get(key).unwrap_or(&0.0)).abs();
                    let walked = alone.iter().any(|(before, after)| {
                        let own = (after.get(key).unwrap_or(&0.0) - before.get(key).unwrap_or(&0.0)).abs();
                        own > delta - 0.05
                    });
                    if delta > worst && !walked {
                        (worst, worst_at) = (delta, n);
                    }
                }
                if n == 1 {
                    println!("{from}->{to} walk {walk}: plants, village {before:?} -> {:?}", (out.instances.len(), out.village.triangles));
                }
                peak = peak.max(out.triangles + out.shadow_triangles);
                excess.push(out.triangles + out.shadow_triangles);
                if walk == 0.0 {
                    let next = picture(&out);
                    if next != frame {
                        moved = n;
                    }
                    frame = next;
                }
                last = now;
            }
            let end = out.triangles + out.shadow_triangles;
            // Frames until nine tenths of what the lower tier saves are gone.
            let relief = excess.iter().rposition(|&t| t > end + start.saturating_sub(end) / 10).map_or(0, |n| n + 1);
            println!("{from}->{to} walk {walk}: image {start} -> {end}, relief {relief}, at 30/60/120: {} {} {}", excess[29], excess[59], excess[119]);
            if to < from && peak > ceiling {
                failures.push(format!("{from}->{to} walk {walk}: {peak} triangles, over the {ceiling} of the tier left"));
            }
            let mean = |s: &[f64]| s.iter().sum::<f64>() / s.len() as f64;
            println!(
                "{from}->{to} walk {walk}: worst {worst:.3} at {worst_at}, last move {moved}, peak {peak} end {end}, cpu ms {:.2} during {:.2} after",
                mean(&cpu[..150]), mean(&cpu[200..])
            );
            if worst > 0.1 {
                failures.push(format!("{from}->{to} walk {walk}: {worst:.3} at frame {worst_at}"));
            }
            if walk == 0.0 {
                let (mut fresh, mut start) = (planner(), Plan::default());
                for _ in 0..20 {
                    step(&mut fresh, &mut start, to, &view(z));
                }
                if moved > 260 {
                    failures.push(format!("{from}->{to}: still moving at frame {moved}"));
                }
                if picture(&out) != picture(&start) {
                    failures.push(format!("{from}->{to}: not the picture of a start at tier {to}"));
                }
            }
        }
    }
    assert!(failures.is_empty(), "{failures:#?}");
}
