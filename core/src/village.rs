//! The village cooked by `scripts/cook_village.py`: where it stands in the
//! world, what one frame draws of it (levels of detail with a dithered
//! hand-over, frustum, far clusters) and what stops the player. The engine only
//! reads mesh data from the same file, so a new village needs no code change.

#[cfg(test)]
use crate::world::terrain::World;
use crate::math::{Frustum, V3};
use crate::world::meadow::Prop;
use crate::world::noise::{lerp, smoothstep};

/// Where the village centre stands: south-west of the start lake.
pub const ORIGIN: (f32, f32) = (-12.0, 28.0);
/// Height of village y = 0 in the world.
pub const LEVEL: f32 = 3.2;
const PLAYER_RADIUS: f32 = 0.36;

/// One draw: a run of the indices of a mesh, `flags` = material | fading << 2.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct Draw {
    pub mesh: u32,
    pub flags: u32,
    pub first: u32,
    pub count: u32,
    /// The run, in indices from the start of the mesh: all of it, or parts.
    pub index_first: u32,
    pub index_count: u32,
}

/// A run of triangles of a large mesh and its box, cut by the cooker.
#[derive(Clone, Copy)]
struct Part {
    first: u32,
    count: u32,
    low: V3,
    high: V3,
}

/// Foliage moves by at most sway (1) × wind (3) × 0.025 × √2.16 = 0.11 m
/// (`flutter` in Scene.metal); nothing else of a cut mesh moves.
const SWAY: f32 = 0.12;
/// Rounding of the transforms.
const PART_PAD: f32 = 0.02;
/// Per metre from the eye: the view is culled without the jitter, which shifts
/// the picture by half a pixel (0.0008 m per metre at the smallest size).
const JITTER_PAD: f32 = 0.002;

/// Runs of the parts of an instance that meet `frustum`, neighbours merged.
/// False when every part does: the whole mesh is then drawn, instanced.
fn kept_runs(parts: &[Part], rows: &[[f32; 4]; 3], frustum: &Frustum, pad: f32, eye: Option<V3>, runs: &mut Vec<(u32, u32)>) -> bool {
    runs.clear();
    let mut dropped = false;
    for part in parts {
        let centre: V3 = std::array::from_fn(|a| (part.low[a] + part.high[a]) * 0.5);
        let half: V3 = std::array::from_fn(|a| (part.high[a] - part.low[a]) * 0.5);
        let at: V3 = std::array::from_fn(|k| rows[k][0] * centre[0] + rows[k][1] * centre[1] + rows[k][2] * centre[2] + rows[k][3]);
        let reach: V3 = std::array::from_fn(|k| (0..3).map(|a| rows[k][a].abs() * half[a]).sum());
        let mut low: V3 = std::array::from_fn(|k| at[k] - reach[k] - pad);
        let mut high: V3 = std::array::from_fn(|k| at[k] + reach[k] + pad);
        if let Some(eye) = eye {
            let jitter = distance_to(eye, low, high) * JITTER_PAD;
            low = low.map(|v| v - jitter);
            high = high.map(|v| v + jitter);
        }
        if !frustum.boxed(low, high) {
            dropped = true;
        } else if let Some(run) = runs.last_mut().filter(|r| r.0 + r.1 == part.first) {
            run.1 += part.count;
        } else {
            runs.push((part.first, part.count));
        }
    }
    dropped
}

#[derive(Default)]
pub struct Visible {
    /// Set before `Site::visible`, as in the uniforms: the sight line cut
    /// (`cut`) and the opened room (`room[0].xy`, `room[3].w`, `room[2].z`):
    /// a wall that is dissolved must not hide anything.
    pub cut: [f32; 4],
    pub opened: [[f32; 4]; 4],
    pub cover: Cover,
    pub draws: Vec<Draw>,
    pub shadow: Vec<Draw>,
    pub far_shadow: Vec<Draw>,
    pub instances: Vec<Prop>,
    pub triangles: u32,
    pub shadow_triangles: u32,
    /// Triangles in view by their sphere but not by their box, or in a part
    /// out of view: not drawn.
    pub culled: u32,
    frame: u64,
    /// How far fades advance this frame (1 and more: at once).
    pub step: f32,
    /// The point on the walker the camera looks at: thin things in front of it
    /// are dithered away. None: nothing is.
    pub focus: Option<V3>,
    /// Per instance: how far it is dithered for hiding the walker.
    veils: Vec<f32>,
    /// Per instance, then per cluster.
    fades: Vec<Fade>,
    /// Per room: how far the door is open and how far the room has taken the
    /// place of the fake rooms behind its windows.
    doors: Vec<RoomState>,
    /// Instances drawn by the rooms themselves, kept to avoid an allocation.
    special: Vec<bool>,
    scratch: Scratch,
    /// Inputs of the lists held, once nothing fades any more.
    rest: Option<Rest>,
    /// Tests only: draw what the box test would drop, to have a reference.
    #[cfg(test)]
    unboxed: bool,
    /// Tests only: no occluder, to measure what the buildings hide.
    #[cfg(test)]
    unhidden: bool,
    /// Tests only: draw every mesh whole.
    #[cfg(test)]
    unparted: bool,
}

impl Visible {
    /// Whether door `i` is opening or open.
    pub fn door_wanted(&self) -> impl Iterator<Item = bool> + '_ {
        self.doors.iter().map(|d| d.wanted_open)
    }
}

#[derive(Clone, Copy, Default)]
struct RoomState {
    open: f32,
    shown: f32,
    wanted_open: bool,
    /// Share of the room forced by its door, in time; the rest is distance.
    held: f32,
}

/// Everything `Site::visible` reads besides the state that runs in time. A new
/// input of the lists has to be added here.
#[derive(Clone, Copy, PartialEq)]
struct Rest {
    site: usize,
    /// Eye, view, near light, far light, inner, hero, k, focus.
    bits: [u32; 94],
    flags: u32,
}

/// A level hand-over or appearance runs in time, so that standing still never
/// leaves a dithered object on screen.
#[derive(Clone, Copy, Default)]
struct Fade {
    far: f32,
    frame: u64,
}

struct MeshInfo {
    triangles: u32,
    material: u32,
    min: V3,
    max: V3,
    /// Its parts in `Site::parts`; empty for a mesh drawn whole.
    parts: std::ops::Range<u32>,
}

struct Model {
    /// lod0 opaque, lod0 foliage, lod1 opaque, lod1 foliage; -1 when absent.
    mesh: [i32; 4],
    lod_distance: f32,
    max_distance: f32,
    shadow: bool,
    /// 1: far cluster, 2: water, 4: house.
    flags: u32,
}

#[derive(Clone, Copy)]
struct Instance {
    model: usize,
    rows: [[f32; 4]; 3],
    cluster: i32,
    low: V3,
    high: V3,
    /// Sphere around the box, with the wind margin: what casters are tested by.
    sphere: (V3, f32),
}

fn sphere_of(low: V3, high: V3) -> (V3, f32) {
    let centre: V3 = std::array::from_fn(|a| (low[a] + high[a]) * 0.5);
    let radius = (0..3).map(|a| (high[a] - low[a]).powi(2)).sum::<f32>().sqrt() * 0.5;
    // Wind moves leaves a little outside the box.
    (centre, radius + 0.5)
}

/// What the buildings hide from the eye of the last `Site::visible`.
///
/// Per box: O(blocks x 8 corners), early reject, no allocation once warm. The
/// default hides nothing. Used for what casts no sun shadow (inhabitants,
/// animals): leaving such a thing out of the view cannot change a pixel.
/// Left out: GPU queries (a frame late, so things would pop), Hi-Z (keeps the
/// depth and splits the pass).
#[derive(Default)]
pub struct Cover {
    eye: V3,
    shades: Vec<Shade>,
}

impl Clone for Cover {
    fn clone(&self) -> Self {
        Self { eye: self.eye, shades: self.shades.clone() }
    }

    fn clone_from(&mut self, from: &Self) {
        self.eye = from.eye;
        self.shades.clone_from(&from.shades);
    }
}

impl Cover {
    pub fn hides(&self, low: V3, high: V3) -> bool {
        !self.shades.is_empty() && site().is_some_and(|s| s.hidden(&self.shades, self.eye, low, high))
    }

    /// `hides` for something standing at `at`: `half` metres around, from
    /// half a metre under the feet to `top` above (blob, halo, ground pool).
    pub fn hides_standing(&self, at: V3, half: f32, top: f32) -> bool {
        self.hides([at[0] - half, at[1] - 0.5, at[2] - half], [at[0] + half, at[1] + top, at[2] + half])
    }
}

/// An occluder as the eye of this frame sees it.
#[derive(Clone, Copy)]
struct Shade {
    block: usize,
    /// Distance of its centre from the eye, on the ground.
    away: f32,
    /// Half diagonal of its footprint.
    reach: f32,
    /// The eye in its frame.
    from: V3,
}

/// Lists of one frame, kept for their capacity: no allocation once warm.
#[derive(Default)]
struct Scratch {
    /// (mesh, fading) -> instances: view, near casters, far casters.
    lists: [Vec<Vec<Prop>>; 3],
    merged: Vec<f32>,
    houses: Vec<(f32, usize)>,
    forced_far: Vec<bool>,
    swung: Vec<(usize, Instance)>,
    /// Runs of the parts kept of one instance.
    runs: Vec<(u32, u32)>,
}

struct Cluster {
    instance: Instance,
    distance: f32,
    /// Merged shadow caster of the members.
    shadow: Option<Instance>,
}

#[derive(Clone, Copy)]
struct Tier {
    lod: f32,
    houses: u32,
}

#[derive(Clone, Copy, Debug)]
pub struct Block {
    pub(crate) x: f32,
    pub(crate) z: f32,
    pub(crate) half: [f32; 2],
    pub(crate) sin: f32,
    pub(crate) cos: f32,
    pub(crate) height: [f32; 2],
}

impl Block {
    /// Part of the way to `next`, a room of the same house: no sudden change.
    pub(crate) fn towards(&self, next: &Block, share: f32) -> Block {
        let mix = |a: f32, b: f32| a + (b - a) * share;
        Block {
            x: mix(self.x, next.x),
            z: mix(self.z, next.z),
            half: std::array::from_fn(|k| mix(self.half[k], next.half[k])),
            height: std::array::from_fn(|k| mix(self.height[k], next.height[k])),
            ..*next
        }
    }

    pub(crate) fn local(&self, x: f32, z: f32) -> [f32; 2] {
        let (dx, dz) = (x - self.x, z - self.z);
        [self.cos * dx - self.sin * dz, self.sin * dx + self.cos * dz]
    }
}

/// Radii by kind of obstacle, each the largest that keeps every room open
/// (`ROBOT_FLOOD`). The narrow one is for furniture; the way through a door
/// (0.92 m) has its own.
const WALL_RADIUS: f32 = 0.34;
const STOREY_RADIUS: f32 = 0.26;
const INDOOR_RADIUS: f32 = 0.23;
const DOOR_RADIUS: f32 = 0.34;
const DOOR_REACH: f32 = 0.6;
const DOOR_HEIGHT: f32 = 1.18;
/// Arm of the camera of `main` in a room, kept for the robot.
pub const ROOM_BOOM: f32 = 2.1;

/// A house one can walk into (`ROOM` and `IBOX` sections).
struct Room {
    /// Instances: furnished room, door leaf, fake rooms behind the windows.
    room: usize,
    door: usize,
    backs: usize,
    /// Footprint of the inside, floor and ceiling in world height.
    inside: Block,
    door_at: [f32; 2],
    hinge: [f32; 3],
    hinge_yaw: f32,
    open_angle: f32,
    walls: Vec<Block>,
    furniture: Vec<Block>,
    /// Occluders of the once solid house.
    replaces: [usize; 2],
}

impl Room {
    /// 0 outside, 1 well inside, continuous across the doorway.
    fn depth_in(&self, x: f32, z: f32) -> f32 {
        let p = self.inside.local(x, z);
        let m = (self.inside.half[0] - p[0].abs()).min(self.inside.half[1] - p[1].abs());
        smoothstep(-0.2, 0.45, m)
    }
}

static SITE: std::sync::OnceLock<Site> = std::sync::OnceLock::new();

/// The village of this process, once installed.
pub fn site() -> Option<&'static Site> {
    SITE.get()
}

/// Puts the cooked village into the world, for the life of the process. Call
/// it before the game is created. False when the file cannot be read.
pub fn install(data: &[u8]) -> bool {
    match crate::pack::load(data).and_then(|d| Site::parse(&d)) {
        Some(s) => {
            let _ = SITE.set(s);
            true
        }
        None => false,
    }
}

/// `install`, with room `n` filled solid: the robot's control that a shut room
/// is still reported.
#[cfg(test)]
pub(crate) fn install_sealed(data: &[u8], n: usize) -> bool {
    let Some(mut s) = crate::pack::load(data).and_then(|d| Site::parse(&d)) else { return false };
    let room = s.volumes[n];
    s.storeys.push(room);
    SITE.set(s).is_ok()
}

#[path = "sight.rs"]
pub mod sight;
#[path = "walk.rs"]
pub mod walk;
#[cfg(test)]
#[path = "main_camera.rs"]
pub mod main_camera;
#[cfg(test)]
#[path = "indoor_view.rs"]
mod indoor_view;

