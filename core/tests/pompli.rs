use lueur_core::pompli::{Input, Pompli, Reaction, Script, gait, level};

const DT: f32 = 1.0 / 60.0;

fn input(at: [f32; 3]) -> Input {
    Input { at, view_yaw: 0.0, airborne: false, swim: 0.0, ground: 0.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] }
}

/// Worst move of a bearing sole between two frames, and the frames measured.
fn slide(speed: f32, turn: f32) -> (f32, usize) {
    let mut p = Pompli::default();
    let (mut at, mut heading) = ([0.0f32; 3], 0.0f32);
    let (mut worst, mut measured) = (0.0f32, 0);
    for frame in 0..600 {
        heading += turn * DT;
        at[0] += heading.sin() * speed * DT;
        at[2] += heading.cos() * speed * DT;
        let before: Vec<_> = (0..2).map(|i| (p.bearing(i), p.sole(i))).collect();
        p.update(DT, &input(at), [at[0], 1.0, at[2] - 3.0], 24_000);
        for (i, (was, sole)) in before.into_iter().enumerate() {
            if frame > 60 && was && p.bearing(i) {
                let now = p.sole(i);
                worst = worst.max((now[0] - sole[0]).hypot(now[2] - sole[2]));
                measured += 1;
            }
        }
    }
    (worst, measured)
}

#[test]
fn the_bearing_foot_does_not_slide() {
    for speed in [0.6, 1.5, 4.2, 6.1, 6.72] {
        for turn in [0.0, 0.8] {
            let (worst, measured) = slide(speed, turn);
            println!("{speed} m/s, {turn} rad/s: {:.2} mm over {measured} frames", worst * 1000.0);
            assert!(measured > 50, "{speed}: {measured}");
            assert!(worst < 0.002, "{speed} m/s, turn {turn}: {worst} m");
        }
    }
}

#[test]
fn the_steps_stop_when_the_walker_does() {
    let mut p = Pompli::default();
    let mut at = [0.0f32; 3];
    for _ in 0..90 {
        at[2] += 4.2 * DT;
        p.update(DT, &input(at), [0.0, 1.0, -3.0], 24_000);
    }
    for _ in 0..90 {
        p.update(DT, &input(at), [0.0, 1.0, -3.0], 24_000);
    }
    let u = p.uniform;
    for foot in u.feet {
        assert!(foot[0].abs() < 0.002 && foot[1].abs() < 0.002 && foot[2].abs() < 0.01, "{foot:?}");
    }
    let (length, duty) = gait(4.2);
    assert!(length > 0.9 && length < 1.4 && duty < 0.5);
}

#[test]
fn a_jump_stretches_then_squashes_and_settles() {
    let mut p = Pompli::default();
    let (mut most, mut least) = (1.0f32, 1.0f32);
    let (mut height, mut rise) = (0.0f32, 6.9f32);
    for _ in 0..30 {
        p.update(DT, &input([0.0; 3]), [0.0, 1.0, -3.0], 24_000);
    }
    for frame in 0..180 {
        let mut i = input([0.0; 3]);
        if frame < 40 {
            rise -= 21.5 * DT;
            height = (height + rise * DT).max(0.0);
        } else {
            height = 0.0;
        }
        i.airborne = height > 0.0;
        i.at[1] = height;
        p.update(DT, &i, [0.0, 1.0, -3.0], 24_000);
        most = most.max(p.uniform.shape[0]);
        least = least.min(p.uniform.shape[0]);
    }
    println!("sq {least:.3} .. {most:.3}, rest {:.3}", p.uniform.shape[0]);
    assert!(most > 1.03 && least < 0.95, "{least} {most}");
    assert!(most <= 1.09 && least >= 0.88);
    assert!((p.uniform.shape[0] - 1.0).abs() < 0.03);
}

