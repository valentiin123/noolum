//! Poses of Pompli for the preview (`scripts/preview_pompli.py`): for each shot,
//! the 76 floats the shaders read, after running the game's own animation.
use lueur_core::pompli::{Input, Pompli, Reaction, Uniform};
use std::io::Write;

const DT: f32 = 1.0 / 60.0;

fn main() {
    let path = std::env::args().nth(1).expect("output file");
    let mut out = std::fs::File::create(path).unwrap();
    if std::env::args().nth(2).as_deref() == Some("film") {
        return film(&mut out);
    }
    let mut shot = |name: &str, speed: f32, react: Option<Reaction>, seconds: f32, jump: bool| {
        let mut p = Pompli::default();
        let (mut z, mut y, mut rise) = (0.0f32, 0.0f32, 0.0f32);
        let mut input = Input { at: [0.0; 3], view_yaw: std::f32::consts::PI, airborne: false, swim: 0.0, ground: 0.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] };
        for _ in 0..60 {
            z += speed * DT;
            input.at = [0.0, 0.0, z];
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
        }
        if let Some(r) = react {
            p.react(r);
        }
        input.pushing = react == Some(Reaction::Effort);
        if jump {
            rise = 6.9;
        }
        for _ in 0..(seconds / DT).round() as usize {
            z += speed * DT;
            if jump {
                rise -= 21.5 * DT;
                y = (y + rise * DT).max(0.0);
            }
            input.airborne = y > 0.0;
            input.at = [0.0, y, z];
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
        }
        let mut u: Uniform = p.uniform;
        (u.root[1], u.root[2]) = (0.0, 0.0);
        u.turn[3] = 1e9;
        let bytes = unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) };
        let mut label = [0u8; 16];
        label[..name.len()].copy_from_slice(name.as_bytes());
        out.write_all(&label).unwrap();
        out.write_all(bytes).unwrap();
    };
    shot("attente", 0.0, None, 0.5, false);
    shot("marche", 1.5, None, 0.2, false);
    shot("course", 4.2, None, 0.13, false);
    shot("saut", 0.0, None, 0.28, true);
    shot("reception", 0.0, None, 0.70, true);
    for (name, r, t) in [
        ("joie", Reaction::Joy, 0.9), ("rire", Reaction::Laugh, 0.9), ("surprise", Reaction::Surprise, 0.8),
        ("triste", Reaction::Sad, 1.8), ("sommeil", Reaction::Sleep, 2.2), ("effort", Reaction::Effort, 0.9),
        ("peur", Reaction::Fear, 0.9), ("curiosite", Reaction::Curious, 1.0), ("fierte", Reaction::Proud, 1.2),
        ("gene", Reaction::Shy, 1.2),
    ] {
        shot(name, 0.0, Some(r), t, false);
    }
}

/// Every other frame of standing, walking, running, sprinting and stopping, on
/// the spot: `f0000`.. at 30 per second.
fn film(out: &mut std::fs::File) {
    let mut p = Pompli::default();
    let mut z = 0.0f32;
    let mut frame = 0;
    for (speed, seconds) in [(0.0, 0.4), (1.5, 1.6), (4.2, 1.8), (6.72, 1.8), (0.0, 1.2f32)] {
        for i in 0..(seconds / DT).round() as usize {
            z += speed * DT;
            let input = Input { at: [0.0, 0.0, z], view_yaw: std::f32::consts::PI, swim: 0.0, airborne: false, ground: 0.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] };
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
            if i % 2 == 0 {
                let mut u: Uniform = p.uniform;
                (u.root[1], u.root[2]) = (0.0, 0.0);
                u.turn[3] = 1e9;
                let bytes = unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) };
                let mut label = [0u8; 16];
                let name = format!("f{frame:04}");
                label[..name.len()].copy_from_slice(name.as_bytes());
                out.write_all(&label).unwrap();
                out.write_all(bytes).unwrap();
                frame += 1;
            }
        }
    }
}