pub struct Site {
    /// Levels of the buildings (`LEVL`): floors and stairs, the openings in the
    /// floors, the walls and rails of each storey, the rooms the camera keeps to.
    decks: Vec<walk::Deck>,
    holes: Vec<Block>,
    storeys: Vec<Block>,
    volumes: Vec<Block>,
    field: Option<sight::Field>,
    voxels: Option<sight::Voxels>,
    /// The wall above each door: nobody jumps through it.
    lintels: Vec<Block>,
    /// Per instance: thin or leafy, seen through when it hides the walker.
    thin: Vec<bool>,
    pub half: f32,
    terrace: [f32; 5],
    stairs: [f32; 4],
    bridge: [f32; 4],
    tiers: [Tier; 2],
    meshes: Vec<MeshInfo>,
    parts: Vec<Part>,
    models: Vec<Model>,
    instances: Vec<Instance>,
    clusters: Vec<Cluster>,
    circles: Vec<[f32; 3]>,
    /// Round shapes further out than the village walk looks (`world::solids`).
    far: Vec<[f32; 3]>,
    boxes: Vec<Block>,
    occluders: Vec<Block>,
    grid: usize,
    cell: f32,
    rooms: Vec<Room>,
    flags: Vec<u8>,
    surface: Vec<f32>,
    terrain: Vec<f32>,
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn u(&self, at: usize) -> Option<u32> {
        Some(u32::from_le_bytes(self.0.get(at..at + 4)?.try_into().ok()?))
    }
    fn f(&self, at: usize) -> Option<f32> {
        self.u(at).map(f32::from_bits)
    }
    fn floats<const N: usize>(&self, at: usize) -> Option<[f32; N]> {
        let mut out = [0.0; N];
        for (i, v) in out.iter_mut().enumerate() {
            *v = self.f(at + i * 4)?;
        }
        Some(out)
    }
    /// (offset, size, count) of a section.
    fn section(&self, tag: &[u8; 4]) -> Option<(usize, usize, usize)> {
        let count = self.u(8)? as usize;
        (0..count).map(|i| 12 + i * 16).find(|&at| self.0.get(at..at + 4) == Some(tag)).and_then(|at| {
            let (o, s, n) = (self.u(at + 4)? as usize, self.u(at + 8)? as usize, self.u(at + 12)? as usize);
            (o + s <= self.0.len()).then_some((o, s, n))
        })
    }
    fn records<T>(&self, tag: &[u8; 4], stride: usize, f: impl Fn(usize) -> Option<T>) -> Option<Vec<T>> {
        let (o, s, n) = self.section(tag)?;
        if n.checked_mul(stride)? > s {
            return None;
        }
        (0..n).map(|i| f(o + i * stride)).collect()
    }
}

/// Instance rows in world space and its world bounding box.
fn place(meshes: &[MeshInfo], model: &Model, pos: V3, yaw: f32, scale: f32) -> ([[f32; 4]; 3], V3, V3) {
    let (s, c) = yaw.sin_cos();
    let t = [pos[0] + ORIGIN.0, pos[1] + LEVEL, pos[2] + ORIGIN.1];
    let rows = [[c * scale, 0.0, s * scale, t[0]], [0.0, scale, 0.0, t[1]], [-s * scale, 0.0, c * scale, t[2]]];
    let (mut lo, mut hi) = ([f32::MAX; 3], [f32::MIN; 3]);
    for &m in model.mesh.iter().filter(|&&m| m >= 0) {
        let b = &meshes[m as usize];
        for corner in 0..8 {
            let p: V3 = std::array::from_fn(|k| if corner >> k & 1 == 0 { b.min[k] } else { b.max[k] });
            for k in 0..3 {
                let v = rows[k][0] * p[0] + rows[k][1] * p[1] + rows[k][2] * p[2] + rows[k][3];
                (lo[k], hi[k]) = (lo[k].min(v), hi[k].max(v));
            }
        }
    }
    (rows, lo, hi)
}

/// Whether the segment from `a` to `b` passes through the box.
fn crosses(a: V3, b: V3, low: V3, high: V3) -> bool {
    let (mut enter, mut leave) = (0.0_f32, 1.0_f32);
    for k in 0..3 {
        let d = b[k] - a[k];
        if d.abs() < 1e-6 {
            if a[k] < low[k] || a[k] > high[k] {
                return false;
            }
            continue;
        }
        let (s, t) = ((low[k] - a[k]) / d, (high[k] - a[k]) / d);
        (enter, leave) = (enter.max(s.min(t)), leave.min(s.max(t)));
    }
    enter <= leave
}

/// Share of the far level at `d` metres for a limit at `at`: 0 up to 80 % of
/// it, 1 from `end` times it, continuous in between.
fn handover(d: f32, at: f32, end: f32) -> f32 {
    ((d - at * 0.8) / (at * (end - 0.8))).clamp(0.0, 1.0)
}

/// Where the band ends. Twice the limit, so that a 25 cm step moves few pixels
/// from one mesh to the other. A model with a `max_distance` keeps 1.2: it
/// must have finished its hand-over before it goes.
const BAND_END: f32 = 2.0;
const SHORT_BAND_END: f32 = 1.2;

