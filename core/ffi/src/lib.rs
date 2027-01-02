//! C ABI of the game core for the Metal engine. Flat buffers per frame and per
//! cell, never a call per object. The header is
//! `engine/Sources/CNoolumeCore/noolume_core.h`.
//!
//! A `Game` belongs to one thread. `noolume_blades`, `noolume_node` and
//! `noolume_plant` are pure and may run on any thread.

pub mod cast;
pub mod sound;
pub mod pompli;

use std::ffi::{CStr, CString, c_char};

use lueur_core::planner::ground;
use lueur_core::game::{Game, Input, RunKind, Uniforms};
use lueur_core::pack;
use lueur_core::planner::{GrassDraw, PropDraw};
use lueur_core::settings::Settings;
use lueur_core::trial::{Hitch, Sample};
use lueur_core::village;
use lueur_core::water::{Drop, Print, WaterFx};
use lueur_core::world::meadow::{self, Blade, Ground, Node, Prop};
use lueur_core::world::{flora, noise, terrain::World};

#[repr(C)]
pub struct Frame {
    pub uniforms: Uniforms,
    pub sky_slot: u32,
    pub sky_phase: f32,
    pub sky: [lueur_core::daytime::SkyParams; 3],
    pub mode: u32,
    pub tier: u32,
    pub render_width: u32,
    pub render_height: u32,
    pub msaa: u32,
    pub fps: u32,
    pub update_far_shadow: u32,
    pub update_near_shadow: u32,
    pub reset_history: u32,
    pub level: u32,
    pub nodes: *const Node,
    pub node_count: u32,
    pub grass: *const GrassDraw,
    pub grass_count: u32,
    pub instances: *const Prop,
    pub instance_count: u32,
    pub props: *const PropDraw,
    pub prop_count: u32,
    pub near_shadow: *const PropDraw,
    pub near_shadow_count: u32,
    pub far_shadow: *const PropDraw,
    pub far_shadow_count: u32,
    pub village: *const village::Draw,
    pub village_count: u32,
    pub village_shadow: *const village::Draw,
    pub village_shadow_count: u32,
    pub village_far: *const village::Draw,
    pub village_far_count: u32,
    pub village_instances: *const Prop,
    pub village_instance_count: u32,
    pub triangles: u32,
    pub shadow_triangles: u32,
    pub cells_built: u32,
    pub water: WaterFx,
    pub prints: *const Print,
    pub print_count: u32,
    pub drops: *const Drop,
    pub drop_count: u32,
}

/// Decoded length of a packed cooked file, 0 when `data` is not one.
///
/// # Safety
/// `data` holds `length` readable bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_unpacked_length(data: *const u8, length: usize) -> usize {
    // An empty file has no address to give.
    if data.is_null() {
        return 0;
    }
    pack::decoded_length(unsafe { std::slice::from_raw_parts(data, length) }).unwrap_or(0)
}

/// Decodes a packed cooked file, using every core. 0 when it is damaged.
///
/// # Safety
/// `data` holds `length` readable bytes, `out` has room for `capacity`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_unpack(data: *const u8, length: usize, out: *mut u8, capacity: usize) -> u32 {
    if data.is_null() || out.is_null() {
        return 0;
    }
    let data = unsafe { std::slice::from_raw_parts(data, length) };
    pack::unpack_into(data, unsafe { std::slice::from_raw_parts_mut(out, capacity) }).into()
}

/// A part of the decoded file: written to `into`, or handed to the sink when
/// `into` is null.
#[repr(C)]
pub struct Piece {
    offset: usize,
    length: usize,
    into: *mut u8,
}

/// Decodes only the wanted pieces (`pack::scatter`), whether the file is packed
/// or not. `sink(context, index, bytes, length)` is called from several threads.
/// 0 when the file is damaged or a piece is wrong.
///
/// # Safety
/// `data` holds `length` readable bytes, `pieces` holds `count` entries sorted
/// by offset, each `into` has room for its length and they do not overlap;
/// `sink` and `context` accept calls from any thread.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_unpack_pieces(
    data: *const u8,
    length: usize,
    pieces: *const Piece,
    count: usize,
    sink: unsafe extern "C" fn(*mut std::ffi::c_void, usize, *const u8, usize),
    context: *mut std::ffi::c_void,
) -> u32 {
    if data.is_null() || pieces.is_null() {
        return 0;
    }
    let data = unsafe { std::slice::from_raw_parts(data, length) };
    let pieces = unsafe { std::slice::from_raw_parts(pieces, count) }
        .iter()
        .map(|p| pack::Piece {
            offset: p.offset,
            length: p.length,
            into: (!p.into.is_null()).then(|| unsafe { std::slice::from_raw_parts_mut(p.into, p.length) }),
        })
        .collect();
    let context = context as usize;
    pack::scatter(data, pieces, &|i, bytes| unsafe {
        sink(context as *mut std::ffi::c_void, i, bytes.as_ptr(), bytes.len())
    })
    .into()
}

