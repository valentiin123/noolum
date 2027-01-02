//! Test robot: walks the whole cooked village and checks the hero and the
//! camera against the real triangles, not against the collision shapes.
//! `NOOLUME_VILLAGE=... cargo test --release robot -- --nocapture`

use super::*;
use crate::village::main_camera::MainCamera;
use crate::math::{dot, sub};
use std::collections::{HashMap, VecDeque};

const CELL: f32 = 0.25;
use std::sync::atomic::{AtomicUsize, Ordering};
const BIN: f32 = 0.5;
const DT: f32 = 1.0 / 60.0;

/// The solid triangles of the village, binned in half metre cubes.
struct Oracle {
    ids: Vec<u32>,
    tris: Vec<[V3; 3]>,
    bins: HashMap<[i32; 3], Vec<u32>>,
}

fn bin(p: V3) -> [i32; 3] {
    p.map(|v| (v / BIN).floor() as i32)
}

impl Oracle {
    fn new(all: Vec<([V3; 3], u32)>) -> Self {
        let (tris, ids): (Vec<_>, Vec<_>) = all.into_iter().unzip();
        let mut bins: HashMap<[i32; 3], Vec<u32>> = HashMap::new();
        for (n, t) in tris.iter().enumerate() {
            let lo = bin(std::array::from_fn(|k| t[0][k].min(t[1][k]).min(t[2][k])));
            let hi = bin(std::array::from_fn(|k| t[0][k].max(t[1][k]).max(t[2][k])));
            for x in lo[0]..=hi[0] {
                for y in lo[1]..=hi[1] {
                    for z in lo[2]..=hi[2] {
                        bins.entry([x, y, z]).or_default().push(n as u32);
                    }
                }
            }
        }
        Self { ids, tris, bins }
    }

    /// Whether any triangle comes within `r` of `p`.
    fn near(&self, p: V3, r: f32) -> bool {
        let (lo, hi) = (bin(p.map(|v| v - r)), bin(p.map(|v| v + r)));
        (lo[0]..=hi[0]).any(|x| {
            (lo[1]..=hi[1]).any(|y| {
                (lo[2]..=hi[2]).any(|z| {
                    self.bins.get(&[x, y, z]).is_some_and(|b| b.iter().any(|&n| distance(p, &self.tris[n as usize]) < r))
                })
            })
        })
    }

    /// Whether the segment crosses a triangle.
    fn crosses(&self, a: V3, b: V3) -> bool {
        self.hits(a, b).is_some()
    }

    /// Whether the segment crosses a triangle where it is still drawn: what
    /// `gone` says the shader discards there hides nothing.
    fn hides(&self, a: V3, b: V3, gone: impl Fn(V3) -> bool) -> bool {
        self.first(a, b, gone).is_some()
    }

    /// The instance the segment goes through.
    fn hits(&self, a: V3, b: V3) -> Option<u32> {
        self.first(a, b, |_| false)
    }

    fn first(&self, a: V3, b: V3, gone: impl Fn(V3) -> bool) -> Option<u32> {
        let d = sub(b, a);
        let steps = (dot(d, d).sqrt() / (BIN * 0.5)).ceil().max(1.0) as usize;
        let mut last = [i32::MAX; 3];
        for i in 0..=steps {
            let c = bin(add(a, scale(d, i as f32 / steps as f32)));
            if c == last {
                continue;
            }
            last = c;
            if let Some(&n) = self.bins.get(&c).and_then(|l| l.iter().find(|&&n| meet(a, d, &self.tris[n as usize]).is_some_and(|w| !gone(add(a, scale(d, w)))))) {
                return Some(self.ids[n as usize]);
            }
        }
        None
    }
}

fn cross(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}

fn hit(o: V3, d: V3, t: &[V3; 3]) -> bool {
    meet(o, d, t).is_some()
}

/// Where the segment `o`, `o + d` crosses the triangle, as a share of it.
fn meet(o: V3, d: V3, t: &[V3; 3]) -> Option<f32> {
    let (e1, e2) = (sub(t[1], t[0]), sub(t[2], t[0]));
    let p = cross(d, e2);
    let det = dot(e1, p);
    if det.abs() < 1e-9 {
        return None;
    }
    let s = sub(o, t[0]);
    let u = dot(s, p) / det;
    let q = cross(s, e1);
    let v = dot(d, q) / det;
    let w = dot(e2, q) / det;
    (u >= 0.0 && v >= 0.0 && u + v <= 1.0 && (0.0..=1.0).contains(&w)).then_some(w)
}