fn distance_to(p: V3, lo: V3, hi: V3) -> f32 {
    let d: V3 = std::array::from_fn(|k| (lo[k] - p[k]).max(p[k] - hi[k]).max(0.0));
    (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt()
}

impl Site {
    pub fn parse(data: &[u8]) -> Option<Self> {
        let r = Reader(data);
        if data.get(0..4)? != b"NVIL" || r.u(4)? != 1 {
            return None;
        }
        let mut meshes = r.records(b"MESH", 48, |a| {
            Some(MeshInfo {
                triangles: r.u(a + 12)? / 3,
                material: r.u(a + 20)?,
                min: r.floats(a + 24)?,
                max: r.floats(a + 36)?,
                parts: 0..0,
            })
        })?;
        // Absent from older cooks: every mesh is then drawn whole. Sorted by mesh.
        let mut parts = Vec::new();
        if r.section(b"PART").is_some() {
            let records = r.records(b"PART", 36, |a| {
                let part = Part { first: r.u(a + 4)?, count: r.u(a + 8)?, low: r.floats(a + 12)?, high: r.floats(a + 24)? };
                Some((r.u(a)? as usize, part))
            })?;
            for (mesh, part) in records {
                let info: &mut MeshInfo = meshes.get_mut(mesh)?;
                if part.first.checked_add(part.count)? > info.triangles * 3 {
                    return None;
                }
                let at = parts.len() as u32;
                if info.parts.is_empty() {
                    info.parts = at..at + 1;
                } else if info.parts.end == at {
                    info.parts.end += 1;
                } else {
                    return None;
                }
                parts.push(part);
            }
        }
        let models = r.records(b"MODL", 32, |a| {
            let mesh: [i32; 4] = [r.u(a)? as i32, r.u(a + 4)? as i32, r.u(a + 8)? as i32, r.u(a + 12)? as i32];
            if mesh.iter().any(|&m| m >= meshes.len() as i32) {
                return None;
            }
            Some(Model { mesh, lod_distance: r.f(a + 16)?, max_distance: r.f(a + 20)?, shadow: r.u(a + 24)? != 0, flags: r.u(a + 28)? })
        })?;
        let instance = |model: usize, pos: V3, yaw: f32, scale: f32, cluster: i32| {
            let (rows, low, high) = place(&meshes, models.get(model)?, pos, yaw, scale);
            Some(Instance { model, rows, cluster, low, high, sphere: sphere_of(low, high) })
        };
        let (b_inst, ..) = r.section(b"INST")?;
        let instances = r.records(b"INST", 32, |a| {
            instance(r.u(a)? as usize, r.floats(a + 4)?, r.f(a + 16)?, r.f(a + 20)?, r.u(a + 24)? as i32)
        })?;
        let clusters = r.records(b"CLUS", 12, |a| {
            let shadow = r.u(a + 8)? as i32;
            Some(Cluster {
                instance: instance(r.u(a)? as usize, [0.0; 3], 0.0, 1.0, -1)?,
                distance: r.f(a + 4)?,
                shadow: if shadow < 0 { None } else { Some(instance(shadow as usize, [0.0; 3], 0.0, 1.0, -1)?) },
            })
        })?;
        // A cluster is seen whenever one of its members is: its simpler mesh
        // may be smaller than what it stands for.
        let mut clusters = clusters;
        for i in &instances {
            if let Some(c) = usize::try_from(i.cluster).ok().and_then(|c| clusters.get_mut(c)) {
                for k in 0..3 {
                    c.instance.low[k] = c.instance.low[k].min(i.low[k]);
                    c.instance.high[k] = c.instance.high[k].max(i.high[k]);
                }
            }
        }
        for c in &mut clusters {
            c.instance.sphere = sphere_of(c.instance.low, c.instance.high);
        }
        let full = Tier { lod: 1.0, houses: u32::MAX };
        let tiers = r
            .records(b"TIER", 12, |a| Some(Tier { lod: r.f(a)?, houses: r.u(a + 8)? }))
            .and_then(|t| <[Tier; 2]>::try_from(t).ok())
            .unwrap_or([full, full]);
        let circles = r.records(b"CIRC", 12, |a| {
            let [x, z, radius] = r.floats(a)?;
            Some([x + ORIGIN.0, z + ORIGIN.1, radius])
        })?;
        let block = |x: f32, z: f32, half: [f32; 2], yaw: f32, height: [f32; 2]| {
            let (sin, cos) = yaw.sin_cos();
            Block { x: x + ORIGIN.0, z: z + ORIGIN.1, half, sin, cos, height }
        };
        let boxes = r.records(b"BOXS", 20, |a| {
            let [x, z, hx, hz, yaw] = r.floats(a)?;
            // No height in the file: a wall or a fence, not to be jumped.
            Some(block(x, z, [hx, hz], yaw, [f32::MIN, f32::MAX]))
        })?;
        let occluders = r.records(b"OCCL", 28, |a| {
            let [x, y, z, yaw, sx, sy, sz] = r.floats(a)?;
            Some(block(x, z, [sx * 0.5, sz * 0.5], yaw, [LEVEL + y - sy * 0.5, LEVEL + y + sy * 0.5]))
        })?;
        // Rooms are optional: a village without any stays solid.
        let inner = |a: usize| {
            let [x, z, hx, hz, yaw] = r.floats(a)?;
            Some(block(x, z, [hx, hz], yaw, [0.0, 0.0]))
        };
        let inner: Vec<Block> = if r.section(b"IBOX").is_some() { r.records(b"IBOX", 20, inner)? } else { Vec::new() };
        let rooms = if r.section(b"ROOM").is_some() {
            r.records(b"ROOM", 80, |a| {
                let u = |k: usize| Some(r.u(a + k * 4)? as usize);
                let [x, z, yaw, hx, hz, floor, height, door_x, door_z, open_angle] = r.floats(a + 32)?;
                let (first, walls, all) = (u(3)?, u(4)?, u(5)?);
                if walls > all || first + all > inner.len() || [u(0)?, u(1)?, u(2)?].iter().any(|&i| i >= instances.len()) {
                    return None;
                }
                let copy = |k: usize| {
                    let b = &inner[first + k];
                    Block { x: b.x, z: b.z, half: b.half, sin: b.sin, cos: b.cos, height: [LEVEL + floor, LEVEL + floor + height] }
                };
                let door = r.floats::<5>(b_inst + u(1)? * 32 + 4)?;
                Some(Room {
                    room: u(0)?,
                    door: u(1)?,
                    backs: u(2)?,
                    inside: block(x, z, [hx, hz], yaw, [LEVEL + floor, LEVEL + floor + height]),
                    door_at: [door_x + ORIGIN.0, door_z + ORIGIN.1],
                    hinge: [door[0], door[1], door[2]],
                    hinge_yaw: door[3],
                    open_angle,
                    walls: (0..walls).map(copy).collect(),
                    furniture: (walls..all).map(copy).collect(),
                    replaces: [u(6)?, u(7)?],
                })
            })?
        } else {
            Vec::new()
        };
        // Records of the levels: kind, rectangle, two heights.
        let (mut decks, mut holes, mut storeys, mut volumes) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let levels: Vec<[f32; 8]> = if r.section(b"LEVL").is_some() { r.records(b"LEVL", 32, |a| r.floats(a))? } else { Vec::new() };
        for [kind, x, z, hx, hz, yaw, a, b] in levels {
            let shape = |y0: f32, y1: f32| block(x, z, [hx, hz], yaw, [LEVEL + y0, LEVEL + y1]);
            match kind as u32 {
                0 => decks.push(walk::Deck { block: shape(b, a), rise: 0.0 }),
                1 => holes.push(shape(a, a)),
                2 => storeys.push(shape(a, b)),
                3 => decks.push(walk::Deck { block: shape(a - b, a), rise: b }),
                _ => volumes.push(shape(a, b)),
            }
        }
        if volumes.is_empty() {
            volumes.extend(rooms.iter().map(|r| Block { ..r.inside }));
        }
        let thin = instances
            .iter()
            .map(|i| {
                let size: V3 = std::array::from_fn(|k| i.high[k] - i.low[k]);
                let model = &models[i.model];
                model.flags == 0 && size[1] > 0.5 && (size[0].max(size[2]) < 0.9 || model.mesh[0] < 0)
            })
            .collect();
        // A house one can enter has its own walls: a round collider of the once
        // solid building (the tower) would shut its stairs.
        let mut circles = circles;
        circles.retain(|c| !rooms.iter().any(|r| {
            let p = r.inside.local(c[0], c[1]);
            p[0].abs() < r.inside.half[0] && p[1].abs() < r.inside.half[1]
        }));
        let (m, ..) = r.section(b"META")?;
        let meta: [f32; 17] = r.floats(m)?;
        // Beyond 2 m out `free` asks nothing: those are the world's to keep.
        let (far, circles): (Vec<_>, Vec<_>) = circles.into_iter().partition(|c| {
            let dx = ((c[0] - ORIGIN.0).abs() - meta[0]).max(0.0);
            dx.hypot(((c[1] - ORIGIN.1).abs() - meta[0]).max(0.0)) > 2.0
        });
        let lintels = rooms
            .iter()
            .map(|r| {
                let p = r.inside.local(r.door_at[0], r.door_at[1]);
                let across = p[0].abs() - r.inside.half[0] > p[1].abs() - r.inside.half[1];
                let half = if across { [0.12, 0.55] } else { [0.55, 0.12] };
                let floor = r.inside.height[0];
                Block { x: r.door_at[0], z: r.door_at[1], half, height: [floor + DOOR_HEIGHT, r.inside.height[1] + 0.3], ..r.inside }
            })
            .collect();
        let (g, size, _) = r.section(b"GRID")?;
        let grid = r.u(g)? as usize;
        let cells = grid.checked_mul(grid)?;
        let heights = g + 12 + cells.next_multiple_of(4);
        if grid < 2 || heights + cells * 8 > g + size {
            return None;
        }
        let floats = |at: usize| (0..cells).map(|i| r.f(at + i * 4)).collect::<Option<Vec<f32>>>();
        Some(Self {
            decks,
            holes,
            storeys,
            volumes,
            field: sight::Field::parse(&r),
            voxels: sight::Voxels::parse(&r),
            lintels,
            thin,
            half: meta[0],
            terrace: [meta[1], meta[2], meta[3], meta[4], meta[5]],
            stairs: [meta[6], meta[7], meta[8], meta[9]],
            bridge: [meta[10], meta[11], meta[12], meta[13]],
            grid,
            cell: r.f(g + 4)?,
            flags: data.get(g + 12..g + 12 + cells)?.to_vec(),
            surface: floats(heights)?,
            terrain: floats(heights + cells * 4)?,
            tiers,
            meshes,
            parts,
            models,
            instances,
            clusters,
            circles,
            far,
            boxes,
            occluders,
            rooms,
        })
    }

    /// Metres outside the village square (0 inside).
    pub fn outside(&self, x: f32, z: f32) -> f32 {
        let dx = ((x - ORIGIN.0).abs() - self.half).max(0.0);
        let dz = ((z - ORIGIN.1).abs() - self.half).max(0.0);
        dx.hypot(dz)
    }

    fn sample(&self, values: &[f32], x: f32, z: f32) -> f32 {
        let last = (self.grid - 1) as f32 - 0.001;
        let at = |v: f32| ((v + self.half) / self.cell - 0.5).clamp(0.0, last);
        let (fx, fz) = (at(x - ORIGIN.0), at(z - ORIGIN.1));
        let (i, j) = (fx as usize, fz as usize);
        let (tx, tz) = (fx - i as f32, fz - j as f32);
        let row = |j: usize| lerp(values[j * self.grid + i], values[j * self.grid + i + 1], tx);
        lerp(row(j), row(j + 1), tz)
    }

    /// Metres inside the village square (0 or less outside).
    pub fn depth(&self, x: f32, z: f32) -> f32 {
        self.half - (x - ORIGIN.0).abs().max((z - ORIGIN.1).abs())
    }

    /// World terrain under and around the village, given the natural height.
    pub fn terrain(&self, x: f32, z: f32, natural: f32) -> f32 {
        let out = self.outside(x, z);
        if out >= 40.0 {
            return natural;
        }
        lerp(LEVEL + self.sample(&self.terrain, x, z), natural, smoothstep(2.0, 40.0, out))
    }

    fn flag(&self, x: f32, z: f32) -> u8 {
        if self.outside(x, z) > 0.0 {
            return 0;
        }
        let at = |v: f32| (((v + self.half) / self.cell) as usize).min(self.grid - 1);
        self.flags[at(z - ORIGIN.1) * self.grid + at(x - ORIGIN.0)]
    }

    /// Paved, built or wet: nothing grows there.
    pub fn bare(&self, x: f32, z: f32) -> bool {
        self.flag(x, z) != 0
    }

    fn on_bridge(&self, x: f32, z: f32) -> bool {
        (x - ORIGIN.0).abs() < self.bridge[0] && (self.bridge[1]..self.bridge[2]).contains(&(z - ORIGIN.1))
    }

    /// What stands beyond the reach of the village walk: x, z, radius.
    pub fn far_solids(&self) -> &[[f32; 3]] {
        &self.far
    }

    /// Every solid footprint: centre, radius around it, and the distance from a
    /// world point to the shape (0 inside).
    pub fn footprints(&self, mut each: impl FnMut(f32, f32, f32, &dyn Fn(f32, f32) -> f32)) {
        for &[cx, cz, radius] in self.circles.iter().chain(&self.far) {
            each(cx, cz, radius, &move |x, z| ((x - cx).hypot(z - cz) - radius).max(0.0));
        }
        // Pots, sacks, mushrooms, posts, people: anything small that stands.
        for i in &self.instances {
            let (w, d) = (i.high[0] - i.low[0], i.high[2] - i.low[2]);
            let ground = self.surface((i.low[0] + i.high[0]) * 0.5, (i.low[2] + i.high[2]) * 0.5);
            let standing = ground.is_some_and(|g| (i.low[1] - g).abs() < 0.2) && i.high[1] - i.low[1] > 0.22;
            if self.models[i.model].flags == 0 && standing && w.max(d) < 2.2 {
                let (cx, cz, radius) = ((i.low[0] + i.high[0]) * 0.5, (i.low[2] + i.high[2]) * 0.5, w.min(d) * 0.38);
                each(cx, cz, radius, &move |x, z| ((x - cx).hypot(z - cz) - radius).max(0.0));
            }
        }
        for b in self.boxes.iter().chain(self.rooms.iter().flat_map(|r| r.walls.iter().chain(&r.furniture))) {
            each(b.x, b.z, b.half[0].hypot(b.half[1]), &|x, z| {
                let p = b.local(x, z);
                (p[0].abs() - b.half[0]).max(0.0).hypot((p[1].abs() - b.half[1]).max(0.0))
            });
        }
    }

    /// Height walked on inside the village square.
    pub fn surface(&self, x: f32, z: f32) -> Option<f32> {
        if self.outside(x, z) > 0.0 {
            return None;
        }
        let (lx, lz) = (x - ORIGIN.0, z - ORIGIN.1);
        let mut h = self.sample(&self.surface, x, z);
        let [x0, x1, z0, z1, height] = self.terrace;
        let [sx0, sx1, sz0, sz1] = self.stairs;
        if (x0..x1).contains(&lx) && (z0..z1).contains(&lz) {
            h = h.max(height);
        } else if (sx0..sx1).contains(&lx) && (sz0..sz1).contains(&lz) {
            h = h.max(height * (sz1 - lz) / (sz1 - sz0).max(0.01));
        }
        if self.on_bridge(x, z) {
            let t = (lz - self.bridge[1]) / (self.bridge[2] - self.bridge[1]);
            h = h.max(self.bridge[3] * (std::f32::consts::PI * t).sin());
        }
        Some(LEVEL + h)
    }

    /// The room under `(x, z)` and how far inside it is (0 to 1).
    fn room_at(&self, x: f32, z: f32) -> Option<(&Room, f32)> {
        self.rooms.iter().map(|r| (r, r.depth_in(x, z))).find(|r| r.1 > 0.0)
    }

    /// Room the point is well inside.
    pub fn room_index(&self, x: f32, z: f32) -> Option<usize> {
        self.rooms.iter().position(|r| r.depth_in(x, z) > 0.5)
    }

    /// Middle of the nearest room within 8 m, where its hearth is heard from.
    pub fn hearth_near(&self, x: f32, z: f32) -> Option<V3> {
        let far = |r: &Room| (r.inside.x - x).hypot(r.inside.z - z);
        let room = self.rooms.iter().min_by(|a, b| far(a).total_cmp(&far(b))).filter(|r| far(r) < 8.0)?;
        let y = self.surface(room.inside.x, room.inside.z).unwrap_or(LEVEL);
        Some([room.inside.x, y + 0.4, room.inside.z])
    }

    /// Where door `i` stands.
    pub fn door_position(&self, i: usize) -> V3 {
        let [x, z] = self.rooms[i].door_at;
        [x, self.surface(x, z).unwrap_or(LEVEL) + 1.0, z]
    }

    /// Paved or trodden ground of the village (no grass grows there).
    pub fn paved(&self, x: f32, z: f32) -> bool {
        self.outside(x, z) <= 0.0 && self.flag(x, z) & 1 != 0
    }

    /// Water of the village.
    pub fn watery(&self, x: f32, z: f32) -> bool {
        self.outside(x, z) <= 0.0 && self.flag(x, z) & 2 != 0 && !self.on_bridge(x, z)
    }

    /// A floor of planks: the terrace and the bridge.
    pub fn planks(&self, x: f32, z: f32) -> bool {
        let (lx, lz) = (x - ORIGIN.0, z - ORIGIN.1);
        let [x0, x1, z0, z1, _] = self.terrace;
        self.on_bridge(x, z) || ((x0..x1).contains(&lx) && (z0..z1).contains(&lz))
    }

    /// In a room or in the way through a door.
    pub fn at_home(&self, x: f32, z: f32) -> bool {
        self.rooms.iter().any(|r| (x - r.door_at[0]).hypot(z - r.door_at[1]) < 1.0 || r.depth_in(x, z) > 0.0)
    }

    /// How much indoors the walker at `(x, z)` is, 0 to 1.
    pub fn indoors(&self, x: f32, z: f32) -> f32 {
        self.room_at(x, z).map_or(0.0, |r| r.1)
    }

    /// Whether a point is inside a building: the camera stays out of them.
    pub fn inside_building(&self, p: V3) -> bool {
        self.occluders.iter().any(|b| {
            let q = b.local(p[0], p[2]);
            // A little larger than the occluder, which sits inside the walls.
            (b.height[0]..b.height[1] + 0.8).contains(&p[1]) && q[0].abs() < b.half[0] + 0.45 && q[1].abs() < b.half[1] + 0.45
        })
    }

    #[cfg(test)]
    fn hides(&self, eye: V3, low: V3, high: V3) -> bool {
        let mut shades = Vec::new();
        self.shades(eye, &mut shades);
        self.hidden(&shades, eye, low, high)
    }

    /// Every building, as this eye sees it.
    fn shades(&self, eye: V3, out: &mut Vec<Shade>) {
        out.clear();
        out.extend(self.occluders.iter().enumerate().map(|(n, b)| {
            let e = b.local(eye[0], eye[2]);
            Shade { block: n, away: (b.x - eye[0]).hypot(b.z - eye[2]), reach: b.half[0].hypot(b.half[1]), from: [e[0], eye[1], e[1]] }
        }));
    }

    /// A house one can enter is solid only while it is shut and shows the fake
    /// rooms behind its windows: door closed, furnished room neither asked for
    /// (eye within 7.5 m, walker near the door) nor still fading. Judged on the
    /// state of the last frame with the limits of this one, erring towards
    /// "seen through". O(rooms x occluders), no allocation.
    fn keep_shut(&self, eye: V3, hero: [f32; 2], doors: &[RoomState], shades: &mut Vec<Shade>) {
        // Only blocks standing on the ground: a raised one (floor at 4.4 m) let
        // sight lines through at a distance (the ray test found them).
        shades.retain(|s| self.occluders[s.block].height[0] <= LEVEL + 0.1);
        for (n, room) in self.rooms.iter().enumerate() {
            let state = doors.get(n).copied().unwrap_or_default();
            let b = &self.instances[room.room];
            let shut = state.open <= 0.0
                && state.held <= 0.0
                && room.depth_in(hero[0], hero[1]) <= 0.0
                && (hero[0] - room.door_at[0]).hypot(hero[1] - room.door_at[1]) >= 3.8
                && distance_to(eye, b.low, b.high) >= 7.5;
            if !shut {
                let own = room.replaces[0]..room.replaces[0] + room.replaces[1];
                shades.retain(|s| !own.contains(&s.block));
            }
        }
    }

    /// Drops the occluders the shader may dissolve this frame (`cut_line`,
    /// `cut_room` in `Scene.metal`): through the hole, what stands behind shows.
    fn keep_solid(&self, eye: V3, cut: [f32; 4], opened: &[[f32; 4]; 4], shades: &mut Vec<Shade>) {
        // The walls stand outside the block (0.45 m), the hole reaches 0.75 m.
        const REACH: f32 = 1.25;
        let [room, _, strength, ring] = *opened;
        shades.retain(|shade| {
            let b = &self.occluders[shade.block];
            if strength[2] > 0.0 && (b.x - room[0]).hypot(b.z - room[1]) < ring[3] + shade.reach + REACH {
                return false;
            }
            let (sin, cos) = (b.sin.abs(), b.cos.abs());
            let (x, z) = (cos * b.half[0] + sin * b.half[1] + REACH, sin * b.half[0] + cos * b.half[1] + REACH);
            let (low, high) = ([b.x - x, b.height[0] - REACH, b.z - z], [b.x + x, b.height[1] + REACH + 2.0, b.z + z]);
            cut[3] <= 0.0 || !crosses(eye, [cut[0], cut[1], cut[2]], low, high)
        });
    }

    /// Whether one building hides the whole box from `eye`. A box is convex
    /// and so is its shadow: all eight corners behind the same one is enough.
    fn hidden(&self, shades: &[Shade], eye: V3, low: V3, high: V3) -> bool {
        let near = distance_to(eye, low, high);
        if near < 3.0 {
            return false;
        }
        shades.iter().any(|shade| {
            if shade.away > near + shade.reach {
                return false;
            }
            let b = &self.occluders[shade.block];
            let from = shade.from;
            let (min, max) = ([-b.half[0], b.height[0], -b.half[1]], [b.half[0], b.height[1], b.half[1]]);
            (0..8).all(|corner| {
                let p: V3 = std::array::from_fn(|k| if corner >> k & 1 == 0 { low[k] } else { high[k] });
                let q = b.local(p[0], p[2]);
                let to = [q[0], p[1], q[1]];
                let (mut enter, mut leave) = (0.0_f32, 1.0_f32);
                for k in 0..3 {
                    let d = to[k] - from[k];
                    if d.abs() < 1e-6 {
                        if from[k] < min[k] || from[k] > max[k] {
                            return false;
                        }
                        continue;
                    }
                    let (a, b) = ((min[k] - from[k]) / d, (max[k] - from[k]) / d);
                    (enter, leave) = (enter.max(a.min(b)), leave.min(a.max(b)));
                }
                enter <= leave
            })
        })
    }

    /// What to draw from `eye`; `k` scales the distances with the tier, `lean`
    /// takes the sober level written in the village file.
    pub fn visible(&self, eye: V3, view_projection: &[f32; 16], lights: [&[f32; 16]; 2], inner: &[f32; 16], hero: [f32; 2], k: f32, lean: bool, out: &mut Visible) {
        // Standing still: same inputs and nothing fading, the lists are the
        // ones held. Cost: one comparison of 380 bytes instead of O(instances).
        let focus = out.focus.unwrap_or_default();
        let mut bits = [0; 94];
        let inputs = eye.iter().chain(view_projection).chain(lights[0]).chain(lights[1]).chain(inner).chain(&hero).chain([&k]).chain(&focus).chain(&out.cut).chain(out.opened.as_flattened());
        for (to, from) in bits.iter_mut().zip(inputs) {
            *to = from.to_bits();
        }
        let flags = u32::from(lean) | u32::from(out.focus.is_some()) << 1;
        #[cfg(test)]
        let flags = flags | u32::from(out.unboxed) << 2 | u32::from(out.unparted) << 3;
        let rest = Rest { site: std::ptr::from_ref(self) as usize, bits, flags };
        if out.rest == Some(rest) {
            return;
        }
        // Whether a fade, a veil or a door changed in this call.
        let mut moved = false;
        let tier = self.tiers[usize::from(lean)];
        let frustum = Frustum::new(view_projection);
        // A caster is kept when its box meets the light's box, seen or not.
        let [near_light, far_light] = lights.map(Frustum::new);
        // Casters inside what the near map shows: the ones that are counted.
        let inner = Frustum::new(inner);
        let mut counted = 0;
        let weight = |i: &Instance, lod: usize| {
            let model = &self.models[i.model];
            (0..2).filter_map(|m| usize::try_from(model.mesh[lod * 2 + m]).ok()).map(|m| self.meshes[m].triangles).sum::<u32>()
        };
        let seen = |i: &Instance| frustum.sphere(i.sphere.0, i.sphere.1);
        // The sphere of a long wall or of a whole sector reaches far past it: the
        // box, with the same 0.5 m of wind and a margin for the camera jitter,
        // drops what cannot put a pixel on screen.
        let mut culled = 0;
        #[cfg(test)]
        let unboxed = out.unboxed;
        #[cfg(not(test))]
        let unboxed = false;
        let boxed = |i: &Instance| {
            let pad = 0.5 + distance_to(eye, i.low, i.high) * 0.004;
            unboxed || frustum.boxed([i.low[0] - pad, i.low[1] - pad, i.low[2] - pad], [i.high[0] + pad, i.high[1] + pad, i.high[2] + pad])
        };
        // (mesh, fading) -> instances, for the view and for the shadow.
        let slots = self.meshes.len() * 2;
        let mut scratch = std::mem::take(&mut out.scratch);
        let Scratch { lists, merged, houses, forced_far, swung, runs } = &mut scratch;
        out.cover.eye = eye;
        let shades = &mut out.cover.shades;
        let [main, shadow, far_shadow] = lists;
        for list in [&mut *main, &mut *shadow, &mut *far_shadow] {
            list.resize_with(slots, Vec::new);
        }
        self.shades(eye, shades);
        // In a room the walls in front are dissolved, houses beyond them too:
        // none may then hide what stands behind.
        if self.rooms.iter().any(|r| r.depth_in(hero[0], hero[1]) > 0.0) {
            shades.clear();
        }
        self.keep_solid(eye, out.cut, &out.opened, shades);
        self.keep_shut(eye, hero, &out.doors, shades);
        #[cfg(test)]
        if out.unhidden {
            shades.clear();
        }
        let prop = |i: &Instance, fade: f32| Prop { rows: i.rows, info: [0.0, fade, 0.0, 0.0] };
        let push = |list: &mut Vec<Vec<Prop>>, i: &Instance, lod: usize, fade: f32| {
            let model = &self.models[i.model];
            for material in 0..2 {
                let mesh = model.mesh[lod * 2 + material];
                if mesh >= 0 {
                    list[mesh as usize * 2 + usize::from(fade < 1.0)].push(prop(i, fade));
                }
            }
        };
        // Only the closest houses keep their detailed level.
        houses.clear();
        if tier.houses != u32::MAX {
            houses.extend(self.instances.iter().enumerate().filter(|(_, i)| self.models[i.model].flags & 4 != 0).map(|(n, i)| (distance_to(eye, i.low, i.high), n)));
            houses.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        }
        forced_far.clear();
        forced_far.resize(self.instances.len(), false);
        houses.iter().skip(tier.houses as usize).for_each(|h| forced_far[h.1] = true);
        let merged_shadows = self.clusters.iter().any(|c| c.shadow.is_some());
        out.frame += 1;
        out.fades.resize(self.instances.len() + self.clusters.len(), Fade::default());
        let step = out.step.clamp(0.0, 1.0);
        let towards = |v: f32, wanted: bool| if wanted { (v + step).min(1.0) } else { (v - step).max(0.0) };
        let frame = out.frame;
        // Where each cluster stands: 0 to 1, its members go to their far level;
        // 1 to 2, its merged mesh takes over from them. One after the other, so
        // that no pixel is ever asked to choose between three meshes.
        merged.clear();
        merged.extend(self.clusters.iter().enumerate().map(|(n, c)| {
            let fade = &mut out.fades[self.instances.len() + n];
            let at = (c.distance * k).max(0.01);
            fade.far = ((distance_to(eye, c.instance.low, c.instance.high) - at * 0.9) / (at * 0.25)).clamp(0.0, 2.0);
            fade.frame = frame;
            fade.far
        }));
        for (c, &stage) in self.clusters.iter().zip(merged.iter()) {
            let (i, m) = (&c.instance, (stage - 1.0).clamp(0.0, 1.0));
            if m > 0.0 && seen(i) {
                // The complement of what the members keep.
                if boxed(i) && !self.hidden(shades, eye, i.low, i.high) {
                    push(main, i, 0, if m >= 1.0 { 1.0 } else { -(1.0 - m).max(0.02) });
                } else {
                    culled += weight(i, 0);
                }
            }
        }
        // Doors open before whoever comes near can look in, and the furnished
        // room takes over from the fake one behind the windows.
        out.doors.resize(self.rooms.len(), RoomState::default());
        let at_once = step >= 1.0;
        let mut special = std::mem::take(&mut out.special);
        special.resize(self.instances.len(), false);
        special.fill(false);
        // Swung leaves, so that their shadow opens with them.
        swung.clear();
        for (room, state) in self.rooms.iter().zip(&mut out.doors) {
            let inside = room.depth_in(hero[0], hero[1]) > 0.0;
            let near = (hero[0] - room.door_at[0]).hypot(hero[1] - room.door_at[1]);
            let before = (state.open, state.shown, state.held, state.wanted_open);
            state.wanted_open = inside || near < if state.wanted_open { 3.8 } else { 3.2 };
            let box_ = &self.instances[room.room];
            let far = distance_to(eye, box_.low, box_.high);
            // The furnished room takes over from the fake one behind the
            // windows as the eye comes, from 7.5 to 6 m. A door that opens, or
            // is still ajar, brings it in by itself: the camera trails well behind.
            let share = if inside { 0.0 } else { ((7.5 - far) / 1.5).clamp(0.0, 1.0) };
            let door = inside || state.wanted_open || state.open > 0.0;
            let go = |v: f32, wanted: bool, s: f32| if at_once { f32::from(u8::from(wanted)) } else if wanted { (v + s).min(1.0) } else { (v - s).max(0.0) };
            state.held = go(if door { state.held.max(share) } else { state.held }, door, step);
            state.shown = state.held.max(share);
            // The leaf stays shut until the room has faded in behind it.
            state.open = go(state.open, state.wanted_open && state.shown >= 1.0, step * 0.55);
            moved |= before != (state.open, state.shown, state.held, state.wanted_open);
            [room.room, room.door, room.backs].iter().for_each(|&i| special[i] = true);
            let t = state.shown;
            let room_box = &self.instances[room.room];
            // Boxes out of the frustum: not drawn, still counted. Kept while the
            // fake room is in view, which dithers against this one.
            let mut drawn = t > 0.0 && (seen(room_box) || seen(&self.instances[room.backs]));
            if drawn && !boxed(room_box) && !boxed(&self.instances[room.backs]) {
                culled += weight(room_box, 0);
                drawn = false;
            }
            if drawn {
                push(main, room_box, 0, t);
                // Marks the indoor lighting.
                let model = &self.models[room_box.model];
                for &mesh in model.mesh[..2].iter().filter(|&&m| m >= 0) {
                    if let Some(p) = main[mesh as usize * 2 + usize::from(t < 1.0)].last_mut() {
                        p.info[2] = 1.0;
                    }
                }
            }
            let group = |i: &Instance| usize::try_from(i.cluster).ok().and_then(|c| merged.get(c)).map_or(0.0, |s| (s - 1.0).clamp(0.0, 1.0));
            let backs = &self.instances[room.backs];
            if t < 1.0 && group(backs) < 1.0 && seen(backs) {
                if boxed(backs) {
                    push(main, backs, 0, if t <= 0.0 { 1.0 } else { -t });
                } else {
                    culled += weight(backs, 0);
                }
            }
            // The leaf swings on its hinge, which is the origin of its mesh.
            if group(&self.instances[room.door]) < 1.0 && frustum.sphere([room.hinge[0] + ORIGIN.0, room.hinge[1] + LEVEL + 0.6, room.hinge[2] + ORIGIN.1], 1.6) {
                let eased = state.open * state.open * (3.0 - 2.0 * state.open);
                let (s, c) = (room.hinge_yaw + room.open_angle * eased).sin_cos();
                let leaf = &self.instances[room.door];
                let mut rows = leaf.rows;
                if eased > 0.0 {
                    (rows[0][0], rows[0][2], rows[2][0], rows[2][2]) = (c, s, -s, c);
                }
                let turned = Instance { model: leaf.model, rows, cluster: -1, ..*leaf };
                push(main, &turned, 0, 1.0);
            }
            let eased = state.open * state.open * (3.0 - 2.0 * state.open);
            if eased > 0.0 {
                let (s, c) = (room.hinge_yaw + room.open_angle * eased).sin_cos();
                let leaf = &self.instances[room.door];
                let mut rows = leaf.rows;
                (rows[0][0], rows[0][2], rows[2][0], rows[2][2]) = (c, s, -s, c);
                swung.push((room.door, Instance { model: leaf.model, rows, cluster: -1, ..*leaf }));
            }
        }
        out.veils.resize(self.instances.len(), 0.0);
        for (index, i) in self.instances.iter().enumerate() {
            let model = &self.models[i.model];
            if special[index] {
                let i = swung.iter().find(|(door, _)| *door == index).map_or(i, |(_, turned)| turned);
                if model.shadow {
                    let (c, r) = i.sphere;
                    let has_far = model.mesh[2] >= 0 || model.mesh[3] >= 0;
                    if near_light.sphere(c, r) {
                        push(shadow, i, usize::from(has_far), 1.0);
                        counted += if inner.sphere(c, r) { weight(i, usize::from(has_far)) } else { 0 };
                    }
                    if far_light.sphere(c, r) {
                        push(far_shadow, i, usize::from(has_far), 1.0);
                    }
                }
                continue;
            }
            let d = distance_to(eye, i.low, i.high);
            let has_far = model.mesh[2] >= 0 || model.mesh[3] >= 0;
            // Small things are never cut: past the range the village file gave
            // for them they take their sober level much earlier.
            let near = if model.max_distance > 0.0 { model.lod_distance.min(model.max_distance * 0.7) } else { model.lod_distance };
            let switch = near * k * tier.lod;
            let stage = usize::try_from(i.cluster).ok().and_then(|c| merged.get(c)).copied().unwrap_or(0.0);
            let group = (stage - 1.0).clamp(0.0, 1.0);
            let fade = &mut out.fades[index];
            let fresh = fade.frame == 0 || fade.frame + 1 != frame || step >= 1.0;
            // The house budget runs in time; the distance hand-over follows the
            // distance itself, over a wide band.
            let before = fade.far;
            if has_far && switch > 0.0 {
                let forced = forced_far[index];
                fade.far = if fresh { f32::from(u8::from(forced)) } else { towards(fade.far, forced) };
            } else {
                fade.far = 0.0;
            }
            moved |= fade.far != before;
            fade.frame = frame;
            let t = if has_far && switch > 0.0 { fade.far.max(handover(d, switch, if model.max_distance > 0.0 { SHORT_BAND_END } else { BAND_END })) } else { 0.0 };
            // Gone to the far level before its cluster starts taking over.
            let t = if has_far { t.max(stage.min(1.0)) } else { t };
            // A thin thing between the eye and the walker lets them be seen.
            let mut keep = 1.0;
            if self.thin[index] {
                let hides = out.focus.is_some_and(|focus| crosses(eye, focus, i.low, i.high));
                let veil = &mut out.veils[index];
                let before = *veil;
                *veil = if hides { (*veil + step).min(1.0) } else { (*veil - step).max(0.0) };
                moved |= *veil != before;
                keep = 1.0 - 0.7 * *veil;
            }
            // Nothing is ever cut by distance: an object only gives way to the
            // merged mesh of its cluster.
            if group >= 1.0 {
            } else if group > 0.0 {
                if seen(i) {
                    if boxed(i) && !self.hidden(shades, eye, i.low, i.high) {
                        push(main, i, usize::from(has_far), (1.0 - group).max(0.02));
                    } else {
                        culled += weight(i, usize::from(has_far));
                    }
                }
            } else if seen(i) {
                // 0 near level only, 1 far level only.
                if !boxed(i) || self.hidden(shades, eye, i.low, i.high) {
                    culled += if t < 1.0 { weight(i, 0) } else { 0 } + if t > 0.0 { weight(i, 1) } else { 0 };
                } else if t <= 0.0 {
                    push(main, i, 0, keep);
                } else if t >= 1.0 {
                    push(main, i, 1, keep);
                } else {
                    // Complementary dither patterns: negative keeps the rest.
                    push(main, i, 0, (1.0 - t).max(0.02));
                    push(main, i, 1, -(1.0 - t).max(0.02));
                }
            }
            // Casters do not depend on the view nor on the distance: what is
            // off screen still shades what is on screen.
            let merged_caster = merged_shadows && i.cluster >= 0 || model.flags & 1 != 0 && merged_shadows;
            if !merged_caster && model.shadow {
                let (c, r) = i.sphere;
                if near_light.sphere(c, r) {
                    push(shadow, i, usize::from(has_far), 1.0);
                    counted += if inner.sphere(c, r) { weight(i, usize::from(has_far)) } else { 0 };
                }
                if far_light.sphere(c, r) {
                    push(far_shadow, i, usize::from(has_far), 1.0);
                }
            }
        }
        for c in &self.clusters {
            if let Some(s) = &c.shadow {
                let (c, r) = s.sphere;
                if near_light.sphere(c, r) {
                    push(shadow, s, 0, 1.0);
                    counted += if inner.sphere(c, r) { weight(s, 0) } else { 0 };
                }
                if far_light.sphere(c, r) {
                    push(far_shadow, s, 0, 1.0);
                }
            }
        }
        out.special = special;
        out.draws.clear();
        out.shadow.clear();
        out.far_shadow.clear();
        out.instances.clear();
        out.triangles = 0;
        out.shadow_triangles = 0;
        // The far cascade is redrawn one frame in six.
        let mut far_triangles = 0;
        let mut drawn_near = 0;
        // Parts are tested for the view and the near cascade: the far one holds
        // all of its box already (nothing to gain, measured).
        #[cfg(test)]
        let unparted = out.unparted;
        #[cfg(not(test))]
        let unparted = false;
        let passes = [
            (main, &mut out.draws, &mut out.triangles, Some((&frustum, Some(eye)))),
            (shadow, &mut out.shadow, &mut drawn_near, Some((&near_light, None))),
            (far_shadow, &mut out.far_shadow, &mut far_triangles, None),
        ];
        for (pass, (lists, draws, total, cull)) in passes.into_iter().enumerate() {
            for (slot, items) in lists.iter_mut().enumerate() {
                if items.is_empty() {
                    continue;
                }
                let mesh = &self.meshes[slot / 2];
                let flags = mesh.material | (slot as u32 & 1) << 2;
                let whole = mesh.triangles * 3;
                let mut draw = Draw { mesh: (slot / 2) as u32, flags, first: 0, count: 1, index_first: 0, index_count: whole };
                let parts = &self.parts[mesh.parts.start as usize..mesh.parts.end as usize];
                if let Some((volume, from)) = cull.filter(|_| !parts.is_empty() && !unparted) {
                    // Only foliage moves, and not in the shadow pass.
                    let pad = PART_PAD + if pass == 0 && mesh.material == 1 { SWAY } else { 0.0 };
                    // The instances cut by the volume leave the list, one draw a
                    // run. In view the order of the list is kept (at equal depth
                    // the first drawn shows), so a cut one also ends the run of
                    // whole ones; shadows are depth only and keep one batch.
                    let mut held = out.instances.len();
                    let flush = |from: usize, to: usize, draws: &mut Vec<Draw>, total: &mut u32| {
                        if to > from {
                            draws.push(Draw { first: from as u32, count: (to - from) as u32, ..draw });
                            *total += mesh.triangles * (to - from) as u32;
                        }
                    };
                    items.retain(|item| {
                        if !kept_runs(parts, &item.rows, volume, pad, from, runs) {
                            if pass != 0 {
                                return true;
                            }
                            out.instances.push(*item);
                            return false;
                        }
                        if pass == 0 {
                            flush(held, out.instances.len(), draws, total);
                        }
                        let first = out.instances.len() as u32;
                        out.instances.push(*item);
                        held = out.instances.len();
                        let mut kept = 0;
                        for &(index_first, index_count) in runs.iter() {
                            draws.push(Draw { first, index_first, index_count, ..draw });
                            kept += index_count / 3;
                        }
                        *total += kept;
                        // Kept in the count the planner budgets with.
                        if pass == 0 {
                            culled += mesh.triangles - kept;
                        }
                        false
                    });
                    if pass == 0 {
                        flush(held, out.instances.len(), draws, total);
                    }
                }
                // What is left in the list: one instanced draw.
                if !items.is_empty() {
                    *total += mesh.triangles * items.len() as u32;
                    (draw.first, draw.count, draw.index_first, draw.index_count) = (out.instances.len() as u32, items.len() as u32, 0, whole);
                    draws.push(draw);
                    out.instances.append(items);
                }
            }
        }
        out.culled = culled;
        // With no step nothing can move, settled or not.
        out.rest = (!moved && step > 0.0).then_some(rest);
        out.shadow_triangles += counted + far_triangles / 6;
        // Opaque first, then cut-outs, water last (it blends).
        out.draws.sort_unstable_by_key(|d| (d.flags & 3, d.flags >> 2, d.mesh, d.first, d.index_first));
        out.scratch = scratch;
        debug_assert!(self.models.iter().any(|m| m.flags == 2));
    }
}

/// The triangles of every mesh of the file, in mesh space.
#[cfg(test)]
fn triangles_of(data: &[u8]) -> Vec<Vec<[V3; 3]>> {
    let u = |a: usize| u32::from_le_bytes(data[a..a + 4].try_into().unwrap()) as usize;
    let half = |a: usize| u16::from_le_bytes(data[a..a + 2].try_into().unwrap()) as usize;
    let section = |tag: &[u8]| {
        let at = (0..u(8)).map(|n| 12 + 16 * n).find(|&a| &data[a..a + 4] == tag).unwrap();
        (u(at + 4), u(at + 12))
    };
    let ((meshes, count), (vertices, _), (indices, _)) = (section(b"MESH"), section(b"VERT"), section(b"INDX"));
    (0..count)
        .map(|m| {
            let a = meshes + 48 * m;
            let [first, _, start, total, size] = std::array::from_fn(|k| u(a + 4 * k));
            let f = |k: usize| f32::from_bits(u(a + 24 + 4 * k) as u32);
            let vertex = |n: usize| -> V3 {
                let at = indices + start + n * size;
                let v = vertices + 28 * (first + if size == 2 { half(at) } else { u(at) });
                std::array::from_fn(|k| f(k) + half(v + 2 * k) as f32 / 65535.0 * (f(3 + k) - f(k)))
            };
            (0..total / 3).map(|t| std::array::from_fn(|c| vertex(3 * t + c))).collect()
        })
        .collect()
}

#[cfg(test)]
impl Site {
    /// World triangles of everything solid: what the test robot looks at.
    pub fn solid_triangles(&self, data: &[u8]) -> Vec<([V3; 3], u32)> {
        let meshes = triangles_of(data);
        let skip: Vec<usize> = self.rooms.iter().flat_map(|r| [r.door, r.backs]).collect();
        let mut out = Vec::new();
        for (n, i) in self.instances.iter().enumerate() {
            let model = &self.models[i.model];
            let size: V3 = std::array::from_fn(|k| i.high[k] - i.low[k]);
            // Water, and small things the camera and the walker may brush.
            if skip.contains(&n) || model.flags & 2 != 0 || (size[0].max(size[2]) < 0.35 && size[1] < 0.6) || self.thin[n] || model.mesh[0] < 0 {
                continue;
            }
            for t in &meshes[model.mesh[0] as usize] {
                out.push((t.map(|v| std::array::from_fn(|k| crate::math::dot([i.rows[k][0], i.rows[k][1], i.rows[k][2]], v) + i.rows[k][3])), n as u32));
            }
        }
        out
    }

    /// Size of an instance and its centre in village space, for reports.
    pub fn describe(&self, n: u32) -> String {
        let i = &self.instances[n as usize];
        let size: V3 = std::array::from_fn(|k| i.high[k] - i.low[k]);
        format!("#{n} size {size:.1?} at {:.1?}", [(i.low[0] + i.high[0]) * 0.5 - ORIGIN.0, i.low[1] - LEVEL, (i.low[2] + i.high[2]) * 0.5 - ORIGIN.1])
    }

    /// Every room of every level, and which of them hold this point.
    pub fn volume_count(&self) -> usize {
        self.volumes.len()
    }

    pub fn in_volume(&self, n: usize, x: f32, feet: f32, z: f32) -> bool {
        let v = &self.volumes[n];
        let p = v.local(x, z);
        p[0].abs() < v.half[0] && p[1].abs() < v.half[1] && feet > v.height[0] - 0.1 && feet < v.height[0] + 0.3
    }

    /// Middle of a room: x, z, floor.
    #[cfg(test)]
    pub(crate) fn volume_floor(&self, n: usize) -> [f32; 3] {
        let v = &self.volumes[n];
        [v.x, v.z, v.height[0]]
    }

    pub fn volume_name(&self, n: usize) -> String {
        let v = &self.volumes[n];
        format!("{n} at {:.1} {:.1} floor {:.2}", v.x - ORIGIN.0, v.z - ORIGIN.1, v.height[0] - LEVEL)
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    /// A village of one house and one bridge over a stream, as the cooker writes.
    pub(crate) fn tiny() -> Vec<u8> {
        let f = |v: &[f32]| v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>();
        let u = |v: &[u32]| v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>();
        let mesh = |tri: u32, material: u32| [u(&[0, 3, 0, tri * 3, 2, material]), f(&[-1.0, 0.0, -1.0, 1.0, 3.0, 1.0])].concat();
        let model = |m: [i32; 4], lod: f32, max: f32, flags: u32| {
            [u(&m.map(|v| v as u32)), f(&[lod, max]), u(&[1, flags])].concat()
        };
        let n = 96usize;
        let mut grid = [u(&[n as u32]), f(&[0.5, -24.0])].concat();
        // A stream across the village, z from 8 to 10.
        for j in 0..n {
            let z = -24.0 + 0.5 * (j as f32 + 0.5);
            grid.extend(std::iter::repeat_n(if (8.0..10.0).contains(&z) { 3u8 } else { 0 }, n));
        }
        grid.extend(f(&vec![0.0; n * n]));
        grid.extend(f(&vec![-0.3; n * n]));
        let sections: Vec<(&[u8; 4], Vec<u8>, u32)> = vec![
            (b"MESH", [mesh(1000, 0), mesh(100, 0), mesh(10, 0)].concat(), 3),
            (b"MODL", [model([0, -1, 1, -1], 10.0, 0.0, 0), model([2, -1, -1, -1], 0.0, 0.0, 2)].concat(), 2),
            (b"INST", [u(&[0]), f(&[5.0, 0.0, 0.0, 0.0, 1.0]), u(&[u32::MAX, 0]), u(&[1]), f(&[0.0, 0.0, 9.0, 0.0, 1.0]), u(&[u32::MAX, 0])].concat(), 2),
            (b"CLUS", Vec::new(), 0),
            (b"CIRC", f(&[-5.0, 0.0, 0.5]), 1),
            (b"BOXS", f(&[5.0, 0.0, 1.0, 1.0, 0.0]), 1),
            (b"OCCL", f(&[5.0, 1.5, 0.0, 0.0, 1.5, 3.0, 1.5]), 1),
            (b"META", f(&[24.0, -10.0, 10.0, -17.0, -9.0, 1.2, -1.0, 1.0, -9.0, -7.0, 1.2, 7.5, 10.5, 0.8, -0.1, 1.5, 24.0]), 17),
            (b"GRID", grid, 1),
        ];
        let mut table = Vec::new();
        let mut body = Vec::new();
        let header = 12 + 16 * sections.len();
        for (tag, data, count) in &sections {
            table.extend_from_slice(*tag);
            table.extend(u(&[(header + body.len()) as u32, data.len() as u32, *count]));
            body.extend_from_slice(data);
        }
        [b"NVIL".to_vec(), u(&[1, sections.len() as u32]), table, body].concat()
    }

    fn at(x: f32, z: f32) -> (f32, f32) {
        (x + ORIGIN.0, z + ORIGIN.1)
    }

    /// A cluster box grows after it is made: its sphere must follow.
    /// Kept lists against everything listed anew:
    /// walks, stops, turns and doors, on the cooked village.
    #[test]
    fn kept_lists_are_the_recomputed_ones() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let data = crate::pack::load(&std::fs::read(path).unwrap()).unwrap().into_owned();
        let s = Site::parse(&data).unwrap();
        let drawn = |v: &Visible, far: bool| {
            let far: &[Draw] = if far { &v.far_shadow } else { &[] };
            [&v.draws[..], &v.shadow[..], far].map(|list| {
                list.iter()
                    .map(|d| {
                        let props = &v.instances[d.first as usize..(d.first + d.count) as usize];
                        let bits: Vec<u32> = props.iter().flat_map(|p| p.rows.iter().flatten().chain(&p.info).map(|f| f.to_bits())).collect();
                        (d.mesh, d.flags, d.index_first, d.index_count, bits)
                    })
                    .collect::<Vec<_>>()
            })
        };
        let door = s.rooms[0].door_at;
        for lean in [false, true] {
            let (mut kept, mut whole) = (Visible::default(), Visible::default());
            let (mut reused, mut eye, mut far, mut hero) = (0, [0.0; 3], [0.0; 16], [0.0; 2]);
            let mut target = [0.0; 3];
            for n in 0..3000u32 {
                // 100 frames moving, 200 standing; every third stop is at a door.
                if n % 300 < 100 {
                    let (p, yaw, _) = crate::player::village_path(n as f32 * 0.25);
                    let p = if (n / 300) % 3 == 2 { [door[0] + (n % 300) as f32 * 0.01 - 1.0, door[1]] } else { p };
                    let f = crate::player::forward(yaw);
                    (hero, target) = (p, [p[0], LEVEL + 1.25, p[1]]);
                    eye = [p[0] - f[0] * 5.0, LEVEL + 2.0, p[1] - f[1] * 5.0];
                }
                let update_far = n % 6 == 0;
                if update_far {
                    far = crate::math::mul(&crate::math::perspective_reversed(1.4, 1.0, 1.0, 300.0), &crate::math::look_at([eye[0], eye[1] + 60.0, eye[2] + 20.0], eye));
                }
                let m = crate::math::mul(&crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0), &crate::math::look_at(eye, target));
                let step = if n == 0 { 1.0 } else { 1.0 / 21.0 };
                (kept.step, whole.step, kept.focus, whole.focus) = (step, step, Some(target), Some(target));
                whole.rest = None;
                reused += u32::from(kept.rest.is_some());
                s.visible(eye, &m, [&m, &far], &m, hero, 0.9, lean, &mut kept);
                s.visible(eye, &m, [&m, &far], &m, hero, 0.9, lean, &mut whole);
                assert_eq!((kept.triangles, kept.shadow_triangles, kept.culled), (whole.triangles, whole.shadow_triangles, whole.culled), "frame {n}");
                assert!(drawn(&kept, update_far) == drawn(&whole, update_far), "frame {n}");
                assert!(kept.door_wanted().eq(whole.door_wanted()), "frame {n}");
            }
            assert!(reused > 500, "lists kept on {reused} frames");
        }
    }

    /// Everything left out for standing behind a building (village, people) is
    /// behind triangles drawn in that same frame, whole and opaque: every sight
    /// line to it inside the view meets one. Also measures the gain, and that
    /// the budget total does not move. Fails if it checked nothing.
    #[test]
    fn what_the_buildings_hide_is_behind_real_walls() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let data = crate::pack::load(&std::fs::read(path).unwrap()).unwrap().into_owned();
        let s = Site::parse(&data).unwrap();
        let meshes = super::triangles_of(&data);
        let sub = |a: V3, b: V3| -> V3 { std::array::from_fn(|k| a[k] - b[k]) };
        let cross = |a: V3, b: V3| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
        let dot = |a: V3, b: V3| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        let meets = |from: V3, to: V3, t: &[V3; 3]| {
            let (d, e1, e2) = (sub(to, from), sub(t[1], t[0]), sub(t[2], t[0]));
            let p = cross(d, e2);
            let det = dot(e1, p);
            if det.abs() < 1e-12 {
                return false;
            }
            let o = sub(from, t[0]);
            let u = dot(o, p) / det;
            let q = cross(o, e1);
            let v = dot(d, q) / det;
            u >= -1e-5 && v >= -1e-5 && u + v <= 1.0 + 2e-5 && (0.0..1.0).contains(&(dot(e2, q) / det))
        };
        let (mut items, mut people, mut rays) = (0u64, 0u64, 0u64);
        let (mut before, mut after) = (Vec::new(), Vec::new());
        for n in 0..60 {
            let (p, yaw, _) = crate::player::village_path(n as f32 * 1.5);
            let f = crate::player::forward(yaw);
            let eye = [p[0] - f[0] * 5.0, LEVEL + 2.0, p[1] - f[1] * 5.0];
            let m = crate::math::mul(&crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0), &crate::math::look_at(eye, [p[0], LEVEL + 1.25, p[1]]));
            let mut out = Visible { step: 1.0, unparted: true, ..Default::default() };
            let mut all = Visible { step: 1.0, unparted: true, unhidden: true, ..Default::default() };
            for o in [&mut out, &mut all] {
                s.visible(eye, &m, [&m, &m], &m, p, 0.9, false, o);
            }
            assert_eq!(out.triangles + out.culled, all.triangles + all.culled, "view {n}: budget moved");
            before.push(all.triangles);
            after.push(out.triangles);
            // What may block a ray, cut-out leaves apart: (box, triangles, fade).
            type Tris = Vec<[V3; 3]>;
            let mut walls: Vec<(V3, V3, Tris, f32)> = Vec::new();
            let mut drawn = std::collections::HashSet::new();
            for d in &out.draws {
                for q in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                    drawn.insert((d.mesh, q.rows.map(|r| r.map(f32::to_bits))));
                    if d.flags & 3 != 0 {
                        continue;
                    }
                    let tris: Tris = meshes[d.mesh as usize]
                        .iter()
                        .map(|t| t.map(|v| std::array::from_fn(|k| dot([q.rows[k][0], q.rows[k][1], q.rows[k][2]], v) + q.rows[k][3])))
                        .collect();
                    let low = std::array::from_fn(|k| tris.iter().flatten().fold(f32::MAX, |a, v| a.min(v[k])) - 0.001);
                    let high = std::array::from_fn(|k| tris.iter().flatten().fold(f32::MIN, |a, v| a.max(v[k])) + 0.001);
                    walls.push((low, high, tris, q.info[1]));
                }
            }
            // Whole meshes first: one of them alone settles a ray.
            walls.sort_by(|a, b| (b.3 >= 1.0).cmp(&(a.3 >= 1.0)));
            let hit = |w: &(V3, V3, Tris, f32), at: V3| crosses(eye, at, w.0, w.1) && w.2.iter().any(|t| meets(eye, at, t));
            // The dither of `faded`: a pixel keeps a fade `f > 0` where d < f and
            // a fade `-g` where d >= g, the same d for all. A ray is blocked by
            // one whole surface, or by f and -g with f >= g.
            let blocked = |at: V3| {
                let (mut kept, mut rest) = (0.0_f32, 2.0_f32);
                walls.iter().any(|w| {
                    let useful = if w.3 >= 0.0 { w.3 > kept } else { -w.3 < rest };
                    if useful && hit(w, at) {
                        if w.3 >= 0.0 { kept = w.3 } else { rest = -w.3 }
                    }
                    kept >= 1.0 || kept >= rest
                })
            };
            // Left out by the buildings: drawn without them, not drawn with them.
            let mut gone: Vec<(V3, V3)> = Vec::new();
            for d in &all.draws {
                for q in &all.instances[d.first as usize..(d.first + d.count) as usize] {
                    if !drawn.contains(&(d.mesh, q.rows.map(|r| r.map(f32::to_bits)))) {
                        let tris = &meshes[d.mesh as usize];
                        let world = |v: V3| -> V3 { std::array::from_fn(|k| dot([q.rows[k][0], q.rows[k][1], q.rows[k][2]], v) + q.rows[k][3]) };
                        let low = std::array::from_fn(|k| tris.iter().flatten().fold(f32::MAX, |a, &v| a.min(world(v)[k])));
                        let high = std::array::from_fn(|k| tris.iter().flatten().fold(f32::MIN, |a, &v| a.max(world(v)[k])));
                        gone.push((low, high));
                        items += 1;
                    }
                }
            }
            let frustum = Frustum::new(&m);
            for k in 0..60 {
                let (q, ..) = crate::player::village_path(k as f32 * 1.5);
                if frustum.sphere([q[0], LEVEL + 0.9, q[1]], 1.2)
                    && s.hidden(&out.cover.shades, eye, [q[0] - 1.5, LEVEL - 0.5, q[1] - 1.5], [q[0] + 1.5, LEVEL + 2.0, q[1] + 1.5])
                {
                    people += 1;
                    gone.push(([q[0] - 0.8, LEVEL + 0.03, q[1] - 0.8], [q[0] + 0.8, LEVEL + 1.9, q[1] + 0.8]));
                }
            }
            let mut last = 0;
            for (low, high) in gone {
                for c in 0..27usize {
                    let w: V3 = [c % 3, c / 3 % 3, c / 9].map(|v| v as f32 / 2.0);
                    let at: V3 = std::array::from_fn(|k| low[k] + (high[k] - low[k]) * w[k]);
                    let clip = crate::math::apply(&m, at);
                    if clip[3] <= 0.15 || clip[0].abs() > clip[3] || clip[1].abs() > clip[3] {
                        continue;
                    }
                    rays += 1;
                    if walls.get(last).is_some_and(|w| w.3 >= 1.0 && hit(w, at)) {
                        continue;
                    }
                    if let Some(found) = walls.iter().position(|w| w.3 >= 1.0 && hit(w, at)) {
                        last = found;
                        continue;
                    }
                    assert!(blocked(at), "view {n}: {at:?} left out but seen from {eye:?}");
                }
            }
        }
        before.sort();
        after.sort();
        let sum = |v: &[u32]| v.iter().map(|&x| u64::from(x)).sum::<u64>();
        println!("HIDDEN proof: {items} village instances and {people} standing places left out, {rays} sight lines blocked");
        println!("HIDDEN gain: village triangles median {} -> {}, mean {} -> {}", before[30], after[30], sum(&before) / 60, sum(&after) / 60);
        assert!(rays > 0, "nothing was checked");
    }

    /// Standing still, a wall that gets cut or a room that opens must remake
    /// the lists: both change what the buildings hide.
    #[test]
    fn kept_lists_follow_the_cut_and_the_opened_room() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let data = crate::pack::load(&std::fs::read(path).unwrap()).unwrap().into_owned();
        let s = Site::parse(&data).unwrap();
        let listed = |v: &Visible| (v.triangles, v.culled, v.instances.iter().map(|p| p.rows.map(|r| r.map(f32::to_bits))).collect::<Vec<_>>());
        let (mut cut_changed, mut room_changed) = (0, 0);
        for n in 0..60 {
            let (p, yaw, _) = crate::player::village_path(n as f32 * 1.5);
            let f = crate::player::forward(yaw);
            let eye = [p[0] - f[0] * 5.0, LEVEL + 2.0, p[1] - f[1] * 5.0];
            let m = crate::math::mul(&crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0), &crate::math::look_at(eye, [p[0], LEVEL + 1.25, p[1]]));
            let mut kept = Visible { step: 1.0, ..Default::default() };
            let see = |o: &mut Visible| s.visible(eye, &m, [&m, &m], &m, p, 0.9, false, o);
            (0..4).for_each(|_| see(&mut kept));
            assert!(kept.rest.is_some(), "view {n}: never at rest");
            let closed = listed(&kept);
            let cut = [p[0] + f[0] * 60.0, LEVEL + 1.25, p[1] + f[1] * 60.0, 1.0];
            let opened = [[eye[0], eye[2], 1.0, 0.0], [1.0; 4], [2.0, 2.0, 1.0, 0.0], [0.0, 3.0, 1.0, 1000.0]];
            for (cut, opened, changed) in [(cut, [[0.0; 4]; 4], &mut cut_changed), ([0.0; 4], opened, &mut room_changed)] {
                (kept.cut, kept.opened) = (cut, opened);
                see(&mut kept);
                let mut whole = Visible { step: 1.0, cut, opened, ..Default::default() };
                (0..4).for_each(|_| {
                    whole.rest = None;
                    see(&mut whole);
                });
                assert!(listed(&kept) == listed(&whole), "view {n}: stale lists");
                *changed += u32::from(listed(&kept) != closed);
                (kept.cut, kept.opened) = ([0.0; 4], [[0.0; 4]; 4]);
                see(&mut kept);
                assert!(listed(&kept) == closed, "view {n}: stale after closing");
            }
        }
        println!("REST views changed by the cut: {cut_changed}, by the opened room: {room_changed}");
        assert!(cut_changed > 0 && room_changed > 0, "nothing was checked");
    }

    #[test]
    fn a_dissolved_wall_hides_nothing() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let data = crate::pack::load(&std::fs::read(path).unwrap()).unwrap().into_owned();
        let s = Site::parse(&data).unwrap();
        let (mut all, mut kept) = (Vec::new(), Vec::new());
        let none = [[0.0; 4]; 4];
        for (n, b) in s.occluders.iter().enumerate() {
            let y = (b.height[0] + b.height[1]) * 0.5;
            let eye = [b.x - 20.0, y, b.z];
            s.shades(eye, &mut all);
            if !all.iter().any(|x| x.block == n) {
                continue;
            }
            let has = |list: &[Shade]| list.iter().any(|x| x.block == n);
            // No cut: every occluder stays.
            kept.clone_from(&all);
            s.keep_solid(eye, [0.0; 4], &none, &mut kept);
            assert_eq!(kept.len(), all.len());
            // The sight line goes through the block: it no longer hides.
            s.keep_solid(eye, [b.x + 20.0, y, b.z, 1.0], &none, &mut kept);
            assert!(!has(&kept), "block {n} cut by the sight line");
            // A room opened around it: the same.
            kept.clone_from(&all);
            s.keep_solid(eye, [0.0; 4], &[[b.x, b.z, 1.0, 0.0], [1.0; 4], [2.0, 2.0, 1.0, 0.0], [0.0, 3.0, 1.0, 6.0]], &mut kept);
            assert!(!has(&kept), "block {n} in an opened room");
        }
    }

    #[test]
    fn spheres_hold_their_boxes() {
        let s = Site::parse(&tiny()).unwrap();
        for i in s.instances.iter().chain(s.clusters.iter().map(|c| &c.instance)) {
            assert_eq!(i.sphere, sphere_of(i.low, i.high));
        }
    }

    #[test]
    fn walls_and_water_stop_the_player_but_not_the_bridge() {
        let s = Site::parse(&tiny()).unwrap();
        let (x, z) = at(2.0, 0.0);
        let (mut p, mut q) = (x, z);
        for _ in 0..200 {
            (p, q) = s.walk(p, q, LEVEL, 0.05, 0.0);
        }
        assert!(p - ORIGIN.0 <= 5.0 - 1.0 - PLAYER_RADIUS + 0.01 && s.free(p, q, LEVEL), "{p}");
        let (x, z) = at(-5.2, 0.0);
        assert!(!s.free(x, z, LEVEL));
        let (nx, nz) = s.nearest_free(x, z, LEVEL);
        assert!((nx - (ORIGIN.0 - 5.0)).hypot(nz - ORIGIN.1) >= 0.5 + PLAYER_RADIUS - 0.01);
        // Water: closed to the routes, open to the player.
        let (x, z) = at(6.0, 9.0);
        assert!(!s.free(x, z, LEVEL) && s.passable(x, z, LEVEL));
        let (x, z) = at(0.0, 9.0);
        let h = s.surface(x, z).unwrap();
        assert!(h > LEVEL + 0.5 && s.free(x, z, h));
        assert!(s.inside_building([ORIGIN.0 + 5.0, LEVEL + 1.0, ORIGIN.1]));
    }

    #[test]
    fn the_terrain_is_flat_under_the_village_and_natural_far_away() {
        let s = Site::parse(&tiny()).unwrap();
        assert!((s.terrain(ORIGIN.0, ORIGIN.1, 20.0) - (LEVEL - 0.3)).abs() < 1e-4);
        assert_eq!(s.terrain(ORIGIN.0 + 200.0, ORIGIN.1, 20.0), 20.0);
    }

    #[test]
    fn levels_hand_over_with_both_meshes_in_the_band() {
        let s = Site::parse(&tiny()).unwrap();
        let mut out = Visible { step: 1.0, ..Default::default() };
        let view = |eye: V3, out: &mut Visible| {
            let m = crate::math::mul(
                &crate::math::perspective_reversed(1.2, 2.0, 0.1, 500.0),
                &crate::math::look_at(eye, [ORIGIN.0 + 5.0, LEVEL + 1.0, ORIGIN.1]),
            );
            s.visible(eye, &m, [&m, &m], &m, [1000.0; 2], 1.0, false, out);
        };
        let house = |d: f32| [ORIGIN.0 + 5.0, LEVEL + 1.5, ORIGIN.1 + 1.0 + d];
        view(house(4.0), &mut out);
        assert!(out.draws.iter().any(|d| d.mesh == 0 && d.flags == 0) && !out.draws.iter().any(|d| d.mesh == 1));
        out.step = 0.25;
        // The share of the far mesh follows the distance alone.
        let mut last = 0.0;
        for n in 0..=40 {
            view(house(7.0 + n as f32 * 0.15), &mut out);
            let fading: Vec<f32> = out.draws.iter().filter(|d| d.flags == 4).map(|d| out.instances[d.first as usize].info[1]).collect();
            let far = match fading[..] {
                [a, b] => {
                    assert!((a + b).abs() < 1e-6, "{fading:?}");
                    a.min(b).abs()
                }
                _ => f32::from(u8::from(out.draws.iter().any(|d| d.mesh == 1))),
            };
            let share = if fading.len() == 2 { 1.0 - far } else { far };
            assert!((share - last).abs() < 0.08, "step {n}: {last} to {share}");
            last = share;
        }
        view(house(30.0), &mut out);
        assert!(out.draws.iter().any(|d| d.mesh == 1) && !out.draws.iter().any(|d| d.mesh == 0));
    }

    /// On the cooked village: from one step of the camera to the next, the
    /// share of each level of each object only moves by its band's slope.
    #[test]
    fn the_cooked_village_hands_levels_over_without_a_jump() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let s = Site::parse(&crate::pack::load(&std::fs::read(path).unwrap()).unwrap()).unwrap();
        let mut out = Visible { step: 1.0, unparted: true, unboxed: true, ..Default::default() };
        let mut last = std::collections::HashMap::<(u32, [u32; 2]), f32>::new();
        let mut worst = (0.0f32, 0usize);
        for n in 0..200 {
            let eye = [ORIGIN.0, LEVEL + 2.0, ORIGIN.1 + 40.0 - n as f32 * 0.25];
            let m = crate::math::mul(
                &crate::math::perspective_reversed(2.4, 1.0, 0.1, 500.0),
                &crate::math::look_at(eye, [eye[0], eye[1], eye[2] - 10.0]),
            );
            s.visible(eye, &m, [&m, &m], &m, [1000.0; 2], 1.0, false, &mut out);
            let mut now = std::collections::HashMap::new();
            for d in &out.draws {
                for p in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                    // A negative value keeps the rest of the pattern.
                    let f = p.info[1];
                    now.insert((d.mesh, [p.rows[0][3].to_bits(), p.rows[2][3].to_bits()]), if f < 0.0 { 1.0 + f } else { f });
                }
            }
            // Only what is well inside both views: the rest enters or leaves.
            for (key, share) in &now {
                if let Some(before) = last.get(key) {
                    if (share - before).abs() > worst.0 {
                        worst = ((share - before).abs(), n);
                    }
                }
            }
            last = now;
        }
        // 25 cm in the narrowest band (a quarter of 8 m x 0.75 at least).
        assert!(worst.0 < 0.2, "share jumps by {} at step {}", worst.0, worst.1);
    }

    /// Walks and turns: whatever has a corner of its box on screen, and is not
    /// behind a building, covers all its pixels, itself or through its cluster.
    fn assert_nothing_is_dropped(s: &Site, eye: V3, m: &[f32; 16], out: &Visible, when: usize) {
        let share = |instance: &Instance, mesh: i32| -> f32 {
            out.draws
                .iter()
                .filter(|d| d.mesh as i32 == mesh)
                .flat_map(|d| &out.instances[d.first as usize..(d.first + d.count) as usize])
                .filter(|p| p.rows == instance.rows)
                .map(|p| if p.info[1] >= 0.0 { p.info[1] } else { 1.0 + p.info[1] })
                .sum()
        };
        let cover = |i: &Instance, material: usize| {
            let meshes = &s.models[i.model].mesh;
            [meshes[material], meshes[2 + material]].iter().filter(|&&m| m >= 0).map(|&m| share(i, m)).sum::<f32>()
        };
        for (n, i) in s.instances.iter().enumerate() {
            let on_screen = (0..8).any(|corner| {
                let p: V3 = std::array::from_fn(|k| if corner >> k & 1 == 0 { i.low[k] } else { i.high[k] });
                let c = crate::math::apply(m, p);
                c[3] > 0.0 && c[0].abs() <= c[3] && c[1].abs() <= c[3] && c[2] >= 0.0 && c[2] <= c[3]
            });
            if !on_screen || s.hidden(&out.cover.shades, eye, i.low, i.high) || s.models[i.model].flags & 8 != 0 {
                continue;
            }
            // The fake rooms give way to the furnished one, never to nothing.
            if let Some(r) = s.rooms.iter().find(|r| r.backs == n) {
                let both = cover(i, 0) + cover(&s.instances[r.room], 0)
                    + usize::try_from(i.cluster).ok().and_then(|c| s.clusters.get(c)).map_or(0.0, |c| cover(&c.instance, 0));
                assert!(both >= 0.95, "frame {when}: room behind the windows covers {both}");
                continue;
            }
            let merged = usize::try_from(i.cluster).ok().and_then(|c| s.clusters.get(c));
            let total = (0..2)
                .map(|material| cover(i, material) + merged.map_or(0.0, |c| cover(&c.instance, material)))
                .fold(0.0, f32::max);
            assert!(total >= 0.95, "frame {when}: instance {n} on screen covers {total}: model {} flags {} meshes {:?} cluster {} box {:?} {:?} eye {eye:?}",
                i.model, s.models[i.model].flags, s.models[i.model].mesh, i.cluster, i.low, i.high);
        }
    }

    /// Triangles of each mesh of a cooked file, in its own frame.
    /// Whether a triangle meets the five planes of a view, each moved out by
    /// `margin` metres (Sutherland-Hodgman, so a wall crossing the screen with
    /// no corner on it counts).
    fn meets(planes: &[[f32; 4]; 5], triangle: [V3; 3], margin: f32) -> bool {
        let mut polygon = triangle.to_vec();
        for p in planes {
            let d = |v: &V3| p[0] * v[0] + p[1] * v[1] + p[2] * v[2] + p[3] + margin;
            let mut kept = Vec::with_capacity(polygon.len() + 1);
            for (n, a) in polygon.iter().enumerate() {
                let b = &polygon[(n + 1) % polygon.len()];
                let (da, db) = (d(a), d(b));
                if da >= 0.0 {
                    kept.push(*a);
                }
                if (da >= 0.0) != (db >= 0.0) {
                    let t = da / (da - db);
                    kept.push(std::array::from_fn(|k| a[k] + (b[k] - a[k]) * t));
                }
            }
            if kept.is_empty() {
                return false;
            }
            polygon = kept;
        }
        true
    }

    fn planes(m: &[f32; 16]) -> [[f32; 4]; 5] {
        let row = |i: usize| [m[i], m[4 + i], m[8 + i], m[12 + i]];
        let (x, y, z, w) = (row(0), row(1), row(2), row(3));
        [(x, 1.0), (x, -1.0), (y, 1.0), (y, -1.0), (z, -1.0)].map(|(r, s)| {
            let p: [f32; 4] = std::array::from_fn(|k| w[k] + s * r[k]);
            let l = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt().max(1e-9);
            p.map(|v| v / l)
        })
    }

    /// (mesh, instance) -> runs of indices drawn, in order.
    fn runs_of(out: &Visible, list: &[Draw]) -> std::collections::BTreeMap<(u32, [u32; 16]), Vec<(u32, u32)>> {
        let mut all = std::collections::BTreeMap::<_, Vec<_>>::new();
        for d in list {
            for q in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                let mut bits = [0; 16];
                bits.iter_mut().zip(q.rows.iter().flatten().chain(&q.info)).for_each(|(b, v)| *b = v.to_bits());
                all.entry((d.mesh, bits)).or_default().push((d.index_first, d.index_count));
            }
        }
        all.values_mut().for_each(|runs| runs.sort_unstable());
        all
    }

    /// Turns on the spot, walks the whole path and enters the houses: every (mesh, instance) the
    /// box test drops has no triangle in view, wind included, and both shadow
    /// lists are those drawn without it.
    #[test]
    fn the_cooked_village_loses_nothing_visible_to_the_box_test() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let data = crate::pack::load(&std::fs::read(path).unwrap()).unwrap().into_owned();
        let s = Site::parse(&data).unwrap();
        let meshes = super::triangles_of(&data);
        // Wind at its strongest setting (3) moves a vertex by less than this.
        let margin = 0.12;
        let mut views = Vec::new();
        // Walking, looking ahead.
        for n in 0..900 {
            let (p, yaw, _) = crate::player::village_path(n as f32 * 0.1);
            views.push((p, yaw, 2.0, 1.25, 5.0));
        }
        // Full turns from places along the walk, level, up and down.
        for place in 0..12 {
            let (p, ..) = crate::player::village_path(place as f32 * 7.5);
            for (height, target) in [(2.0, 1.25), (5.0, 0.2), (0.6, 3.5)] {
                for step in 0..48 {
                    views.push((p, step as f32 * std::f32::consts::TAU / 48.0, height, target, 5.0));
                }
            }
        }
        // Indoors and on the doorstep of every house one can enter.
        for room in &s.rooms {
            for p in [[room.inside.x, room.inside.z], room.door_at] {
                for step in 0..48 {
                    views.push((p, step as f32 * std::f32::consts::TAU / 48.0, 1.7, 1.1, 1.5));
                }
            }
        }
        for lean in [false, true] {
            let mut boxed = Visible { step: 1.0, ..Default::default() };
            let mut plain = Visible { step: 1.0, unboxed: true, ..Default::default() };
            let (mut dropped, mut checked) = (0, std::collections::HashSet::new());
            let mut whole = Visible { step: 1.0, unparted: true, ..Default::default() };
            let mut left_out = [0u64; 2];
            let mut view_draws = 0;
            for (when, &(p, yaw, height, target, back)) in views.iter().enumerate() {
                let f = crate::player::forward(yaw);
                let eye = [p[0] - f[0] * back, LEVEL + height, p[1] - f[1] * back];
                let at = [p[0], LEVEL + target, p[1]];
                let m = crate::math::mul(&crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0), &crate::math::look_at(eye, at));
                let light = |half| {
                    let from = [at[0] - 300.0, at[1] + 200.0, at[2] + 40.0];
                    crate::math::mul(&crate::math::orthographic(half, 1.0, 900.0), &crate::math::look_at(from, at))
                };
                let (near, far) = (light(22.0), light(240.0));
                for out in [&mut boxed, &mut plain] {
                    s.visible(eye, &m, [&near, &far], &near, p, 0.9, lean, out);
                }
                let drawn = |out: &Visible, list: &[Draw]| -> std::collections::BTreeSet<(u32, [u32; 16])> {
                    list.iter()
                        .flat_map(|d| {
                            out.instances[d.first as usize..(d.first + d.count) as usize].iter().map(|q| {
                                let mut bits = [0; 16];
                                let values = q.rows.iter().flatten().chain(&q.info);
                                bits.iter_mut().zip(values).for_each(|(b, v)| *b = v.to_bits());
                                (d.mesh, bits)
                            })
                        })
                        .collect()
                };
                // Parts: what a cut mesh leaves out never shows, whatever the jitter.
                s.visible(eye, &m, [&near, &far], &near, p, 0.9, lean, &mut whole);
                assert_eq!(drawn(&boxed, &boxed.far_shadow), drawn(&whole, &whole.far_shadow), "view {when}: far casters, parts");
                // At equal depth the first drawn shows: cutting keeps the order
                // of the instances of a mesh.
                let order = |out: &Visible, mesh: u32, flags: u32| {
                    let mut seen: Vec<String> = out.draws.iter().filter(|d| (d.mesh, d.flags) == (mesh, flags))
                        .flat_map(|d| out.instances[d.first as usize..(d.first + d.count) as usize].iter().map(|q| format!("{:?}{:?}", q.rows, q.info)))
                        .collect();
                    seen.dedup();
                    seen
                };
                let listed: std::collections::BTreeSet<_> = boxed.draws.iter().map(|d| (d.mesh, d.flags)).collect();
                for (mesh, flags) in listed {
                    let mut all = order(&whole, mesh, flags).into_iter();
                    assert!(order(&boxed, mesh, flags).iter().all(|q| all.any(|a| a == *q)), "view {when}: instances of mesh {mesh} out of order");
                }
                view_draws += boxed.draws.len();
                // Half a pixel of jitter either way, at the smallest picture size.
                let jittered = [[1.0, 1.0], [1.0, -1.0], [-1.0, 1.0], [-1.0, -1.0]].map(|[x, y]: [f32; 2]| {
                    let mut j = m;
                    for c in 0..4 {
                        j[4 * c] += x / 844.0 * m[4 * c + 3];
                        j[4 * c + 1] += y / 390.0 * m[4 * c + 3];
                    }
                    planes(&j)
                });
                let lists = [(&boxed.draws, &whole.draws, &jittered[..]), (&boxed.shadow, &whole.shadow, &[planes(&near)][..])];
                for (pass, (cut, full, volumes)) in lists.into_iter().enumerate() {
                    let (cut, full) = (runs_of(&boxed, cut), runs_of(&whole, full));
                    assert!(cut.keys().all(|k| full.contains_key(k)));
                    for (key, runs) in &full {
                        let kept = cut.get(key).map_or(&[][..], Vec::as_slice);
                        assert_eq!(runs.len(), 1);
                        let mut gaps = Vec::new();
                        let mut at = runs[0].0;
                        for &(first, count) in kept {
                            assert!(first >= at, "view {when}: overlapping runs");
                            gaps.push((at, first));
                            at = first + count;
                        }
                        gaps.push((at, runs[0].0 + runs[0].1));
                        let (mesh, bits) = key;
                        let r: [f32; 12] = std::array::from_fn(|k| f32::from_bits(bits[k]));
                        let world = |v: V3| -> V3 { std::array::from_fn(|k| r[4 * k] * v[0] + r[4 * k + 1] * v[1] + r[4 * k + 2] * v[2] + r[4 * k + 3]) };
                        // Only foliage moves, and only in the view.
                        let sway = if pass == 0 && s.meshes[*mesh as usize].material == 1 { margin } else { 0.0 };
                        for (from, to) in gaps {
                            for t in &meshes[*mesh as usize][from as usize / 3..to as usize / 3] {
                                let t = t.map(world);
                                left_out[pass] += 1;
                                for planes in volumes {
                                    let beyond = planes.iter().any(|p| t.iter().all(|v| p[0] * v[0] + p[1] * v[1] + p[2] * v[2] + p[3] < -sway));
                                    assert!(beyond || !meets(planes, t, sway), "view {when} pass {pass}: mesh {mesh} leaves out a triangle that shows: {t:?}");
                                }
                            }
                        }
                    }
                }
                assert_eq!(drawn(&boxed, &boxed.shadow), drawn(&plain, &plain.shadow), "view {when}: near casters");
                assert_eq!(drawn(&boxed, &boxed.far_shadow), drawn(&plain, &plain.far_shadow), "view {when}: far casters");
                let (kept, all) = (drawn(&boxed, &boxed.draws), drawn(&plain, &plain.draws));
                assert!(kept.is_subset(&all));
                for (mesh, bits) in all.difference(&kept) {
                    dropped += 1;
                    checked.insert((*mesh, bits[..12].to_vec()));
                    let r: [f32; 12] = std::array::from_fn(|k| f32::from_bits(bits[k]));
                    let world = |v: V3| -> V3 { std::array::from_fn(|k| r[4 * k] * v[0] + r[4 * k + 1] * v[1] + r[4 * k + 2] * v[2] + r[4 * k + 3]) };
                    let planes = planes(&m);
                    let seen = meshes[*mesh as usize].iter().any(|t| meets(&planes, t.map(world), margin));
                    assert!(!seen, "view {when}: mesh {mesh} at {:?} is dropped but shows (eye {eye:?}, yaw {yaw})", [r[3], r[7], r[11]]);
                }
            }
            println!("box test, lean {lean}: {} views, {dropped} draws dropped ({} distinct), none with a triangle in view", views.len(), checked.len());
            println!("draws in view, lean {lean}: {:.1} a view", view_draws as f32 / views.len() as f32);
            assert!(dropped > 0, "nothing was dropped: the check is empty");
            println!("parts, lean {lean}: {} triangles left out of the view, {} of the near cascade", left_out[0], left_out[1]);
            assert!(s.parts.is_empty() || left_out[0] > 0 && left_out[1] > 0, "no part was left out: the check is empty");
        }
    }

    /// With NOOLUME_VILLAGE set to a cooked file: the trial walk stays out of
    /// buildings and water, and costs are printed.
    /// Every room of every level is walked to from the street, on a 10 cm grid,
    /// and from everywhere reached there is a way back.
    #[test]
    fn the_cooked_village_reaches_every_room_and_lets_back() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let s = Site::parse(&crate::pack::load(&std::fs::read(path).unwrap()).unwrap()).unwrap();
        let mut missed = Vec::new();
        let mut shut = Vec::new();
        for room in &s.rooms {
            let p = room.inside.local(room.door_at[0], room.door_at[1]);
            let out = if p[0].abs() - room.inside.half[0] > p[1].abs() - room.inside.half[1] { [p[0].signum(), 0.0] } else { [0.0, p[1].signum()] };
            let out = [room.inside.cos * out[0] + room.inside.sin * out[1], -room.inside.sin * out[0] + room.inside.cos * out[1]];
            let (x, z) = (room.door_at[0] + out[0] * 0.7, room.door_at[1] + out[1] * 0.7);
            let feet = s.surface(x, z).unwrap_or(LEVEL);
            let (x, z) = s.nearest_free(x, z, feet);
            let key = |p: (f32, f32, f32)| ((p.0 * 10.0).round() as i32, (p.1 * 10.0).round() as i32, (p.2 * 6.0).round() as i32);
            let mut seen = std::collections::HashMap::from([(key((x, z, feet)), 0usize)]);
            let mut states = vec![(x, z, feet)];
            let mut from: Vec<Vec<usize>> = vec![Vec::new()];
            let mut n = 0;
            while n < states.len() {
                let (x, z, feet) = states[n];
                for (dx, dz) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)] {
                    let (mut p, mut y) = ((x, z), feet);
                    for _ in 0..3 {
                        p = s.walk(p.0, p.1, y, dx * 0.04, dz * 0.04);
                        y = s.support(p.0, p.1, y, LEVEL);
                    }
                    if (p.0 - room.inside.x).hypot(p.1 - room.inside.z) >= 7.0 {
                        continue;
                    }
                    let m = *seen.entry(key((p.0, p.1, y))).or_insert_with(|| {
                        states.push((p.0, p.1, y));
                        from.push(Vec::new());
                        states.len() - 1
                    });
                    from[m].push(n);
                }
                n += 1;
            }
            // Back to the street, along the moves taken backwards. A move cut by
            // the 7 m limit does not count against a state next to it.
            let mut home: Vec<bool> = states.iter().map(|p| (p.0 - room.inside.x).hypot(p.1 - room.inside.z) > 6.5).collect();
            home[0] = true;
            let mut queue: Vec<usize> = (0..states.len()).filter(|&i| home[i]).collect();
            while let Some(m) = queue.pop() {
                for &i in &from[m] {
                    if !home[i] {
                        home[i] = true;
                        queue.push(i);
                    }
                }
            }
            let lost: Vec<_> = (0..states.len()).filter(|&i| !home[i]).collect();
            if let Some(&i) = lost.first() {
                let p = states[i];
                shut.push(format!("{} states, one at {:.2} {:.2} y {:.2}", lost.len(), p.0 - ORIGIN.0, p.1 - ORIGIN.1, p.2 - LEVEL));
            }
            // The rooms stacked over this footprint.
            for (n, v) in s.volumes.iter().enumerate() {
                let q = room.inside.local(v.x, v.z);
                if q[0].abs() < room.inside.half[0] && q[1].abs() < room.inside.half[1] {
                    let got = states.iter().any(|p| s.in_volume(n, p.0, p.2, p.1));
                    if !got {
                        missed.push(s.volume_name(n));
                    }
                }
            }
        }
        println!("{} rooms, not reached: {missed:#?}\nno way back: {shut:#?}", s.volumes.len());