/// Puts the cooked village in the world. Call before `noolume_new`. Returns 0
/// when the file cannot be read.
///
/// # Safety
/// `data` holds `length` readable bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_load_village(data: *const u8, length: usize) -> u32 {
    village::install(unsafe { std::slice::from_raw_parts(data, length) }).into()
}

/// World position of the village origin (xyz), for data the engine places.
///
/// # Safety
/// `out` has room for three floats.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_village_anchor(out: *mut f32) {
    let at = [village::ORIGIN.0, village::LEVEL, village::ORIGIN.1];
    unsafe { std::ptr::copy_nonoverlapping(at.as_ptr(), out, 3) };
}

/// Contact occlusion and paths of a square of the world, two bytes per texel.
///
/// # Safety
/// `out` has room for `n * n * 2` bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_contact(seed: u32, x: f32, z: f32, size: f32, n: u32, out: *mut u8) {
    let out = unsafe { std::slice::from_raw_parts_mut(out, (n * n * 2) as usize) };
    lueur_core::contact::draw(&World { seed }, x, z, size, n as usize, out);
}

pub struct Handle {
    game: Game,
    text: CString,
    cast: Option<lueur_core::character::Cast>,
    touches: lueur_core::touch::Touches,
    sound: lueur_core::sound::Sound,
    pompli: Option<Box<lueur_core::pompli::Pompli>>,
    /// The villagers, once the engine asks for them (`pompli.rs`).
    crowd: Option<Box<lueur_core::villagers::Crowd>>,
    /// How far the stick was pushed in the last frame.
    push: f32,
}

impl Handle {
    fn give(&mut self, s: String) -> *const c_char {
        self.text = CString::new(s.replace('\0', " ")).unwrap_or_default();
        self.text.as_ptr()
    }
}

/// Mode, render width, render height and MSAA samples of the first frame.
///
/// # Safety
/// `settings` is null or a NUL-terminated string; `out` holds four `u32`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_first_targets(settings: *const c_char, width: u32, height: u32, temporal: u32, spatial: u32, out: *mut u32) {
    let text = if settings.is_null() {
        String::new()
    } else {
        unsafe { CStr::from_ptr(settings) }.to_string_lossy().into_owned()
    };
    let made = lueur_core::game::first_targets(&text, width, height, temporal != 0, spatial != 0);
    unsafe { out.copy_from_nonoverlapping(made.as_ptr(), made.len()) };
}

/// # Safety
/// `settings` is null or a NUL-terminated string. Release with `noolume_free`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_new(settings: *const c_char) -> *mut Handle {
    let text = if settings.is_null() {
        String::new()
    } else {
        unsafe { CStr::from_ptr(settings) }.to_string_lossy().into_owned()
    };
    Box::into_raw(Box::new(Handle { game: Game::new(&text), text: CString::default(), cast: None, touches: Default::default(), sound: Default::default(), pompli: None, crowd: None, push: 0.0 }))
}

#[repr(C)]
pub struct TouchRead {
    stick: [f32; 2],
    drag: [f32; 2],
    jump: u32,
    touched: u32,
}

/// One finger: `phase` 0 began, 1 moved, 2 ended, else cancelled; points.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_touch(h: *mut Handle, id: u64, phase: u32, x: f32, y: f32, width: f32, time: f64) {
    use lueur_core::touch::Phase;
    let phase = match phase {
        0 => Phase::Began,
        1 => Phase::Moved,
        2 => Phase::Ended,
        _ => Phase::Cancelled,
    };
    unsafe { &mut *h }.touches.event(id, phase, [x, y], width, time);
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_touch_clear(h: *mut Handle) {
    unsafe { &mut *h }.touches.clear();
}

