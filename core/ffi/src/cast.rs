//! C interface of the characters (`lueur_core::character`).

use lueur_core::character::{self, Cast, CastDraw, HeroState};
use lueur_core::village;

use crate::Handle;

/// Buffers of this frame, owned by the game, valid until the next call.
#[repr(C)]
pub struct CastFrame {
    pub palette: *const f32,
    pub palette_floats: u32,
    pub draws: *const CastDraw,
    pub draw_count: u32,
    /// x, y, z, radius per shadow.
    pub blobs: *const f32,
    pub blob_count: u32,
}

/// Where the cooked file keeps what the engine uploads.
#[repr(C)]
pub struct CastAssets {
    pub geometry_offset: u32,
    pub geometry_size: u32,
    pub texture_count: u32,
    pub texture_offsets: [u32; 64],
}

/// Reads the header and models of characters.nchr, decoded length
/// `file_length`. Returns 0 when it cannot be used.
///
/// # Safety
/// `data` holds `length` readable bytes, `out` is writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_load_characters(data: *const u8, length: usize, file_length: usize, out: *mut CastAssets) -> u32 {
    // An empty buffer may have no address (`Data` of zero bytes).
    if data.is_null() || out.is_null() {
        return 0;
    }
    if !character::install(unsafe { std::slice::from_raw_parts(data, length) }, file_length) {
        return 0;
    }
    let Some(library) = character::library() else { return 0 };
    let mut assets = CastAssets {
        geometry_offset: library.geometry.0,
        geometry_size: library.geometry.1,
        texture_count: 0,
        texture_offsets: [0; 64],
    };
    if library.textures.len() > assets.texture_offsets.len() {
        return 0;
    }
    assets.texture_count = library.textures.len() as u32;
    assets.texture_offsets[..library.textures.len()].copy_from_slice(&library.textures);
    unsafe { out.write(assets) };
    1
}

/// Call after `noolume_frame`, with its `dt` and the matrix and eye of its
/// uniforms. Everything is empty without characters.
///
/// # Safety
/// `h` is live, `view_projection` holds 16 floats and `eye` 3.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_cast(h: *mut Handle, dt: f32, view_projection: *const f32, eye: *const f32) -> CastFrame {
    let h = unsafe { &mut *h };
    let matrix: [f32; 16] = unsafe { *view_projection.cast() };
    let eye: [f32; 3] = unsafe { *eye.cast() };
    if h.cast.is_none()
        && let Some(library) = character::library()
    {
        lueur_core::world::forest::trunks(&h.game.world);
        h.cast = Some(Cast::new(library, village::site().is_some().then_some([village::ORIGIN.0, village::ORIGIN.1])));
    }
    let Some(cast) = h.cast.as_mut() else {
        return CastFrame {
            palette: std::ptr::null(),
            palette_floats: 0,
            draws: std::ptr::null(),
            draw_count: 0,
            blobs: std::ptr::null(),
            blob_count: 0,
        };
    };
    // Walking into an inhabitant moves the hero aside, never into a wall.
    cast.light = h.game.light();
    let player = &mut h.game.player;
    let feet = player.foot_height();
    cast.hide_residents = h.crowd.is_some();
    cast.cover.clone_from(&h.game.plan.village.cover);
    let (mut x, mut z) = cast.push(player.x, feet, player.z);
    if let Some(crowd) = &h.crowd {
        (x, z) = crowd.push(x, feet, z);
    }
    if (x, z) != (player.x, player.z) {
        // A short move like any other: it slides along walls, never into one.
        (player.x, player.z) =
            village::site().map_or((x, z), |v| v.walk(player.x, player.z, feet, x - player.x, z - player.z));
    }
    let (player, world) = (&h.game.player, &h.game.world);
    let ground = |x: f32, z: f32| village::site().and_then(|v| v.surface(x, z)).unwrap_or_else(|| world.height(x, z));
    let hero = HeroState {
        at: [player.x, player.foot_height(), player.z],
        view_yaw: player.yaw,
        airborne: player.airborne(),
        ground: ground(player.x, player.z),
    };
    let indoors = |x: f32, z: f32| village::site().map_or(0.0, |v| v.indoors(x, z));
    // Pompli is drawn in his place: the stand-in leaves the stage.
    cast.hide_hero = h.pompli.is_some();
    cast.update(dt.clamp(0.0, 0.1), &hero, eye, &matrix, &ground, &indoors);
    CastFrame {
        palette: cast.palette.as_ptr(),
        palette_floats: cast.palette.len() as u32,
        draws: cast.draws.as_ptr(),
        draw_count: cast.draws.len() as u32,
        blobs: cast.blobs.as_ptr().cast(),
        blob_count: cast.blobs.len() as u32,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_empty_head_without_address_is_refused() {
        let mut out = std::mem::MaybeUninit::<CastAssets>::uninit();
        assert_eq!(unsafe { noolume_load_characters(std::ptr::null(), 0, 0, out.as_mut_ptr()) }, 0);
    }

    #[test]
    fn layouts_match_the_header_and_an_empty_cast_is_safe() {
        assert_eq!(std::mem::size_of::<CastDraw>(), 72);
        assert_eq!(std::mem::size_of::<CastAssets>(), 67 * 4);
        let game = unsafe { crate::noolume_new(std::ptr::null()) };
        let (matrix, eye) = ([0.0f32; 16], [0.0f32; 3]);
        // No characters installed in this process: nothing to draw.
        let frame = unsafe { noolume_cast(game, 0.016, matrix.as_ptr(), eye.as_ptr()) };
        assert_eq!((frame.draw_count, frame.blob_count), (0, 0));
        unsafe { crate::noolume_free(game) };
    }
}