#[test]
fn every_reaction_ends_and_stays_finite() {
    for r in Reaction::ALL {
        let mut p = Pompli::default();
        p.react(r);
        for _ in 0..200 {
            p.update(DT, &input([0.0; 3]), [0.0, 1.0, -3.0], 24_000);
            let u = p.uniform;
            assert!(u.shape.iter().chain(&u.light).chain(&u.arms[1][2]).all(|v| v.is_finite()), "{r:?}");
        }
        if r != Reaction::Sleep {
            assert_eq!(p.reaction(), None, "{r:?}");
        }
    }
}

#[test]
fn the_strands_thin_out_without_a_step() {
    let mut last = level(0.5, 24_000);
    for i in 1..2000 {
        let now = level(0.5 + i as f32 * 0.01, 24_000);
        assert!(last.0 - now.0 >= 0.0 && last.0 - now.0 < 200.0, "{i}");
        assert!((now.1 - last.1).abs() < 0.02);
        last = now;
    }
}

#[test]
fn cost() {
    let mut p = Pompli::default();
    let mut at = [0.0f32; 3];
    let start = std::time::Instant::now();
    for _ in 0..20_000 {
        at[2] += 4.2 * DT;
        p.update(DT, &input(at), [at[0], 1.0, at[2] - 3.0], 24_000);
    }
    println!("{:.1} us per frame", start.elapsed().as_secs_f64() * 1e6 / 20_000.0);
}

#[test]
fn the_uniform_is_what_the_header_declares() {
    // `NoolumePompli`: 21 float4.
    assert_eq!(std::mem::size_of::<lueur_core::pompli::Uniform>(), 21 * 16);
}

#[test]
fn far_level_slides_without_a_step() {
    use lueur_core::pompli::{FOLD, fold};
    assert_eq!((fold(FOLD.0), fold(FOLD.1)), (0.0, 1.0));
    let steps: Vec<f32> = (0..=1000).map(|i| fold(3.0 + i as f32 * 0.004)).collect();
    assert!(steps.windows(2).all(|w| w[1] >= w[0] && w[1] - w[0] < 0.005));
}

#[test]
fn hidden_face_groups_are_not_sent() {
    use lueur_core::pompli::{Uniform, groups};
    // SAFETY: plain floats.
    let mut u: Uniform = unsafe { std::mem::zeroed() };
    assert_eq!(groups(&u, 1.0), 0b000_0111);
    u.face[0] = 1.0; // eyes shut: no glint
    assert_eq!(groups(&u, 1.0), 0b000_0011);
    u.props = [1.0, 1.0, 1.0, 1.0];
    assert_eq!(groups(&u, 1.0), 0b111_1001);
    assert_eq!(groups(&u, -1.0), 0b111_0000);
}

#[test]
fn a_tight_turn_does_not_drag_a_bearing_foot() {
    for turn in [3.0f32, -3.0] {
        for dt in [1.0 / 30.0f32, 1.0 / 60.0, 1.0 / 120.0] {
            let mut p = Pompli::default();
            let (mut at, mut heading, mut t, mut worst) = ([0.0f32; 3], 0.0f32, 0.0f32, 0.0f32);
            while t < 8.0 {
                t += dt;
                heading += turn * dt;
                at[0] += heading.sin() * 0.6 * dt;
                at[2] += heading.cos() * 0.6 * dt;
                let before: Vec<_> = (0..2).map(|i| (p.bearing(i), p.sole(i))).collect();
                p.update(dt, &input(at), [at[0], 1.0, at[2] - 3.0], 24_000);
                for (i, (was, sole)) in before.into_iter().enumerate() {
                    if t > 1.5 && was && p.bearing(i) {
                        let now = p.sole(i);
                        worst = worst.max((now[0] - sole[0]).hypot(now[2] - sole[2]));
                    }
                }
            }
            assert!(worst < 0.002, "turn {turn}, dt {dt}: {worst} m");
        }
    }
}