/// What the fingers ask of this frame.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_touch_read(h: *mut Handle, time: f64) -> TouchRead {
    let r = unsafe { &mut *h }.touches.read(time);
    TouchRead { stick: r.stick, drag: r.drag, jump: r.jump.into(), touched: r.touched.into() }
}

/// # Safety
/// `h` comes from `noolume_new` and is not used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_free(h: *mut Handle) {
    if !h.is_null() {
        drop(unsafe { Box::from_raw(h) });
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn noolume_settings_template() -> *const c_char {
    static TEXT: std::sync::OnceLock<CString> = std::sync::OnceLock::new();
    TEXT.get_or_init(|| CString::new(Settings::template()).unwrap_or_default()).as_ptr()
}

/// Settings that could not be read, one per line.
///
/// # Safety
/// `h` is live. The string is valid until the next call on `h` returning text.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_errors(h: *mut Handle) -> *const c_char {
    let h = unsafe { &mut *h };
    let s = h.game.errors.join("\n");
    h.give(s)
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_look_speed(h: *const Handle) -> f32 {
    unsafe { &*h }.game.settings.look_speed
}

/// Advances one frame. The pointers of the result are valid until the next call.
///
/// # Safety
/// `h` is live and `input` readable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_frame(h: *mut Handle, input: *const Input) -> Frame {
    let (h, input) = unsafe { (&mut *h, &*input) };
    h.push = input.stick[0].hypot(input.stick[1]);
    h.game.player.sprint(h.touches.sprinting());
    let s = h.game.frame(input);
    let p = &h.game.plan;
    Frame {
        uniforms: s.uniforms,
        sky_slot: s.sky_slot,
        sky_phase: s.sky_phase,
        sky: s.sky,
        mode: s.mode as u32,
        tier: s.tier,
        render_width: s.render_width,
        render_height: s.render_height,
        msaa: s.msaa,
        fps: s.fps,
        update_far_shadow: s.update_far_shadow.into(),
        update_near_shadow: s.update_near_shadow.into(),
        reset_history: s.reset_history.into(),
        level: s.level,
        nodes: p.nodes.as_ptr(),
        node_count: p.nodes.len() as u32,
        grass: p.grass.as_ptr(),
        grass_count: p.grass.len() as u32,
        instances: p.instances.as_ptr(),
        instance_count: p.instances.len() as u32,
        props: p.props.as_ptr(),
        prop_count: p.props.len() as u32,
        near_shadow: p.near_shadow.as_ptr(),
        near_shadow_count: p.near_shadow.len() as u32,
        far_shadow: p.far_shadow.as_ptr(),
        far_shadow_count: p.far_shadow.len() as u32,
        village: p.village.draws.as_ptr(),
        village_count: p.village.draws.len() as u32,
        village_shadow: p.village.shadow.as_ptr(),
        village_shadow_count: p.village.shadow.len() as u32,
        village_far: p.village.far_shadow.as_ptr(),
        village_far_count: p.village.far_shadow.len() as u32,
        village_instances: p.village.instances.as_ptr(),
        village_instance_count: p.village.instances.len() as u32,
        triangles: p.triangles,
        shadow_triangles: p.shadow_triangles,
        cells_built: h.game.planner.built,
        water: h.game.water.fx(),
        prints: h.game.water.prints().as_ptr(),
        print_count: h.game.water.prints().len() as u32,
        drops: h.game.water.drops().as_ptr(),
        drop_count: h.game.water.drops().len() as u32,
    }
}

/// The lamps the water may mirror: position and strength. At load only.
///
/// # Safety
/// `h` is live; `lamps` holds `count` groups of four floats.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_set_lamps(h: *mut Handle, lamps: *const [f32; 4], count: u32) {
    if !lamps.is_null() {
        unsafe { &mut *h }.game.water.set_lamps(unsafe { std::slice::from_raw_parts(lamps, count as usize) });
    }
}

/// Tells the planner how many blades a generated cell really holds.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_record_sown(h: *mut Handle, cx: i32, cz: i32, level: u32, count: u32) {
    unsafe { &mut *h }.game.planner.record_sown(cx, cz, level, count);
}

/// Returns 1 when a measurement run has just ended.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_sample(h: *mut Handle, sample: Sample, hitch: Hitch) -> u32 {
    unsafe { &mut *h }.game.sample(sample, hitch).into()
}

