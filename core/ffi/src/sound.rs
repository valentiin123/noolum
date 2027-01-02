//! What to play this frame; the rules are in core/src/sound.rs.

use crate::Handle;
use lueur_core::pompli::Reaction;
use lueur_core::sound::{Frame, Scene, surface, voice};
use lueur_core::village;
use lueur_core::world::terrain::WATER_LEVEL;

/// Call once per frame, after `noolume_cast` (the feet come from it).
///
/// # Safety
/// `h` is a live handle.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_sound(h: *mut Handle, dt: f32) -> Frame {
    let h = unsafe { &mut *h };
    let game = &h.game;
    let (player, world, site) = (&game.player, &game.world, village::site());
    let at = player.feet();
    let [x, _, z] = at;
    let indoors = site.map_or(0.0, |v| v.indoors(x, z));
    let under = match site {
        _ if at[1] < WATER_LEVEL - 0.02 => surface::WATER,
        Some(v) if v.planks(x, z) || indoors > 0.5 => surface::WOOD,
        Some(v) if v.paved(x, z) => surface::STONE,
        _ if at[1] < WATER_LEVEL + 0.5 => surface::SAND,
        _ => surface::GRASS,
    };
    let water = |x: f32, z: f32| match site {
        Some(v) if v.outside(x, z) <= 0.0 => v.watery(x, z),
        _ => world.height(x, z) < WATER_LEVEL,
    };
    let forest = |x: f32, z: f32| world.cover(x, z, world.height(x, z)).forest;
    let mut doors = site.into_iter().flat_map(|_| game.plan.village.door_wanted());
    let door_at = |i: usize| site.map_or(at, |v| v.door_position(i));
    let scene = Scene {
        at,
        yaw: player.yaw,
        eye: game.last_eye().unwrap_or(at),
        speed: player.speed(),
        planted: h.cast.as_ref().map_or([true; 2], |c| c.planted()),
        surface: under,
        indoors,
        hearth: site.and_then(|v| v.hearth_near(x, z)),
        room: site.and_then(|v| v.room_index(x, z)),
        doors: &mut doors,
        door_at: &door_at,
        water_at: &water,
        forest_at: &forest,
        outside: site.map_or(f32::MAX, |v| v.outside(x, z)),
        night: game.night(),
        airborne: player.airborne(),
        voice: h.pompli.as_ref().and_then(|p| p.reaction()).and_then(|r| match r {
            Reaction::Fear => Some(voice::FEAR),
            Reaction::Sad => Some(voice::OUCH),
            Reaction::Surprise => Some(voice::SURPRISE),
            Reaction::Effort => Some(voice::EFFORT),
            Reaction::Joy => Some(voice::CONTENT),
            Reaction::Laugh => Some(voice::LAUGH),
            Reaction::Curious => Some(voice::CURIOUS),
            Reaction::Sleep => Some(voice::SLEEP),
            _ => None,
        }),
    };
    h.sound.step(dt, scene)
}