/// Distance from a point to a triangle (Ericson, closest point).
fn distance(p: V3, t: &[V3; 3]) -> f32 {
    let [a, b, c] = *t;
    let (ab, ac, ap) = (sub(b, a), sub(c, a), sub(p, a));
    let (d1, d2) = (dot(ab, ap), dot(ac, ap));
    let len = |q: V3| dot(sub(p, q), sub(p, q)).sqrt();
    if d1 <= 0.0 && d2 <= 0.0 {
        return len(a);
    }
    let bp = sub(p, b);
    let (d3, d4) = (dot(ab, bp), dot(ac, bp));
    if d3 >= 0.0 && d4 <= d3 {
        return len(b);
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        return len(add(a, scale(ab, d1 / (d1 - d3))));
    }
    let cp = sub(p, c);
    let (d5, d6) = (dot(ab, cp), dot(ac, cp));
    if d6 >= 0.0 && d5 <= d6 {
        return len(c);
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        return len(add(a, scale(ac, d2 / (d2 - d6))));
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && d4 >= d3 && d5 >= d6 {
        return len(add(b, scale(sub(c, b), (d4 - d3) / (d4 - d3 + d5 - d6))));
    }
    let k = 1.0 / (va + vb + vc);
    len(add(a, add(scale(ab, vb * k), scale(ac, vc * k))))
}

#[derive(Default, Debug)]
struct Tally {
    cells: usize,
    rooms_entered: usize,
    rooms: usize,
    stuck: usize,
    trapped: usize,
    through_wall: usize,
    through_wall_jumping: usize,
    fell: usize,
    views: usize,
    eye_in_geometry: usize,
    hero_hidden: usize,
    under_ground: usize,
    short_arm: usize,
    short_arm_indoors: usize,
    turn_jumps: usize,
    /// Backwards by more than 0.5 m in one frame: never allowed.
    leaps_out: usize,
    turn_frames: usize,
    walk_jumps: usize,
    walk_frames: usize,
}

fn length(v: V3) -> f32 {
    dot(v, v).sqrt()
}

fn head(p: &Player) -> V3 {
    [p.x, p.height + 0.75, p.z]
}

#[derive(Default)]
struct Tried {
    ends: Vec<Player>,
    moved: f32,
    through_wall: usize,
    jumping: usize,
    fell: usize,
    crossed: Vec<u32>,
}

/// Most places the finer search tries for one room.
const SEARCH: usize = 20_000;

/// Every place the finer search tried, with what its moves did: counted like
/// the places of the grid.
type Searched = Vec<((f32, f32, f32), Tried)>;

/// Best first towards room `room` from `from`, a place per `fine` cell.
/// Whether a move ends in the room (and where), and all that was tried.
#[allow(clippy::too_many_arguments)]
fn search(
    site: &village::Site,
    w: &World,
    oracle: &Oracle,
    start: Player,
    speed: f32,
    room: usize,
    from: &[(f32, f32, f32)],
    mut seen: std::collections::HashSet<(i32, i32, i32)>,
    fine: impl Fn(&Player) -> (i32, i32, i32),
) -> (Option<(f32, f32, f32)>, Searched) {
    let [rx, rz, floor] = site.volume_floor(room);
    let far = |p: (f32, f32, f32)| (((p.0 - rx).hypot(p.1 - rz) + 2.0 * (p.2 - floor).abs()) * 1000.0) as u32;
    let mut places = from.to_vec();
    let mut queue: std::collections::BinaryHeap<_> = places.iter().enumerate().map(|(n, &p)| std::cmp::Reverse((far(p), n))).collect();
    let cores = std::thread::available_parallelism().map_or(1, |n| n.get());
    let mut tried = Searched::new();
    while !queue.is_empty() && tried.len() < SEARCH {
        let wave: Vec<usize> = std::iter::from_fn(|| queue.pop().map(|q| q.0.1)).take(cores).collect();
        let found: Vec<Tried> = std::thread::scope(|s| {
            let jobs: Vec<_> = wave.iter().map(|&n| (n, places[n])).map(|(n, p)| s.spawn(move || try_moves(site, w, oracle, start, speed, n, p))).collect();
            jobs.into_iter().map(|j| j.join().unwrap()).collect()
        });
        let mut entry = None;
        for p in found.iter().flat_map(|f| &f.ends) {
            if site.outside(p.x, p.z) > 0.0 {
                continue;
            }
            if entry.is_none() && site.in_volume(room, p.x, p.height, p.z) {
                entry = Some((p.x, p.z, p.height));
            }
            if seen.insert(fine(p)) {
                queue.push(std::cmp::Reverse((far((p.x, p.z, p.height)), places.len())));
                places.push((p.x, p.z, p.height));
            }
        }
        tried.extend(wave.iter().map(|&n| places[n]).zip(found));
        if entry.is_some() {
            return (entry, tried);
        }
    }
    (None, tried)
}

/// The eight moves tried from place `n`.
fn try_moves(site: &village::Site, w: &World, oracle: &Oracle, start: Player, speed: f32, n: usize, (x, z, y): (f32, f32, f32)) -> Tried {
    let mut found = Tried::default();
        let mut p = start;
        for k in 0..8 {
            let yaw = k as f32 * std::f32::consts::FRAC_PI_4;
            p.restore(w, x, y, z, yaw);
            let jumping = k % 2 == 0 && (n % 5 == 0);
            let fast = if n % 3 == 0 { speed * 0.3 } else { speed };
            let frames = if jumping { 40 } else if n % 3 == 0 { 24 } else { 8 };
            for f in 0..frames {
                let from = [p.x, p.height + 0.55, p.z];
                p.jump(jumping && f < 20);
                p.step(w, DT, [0.0, 1.0], [0.0; 2], fast);
                let to = [p.x, p.height + 0.55, p.z];
                if let Some(i) = oracle.hits(from, to) {
                    if std::env::var("ROBOT_CROSS").is_ok() {
                        let d = sub(to, from);
                        let tri = oracle.tris.iter().zip(&oracle.ids).find(|p| *p.1 == i && hit(from, d, p.0)).unwrap().0;
                        let n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]));
                        let n = scale(n, 1.0 / dot(n, n).sqrt());
                        let lo: V3 = std::array::from_fn(|k| tri[0][k].min(tri[1][k]).min(tri[2][k]));
                        let hi: V3 = std::array::from_fn(|k| tri[0][k].max(tri[1][k]).max(tri[2][k]));
                        let v = |p: V3| format!("{:.2} {:.2} {:.2}", p[0] - village::ORIGIN.0, p[1] - village::LEVEL, p[2] - village::ORIGIN.1);
                        println!("CROSS {} {i} from {} to {} n {:.1} {:.1} {:.1} lo {} hi {}", jumping as u8, v(from), v(to), n[0], n[1], n[2], v(lo), v(hi));
                    }
                    if jumping {
                        found.jumping += 1;
                    } else {
                        found.through_wall += 1;
                        found.crossed.push(i);
                    }
                }
                if p.height < site.surface(p.x, p.z).unwrap_or(0.0) - 0.6 {
                    found.fell += 1;
                }
            }
            found.moved = found.moved.max((p.x - x).hypot(p.z - z));
            // Settle before the cell is written down.
            for _ in 0..30 {
                p.jump(false);
                p.step(w, DT, [0.0; 2], [0.0; 2], speed);
            }
            found.ends.push(p);
        }
    found
}

/// Places where the drawn body, an ellipse at two heights, reaches through a
/// triangle: on the walker's axis, then where `fit` draws it.
fn body_in_walls(site: &village::Site, oracle: &Oracle, at: &[(f32, f32, f32)]) {
    let half = crate::character::BODY_HALF;
    let (mut raw, mut fitted, mut tried, mut narrow) = (0, 0, 0, 1.0_f32);
    for (n, &(x, z, y)) in at.iter().enumerate() {
        let heading = (n % 8) as f32 * std::f32::consts::FRAC_PI_4;
        let (sin, cos) = heading.sin_cos();
        let ([dx, dz], wide) = site.fit(x, z, y, heading, half);
        narrow = narrow.min(wide);
        let enters = |cx: f32, cz: f32, wide: f32| {
            [0.4, 0.65].iter().any(|up| {
                (0..16).any(|k| {
                    let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_8).sin_cos();
                    let (side, ahead) = (c * half[0] * wide, s * half[1] * wide);
                    oracle.crosses([cx, y + up, cz], [cx + side * cos + ahead * sin, y + up, cz - side * sin + ahead * cos])
                })
            })
        };
        raw += usize::from(enters(x, z, 1.0));
        fitted += usize::from(enters(x + dx, z + dz, wide) || oracle.crosses([x, y + 0.55, z], [x + dx, y + 0.55, z + dz]));
        tried += 1;
    }
    println!("ROBOT body in walls: {raw} on the axis, {fitted} drawn, of {tried} places; narrowest {narrow:.2}");
}

/// Whether walking alone leads from the ground floor of a house, at `(x, z,
/// y)`, up to its floor at `goal`: cells of 8 cm, sixteen headings.
fn climbs(w: &World, x: f32, z: f32, y: f32, goal: f32) -> bool {
    let mut p = Player::new(w);
    p.restore(w, x, y, z, 0.0);
    let (x0, z0) = (p.x, p.z);
    let key = |p: &Player| ((p.x / 0.08).round() as i32, (p.z / 0.08).round() as i32, (p.height / 0.12).round() as i32);
    let mut seen = std::collections::HashSet::from([key(&p)]);
    let mut queue = VecDeque::from([(p.x, p.z, p.height)]);
    while let Some((x, z, y)) = queue.pop_front() {
        if (y - goal).abs() < 0.06 {
            return true;
        }
        for k in 0..16 {
            p.restore(w, x, y, z, k as f32 * std::f32::consts::FRAC_PI_8);
            for _ in 0..10 {
                p.jump(false);
                p.step(w, DT, [0.0, 1.0], [0.0; 2], 1.6);
            }
            if (p.x - x0).hypot(p.z - z0) < 5.0 && seen.insert(key(&p)) {
                queue.push_back((p.x, p.z, p.height));
            }
        }
    }
    false
}