/// 0 ten-minute trial, 1 mode comparison, 2 tier comparison, other: stop.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_run(h: *mut Handle, kind: u32) {
    let game = &mut unsafe { &mut *h }.game;
    match kind {
        0 => game.start(RunKind::Trial),
        1 => game.start(RunKind::Modes),
        2 => game.start(RunKind::Tiers),
        _ => game.stop(),
    }
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_place(h: *mut Handle, x: f32, z: f32, yaw: f32, pitch: f32) {
    unsafe { &mut *h }.game.place(x, z, yaw, pitch);
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_hold_detail(h: *mut Handle, hold: bool) {
    unsafe { &mut *h }.game.planner.hold = hold;
}

/// Registers the scanned kits: kit `i` is drawn as species 11 + `i`.
///
/// # Safety
/// `h` is live and `kits` holds `count` entries.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_set_kits(h: *mut Handle, kits: *const lueur_core::world::nature::Kit, count: u32) {
    let kits = unsafe { std::slice::from_raw_parts(kits, count as usize) };
    unsafe { &mut *h }.game.set_kits(kits);
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_set_nature(h: *mut Handle, on: u32) {
    unsafe { &mut *h }.game.set_nature(on != 0);
}

/// Scanned triangles in view in the last frame.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_nature_triangles(h: *const Handle) -> u32 {
    unsafe { &*h }.game.planner.nature_triangles
}

/// Plant and grass vertices in view in the last frame.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_green_vertices(h: *const Handle) -> u32 {
    unsafe { &*h }.game.green_vertices()
}

/// The last frame was dropped or rejected: draw both shadow maps again.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_forget_shadows(h: *mut Handle) {
    unsafe { &mut *h }.game.forget_shadows();
}

/// 0 next display mode, 1 next triangle tier.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_cycle(h: *mut Handle, what: u32) {
    unsafe { &mut *h }.game.cycle(what);
}

/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_demo_report(h: *mut Handle) {
    unsafe { &mut *h }.game.demo_report();
}

/// What: 0 live summary, 1 run progress, 2 report, 3 CSV, 4 worst frames,
/// 5 journal lines of slow frames (drained).
///
/// # Safety
/// `h` is live. The string is valid until the next call on `h` returning text.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_text(h: *mut Handle, what: u32) -> *const c_char {
    let h = unsafe { &mut *h };
    let s = match what {
        0 => h.game.live.summary(),
        1 => h.game.progress(),
        2 => h.game.report.clone(),
        3 => h.game.csv.clone(),
        4 => h.game.hitches.summary(),
        6 => h.game.describe(),
        _ => h.game.hitches.drain().join("\n"),
    };
    h.give(s)
}

#[unsafe(no_mangle)]
pub extern "C" fn noolume_blade_capacity(level: u32) -> u32 {
    meadow::capacity(level)
}

/// Blades of one grass cell into `out`. Returns the number written.
///
/// # Safety
/// `out` has room for `noolume_blade_capacity(level)` blades.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_blades(seed: u32, cx: i32, cz: i32, level: u32, out: *mut Blade) -> u32 {
    let blades = meadow::blades(&World { seed }, cx, cz, level);
    unsafe { std::ptr::copy_nonoverlapping(blades.as_ptr(), out, blades.len()) };
    blades.len() as u32
}

/// The blades of that sowing from candidate `from` on (the capacity of a
/// coarser level already sown). Returns the number written.
///
/// # Safety
/// `out` has room for `noolume_blade_capacity(level) - from` blades.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_blades_from(seed: u32, cx: i32, cz: i32, level: u32, from: u32, out: *mut Blade) -> u32 {
    let blades = meadow::blades_from(&World { seed }, cx, cz, level, from);
    unsafe { std::ptr::copy_nonoverlapping(blades.as_ptr(), out, blades.len()) };
    blades.len() as u32
}

/// Vertices of a terrain node into `out`. Writes its lowest ground to `low`.
///
/// # Safety
/// `out` has room for `NOOLUME_NODE_VERTICES` and `low` is writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_node(seed: u32, x: f32, z: f32, size: f32, out: *mut Ground, low: *mut f32) {
    unsafe { *low = ground::node_into(&World { seed }, x, z, size, out) };
}

/// Indices shared by all nodes. Returns their count; writes when `out` is set.
///
/// # Safety
/// `out` is null or has room for the returned count.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_node_indices(out: *mut u16) -> u32 {
    let i = meadow::node_indices();
    if !out.is_null() {
        unsafe { std::ptr::copy_nonoverlapping(i.as_ptr(), out, i.len()) };
    }
    i.len() as u32
}