assert!(missed.is_empty() && shut.is_empty());
    }

    #[test]
    fn the_cooked_village_can_be_walked() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let s = Site::parse(&crate::pack::load(&std::fs::read(path).unwrap()).unwrap()).unwrap();
        for lean in [false, true] {
            // Instance by instance: a part left out is checked triangle by
            // triangle in the test above, on these same views.
            let mut out = Visible { step: 1.0, unparted: true, ..Default::default() };
            let mut costs: [Vec<u32>; 4] = Default::default();
            for i in 0..900 {
                let (p, yaw, _) = crate::player::village_path(i as f32 * 0.1);
                // Under the roof line of a house, not only brushing its eaves.
                let within = s.occluders.iter().any(|b| {
                    let q = b.local(p[0], p[1]);
                    q[0].abs() < b.half[0] && q[1].abs() < b.half[1] && b.height[0] < LEVEL + 1.0 && b.height[1] > LEVEL + 1.0
                });
                assert!(!within, "building at {p:?} t={i}");
                // Brushing a post is fine: a free place is right beside.
                let ground = s.surface(p[0], p[1]).unwrap_or(LEVEL);
                let (x, z) = s.nearest_free(p[0], p[1], ground);
                assert!((x - p[0]).hypot(z - p[1]) < 0.6, "blocked at {p:?}");
                let f = crate::player::forward(yaw);
                let eye = [p[0] - f[0] * 5.0, LEVEL + 2.0, p[1] - f[1] * 5.0];
                let m = crate::math::mul(
                    &crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0),
                    &crate::math::look_at(eye, [p[0], LEVEL + 1.25, p[1]]),
                );
                s.visible(eye, &m, [&m, &m], &m, [1000.0; 2], 0.9, lean, &mut out);
                if i % 3 == 0 {
                    assert_nothing_is_dropped(&s, eye, &m, &out, i);
                }
                // From then on levels hand over in time, as in the game.
                out.step = 0.05;
                let row = [out.triangles, out.shadow_triangles, out.draws.len() as u32, out.shadow.len() as u32];
                for (list, v) in costs.iter_mut().zip(row) {
                    list.push(v);
                }
            }
            for (name, list) in ["triangles", "shadow triangles", "draws", "shadow draws"].iter().zip(&mut costs) {
                list.sort();
                println!("village {} {name}: median {} max {}", if lean { "lean" } else { "full" }, list[450], list[899]);
            }
            assert!(costs[0][899] > 0, "nothing of the village was drawn");
        }
    }

    /// Every house one can enter: walk in from the street through its door.
    #[test]
    fn the_cooked_village_can_be_entered() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let s = Site::parse(&crate::pack::load(&std::fs::read(path).unwrap()).unwrap()).unwrap();
        assert!(!s.rooms.is_empty());
        for (n, room) in s.rooms.iter().enumerate() {
            let (cx, cz) = (room.inside.x, room.inside.z);
            // Outward from the room through the door.
            let p = room.inside.local(room.door_at[0], room.door_at[1]);
            let out = if p[0].abs() - room.inside.half[0] > p[1].abs() - room.inside.half[1] { [p[0].signum(), 0.0] } else { [0.0, p[1].signum()] };
            let out = [room.inside.cos * out[0] + room.inside.sin * out[1], -room.inside.sin * out[0] + room.inside.cos * out[1]];
            let (mut x, mut z) = (room.door_at[0] + out[0] * 0.9, room.door_at[1] + out[1] * 0.9);
            let mut deepest = 0.0_f32;
            for _ in 0..200 {
                let feet = s.support(x, z, s.surface(x, z).unwrap_or(LEVEL), LEVEL);
                (x, z) = s.walk(x, z, feet, -out[0] * 0.03, -out[1] * 0.03);
                deepest = deepest.max(s.indoors(x, z));
            }
            // Furniture may stand in the straight line: the hero walks around it.
            if deepest <= 0.8 {
                let start = (room.door_at[0] + out[0] * 0.9, room.door_at[1] + out[1] * 0.9);
                let mut seen = std::collections::HashSet::new();
                let mut todo = vec![(0i32, 0i32)];
                while let Some((i, j)) = todo.pop() {
                    for k in [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)] {
                        let (x, z) = (start.0 + k.0 as f32 * 0.1, start.1 + k.1 as f32 * 0.1);
                        if (x - start.0).hypot(z - start.1) > 5.0 || seen.contains(&k) { continue; }
                        if s.free(x, z, s.surface(x, z).unwrap_or(LEVEL)) {
                            seen.insert(k);
                            todo.push(k);
                            deepest = deepest.max(s.indoors(x, z));
                        }
                    }
                }
            }
            println!("room {n}: depth {deepest:.2}, {:.2} m from the centre", (x - cx).hypot(z - cz));
            // Straight on from the door: furniture or stairs may stop short of the
            // middle. The robot checks that every room is reached.
            assert!(deepest > 0.7, "room {n} is not reached ({deepest})");
        }
    }

    /// In front of every door with the trailing camera: the leaf only moves
    /// once the room behind is fully there, and its shadow turns with it.
    #[test]
    fn a_door_never_opens_on_an_empty_house() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        let s = Site::parse(&crate::pack::load(&std::fs::read(path).unwrap()).unwrap()).unwrap();
        for (n, room) in s.rooms.iter().enumerate() {
            let p = room.inside.local(room.door_at[0], room.door_at[1]);
            let out = if p[0].abs() - room.inside.half[0] > p[1].abs() - room.inside.half[1] { [p[0].signum(), 0.0] } else { [0.0, p[1].signum()] };
            let out = [room.inside.cos * out[0] + room.inside.sin * out[1], -room.inside.sin * out[0] + room.inside.cos * out[1]];
            let mut seen = Visible { step: 1.0, ..Default::default() };
            let run = |seen: &mut Visible, gap: f32| {
                let hero = [room.door_at[0] + out[0] * gap, room.door_at[1] + out[1] * gap];
                let eye = [hero[0] + out[0] * 5.2, LEVEL + 2.4, hero[1] + out[1] * 5.2];
                let m = crate::math::mul(
                    &crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0),
                    &crate::math::look_at(eye, [hero[0], LEVEL + 1.25, hero[1]]),
                );
                s.visible(eye, &m, [&m, &m], &m, hero, 1.0, false, seen);
            };
            run(&mut seen, 8.0);
            seen.step = 1.0 / 60.0 / 0.35;
            for _ in 0..180 {
                run(&mut seen, 2.4);
                let door = seen.doors[n];
                assert!(door.open == 0.0 || door.shown >= 1.0, "room {n}: open {} shown {}", door.open, door.shown);
            }
            assert_eq!(seen.doors[n].open, 1.0, "room {n}");
            let leaf = &s.instances[room.door];
            let turned = seen.shadow.iter().any(|d| {
                seen.instances[d.first as usize..(d.first + d.count) as usize]
                    .iter()
                    .any(|i| i.rows[0][3] == leaf.rows[0][3] && i.rows[2][3] == leaf.rows[2][3] && i.rows[0][0] != leaf.rows[0][0])
            });
            assert!(turned || !s.models[leaf.model].shadow, "room {n}: shadow of a shut door");
        }
    }

    #[test]
    fn a_building_hides_what_is_right_behind_it() {
        let s = Site::parse(&tiny()).unwrap();
        let (x, z) = at(5.0, 0.0);
        let eye = [x, LEVEL + 1.0, z + 8.0];
        let box_at = |dx: f32, half: f32| {
            ([x + dx - half, LEVEL + 0.2, z - 4.0], [x + dx + half, LEVEL + 0.8, z - 3.5])
        };
        let (low, high) = box_at(0.0, 0.2);
        assert!(s.hides(eye, low, high));
        let (low, high) = box_at(4.0, 0.2);
        assert!(!s.hides(eye, low, high));
        let (low, high) = box_at(0.0, 3.0);
        assert!(!s.hides(eye, low, high));
    }

    #[test]
    fn a_broken_file_is_refused() {
        assert!(Site::parse(b"NVIL").is_none());
        let data = tiny();
        assert!(Site::parse(&data[..data.len() / 2]).is_none());
    }
}