/// The rooms the walker itself, on foot and without jumping, cannot get into
/// from the way in: its own steps, in twelve headings from every place found.
fn unreached(site: &village::Site, w: &World) -> Vec<usize> {
    let mut base = Player::new(w);
    base.restore(w, village::ORIGIN.0 + 0.2, village::LEVEL, village::ORIGIN.1 + 21.0, 0.0);
    let key = |p: &Player| ((p.x / 0.14).round() as i32, (p.z / 0.14).round() as i32, (p.height / 0.15).round() as i32);
    let mut seen = std::collections::HashSet::from([key(&base)]);
    let mut queue = vec![(base.x, base.z, base.height)];
    let mut got = vec![false; site.volume_count()];
    let mut left = got.len();
    while let Some((x, z, y)) = queue.pop() {
        for (n, g) in got.iter_mut().enumerate() {
            if !*g && site.in_volume(n, x, y, z) {
                *g = true;
                left -= 1;
            }
        }
        if left == 0 || seen.len() > 600_000 {
            break;
        }
        for k in 0..12 {
            let mut p = base;
            (p.x, p.z, p.height) = (x, z, y);
            p.heading = k as f32 * std::f32::consts::TAU / 12.0;
            p.yaw = p.heading;
            let f = forward(p.heading);
            p.velocity = [f[0] * 1.8, f[1] * 1.8];
            for _ in 0..12 {
                p.tick(w, 1.0 / 120.0, [0.0, 1.0], false, 1.8);
            }
            if p.grounded && site.outside(p.x, p.z) == 0.0 && seen.insert(key(&p)) {
                queue.push((p.x, p.z, p.height));
            }
        }
    }
    println!("ROBOT reach cells {}", seen.len());
    // The flood is coarse on narrow flights: an upper floor it missed is tried
    // again from the floor below it, which the flood did reach.
    let shut: Vec<usize> = (0..got.len()).filter(|&n| !got[n]).collect();
    shut.into_iter()
        .filter(|&n| {
            let up = site.volume_floor(n);
            !(0..got.len()).any(|m| {
                let low = site.volume_floor(m);
                got[m] && (low[0] - up[0]).hypot(low[1] - up[1]) < 0.3 && low[2] < up[2] - 0.5 && climbs(w, low[0], low[1], low[2], up[2])
            })
        })
        .collect()
}

/// The walls the robot forgives must also be discarded by the village fragments,
/// solid and leaf: `cut_away` defined is not `cut_away` called. And the
/// renderer must take the fading pipeline as soon as a room is open.
#[test]
fn the_village_fragments_cut_what_the_robot_forgives() {
    let shader = include_str!("../../engine/Shaders/Scene.metal");
    for name in ["village_fade_fragment", "village_leaf_fragment"] {
        let start = shader.find(&format!("fragment Surface {name}(")).unwrap_or_else(|| panic!("no {name}"));
        let body = &shader[start..start + shader[start..].find("\n}").unwrap()];
        assert!(body.contains("|| cut_away(in.world, u, in.position.xy)) { discard_fragment(); }"), "{name} draws the walls");
    }
    let renderer = include_str!("../../engine/Sources/NoolumeEngine/Renderer.swift");
    assert!(renderer.contains("f.uniforms.room.2.2 > 0 ? set.villageFade : set.village"), "an open room is drawn solid");
    // The same for what the open country grows.
    for name in ["nature_fade_fragment", "nature_leaf_fragment", "impostor_fragment"] {
        let start = shader.find(&format!("fragment Surface {name}(")).unwrap_or_else(|| panic!("no {name}"));
        let body = &shader[start..start + shader[start..].find("\n}").unwrap()];
        assert!(body.contains("|| cut_away(in.world, u, in.position.xy)) { discard_fragment(); }"), "{name} hides the walker");
    }
    assert!(shader.contains("if (cut && (faded(in.fade, in.position.xy, fract(u.screen.x)) || cut_away("), "plants hide the walker");
    assert!(renderer.contains("let cutOpen = f.uniforms.cut.3 > 0 || f.uniforms.room.2.2 > 0\n"), "an open room is not an open view");
    assert!(renderer.contains("cutOpen ? set.natureFade : set.natureSolid"), "rocks are drawn solid over the walker or an open room");
    // Only the instances the planner marks (bit 3) discard; that none it
    // leaves solid is reached: `nothing_the_cut_reaches_is_drawn_solid`.
    assert!(renderer.contains("!mesh.holes && d.lod & 8 == 0\n"), "plants are drawn solid over the walker or an open room");
    // Rocks and trunks: the unmarked ones solid, then the marked ones.
    assert!(renderer.contains("if cuts.map({ $0 != (d.lod & 8 != 0) }) ?? false { continue }\n"), "the marked rocks are not told apart");
    assert!(renderer.contains("e.setRenderPipelineState(set.natureSolid)\n            drawScanned(e, props, foliage: false, faded: false, textured: true, cuts: false)\n            e.setRenderPipelineState(cutOpen ? set.natureFade : set.natureSolid)\n            drawScanned(e, props, foliage: false, faded: false, textured: true, cuts: true)\n"), "rocks are drawn solid over the walker or an open room");
    // The volumes `Cut` rounds outwards: change both together.
    for limit in ["smoothstep(0.4, 0.6, length(from))", "smoothstep(0.45, 0.75,", "far - 0.6, far - 0.35", "room[2].xxyy - 0.3", "room[3].y - 0.3", "room[3].w - 1.0, room[3].w"] {
        assert!(shader.contains(limit), "the cut moved: {limit}");
    }
}

