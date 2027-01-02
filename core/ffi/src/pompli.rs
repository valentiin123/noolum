//! Pompli for the engine: the numbers his shaders read (`lueur_core::pompli`).

use crate::Handle;
use lueur_core::accessories::build;
use lueur_core::pompli::{HALF, Input, Pompli, Uniform};
use lueur_core::village;
use lueur_core::villagers::{Around, COUNT, Crowd};

/// # Safety
/// `h` comes from `noolume_new`; `eye` holds 3 floats; `out` has room for two
/// `NoolumePompli` (this frame's, then the previous one's).
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_pompli(h: *mut Handle, dt: f32, eye: *const f32, strands: u32, out: *mut Uniform) {
    let h = unsafe { &mut *h };
    let eye: [f32; 3] = unsafe { *eye.cast() };
    let (player, world) = (&h.game.player, &h.game.world);
    let (x, z) = (player.x, player.z);
    // The floor he stands on, not the street under an upper storey.
    let ground = player.floor_below(world);
    let pompli = h.pompli.get_or_insert_with(|| Box::new(Pompli::default()));
    let foot = player.foot_height();
    // No village yet: not kept, so the first one installed is looked at.
    let room = village::site().map_or([0.0, 0.0, 1.0], |v| {
        pompli.around.around([x, z, foot, pompli.heading()], |[x, z, foot, heading]| {
            let ([dx, dz], wide) = v.fit(x, z, foot, heading, HALF);
            [dx, dz, wide]
        })
    });
    let bump = h.game.player.take_bump();
    let player = &h.game.player;
    let resident = h.cast.as_ref().and_then(|c| c.resident_near([x, foot, z], 1.6));
    let input = Input {
        bump,
        resident,
        room,
        at: [x, foot, z],
        view_yaw: player.yaw,
        airborne: player.airborne(),
        swim: player.afloat(),
        ground,
        pushing: h.push > 0.5,
        indoor: village::site().map_or(0.0, |v| v.indoors(x, z)),
    };
    pompli.update(dt, &input, eye, strands);
    // Wet prints go where the feet come down; drawn from the next frame on.
    for i in 0..2 {
        h.game.water.foot(i, pompli.grounded(i, input.airborne), pompli.sole(i), player.yaw);
    }
    unsafe {
        out.write_unaligned(pompli.uniform);
        out.add(1).write_unaligned(pompli.previous);
    }
}

/// The village as the game walks on it.
struct OnSite<'a>(&'a village::Site);

impl Around for OnSite<'_> {
    fn ground(&self, x: f32, z: f32) -> f32 {
        self.0.surface(x, z).unwrap_or(0.0)
    }
    fn indoors(&self, x: f32, z: f32) -> f32 {
        self.0.indoors(x, z)
    }
    fn fit(&self, [x, z, feet, heading]: [f32; 4], half: [f32; 2]) -> [f32; 3] {
        let ([dx, dz], wide) = self.0.fit(x, z, feet, heading, half);
        [dx, dz, wide]
    }
}

/// Moves the villagers by `dt` and writes, for each one in view (nearest
/// first), this frame's pose then the previous one's. Returns how many; none
/// without a village. Call once per frame, before `noolume_cast`.
///
/// # Safety
/// `h` comes from `noolume_new`; `view_projection` holds 16 floats and `eye` 3;
/// `out` has room for `2 * capacity` `NoolumePompli`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_villagers(
    h: *mut Handle,
    dt: f32,
    view_projection: *const f32,
    eye: *const f32,
    strands: u32,
    out: *mut Uniform,
    capacity: u32,
) -> u32 {
    let h = unsafe { &mut *h };
    let matrix: [f32; 16] = unsafe { *view_projection.cast() };
    let eye: [f32; 3] = unsafe { *eye.cast() };
    let Some(site) = village::site() else { return 0 };
    let crowd = h.crowd.get_or_insert_with(|| Box::new(Crowd::new([village::ORIGIN.0, village::ORIGIN.1])));
    let mut poses = [[Uniform::default(); 2]; COUNT];
    crowd.cover.clone_from(&h.game.plan.village.cover);
    crowd.light = h.game.light();
    let n = crowd.update(dt, eye, &matrix, strands, &OnSite(site), &mut poses).min(capacity as usize);
    for (i, [now, before]) in poses.iter().take(n).enumerate() {
        unsafe {
            out.add(2 * i).write_unaligned(*now);
            out.add(2 * i + 1).write_unaligned(*before);
        }
    }
    n as u32
}

/// The villagers' accessories (core `accessories.rs`), cooked into the library. Returns the
/// vertices (20 bytes each) and writes their number, the 16-bit indices and their number, and per
/// villager `[first index, count]` to `ranges` (18 `u32`).
///
/// # Safety
/// `vertex_count` and `index_count` point to one `u32`, `indices` to one pointer, `ranges` to 18 `u32`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_accessories(
    vertex_count: *mut u32,
    indices: *mut *const u16,
    index_count: *mut u32,
    ranges: *mut u32,
) -> *const u8 {
    let (vertices, list, parts) = build();
    unsafe {
        *vertex_count = vertices.len() as u32;
        *indices = list.as_ptr();
        *index_count = list.len() as u32;
        std::ptr::copy_nonoverlapping(parts.as_ptr().cast::<u32>(), ranges, 18);
    }
    vertices.as_ptr().cast()
}