#[test]
fn between_walls_the_arms_come_in_and_the_body_barely_narrows() {
    let mut p = Pompli::default();
    let mut i = input([0.0; 3]);
    p.update(DT, &i, [0.0, 1.0, -3.0], 24_000);
    let (open, mut last) = (p.uniform.arms[1][2], 1.0f32);
    i.room = [0.05, 0.0, 0.7];
    for _ in 0..60 {
        p.update(DT, &i, [0.0, 1.0, -3.0], 24_000);
        let wide = p.uniform.arms[0][0][3];
        // Never back and forth, never a jump.
        assert!(wide <= last + 1e-6 && last - wide < 0.03 && wide >= 0.92, "{wide}");
        last = wide;
    }
    assert!(p.uniform.arms[1][2][0].abs() < open[0].abs() * 0.5, "{open:?}");
    assert!((p.uniform.root[0] - 0.05).abs() < 0.002);
}

/// Worst move of a bearing sole, as drawn, on a path given by speed and turn,
/// with the room `width(t)` around him.
fn drawn_slide(speed: f32, turn: impl Fn(f32) -> f32, width: impl Fn(f32) -> f32) -> (f32, usize) {
    let mut p = Pompli::default();
    let (mut at, mut heading, mut worst, mut measured) = ([0.0f32; 3], 0.0f32, 0.0f32, 0);
    for frame in 0..600 {
        let t = frame as f32 * DT;
        heading += turn(t) * DT;
        at[0] += heading.sin() * speed * DT;
        at[2] += heading.cos() * speed * DT;
        let mut i = input(at);
        i.room[2] = width(t);
        let before: Vec<_> = (0..2).map(|i| (p.bearing(i), p.sole(i))).collect();
        p.update(DT, &i, [at[0], 1.0, at[2] - 3.0], 24_000);
        for (i, (was, sole)) in before.into_iter().enumerate() {
            if frame > 60 && was && p.bearing(i) {
                let now = p.sole(i);
                worst = worst.max((now[0] - sole[0]).hypot(now[2] - sole[2]));
                measured += 1;
            }
        }
    }
    (worst, measured)
}

#[test]
fn a_bearing_foot_does_not_slide_while_narrowed() {
    for speed in [0.6, 1.5, 4.2, 6.1] {
        for turn in [0.0f32, 3.0] {
            // Steadily between two walls, then going in and out of them.
            let steady = drawn_slide(speed, |_| turn, |_| 0.7);
            let changing = drawn_slide(speed, |_| turn, |t| if (t * 1.7).fract() < 0.5 { 1.0 } else { 0.7 });
            for (worst, measured) in [steady, changing] {
                println!("{speed} m/s, {turn} rad/s: {:.2} mm over {measured}", worst * 1000.0);
                assert!(measured > 50 && worst < 0.002, "{speed} m/s, turn {turn}: {worst} m");
            }
        }
    }
}

#[test]
fn sharp_turns_do_not_drag_a_bearing_foot() {
    let mut bad = Vec::new();
    for speed in [0.35f32, 0.6, 1.5, 4.2, 6.1] {
        let cases: [(&str, Box<dyn Fn(f32) -> f32>); 4] = [
            ("6 rad/s", Box::new(|_| 6.0)),
            ("12 rad/s", Box::new(|_| -12.0)),
            ("about turn", Box::new(|t| if (t % 2.0) < DT { std::f32::consts::PI * 0.999 / DT } else { 0.0 })),
            ("zigzag", Box::new(|t| if (t % 0.5) < 0.25 { 5.0 } else { -5.0 })),
        ];
        for (name, turn) in cases {
            let (worst, measured) = drawn_slide(speed, turn, |_| 1.0);
            println!("{speed} m/s, {name}: {:.2} mm over {measured}", worst * 1000.0);
            // An instant about-turn puts the hip on the other side of a planted
            // foot, further than the leg reaches: it is pulled once, under 3 cm.
            let most = if name == "about turn" { 0.03 } else { 0.002 };
            if worst >= most {
                bad.push(format!("{speed} {name} {worst}"));
            }
        }
    }
    assert!(bad.is_empty(), "{bad:?}");
}