/// The stairs of two houses, walked finely: every move from every place
/// reached from their ground floor, and nothing drawn gone through.
#[test]
fn nothing_is_crossed_on_the_stairs_indoors() {
    let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
    if std::env::var_os("ROBOT_ALONE").is_none() {
        let name = "player::robot::nothing_is_crossed_on_the_stairs_indoors";
        let status = std::process::Command::new(std::env::current_exe().unwrap())
            .args([name, "--exact", "--nocapture"]).env("ROBOT_ALONE", "1").status().unwrap();
        assert!(status.success(), "ROBOT failed in its own process");
        return;
    }
    let file = std::fs::read(path).unwrap();
    let data = crate::pack::load(&file).unwrap();
    assert!(village::install(&data));
    let site = village::site().unwrap();
    let w = World { seed: 7 };
    let oracle = Oracle::new(site.solid_triangles(&data));
    let start = Player::new(&w);
    let key = |p: &Player| ((p.x / 0.1).round() as i32, (p.z / 0.1).round() as i32, (p.height / 0.2).round() as i32);
    let mut wrong = Vec::new();
    for (px, pz) in [(4.1, 4.7), (4.2, 14.6)] {
        let (cx, cz) = (px + village::ORIGIN.0, pz + village::ORIGIN.1);
        let (sx, sz) = site.nearest_free(cx, cz, village::LEVEL);
        let mut queue = VecDeque::from([(sx, sz, village::LEVEL)]);
        let mut seen = std::collections::HashSet::new();
        let (mut n, mut walking, mut jumping, mut high) = (0, 0, 0, 0.0_f32);
        while let Some(from) = queue.pop_front() {
            // Running, slow, and with jumps: the robot's three gaits.
            let tried = [1, 5, 0].map(|gait| try_moves(site, &w, &oracle, start, 4.2, gait, from));
            n += 1;
            walking += tried.iter().map(|f| f.through_wall).sum::<usize>();
            jumping += tried.iter().map(|f| f.jumping).sum::<usize>();
            for p in tried.into_iter().flat_map(|f| f.ends) {
                if (p.x - cx).hypot(p.z - cz) < 1.6 && seen.insert(key(&p)) {
                    high = high.max(p.height - village::LEVEL);
                    queue.push_back((p.x, p.z, p.height));
                }
            }
        }
        println!("STAIRS {px} {pz}: {n} places up to {high:.2} m, {walking} crossings walking, {jumping} jumping");
        // The stairs were climbed: a run that stays on the floor proves nothing.
        assert!(n > 100 && high > 0.9, "ROBOT the stairs were not walked");
        wrong.push((walking, jumping));
    }
    assert_eq!(wrong, [(0, 0), (0, 0)], "ROBOT crossings on the stairs");
}