/// Indices of the quads of a node where water can show, written to `out` in the
/// order of `noolume_node_indices`. Returns their number, or `u32::MAX` when
/// they do not fit in `room` (draw the whole grid then). Once a node, no allocation
/// after the first call.
///
/// # Safety
/// `vertices` holds the `NOOLUME_NODE_VERTICES` of one node, `out` has `room` indices.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_node_water(vertices: *const Ground, out: *mut u16, room: u32) -> u32 {
    static GRID: std::sync::LazyLock<Vec<u16>> = std::sync::LazyLock::new(meadow::node_indices);
    let mesh = unsafe { std::slice::from_raw_parts(vertices, meadow::NODE_VERTICES) };
    let out = unsafe { std::slice::from_raw_parts_mut(out, room as usize) };
    meadow::water_indices(&GRID, mesh, out).map_or(u32::MAX, |n| n as u32)
}

pub struct Plant(flora::Mesh);

#[repr(C)]
pub struct PlantData {
    pub vertices: *const flora::Vertex,
    pub vertex_count: u32,
    pub indices: *const u32,
    pub index_count: u32,
    pub owner: *mut Plant,
}

#[unsafe(no_mangle)]
pub extern "C" fn noolume_plant(species: u32, lod: u32) -> PlantData {
    let owner = Box::new(Plant(flora::mesh(species, lod)));
    PlantData {
        vertices: owner.0.vertices.as_ptr(),
        vertex_count: owner.0.vertices.len() as u32,
        indices: owner.0.indices.as_ptr(),
        index_count: owner.0.indices.len() as u32,
        owner: Box::into_raw(owner),
    }
}

/// # Safety
/// `owner` comes from `noolume_plant` and is not used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_plant_free(owner: *mut Plant) {
    if !owner.is_null() {
        drop(unsafe { Box::from_raw(owner) });
    }
}

/// Tileable RGBA noise of `size`² texels into `out`.
///
/// # Safety
/// `out` has room for `size * size * 4` bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_noise(size: u32, seed: u32, out: *mut u8) {
    let t = noise::texture(size as usize, seed);
    unsafe { std::ptr::copy_nonoverlapping(t.as_ptr(), out, t.len()) };
}

#[cfg(test)]
mod tests {
    use super::*;
    use lueur_core::world::meadow::NODE_VERTICES;

    #[test]
    fn layouts_match_the_header() {
        assert_eq!(size_of::<Uniforms>(), 8 * 64 + 7 * 16 + 4 * 16 + 4 * 16);
        assert_eq!(size_of::<lueur_core::daytime::SkyParams>(), 10 * 16);
        assert_eq!(size_of::<Input>(), 52);
        assert_eq!(size_of::<GrassDraw>(), 24);
        assert_eq!(size_of::<PropDraw>(), 16);
        assert_eq!(size_of::<Prop>(), 64);
        assert_eq!(size_of::<Node>(), 16);
        assert_eq!(size_of::<Blade>(), 20);
        assert_eq!(size_of::<Ground>(), 32);
        assert_eq!(size_of::<flora::Vertex>(), 32);
        assert_eq!(size_of::<Sample>(), 20);
        assert_eq!(size_of::<Hitch>(), 20);
        assert_eq!(size_of::<WaterFx>(), 656);
        assert_eq!(size_of::<Print>(), 32);
        assert_eq!(size_of::<Drop>(), 32);
        assert_eq!(NODE_VERTICES, 1221);
    }

    #[test]
    fn a_frame_through_the_c_interface() {
        unsafe {
            let h = noolume_new(noolume_settings_template());
            assert!(CStr::from_ptr(noolume_errors(h)).is_empty());
            let input = Input { dt: 0.016, width: 844, height: 390, temporal_supported: 1, ..Default::default() };
            let f = noolume_frame(h, &input);
            assert!(f.node_count > 0 && f.grass_count > 0 && f.prop_count > 0 && f.cells_built > 0);
            let mut blades = vec![std::mem::zeroed::<Blade>(); noolume_blade_capacity(0) as usize];
            assert!(noolume_blades(7, 0, 0, 0, blades.as_mut_ptr()) > 0);
            noolume_free(h);
        }
    }
}