#[test]
fn the_room_is_looked_at_only_when_he_moves_or_turns() {
    let mut room = lueur_core::pompli::Room::default();
    let mut calls = 0;
    let mut ask = |at: [f32; 4]| {
        room.around(at, |at| {
            calls += 1;
            [at[0] + at[1], at[2], at[3]]
        })
    };
    let mut at = [1.0, 2.0, 3.0, 4.0];
    assert_eq!(ask(at), [3.0, 3.0, 4.0]);
    assert_eq!(ask(at), [3.0, 3.0, 4.0]);
    for k in 0..4 {
        at[k] += 0.5;
        ask(at);
        assert_eq!(ask(at), [at[0] + at[1], at[2], at[3]]);
    }
    assert_eq!(calls, 5);
}

/// `pompli_bend` of Scene.metal, from what the shader is given (-y: forward).
fn bend(p: &Pompli, h: f32) -> f32 {
    let (bow, trail) = (p.uniform.arms[0][1][3], p.uniform.arms[0][2][3]);
    let u = ((h - 0.12) / 0.88).clamp(0.0, 1.0);
    let s = |t: f32| { let t = t.clamp(0.0, 1.0); t * t * (3.0 - 2.0 * t) };
    let push = p.uniform.arms[1][0][3] * s((h - 0.12) / 0.30) * (1.0 - 0.5 * s((h - 0.62) / 0.38));
    -bow * 16.0 * (u * (1.0 - u)).powi(2) + trail * u * u * (3.0 - 2.0 * u) - push
}

fn travel(p: &mut Pompli, z: &mut f32, speed: f32, frames: usize, mut each: impl FnMut(&Pompli)) {
    for _ in 0..frames {
        *z += speed * DT;
        p.update(DT, &input([0.0, 0.0, *z]), [0.0, 1.0, *z - 3.0], 24_000);
        each(p);
    }
}

#[test]
fn the_middle_pulls_forward_and_the_top_trails() {
    for speed in [1.5, 4.2, 6.72] {
        let (mut p, mut z) = (Pompli::default(), 0.0);
        travel(&mut p, &mut z, speed, 180, |_| ());
        assert!(bend(&p, 0.5) < -0.015 && bend(&p, 1.0) - bend(&p, 0.5) > 0.035, "{speed}: {} {}", bend(&p, 0.5), bend(&p, 1.0));
        assert!([0.0, 0.06, 0.12].iter().all(|&h| bend(&p, h) == 0.0), "the feet stay");
        assert_eq!(p.uniform.shape[2], 0.0, "no lean left at {speed}");
        // At rest again: upright.
        travel(&mut p, &mut z, 0.0, 180, |_| ());
        assert!(bend(&p, 0.5).abs() < 1e-3 && bend(&p, 1.0).abs() < 1e-3);
    }
}

#[test]
fn the_top_lags_at_the_start_and_never_jumps() {
    let (mut p, mut z) = (Pompli::default(), 0.0);
    travel(&mut p, &mut z, 0.0, 30, |_| ());
    let (mut last, mut most) = (0.0f32, 0.0f32);
    for speed in [4.2, 6.72, 0.0] {
        travel(&mut p, &mut z, speed, 90, |p| {
            let trail = p.uniform.arms[0][2][3];
            assert!((trail - last).abs() < 0.012 && (-0.02..0.055).contains(&trail), "{last} -> {trail}");
            (last, most) = (trail, most.max(trail));
        });
    }
    assert!(most > 0.033, "the start drags the top behind: {most}");
}

#[test]
fn the_villagers_keep_their_lean() {
    let (mut p, mut z) = (Pompli::villager(1.2, [1.0; 3], 0), 0.0f32);
    for _ in 0..120 {
        z += 1.5 * DT;
        p.script = Some(Script { heading: 0.0, busy: None });
        p.update(DT, &input([0.0, 0.0, z]), [0.0, 1.0, z - 3.0], 24_000);
    }
    assert!(p.uniform.shape[2] < -0.005);
    assert_eq!((p.uniform.arms[0][1][3], p.uniform.arms[0][2][3], p.uniform.arms[1][0][3]), (0.0, 0.0, 0.0));
}