#[test]
fn robot_walks_the_cooked_village() {
    let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
    // `room_cover` stands for this line of the shader: without it, the walls
    // the robot no longer counts would be drawn.
    let shader = include_str!("../../engine/Shaders/Scene.metal");
    assert!(shader.contains("max(cut_line(world, u.eye, u.cut), cut_room(world, u.room))"), "ROBOT the shader no longer cuts the room");
    // The village is installed for the life of the process and changes the
    // world under the other tests: the robot takes a process of its own.
    if std::env::var_os("ROBOT_ALONE").is_none() {
        let name = "player::robot::robot_walks_the_cooked_village";
        let status = std::process::Command::new(std::env::current_exe().unwrap())
            .args([name, "--exact", "--nocapture"]).env("ROBOT_ALONE", "1").status().unwrap();
        assert!(status.success(), "ROBOT failed in its own process");
        return;
    }
    let file = std::fs::read(path).unwrap();
    let data = crate::pack::load(&file).unwrap();
    // `ROBOT_SEAL=n`: room `n` is really shut, and must be reported so.
    match std::env::var("ROBOT_SEAL").ok().map(|v| v.parse().unwrap()) {
        Some(n) => assert!(village::install_sealed(&data, n)),
        None => assert!(village::install(&data)),
    }
    let site = village::site().unwrap();
    let w = World { seed: 7 };
    let oracle = Oracle::new(site.solid_triangles(&data));
    let mut t = Tally::default();
    let speed = 4.2;

    // Every room must be joined to the way in by ground the walker may stand
    // on: cells of 8 cm, steps up and down as walked. `ROBOT_REACH=1`: only this.
    if std::env::var_os("ROBOT_FLOOD").is_some() {
        let key = |p: (f32, f32, f32)| ((p.0 / 0.07).round() as i32, (p.1 / 0.07).round() as i32, (p.2 / 0.15).round() as i32);
        let start = (village::ORIGIN.0 + 0.2, village::ORIGIN.1 + 21.0, village::LEVEL);
        let start = (start.0, start.1, site.support(start.0, start.1, start.2, start.2));
        let mut seen = std::collections::HashSet::from([key(start)]);
        let mut queue = vec![start];
        let mut got = vec![false; site.volume_count()];
        while let Some((x, z, y)) = queue.pop() {
            for (n, g) in got.iter_mut().enumerate() {
                *g |= site.in_volume(n, x, y, z);
            }
            for k in 0..8 {
                let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
                let (nx, nz) = site.walk(x, z, y, c * 0.08, s * 0.08);
                let next = (nx, nz, site.support(nx, nz, y, y));
                if site.outside(nx, nz) == 0.0 && seen.insert(key(next)) {
                    queue.push(next);
                }
            }
        }
        for n in (0..got.len()).filter(|&n| !got[n]) {
            println!("FLOOD shut {}", site.volume_name(n));
        }
        println!("FLOOD {} of {} cells {}", got.iter().filter(|g| **g).count(), got.len(), seen.len());
        return;
    }
    if std::env::var_os("ROBOT_REACH").is_some() {
        let shut = unreached(site, &w);
        for &i in &shut {
            println!("ROBOT no way on foot to room {}", site.volume_name(i));
        }
        println!("ROBOT reach {} of {}", site.volume_count() - shut.len(), site.volume_count());
        return;
    }

    // A coarser grid to look for faults quickly (`ROBOT_CELL=0.5`).
    let cell: f32 = std::env::var("ROBOT_CELL").ok().and_then(|v| v.parse().ok()).unwrap_or(CELL);

    // `ROBOT_CLIMB="name:x z y:goal_y|…"`: every way from a place, on foot only and
    // on a fine grid, until the height `goal_y` is reached (or nothing is left).
    if let Ok(list) = std::env::var("ROBOT_CLIMB") {
        for item in list.split('|') {
            let mut parts = item.split(':');
            let (name, at, goal) = (parts.next().unwrap(), parts.next().unwrap(), parts.next().unwrap().parse::<f32>().unwrap());
            let v: Vec<f32> = at.split(' ').map(|v| v.parse().unwrap()).collect();
            let (x0, z0, y0) = (v[0] + village::ORIGIN.0, v[1] + village::ORIGIN.1, v[2] + village::LEVEL);
            let mut p = Player::new(&w);
            p.restore(&w, x0, y0, z0, 0.0);
            let key = |p: &Player| ((p.x / 0.08).round() as i32, (p.z / 0.08).round() as i32, (p.height / 0.12).round() as i32);
            let mut seen = std::collections::HashSet::from([key(&p)]);
            let mut queue = VecDeque::from([(p.x, p.z, p.height)]);
            let mut done = false;
            while let Some((x, z, y)) = queue.pop_front() {
                if (y - village::LEVEL - goal).abs() < 0.06 {
                    done = true;
                    break;
                }
                for k in 0..16 {
                    p.restore(&w, x, y, z, k as f32 * std::f32::consts::FRAC_PI_8);
                    for _ in 0..10 {
                        p.jump(false);
                        p.step(&w, DT, [0.0, 1.0], [0.0; 2], 1.6);
                    }
                    if (p.x - x0).hypot(p.z - z0) < 5.0 && seen.insert(key(&p)) {
                        queue.push_back((p.x, p.z, p.height));
                    }
                }
            }
            println!("CLIMB {name} {} {}", if done { "yes" } else { "NO" }, seen.len());
        }
        return;
    }
    // `ROBOT_PROBE="x z y"` (village coordinates): where each move from there ends.
    if let Ok(at) = std::env::var("ROBOT_PROBE") {
        let v: Vec<f32> = at.split(' ').map(|v| v.parse().unwrap()).collect();
        let (x, z, y) = (v[0] + village::ORIGIN.0, v[1] + village::ORIGIN.1, v[2] + village::LEVEL);
        let speed = 3.8;
        let mut p = Player::new(&w);
        println!("PROBE free {} surface {:?} ceiling {:.2} outside {:.2}", site.free(x, z, y), site.surface(x, z).map(|g| g - village::LEVEL), site.ceiling(x, z, y) - village::LEVEL, site.outside(x, z));
        for k in 0..8 {
            let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
            let line: String = (1..=7).map(|i| {
                let at = |i: i32| (x + c * 0.08 * i as f32, y, z + s * 0.08 * i as f32);
                format!("{}{} ", if site.enters(at(i - 1), at(i)) { 'V' } else { '.' }, if site.free(at(i).0, at(i).2, y) { '.' } else { 'B' })
            }).collect();
            println!("PROBE line {c:.1} {s:.1}: {line} solid {}", site.in_solid(x, y, z));
        }
        for k in 0..16 {
            p.restore(&w, x, y, z, (k % 8) as f32 * std::f32::consts::FRAC_PI_4);
            for f in 0..if k >= 8 { 40 } else { 24 } {
                p.jump(k >= 8 && f < 20);
                p.step(&w, DT, [0.0, 1.0], [0.0; 2], speed);
            }
            for _ in 0..30 {
                p.jump(false);
                p.step(&w, DT, [0.0; 2], [0.0; 2], speed);
            }
            println!("PROBE {k} -> {:.2} {:.2} y {:.2}", p.x - village::ORIGIN.0, p.z - village::ORIGIN.1, p.height - village::LEVEL);
        }
        return;
    }
    // The places found are kept in `ROBOT_SPOTS`, to measure the camera again
    // without searching.
    let cache = std::env::var("ROBOT_SPOTS").ok();
    let cached = cache.as_ref().and_then(|f| std::fs::read_to_string(f).ok());
    let mut moves = Vec::new();
    let spots: Vec<(f32, f32, f32)> = match cached {
        Some(text) => text.lines().map(|l| {
            let v: Vec<f32> = l.split(' ').map(|v| v.parse().unwrap()).collect();
            (v[0], v[1], v[2])
        }).collect(),
        None => {
    // Reachable ground, by walking, running and jumping in eight directions.
    let key = |p: &Player| ((p.x / cell).round() as i32, (p.z / cell).round() as i32, (p.height / 0.8).round() as i32);
    let start = Player::new(&w);
    let mut ids = HashMap::from([(key(&start), 0usize)]);
    let mut at = vec![(start.x, start.z, start.height)];
    let mut back: Vec<Vec<usize>> = vec![Vec::new()];
    let mut queue = VecDeque::from([0usize]);
    let mut p = start;
    let rooms = site.volume_count();
    // Ends the grid drops because their cell is already taken, kept for the
    // rooms it misses.
    let fine = |p: &Player| ((p.x / (cell * 0.5)).round() as i32, (p.z / (cell * 0.5)).round() as i32, (p.height / 0.2).round() as i32);
    let mut seen_fine = std::collections::HashSet::from([fine(&start)]);
    let mut spare: Vec<(f32, f32, f32)> = Vec::new();
    let mut entered = vec![false; rooms];
    let mut crossed = HashMap::new();
    let clock = std::time::Instant::now();
    // Breadth first, one wave at a time shared between the cores, then written
    // down in order: the same places as one thread would find.
    let cores = std::thread::available_parallelism().map_or(1, |n| n.get());
    while !queue.is_empty() {
        let wave: Vec<(usize, (f32, f32, f32))> = queue.drain(..).map(|n| (n, at[n])).collect();
        eprintln!("BFS {}/{} {:.0?}", wave[0].0, at.len(), clock.elapsed());
        let share = wave.len().div_ceil(cores);
        let tried: Vec<Tried> = std::thread::scope(|s| {
            let jobs: Vec<_> = wave
                .chunks(share)
                .map(|part| {
                    let (w, oracle) = (&w, &oracle);
                    s.spawn(move || part.iter().map(|&(n, from)| try_moves(site, w, oracle, start, speed, n, from)).collect::<Vec<_>>())
                })
                .collect();
            jobs.into_iter().flat_map(|j| j.join().unwrap()).collect()
        });
        for (&(n, (x, z, y)), found) in wave.iter().zip(tried) {
            t.through_wall += found.through_wall;
            t.through_wall_jumping += found.jumping;
            t.fell += found.fell;
            for i in found.crossed {
                *crossed.entry(i).or_insert(0u32) += 1;
            }
            for p in found.ends {
                if site.outside(p.x, p.z) > 0.0 {
                    continue;
                }
                for (i, e) in entered.iter_mut().enumerate() {
                    *e |= site.in_volume(i, p.x, p.height, p.z);
                }
                if seen_fine.insert(fine(&p)) && ids.contains_key(&key(&p)) {
                    spare.push((p.x, p.z, p.height));
                }
                let next = *ids.entry(key(&p)).or_insert_with(|| {
                    at.push((p.x, p.z, p.height));
                    back.push(Vec::new());
                    queue.push_back(at.len() - 1);
                    at.len() - 1
                });
                back[next].push(n);
            }
            if found.moved < 0.12 {
                println!("ROBOT stuck at {:.2} {:.2} y {:.2} moved {:.3} free {}", x - village::ORIGIN.0, z - village::ORIGIN.1, y - village::LEVEL, found.moved, site.free(x, z, y));
                t.stuck += 1;
            }
            assert!(at.len() < 200_000);
        }
    }
    body_in_walls(site, &oracle, &at);
    // One place per cell depends on the order of the walk: a room it missed is
    // searched again, nearest first, from the dropped ends. Same moves, same
    // test of being in the room, and the same faults: its places join the
    // graph (trapped) and the camera's places.
    let mut extra: HashMap<_, usize> = HashMap::new();
    let mut entries = Vec::new();
    for (i, e) in entered.iter_mut().enumerate().filter(|e| !*e.1) {
        let (entry, tried) = search(site, &w, &oracle, start, speed, i, &spare, seen_fine.clone(), fine);
        *e = entry.is_some();
        entries.extend(entry);
        println!("ROBOT finer search of room {}: {} after {} places", site.volume_name(i), if *e { "entered" } else { "NOT entered" }, tried.len());
        let faults = |t: &Tally| [t.stuck, t.fell, t.through_wall, t.through_wall_jumping];
        let before = faults(&t);
        for ((x, z, y), found) in tried {
            let mut node = |p: (f32, f32, f32), key: (i32, i32, i32), fine: (i32, i32, i32)| {
                // A coarse cell stands for its own place only.
                if ids.get(&key).is_some_and(|&m| at[m] == p) {
                    return ids[&key];
                }
                *extra.entry(fine).or_insert_with(|| {
                    at.push(p);
                    back.push(Vec::new());
                    ids.entry(key).or_insert(at.len() - 1);
                    at.len() - 1
                })
            };
            let mut here = start;
            (here.x, here.z, here.height) = (x, z, y);
            let n = node((x, z, y), key(&here), fine(&here));
            t.through_wall += found.through_wall;
            t.through_wall_jumping += found.jumping;
            t.fell += found.fell;
            for i in found.crossed {
                *crossed.entry(i).or_insert(0u32) += 1;
            }
            if found.moved < 0.12 {
                println!("ROBOT stuck at {:.2} {:.2} y {:.2} moved {:.3} free {}", x - village::ORIGIN.0, z - village::ORIGIN.1, y - village::LEVEL, found.moved, site.free(x, z, y));
                t.stuck += 1;
            }
            let next: Vec<usize> = found.ends.iter().filter(|p| site.outside(p.x, p.z) == 0.0).map(|p| node((p.x, p.z, p.height), key(p), fine(p))).collect();
            // A move out of the village is a way back, as below.
            if next.len() < found.ends.len() {
                back[0].push(n);
            }
            for m in next {
                back[m].push(n);
            }
            assert!(at.len() < 200_000);
        }
        let after = faults(&t);
        println!("ROBOT finer search faults (stuck, fell, through wall, jumping): {:?}", std::array::from_fn::<usize, 4, _>(|k| after[k] - before[k]));
    }
    t.cells = at.len();
    t.rooms = rooms;
    for (i, _) in entered.iter().enumerate().filter(|e| !e.1) {
        println!("ROBOT room not reached: {}", site.volume_name(i));
    }
    t.rooms_entered = entered.iter().filter(|&&e| e).count();
    // Cells from which the walker never gets back to the start.
    let mut home = vec![false; at.len()];
    let mut queue = VecDeque::from([0usize]);
    home[0] = true;
    while let Some(n) = queue.pop_front() {
        for &m in &back[n] {
            if !home[m] {
                home[m] = true;
                queue.push_back(m);
            }
        }
    }
    // A cell with no way back by the moves sampled is tried again with every
    // move from every place, jumps included.
    for n in 0..at.len() {
        if home[n] {
            continue;
        }
        let (x, z, y) = at[n];
        p.restore(&w, x, y, z, 0.0);
        let mut seen = std::collections::HashSet::from([key(&p)]);
        let mut todo = VecDeque::from([at[n]]);
        'out: while let Some((x, z, y)) = todo.pop_front() {
            for k in 0..16 {
                let jumping = k >= 8;
                p.restore(&w, x, y, z, k as f32 * std::f32::consts::FRAC_PI_4);
                for f in 0..if jumping { 40 } else { 24 } {
                    p.jump(jumping && f < 20);
                    p.step(&w, DT, [0.0, 1.0], [0.0; 2], speed);
                }
                for _ in 0..30 {
                    p.jump(false);
                    p.step(&w, DT, [0.0; 2], [0.0; 2], speed);
                }
                if site.outside(p.x, p.z) > 0.0 || ids.get(&key(&p)).is_some_and(|&m| home[m]) {
                    home[n] = true;
                    break 'out;
                }
                if seen.len() < 1500 && seen.insert(key(&p)) {
                    todo.push_back((p.x, p.z, p.height));
                }
            }
        }
    }
    t.trapped = home.iter().filter(|&&h| !h).count();
    for (n, c) in at.iter().enumerate().filter(|c| !home[c.0]).take(6) {
        for &m in back[n].iter().filter(|&&m| home[m]).take(3) {
            let (x, z, y) = at[m];
            println!("ROBOT into trap from {m} {:.2} {:.2} y {:.2}", x - village::ORIGIN.0, z - village::ORIGIN.1, y - village::LEVEL);
        }
        println!("ROBOT trapped {n} at {:.2} {:.2} y {:.2}", c.0 - village::ORIGIN.0, c.1 - village::ORIGIN.1, c.2 - village::LEVEL);
    }
    let mut crossed: Vec<_> = crossed.into_iter().collect();
    crossed.sort_by_key(|c| std::cmp::Reverse(c.1));
    for (i, n) in crossed.iter().take(12) {
        println!("ROBOT crossed {n} x {}", site.describe(*i));
    }

    // One place per metre and level of the reached cells.
    let mut lattice = HashMap::new();
    for &(x, z, y) in &at {
        lattice.entry((x.round() as i32, z.round() as i32, (y / 0.8).round() as i32)).or_insert((x, z, y));
    }
    let mut found: Vec<_> = lattice.into_iter().collect();
    found.sort_by_key(|s| s.0);
    let mut found: Vec<(f32, f32, f32)> = found.into_iter().map(|s| s.1).collect();
    // The camera is also measured where the finer search got in.
    found.extend(entries.into_iter().filter(|e| !found.contains(e)).collect::<Vec<_>>());
    println!("ROBOT moves {t:?}");
    // Movement alone, blocking in CI: nothing gone through, nobody held.
    if std::env::var("ROBOT_MOVES").is_ok() {
        let faults = [t.stuck, t.trapped, t.fell, t.through_wall, t.through_wall_jumping];
        assert!(faults == [0; 5], "ROBOT stuck, trapped, fell, through wall, jumping: {faults:?}");
        return;
    }
    for (name, v, most) in [("stuck", t.stuck, 0), ("trapped", t.trapped, 0), ("fell", t.fell, 0), ("through wall", t.through_wall, 0), ("through wall jumping", t.through_wall_jumping, 0), ("rooms not entered", t.rooms - t.rooms_entered, 0)] {
        if v > most {
            moves.push(format!("moves {name}: {v} > {most}"));
        }
    }
    if let Some(f) = &cache {
        std::fs::write(f, found.iter().map(|s| format!("{} {} {}\n", s.0, s.1, s.2)).collect::<String>()).unwrap();
    }
    found
        }
    };
    let stride: usize = std::env::var("ROBOT_STRIDE").ok().and_then(|v| v.parse().ok()).unwrap_or(1);
    let spots: Vec<_> = spots.into_iter().step_by(stride).collect();
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get());
    let mut table = Table::default();
    std::thread::scope(|scope| {
        let parts: Vec<_> = (0..threads)
            .map(|k| {
                let (spots, oracle, w) = (&spots, &oracle, &w);
                scope.spawn(move || {
                    let mut table = Table::default();
                    for &spot in spots.iter().skip(k).step_by(threads) {
                        let mut here = Table::default();
                        look_around(site, w, oracle, spot, &mut here);
                        // `ROBOT_PLACES=1`: each faulty place, to compare two versions at the same ones.
                        for (zone, f) in here[1].iter().enumerate() {
                            if f.views > 0 && std::env::var_os("ROBOT_PLACES").is_some() && (f.in_geometry + f.short + f.turn_jumps + f.blind + f.body_blind) > 0 {
                                println!("PLACE {zone} {} {} {} short {} geom {} jumps {} blind {} body {}", spot.0, spot.1, spot.2, f.short, f.in_geometry, f.turn_jumps, f.blind, f.body_blind);
                            }
                        }
                        // `ROBOT_UPSTAIRS=1`: the upper places one by one, to group them by house.
                        let up = &here[1][2];
                        if up.views > 0 && std::env::var("ROBOT_UPSTAIRS").is_ok() {
                            println!("SPOT {} {} {} {} {} {}", spot.0, spot.1, spot.2, up.views, up.short, up.in_geometry);
                        }
                        for (all, one) in table.iter_mut().flatten().zip(here.iter().flatten()) {
                            all.add(one);
                        }
                    }
                    table
                })
            })
            .collect();
        for part in parts {
            for (all, one) in table.iter_mut().flatten().zip(part.join().unwrap().iter().flatten()) {
                all.add(one);
            }
        }
    });
    for (c, camera) in ["main", "branch"].iter().enumerate() {
        for (z, zone) in ["out", "room", "upper"].iter().enumerate() {
            println!("ROBOT {camera} {zone} {}", table[c][z].line());
        }
    }
    for (z, zone) in ["out", "room", "upper"].iter().enumerate() {
        let f = &table[1][z];
        println!("ROBOT shake {zone} frames {} >1cm {} >3cm {} >10cm {} run {} paused {}", f.frames, f.shakes[0], f.shakes[1], f.shakes[2], f.run, f.paused);
    }
    cost(&w, &spots);
    // No measure worse than the camera of `main` at the same places, and none
    // of the faults this one is built to exclude.
    let mut worse = moves;
    for (z, zone) in ["out", "room", "upper"].iter().enumerate() {
        let (main, ours) = (table[0][z].values(), table[1][z].values());
        for (i, name) in NAMES.iter().enumerate() {
            if !matches!(i, 0 | 5 | 7) && ours[i] > main[i] {
                worse.push(format!("{zone} {name}: {} > main {}", ours[i], main[i]));
            }
        }
        for i in [3, 6, 8, 9] {
            if ours[i] > 0 {
                worse.push(format!("{zone} {}: {} > 0", NAMES[i], ours[i]));
            }
        }
    }
    // Nor worse than what this branch reached (docs/tech/camera-collisions.md):
    // geometry, hidden, arm under 0.8 m, seen without the cut. These hold for
    // one cooked village; measure again when the art changes.
    let reached = [[9704, 9150, 11, 26], [3660, 2200, 3095, 0], [1597, 421, 7600, 0]];
    for (z, zone) in ["out", "room", "upper"].iter().enumerate() {
        for (most, i) in reached[z].into_iter().zip([1, 2, 4, 10]) {
            let v = table[1][z].values()[i];
            if v > most {
                worse.push(format!("{zone} {}: {v} > {most} reached", NAMES[i]));
            }
        }
    }
    // The eye going back and forth indoors, no more than in 0.19.0.
    let shakes = table[1][1].shakes[0] + table[1][2].shakes[0];
    if shakes > 627 {
        worse.push(format!("indoor eye back and forth over 1 cm: {shakes} > 627 reached"));
    }
    // The same across one still picture, no more than in 0.19.0.
    let paused = table[1][1].paused + table[1][2].paused;
    if paused > 73 {
        worse.push(format!("indoor eye back after a still picture: {paused} > 73 reached"));
    }
    println!("ROBOT ground in the way {} eye where the wild grows {}", GROUND.load(Ordering::Relaxed), WILD.load(Ordering::Relaxed));
    assert!(worse.is_empty(), "ROBOT {worse:#?}");
}

