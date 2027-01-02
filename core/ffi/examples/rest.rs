//! CPU of one whole game frame as the engine calls it: `noolume_frame`, then
//! pompli, villagers, cast and sound. Thread CPU time, and a fingerprint
//! of what they hand back.
//!
//! `cargo run --release --example rest -- <dir> [reps]`, `<dir>` holding
//! `village.nvil`, `characters.nchr` and `kits.txt`.

use std::hint::black_box;

use lueur_core::game::Input;
use lueur_core::pompli::Uniform;
use lueur_core::world::nature::Kit;
use noolume_core_ffi::{cast::*, pompli::*, sound::*, *};

#[repr(C)]
struct Timespec {
    sec: i64,
    nsec: i64,
}
unsafe extern "C" {
    fn clock_gettime(id: i32, t: *mut Timespec) -> i32;
}
/// CPU seconds of this thread (Linux `CLOCK_THREAD_CPUTIME_ID`).
fn cpu() -> f64 {
    let mut t = Timespec { sec: 0, nsec: 0 };
    unsafe { clock_gettime(3, &mut t) };
    t.sec as f64 + t.nsec as f64 * 1e-9
}

fn hash<T>(h: &mut u64, v: *const T, n: usize) {
    if n == 0 {
        return;
    }
    let bytes = unsafe { std::slice::from_raw_parts(v.cast::<u8>(), n * size_of::<T>()) };
    for &b in bytes {
        *h = (*h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3);
    }
}

const PARTS: [&str; 5] = ["frame", "pompli", "villagers", "cast", "sound"];
/// Name, start, frames, stick, yaw a frame.
const SCENES: [(&str, [f32; 4], u32, f32, f32); 3] = [
    ("still, start", [-12.0, 40.0, 0.0, -0.1], 600, 0.0, 0.0),
    ("turn, village", [-12.0, 30.0, 0.0, -0.1], 600, 0.0, 0.012),
    ("walk, village", [-12.0, 45.0, 0.0, -0.1], 1200, 1.0, 0.003),
];

fn main() {
    let mut args = std::env::args().skip(1);
    let dir = args.next().expect("directory");
    let reps: usize = args.next().and_then(|v| v.parse().ok()).unwrap_or(5);
    let village = std::fs::read(format!("{dir}/village.nvil")).unwrap();
    assert!(unsafe { noolume_load_village(village.as_ptr(), village.len()) } != 0, "village");
    let packed = std::fs::read(format!("{dir}/characters.nchr")).unwrap();
    let data = lueur_core::pack::load(&packed).expect("characters");
    let mut assets = std::mem::MaybeUninit::<CastAssets>::uninit();
    assert!(unsafe { noolume_load_characters(data.as_ptr(), data.len(), data.len(), assets.as_mut_ptr()) } != 0, "characters");
    let kits: Vec<Kit> = std::fs::read_to_string(format!("{dir}/kits.txt"))
        .unwrap()
        .lines()
        .map(|l| {
            let v: Vec<f32> = l.split_whitespace().map(|x| x.parse().unwrap()).collect();
            Kit {
                class: v[0] as u32,
                meshes: v[1] as u32,
                impostor: v[2] as u32,
                triangles: [v[3] as u32, v[4] as u32, v[5] as u32],
                distances: [v[6], v[7]],
                far: v[8],
                height: v[9],
                radius: v[10],
                reach: v.get(14).copied().unwrap_or(v[10] * 2.0 * std::f32::consts::SQRT_2),
                low: [v[15], v[16], v[17]],
                high: [v[18], v[19], v[20]],
                vertices: [v[11] as u32, v[12] as u32, v[13] as u32],
            }
        })
        .collect();
    for (name, at, frames, stick, look) in SCENES {
        let mut best = [f64::MAX; 5];
        let mut key = 0;
        for _ in 0..reps {
            let h = unsafe { noolume_new(std::ptr::null()) };
            unsafe {
                noolume_set_kits(h, kits.as_ptr(), kits.len() as u32);
                noolume_place(h, at[0], at[1], at[2], at[3]);
            }
            let mut total = [0.0; 5];
            let mut k = 0xcbf2_9ce4_8422_2325u64;
            let mut villagers = [Uniform::default(); 24];
            let mut pompli = [Uniform::default(); 2];
            for n in 0..frames + 60 {
                let moving = n >= 60;
                let input = Input {
                    dt: 1.0 / 60.0,
                    stick: [0.0, if moving { stick } else { 0.0 }],
                    look: [if moving { look } else { 0.0 }, 0.0],
                    width: 2532,
                    height: 1170,
                    temporal_supported: 1,
                    spatial_supported: 1,
                    touched: 1,
                    ..Default::default()
                };
                let mut t = [0.0; 6];
                t[0] = cpu();
                let f = unsafe { noolume_frame(h, &input) };
                t[1] = cpu();
                let (vp, eye) = (f.uniforms.view_projection.as_ptr(), f.uniforms.eye.as_ptr());
                unsafe { noolume_pompli(h, input.dt, eye, 8, pompli.as_mut_ptr()) };
                t[2] = cpu();
                let seen = unsafe { noolume_villagers(h, input.dt, vp, eye, 8, villagers.as_mut_ptr(), 12) };
                t[3] = cpu();
                let c = unsafe { noolume_cast(h, input.dt, vp, eye) };
                t[4] = cpu();
                black_box(unsafe { noolume_sound(h, input.dt) });
                t[5] = cpu();
                if moving {
                    for p in 0..5 {
                        total[p] += t[p + 1] - t[p];
                    }
                }
                hash(&mut k, pompli.as_ptr(), 2);
                hash(&mut k, villagers.as_ptr(), 2 * seen as usize);
                hash(&mut k, c.palette, c.palette_floats as usize);
                hash(&mut k, c.draws, c.draw_count as usize);
                hash(&mut k, c.blobs, 4 * c.blob_count as usize);
            }
            unsafe { noolume_free(h) };
            key = k;
            for p in 0..5 {
                best[p] = best[p].min(total[p] / f64::from(frames));
            }
        }
        let parts: Vec<String> = PARTS.iter().zip(best).map(|(n, t)| format!("{n} {:.1}", t * 1e6)).collect();
        println!("{name} (us/frame): {}; key {key:016x}", parts.join(", "));
    }
}