/// The eye going back and forth about the walker's head: two steps in a row
/// that point against each other, both longer than 1, 3 and 10 cm.
#[derive(Default, Clone, Copy)]
struct Shake {
    offset: Option<V3>,
    step: Option<V3>,
    run: usize,
    before: Option<V3>,
}

impl Shake {
    fn see(&mut self, offset: V3, faults: &mut Faults) {
        let step = self.offset.replace(offset).map(|was| sub(offset, was));
        if let (Some(a), Some(m), Some(b)) = (self.before, self.step, step) {
            let back = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < 0.0;
            faults.paused += usize::from(back && length(m) <= 0.01 && length(a).min(length(b)) > 0.01);
        }
        self.before = self.step;
        let (Some(a), Some(b)) = (std::mem::replace(&mut self.step, step), step) else { return };
        let back = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < 0.0;
        let short = length(a).min(length(b));
        faults.frames += 1;
        for (n, most) in faults.shakes.iter_mut().zip([0.01, 0.03, 0.1]) {
            *n += usize::from(back && short > most);
        }
        self.run = if back && short > 0.01 { self.run + 1 } else { 0 };
        faults.run = faults.run.max(self.run);
    }
}

/// Camera faults of one camera in one kind of place.
#[derive(Default, Clone, Copy)]
struct Faults {
    paused: usize,
    frames: usize,
    shakes: [usize; 3],
    run: usize,
    views: usize,
    in_geometry: usize,
    hidden: usize,
    under: usize,
    short: usize,
    turn_frames: usize,
    turn_jumps: usize,
    walk_frames: usize,
    walk_jumps: usize,
    leaps_out: usize,
    /// In geometry or hidden while the view is not cut open: what is seen.
    blind: usize,
    /// The same two for the body, 0.3 m above the feet: what a low wall or a
    /// fence hides while the head shows.
    body_hidden: usize,
    body_blind: usize,
}

const NAMES: [&str; 13] = ["views", "geom", "hidden", "under", "short", "turn", "turn jumps", "walk", "walk jumps", "leaps", "blind", "body hidden", "body blind"];

/// By camera (main, branch) and place (street, ground floor room, upper room).
type Table = [[Faults; 3]; 2];

impl Faults {
    fn values(&self) -> [usize; 13] {
        [self.views, self.in_geometry, self.hidden, self.under, self.short, self.turn_frames, self.turn_jumps, self.walk_frames, self.walk_jumps, self.leaps_out, self.blind, self.body_hidden, self.body_blind]
    }

    fn add(&mut self, o: &Self) {
        let v: [usize; 13] = std::array::from_fn(|i| self.values()[i] + o.values()[i]);
        let [views, in_geometry, hidden, under, short, turn_frames, turn_jumps, walk_frames, walk_jumps, leaps_out, blind, body_hidden, body_blind] = v;
        let frames = self.frames + o.frames;
        let shakes = std::array::from_fn(|i| self.shakes[i] + o.shakes[i]);
        let run = self.run.max(o.run);
        let paused = self.paused + o.paused;
        *self = Self { views, in_geometry, hidden, under, short, turn_frames, turn_jumps, walk_frames, walk_jumps, leaps_out, blind, body_hidden, body_blind, frames, shakes, run, paused };
    }

    fn line(&self) -> String {
        let v = self.values();
        format!("views {} geom {} hidden {} under {} short {} | turn {} jumps {} | walk {} jumps {} leaps {} blind {} | body hidden {} blind {}", v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12])
    }

    /// `room` is the walker whose opened room the shader draws (the camera of
    /// this branch); `main` has none. The hole about the sight line does not
    /// count here: `hidden` never took it into account.
    fn see(&mut self, site: &village::Site, oracle: &Oracle, head: V3, eye: V3, cut: bool, room: Option<&Player>) {
        self.views += 1;
        let inside = oracle.near(eye, 0.12);
        let hidden = oracle.hides(head, eye, |at| room.is_some_and(|p| p.room_cover(at) >= 0.5));
        self.in_geometry += usize::from(inside);
        self.hidden += usize::from(hidden);
        self.blind += usize::from((inside || hidden) && !cut);
        let body = [head[0], head[1] - 0.45, head[2]];
        let low = oracle.hides(body, eye, |at| room.is_some_and(|p| p.room_cover(at) >= 0.5));
        self.body_hidden += usize::from(low);
        self.body_blind += usize::from((inside || low) && !cut);
        self.short += usize::from(length(sub(eye, head)) < 0.8);
        self.under += usize::from(eye[1] < site.surface(eye[0], eye[2]).unwrap_or(0.0) + 0.1);
    }
}

/// Views where the ground stands between the walker and the eye, and views
/// with the eye far enough out for wild trees and rocks to grow in between.
static GROUND: AtomicUsize = AtomicUsize::new(0);
static WILD: AtomicUsize = AtomicUsize::new(0);

fn others_in_the_way(site: &village::Site, head: V3, eye: V3) {
    let ground = (1..24).any(|i| {
        let p: V3 = std::array::from_fn(|k| head[k] + (eye[k] - head[k]) * i as f32 / 24.0);
        site.surface(p[0], p[2]).is_some_and(|g| p[1] < g - 0.02 && head[1] > g)
    });
    GROUND.fetch_add(usize::from(ground), Ordering::Relaxed);
    WILD.fetch_add(usize::from(site.outside(eye[0], eye[2]) > 2.5), Ordering::Relaxed);
}

/// Both cameras over the same frames: a whole turn at three heights of look,
/// then a straight run in four directions with the camera left alone.
/// `ROBOT_BLIND=1`: each view the walker is hindered in, and how far the cut is.
fn diagnose(kind: &str, site: &village::Site, oracle: &Oracle, zone: usize, f: usize, p: &Player, head: V3, eye: V3) {
    let open = p.cut().map_or(0.0, |c| c.1);
    let (inside, hidden) = (oracle.near(eye, 0.12), oracle.crosses(head, eye));
    if (inside || hidden) && open < 0.5 && std::env::var_os("ROBOT_BLIND").is_some() {
        println!("BLIND {kind} zone {zone} f {f} open {open:.2} in {inside} hidden {hidden} at {:.2} {:.2} {:.2} yaw {:.2} pitch {:.2} room {:.2}",
            p.x - village::ORIGIN.0, p.z - village::ORIGIN.1, p.height - village::LEVEL, p.yaw, p.pitch, site.clearance(eye).unwrap_or(9.0));
    }
}

fn look_around(site: &village::Site, w: &World, oracle: &Oracle, (x, z, y): (f32, f32, f32), table: &mut Table) {
    let speed = 4.2;
    let mut p = Player::new(w);
    p.restore(w, x, y, z, 0.0);
    let zone = if site.indoors(p.x, p.z) <= 0.5 {
        0
    } else if p.height > site.surface(p.x, p.z).unwrap_or(p.height) + 0.5 {
        2
    } else {
        1
    };
    for pitch in [-0.6, -0.14, 0.25] {
        p.restore(w, x, y, z, 0.0);
        p.pitch = pitch;
        let mut old = MainCamera::new(site, p.x, p.height, p.z, p.yaw, pitch);
        let mut last: [Option<(V3, f32)>; 2] = [None; 2];
        let mut shake = [Shake::default(); 2];
        // One whole turn at 3 rad/s: what the thumb does.
        for f in 0..126 {
            p.jump(false);
            p.step(w, DT, [0.0; 2], [0.05, 0.0], speed);
            let eyes = [old.step(site, w, DT, p.x, p.height, p.z, p.yaw, p.pitch), p.view(w).eye];
            let h = head(&p);
            for (c, &eye) in eyes.iter().enumerate() {
                shake[c].see(sub(eye, h), &mut table[c][zone]);
                let faults = &mut table[c][zone];
                let arm = length(sub(eye, h));
                if let Some((before, was)) = last[c] {
                    faults.turn_frames += 1;
                    if f > 5 {
                        faults.turn_jumps += usize::from(length(sub(eye, before)) > 0.6);
                        faults.leaps_out += usize::from(arm - was > 0.5);
                    }
                }
                last[c] = Some((eye, arm));
                if f % 7 == 0 {
                    faults.see(site, oracle, h, eye, c == 1 && p.cut().is_some_and(|(_, open)| open >= 0.5), (c == 1).then_some(&p));
                    if c == 1 {
                        diagnose("turn", site, oracle, zone, f, &p, h, eye);
                    }
                    if c == 1 {
                        others_in_the_way(site, h, eye);
                    }
                }
            }
        }
    }
    for k in 0..4 {
        p.restore(w, x, y, z, k as f32 * std::f32::consts::FRAC_PI_2);
        let mut old = MainCamera::new(site, p.x, p.height, p.z, p.yaw, p.pitch);
        let mut last: [Option<(V3, V3)>; 2] = [None; 2];
        let mut shake = [Shake::default(); 2];
        for f in 0..60 {
            p.jump(false);
            p.step(w, DT, [0.0, 1.0], [0.0; 2], speed);
            let eyes = [old.step(site, w, DT, p.x, p.height, p.z, p.yaw, p.pitch), p.view(w).eye];
            let h = head(&p);
            for (c, &eye) in eyes.iter().enumerate() {
                shake[c].see(sub(eye, h), &mut table[c][zone]);
                let faults = &mut table[c][zone];
                if let Some((before, was)) = last[c] {
                    faults.walk_frames += 1;
                    faults.walk_jumps += usize::from(length(sub(sub(eye, before), sub(h, was))) > 0.5);
                    faults.leaps_out += usize::from(length(sub(eye, h)) - length(sub(before, was)) > 0.5);
                }
                last[c] = Some((eye, h));
                if f % 10 == 9 {
                    faults.see(site, oracle, h, eye, c == 1 && p.cut().is_some_and(|(_, open)| open >= 0.5), (c == 1).then_some(&p));
                    if c == 1 {
                        diagnose("walk", site, oracle, zone, f, &p, h, eye);
                    }
                    if c == 1 {
                        others_in_the_way(site, h, eye);
                    }
                }
            }
        }
    }
}

/// Mean time of one step plus one view, over places all over the village.
fn cost(w: &World, at: &[(f32, f32, f32)]) {
    let mut p = Player::new(w);
    let (mut sum, mut n) = (0.0, 0u32);
    let clock = std::time::Instant::now();
    for &(x, z, y) in at.iter().step_by(7) {
        p.restore(w, x, y, z, x + z);
        for _ in 0..100 {
            p.step(w, DT, [0.3, 1.0], [0.02, 0.0], 4.2);
            sum += p.view(w).eye[0];
            n += 1;
        }
    }
    std::hint::black_box(sum);
    println!("ROBOT cost step+view {:.2} us", clock.elapsed().as_secs_f64() * 1e6 / f64::from(n));
}
