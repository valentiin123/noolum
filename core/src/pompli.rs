//! Pompli v10, the hero: clip targets, the three `ELASTIC` springs and the steps,
//! ported from `art/blender/pompli_v10_anim.py`. The deformation itself is in the
//! vertex shaders; this fills the numbers they need. No allocation per frame.
//! Algorithm and cost: `docs/tech/pompli-moteur.md`.

use std::f32::consts::{PI, TAU};

use crate::reactions::{Director, IDLE_AFTER, Situation};
use crate::world::terrain::WATER_LEVEL;

type V3 = [f32; 3];

/// Model metres to world metres.
pub const SCALE: f32 = 1.5;
// His look, one setting each (1 and 0 give back 0.23.0).
/// Eyes and their glints.
pub const EYE_SCALE: f32 = 1.14;
/// Every mouth shape.
pub const MOUTH_SCALE: f32 = 1.12;
/// The blush, over what each mood asks for.
pub const CHEEKS: f32 = 1.2;
/// Added to his own light in every state: coat, halo and pool on the ground.
pub const GLOW_LIFT: f32 = 0.30;
/// Top of the model at rest (`pompli.npom`); `POMPLI_TOP` in Scene.metal.
pub const TOP: f32 = 0.482;
/// Standing height in the world, metres.
pub const HEIGHT: f32 = TOP * SCALE;
const DT: f32 = 1.0 / 480.0;
const SQUASH: f32 = 0.45;
const SQ: (f32, f32) = (0.88, 1.09);
const REST: f32 = 30.0;
const FWD: f32 = 14.0;
/// Feet at rest, model metres aside; the furthest a foot goes forward or back.
const HOME: f32 = 0.085;
const REACH: f32 = 0.07;

// ---------------------------------------------------------------- pose
const SQUASHED: usize = 0;
const LEAN_X: usize = 1;
const LEAN_Y: usize = 2;
const ROLL: usize = 3;
const HOP: usize = 4;
const SPLAY: usize = 5;
const ARM_L: usize = 6;
const ARM_R: usize = 9;
const BLINK: usize = 12;
const LID_CURVE: usize = 13;
const LID_TILT: usize = 14;
const EYE_SIZE: usize = 15;
const GAZE_X: usize = 16;
const GAZE_Y: usize = 17;
const EYE_ASYM: usize = 18;
const BLUSH: usize = 19;
const SWEAT: usize = 20;
const ZZZ: usize = 21;
const SPARK: usize = 22;
const CHEVRON: usize = 23;
const MOUTH_SIZE: usize = 24;
const LIGHT: usize = 25;
const LIGHT_DZ: usize = 26;
const LIGHT_SIZE: usize = 27;
const TINT: usize = 28;
const HAIR_LAG: usize = 31;
const HAIR_SIDE: usize = 32;
const HAIR_BACK: usize = 33;
const WIND: usize = 34;
/// The walking arc of the hero (`pompli_bend` in Scene.metal), model metres.
const BOW: usize = 35;
const TRAIL: usize = 36;
const PUSH: usize = 37;
const MOUTH: usize = 38;
const MOUTHS: usize = 13;
const POSE: usize = MOUTH + MOUTHS;

// Order of `pompli_v9_shape.MOUTHS`.
const SMILE: usize = 0;
const LAUGHING: usize = 1;
const O: usize = 3;
const SAD: usize = 5;
const DOZING: usize = 6;
const STRAIN: usize = 7;
const JOY: usize = 8;
const AFRAID: usize = 9;
const PROUD: usize = 10;
const SHY: usize = 11;
const CURIOUS: usize = 12;

type Pose = [f32; POSE];

/// intensity, centre offset, size, heart colour, pulse depth and Hz.
type Emotion = (f32, f32, f32, V3, f32, f32);
const CALM: Emotion = (1.00, 0.000, 1.00, [1.00, 0.68, 0.32], 0.06, 0.33);
const E_JOY: Emotion = (1.08, 0.012, 1.10, [1.00, 0.62, 0.16], 0.10, 2.0);
const E_LAUGH: Emotion = (1.06, 0.006, 1.06, [1.00, 0.60, 0.18], 0.14, 4.2);
const E_SURPRISE: Emotion = (1.10, 0.022, 1.18, [1.00, 0.90, 0.72], 0.00, 1.0);
const E_SAD: Emotion = (0.50, -0.055, 0.82, [0.62, 0.74, 1.00], 0.05, 0.2);
const E_SLEEP: Emotion = (0.42, -0.035, 0.95, [1.00, 0.68, 0.40], 0.28, 0.22);
const E_EFFORT: Emotion = (1.08, -0.012, 0.82, [1.00, 0.62, 0.30], 0.12, 5.0);
const E_FEAR: Emotion = (0.66, -0.020, 0.68, [0.80, 0.88, 1.00], 0.22, 7.0);
const E_CURIOUS: Emotion = (1.02, 0.028, 0.90, [1.00, 0.68, 0.22], 0.07, 1.2);
const E_PROUD: Emotion = (1.10, 0.020, 1.22, [1.00, 0.72, 0.30], 0.05, 0.6);
const E_SHY: Emotion = (0.90, -0.022, 0.92, [1.00, 0.58, 0.56], 0.10, 1.4);

fn smooth(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn pulse(t: f32, at: f32, width: f32) -> f32 {
    let u = (t - at) / width;
    if 0.0 < u && u < 1.0 { (PI * u).sin().powi(2) } else { 0.0 }
}

fn keys(t: f32, table: &[(f32, f32)]) -> f32 {
    if t <= table[0].0 {
        return table[0].1;
    }
    for w in table.windows(2) {
        let ((a, va), (b, vb)) = (w[0], w[1]);
        if t <= b {
            return va + (vb - va) * smooth((t - a) / (b - a));
        }
    }
    table[table.len() - 1].1
}

fn calm(e: Emotion, t: f32, amount: f32) -> Pose {
    let mut p = [0.0; POSE];
    (p[SQUASHED], p[EYE_SIZE], p[BLUSH], p[MOUTH_SIZE]) = (1.0, 1.0, 1.0, 1.0);
    (p[ARM_L], p[ARM_L + 1], p[ARM_R], p[ARM_R + 1]) = (REST, FWD, REST, FWD);
    let mix = |a: f32, b: f32| a + (b - a) * amount;
    p[LIGHT] = mix(CALM.0, e.0) * (1.0 + e.4 * (TAU * e.5 * t).sin());
    p[LIGHT_DZ] = mix(CALM.1, e.1);
    p[LIGHT_SIZE] = mix(CALM.2, e.2);
    for c in 0..3 {
        p[TINT + c] = mix(CALM.3[c], e.3[c]);
    }
    p[WIND] = 0.04;
    p[MOUTH + SMILE] = 1.0;
    p
}

/// `a` of `shape`, the rest of the smile.
fn mouth(p: &mut Pose, shape: usize, a: f32) {
    p[MOUTH + SMILE] = 1.0 - a;
    p[MOUTH + shape] += a;
}

fn arms(p: &mut Pose, left: V3, right: V3) {
    p[ARM_L..ARM_L + 3].copy_from_slice(&left);
    p[ARM_R..ARM_R + 3].copy_from_slice(&right);
}

fn both(p: &mut Pose, out: f32, fwd: f32) {
    arms(p, [out, fwd, 0.0], [out, fwd, 0.0]);
}

fn idle(t: f32) -> Pose {
    let breath = (TAU * t / 3.0).sin();
    let swing = 3.0 * (TAU * t / 3.0 - 0.9).sin();
    let mut p = calm(CALM, t, 1.0);
    p[SQUASHED] = 1.0 + 0.028 * breath;
    p[LIGHT] *= 1.0 + 0.09 * breath;
    p[LEAN_X] = 0.002 * breath;
    both(&mut p, REST + swing, FWD);
    p
}

/// `w`: angle of the walk cycle (left foot in the air for 0..π).
fn walk(w: f32, t: f32) -> Pose {
    let (s, c) = w.sin_cos();
    let mut p = calm(CALM, t, 1.0);
    p[ROLL] = 0.105 * s;
    p[SQUASHED] = 1.0 + 0.022 * (2.0 * w).cos();
    p[HOP] = 0.015 * c.abs();
    p[LEAN_Y] = -0.010;
    (p[BOW], p[TRAIL]) = (0.045, 0.028);
    arms(&mut p, [32.0, 6.0 - 34.0 * c, 0.0], [32.0, 6.0 + 34.0 * c, 0.0]);
    p[HAIR_SIDE] = 0.022 * (w - 0.5).sin();
    p
}

/// Like `walk`, but in the air between the two supports.
fn run(w: f32, t: f32) -> Pose {
    let (s, c) = w.sin_cos();
    let air = c.abs().powf(1.3);
    let mut p = calm(E_JOY, t, 0.45);
    p[SPLAY] = 0.022;
    p[ROLL] = 0.095 * s;
    p[SQUASHED] = 0.96 + 0.065 * air;
    p[HOP] = 0.030 * air;
    p[LEAN_Y] = -0.090;
    (p[BOW], p[TRAIL], p[PUSH]) = (0.0, 0.020, 0.085);
    arms(&mut p, [46.0, -18.0 - 62.0 * c, 0.0], [46.0, -18.0 + 62.0 * c, 0.0]);
    mouth(&mut p, LAUGHING, 1.0);
    (p[HAIR_BACK], p[WIND], p[BLINK], p[LID_CURVE]) = (-0.26, 0.10, 0.12, -0.3);
    p
}

/// What the sprint adds to `run`: a deeper arc (villagers: head down), arms
/// streaming back.
fn sprint(w: f32, t: f32) -> Pose {
    let mut p = run(w, t);
    let (s, c) = w.sin_cos();
    let air = c.abs().powf(1.3);
    p[LEAN_Y] = -0.170;
    (p[BOW], p[TRAIL], p[PUSH]) = (0.0, 0.026, 0.110);
    p[HOP] = 0.042 * air;
    p[ROLL] = 0.070 * s;
    arms(&mut p, [34.0, -72.0 - 26.0 * c, 0.0], [34.0, -72.0 + 26.0 * c, 0.0]);
    mouth(&mut p, STRAIN, 0.6);
    (p[HAIR_BACK], p[WIND], p[BLINK], p[LID_CURVE], p[LID_TILT]) = (-0.42, 0.16, 0.20, -0.15, -0.40);
    p
}

/// Eyes, mouth, cheeks, props and heart: what a reaction may change on the move.
fn is_face(channel: usize) -> bool {
    (BLINK..HAIR_LAG).contains(&channel) || channel >= MOUTH
}

/// A reaction over `pose`: the face by `w`, the body by `w * stance`, so that
/// walking feet and hips keep walking.
fn react_over(pose: &mut Pose, target: &Pose, w: f32, stance: f32) {
    for (i, (a, b)) in pose.iter_mut().zip(target).enumerate() {
        *a += (b - *a) * if is_face(i) { w } else { w * stance };
    }
}

/// In the air: `t` since the take-off, `rising` from 1 (going up) to 0.
/// Afloat or under water: breaststroke, quicker with `go` (0 to 1), the body
/// leaning into it. Only existing pose terms: nothing new bends the coat.
fn stroke(t: f32, go: f32) -> Pose {
    let mut p = idle(t);
    let (s, c) = (TAU * t * (0.55 + 0.75 * go)).sin_cos();
    both(&mut p, 66.0 + 20.0 * s, 24.0 + (20.0 + 34.0 * go) * c);
    p[LEAN_Y] = -0.015 - 0.085 * go;
    p[HOP] = 0.014 * (TAU * 0.5 * t).sin() * (1.0 - go);
    p
}

fn airborne(t: f32, rising: f32) -> Pose {
    // The clip of v10 from its take-off (0.62 s); the height is the game's.
    let at = 0.70 + t.min(0.75);
    let air = smooth(t / 0.12);
    let mut p = calm(E_JOY, t, air);
    p[SQUASHED] = 1.06 + 0.13 * rising;
    let out = keys(at, &[(0.66, 14.0), (0.86, 140.0), (1.18, 112.0), (1.46, 70.0)]);
    let fwd = keys(at, &[(0.66, -28.0), (0.90, 14.0), (1.45, 24.0)]);
    both(&mut p, out, fwd);
    mouth(&mut p, JOY, air);
    p
}

/// `t` since the reception, `hard` from 0 to 1.
fn land(p: &mut Pose, t: f32, hard: f32) {
    let w = hard * (1.0 - smooth((t - 0.10) / 0.12));
    p[SQUASHED] += (0.80 - p[SQUASHED]) * w * smooth((t + 0.02) / 0.06);
    p[BLINK] = p[BLINK].max(0.9 * hard * pulse(t, 0.0, 0.25));
}

// ---------------------------------------------------------------- villagers
/// What a villager does at a stop, with no tool in hand: the gesture tells the job.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Gesture {
    /// Between two tasks: looks around.
    #[default]
    Look,
    Deliver,
    Knead,
    Water,
    Carry,
    Fish,
    Wash,
    Light,
    Sweep,
    Wind,
}

/// A villager follows his routine instead of his own moods.
#[derive(Clone, Copy, Debug)]
pub struct Script {
    /// Where the routine has him face, in the walker's convention.
    pub heading: f32,
    /// The gesture, while standing at a stop.
    pub busy: Option<Gesture>,
}

/// A villager's light: share of the hero's and its warm white
/// (`village-pomplis.json`, `lueur`), so that his coat keeps its colour.
const VILLAGER_GLOW: (f32, [f32; 3]) = (0.55, [1.0, 0.93, 0.85]);

/// Seconds to take up a gesture or to leave it.
const TAKE_UP: f32 = 0.3;

fn task(g: Gesture, t: f32) -> Pose {
    let mut p = calm(CALM, t, 1.0);
    let wave = |hz: f32| (TAU * hz * t).sin();
    match g {
        Gesture::Look => {
            let s = wave(0.22);
            (p[GAZE_X], p[ROLL]) = (0.007 * s, 0.05 * s);
            both(&mut p, REST, FWD);
        }
        Gesture::Deliver => {
            // Holds the letter out, nods.
            (p[LEAN_Y], p[SQUASHED]) = (-0.03 - 0.02 * wave(0.7), 1.0 + 0.02 * wave(1.4));
            arms(&mut p, [REST, FWD, 0.0], [34.0, 88.0 + 8.0 * wave(0.7), 0.0]);
        }
        Gesture::Knead => {
            let s = wave(1.3);
            (p[LEAN_Y], p[SQUASHED], p[GAZE_Y]) = (-0.075, 0.96 + 0.06 * s.abs(), -0.005);
            arms(&mut p, [22.0, 66.0 + 20.0 * s, 0.0], [22.0, 66.0 - 20.0 * s, 0.0]);
        }
        Gesture::Water => {
            // One arm out, tipping slowly over the rows.
            let s = wave(0.35);
            (p[LEAN_Y], p[ROLL], p[GAZE_Y]) = (-0.05, 0.08 + 0.05 * s, -0.005);
            arms(&mut p, [REST, FWD, 0.0], [58.0 + 10.0 * s, 62.0, 0.0]);
        }
        Gesture::Carry => {
            // A sack held against him, set down and taken again.
            let s = smooth(0.5 + wave(0.45));
            (p[SQUASHED], p[LEAN_Y]) = (0.92 + 0.08 * s, -0.08 * (1.0 - s));
            both(&mut p, 26.0, 44.0 + 40.0 * s);
        }
        Gesture::Fish => {
            // Still, the rod held forward; now and then a lift.
            let tug = pulse(t % 6.0, 4.6, 0.7);
            (p[LEAN_Y], p[GAZE_Y], p[BLINK]) = (0.02 * tug, -0.004, 0.18);
            arms(&mut p, [18.0, 62.0 + 40.0 * tug, 0.0], [18.0, 76.0 + 40.0 * tug, 0.0]);
        }
        Gesture::Wash => {
            let s = wave(1.7);
            (p[LEAN_Y], p[SQUASHED], p[GAZE_Y]) = (-0.085, 0.90 + 0.02 * s, -0.007);
            both(&mut p, 24.0 + 12.0 * s, 58.0 + 10.0 * s);
        }
        Gesture::Light => {
            // Reaches up to the lamp, looking at it.
            let s = smooth(0.5 + wave(0.3));
            (p[LEAN_Y], p[GAZE_Y], p[SQUASHED]) = (0.05 * s, 0.006 * s, 1.0 + 0.09 * s);
            arms(&mut p, [REST, FWD, 0.0], [REST + 122.0 * s, FWD + 16.0 * s, 0.0]);
        }
        Gesture::Sweep => {
            let s = wave(0.85);
            (p[LEAN_Y], p[ROLL], p[GAZE_X]) = (-0.055, 0.09 * s, 0.006 * s);
            arms(&mut p, [30.0 - 26.0 * s, 52.0, 0.0], [30.0 + 26.0 * s, 52.0, 0.0]);
        }
        Gesture::Wind => {
            // Turns the big key: one arm going round.
            let (s, c) = (TAU * 0.6 * t).sin_cos();
            (p[LEAN_Y], p[ROLL]) = (-0.02, 0.03 * s);
            arms(&mut p, [REST, FWD, 0.0], [70.0 + 36.0 * s, 56.0 + 36.0 * c, 0.0]);
        }
    }
    p
}

// ---------------------------------------------------------------- reactions
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reaction {
    Joy,
    Laugh,
    Surprise,
    Sad,
    Sleep,
    Effort,
    Fear,
    Curious,
    Proud,
    Shy,
}

impl Reaction {
    pub const ALL: [Self; 10] = [
        Self::Joy, Self::Laugh, Self::Surprise, Self::Sad, Self::Sleep,
        Self::Effort, Self::Fear, Self::Curious, Self::Proud, Self::Shy,
    ];

    /// Seconds; sleep lasts until something wakes him.
    pub fn duration(self) -> f32 {
        match self {
            Self::Joy | Self::Laugh => 1.6,
            Self::Surprise => 1.7,
            Self::Sad | Self::Curious | Self::Shy => 2.4,
            Self::Sleep => f32::INFINITY,
            Self::Effort => 1.5,
            Self::Fear => 1.8,
            Self::Proud => 2.0,
        }
    }

    fn pose(self, t: f32) -> Pose {
        let on = |a: f32, b: f32| smooth((t - a) / (b - a));
        match self {
            Self::Joy => {
                let a = on(0.05, 0.3);
                let (b, wave) = ((TAU * t * 1.5).sin().abs(), (TAU * t * 3.0).sin());
                let mut p = calm(E_JOY, t, a);
                p[HOP] = 0.045 * b * a;
                p[SQUASHED] = 1.0 - 0.03 * a + 0.07 * b * a;
                arms(&mut p, [REST + (108.0 + 18.0 * wave) * a, FWD + 8.0 * a, 0.0], [REST + (108.0 - 18.0 * wave) * a, FWD + 8.0 * a, 0.0]);
                mouth(&mut p, JOY, a);
                (p[BLINK], p[LID_CURVE], p[BLUSH]) = (0.93 * a, 1.15, 1.0 + 0.4 * a);
                p[ROLL] = 0.06 * a * (TAU * t * 1.5).sin();
                p
            }
            Self::Laugh => {
                let a = on(0.05, 0.3);
                let j = (TAU * t * 4.2).sin().abs() * a;
                let mut p = calm(E_LAUGH, t, a);
                p[SQUASHED] = 1.0 - 0.08 * a + 0.04 * j;
                (p[LEAN_Y], p[ROLL], p[MOUTH_SIZE]) = (0.085 * a, 0.10 * a, 1.0 + 0.55 * a);
                both(&mut p, REST + (8.0 + 8.0 * j) * a, FWD + (56.0 + 8.0 * j) * a);
                mouth(&mut p, JOY, a);
                (p[BLINK], p[LID_CURVE], p[BLUSH]) = (0.96 * a, 1.3, 1.0 + 0.6 * a);
                p
            }
            Self::Surprise => {
                let a = keys(t, &[(0.0, 0.0), (0.25, 0.0), (0.40, 1.0), (1.3, 1.0), (1.6, 0.35)]);
                let mut p = calm(E_SURPRISE, t, a);
                p[SQUASHED] = keys(t, &[(0.0, 1.0), (0.22, 0.88), (0.38, 1.16), (0.8, 1.05), (1.6, 1.0)]);
                (p[HOP], p[EYE_SIZE]) = (0.045 * pulse(t, 0.3, 0.34), 1.0 + 0.24 * a);
                mouth(&mut p, O, a);
                both(&mut p, REST + 66.0 * a, FWD + 8.0 * a);
                (p[LEAN_Y], p[GAZE_Y]) = (0.028 * a, 0.003 * a);
                p
            }
            Self::Sad => {
                let a = on(0.0, 0.9);
                let mut p = calm(E_SAD, t, a);
                p[SQUASHED] = 1.0 - 0.095 * a + 0.045 * pulse(t, 1.3, 0.9);
                p[LEAN_Y] = -0.052 * a;
                mouth(&mut p, SAD, a);
                (p[BLINK], p[LID_CURVE], p[LID_TILT], p[GAZE_Y]) = (0.30 * a, -0.5, 0.40 * a, -0.007 * a);
                both(&mut p, REST - 19.0 * a, FWD - 8.0 * a);
                p[BLUSH] = 1.0 - 0.6 * a;
                p
            }
            Self::Sleep => {
                let br = (TAU * t / 3.0).sin();
                let mut p = calm(E_SLEEP, t, 1.0);
                p[SQUASHED] = 0.83 + 0.065 * br;
                (p[LEAN_X], p[LEAN_Y], p[ROLL]) = (0.085, -0.060, 0.13 - 0.02 * br.max(0.0));
                mouth(&mut p, DOZING, 1.0);
                (p[MOUTH_SIZE], p[BLINK], p[LID_CURVE]) = (1.0 + 0.35 * br.max(0.0), 1.0, -1.0);
                both(&mut p, 14.0, 4.0);
                (p[WIND], p[ZZZ], p[BLUSH]) = (0.015, 1.0, 1.15);
                p
            }
            Self::Effort => {
                let a = on(0.0, 0.40);
                let shake = (TAU * 9.0 * t).sin() * a * (-(t - 0.45).max(0.0) / 0.18).exp();
                let push = 0.5 + 0.5 * (TAU * 1.4 * t - 1.2).sin();
                let mut p = calm(E_EFFORT, t, a);
                p[SQUASHED] = 1.0 - (0.19 + 0.04 * push) * a;
                (p[LEAN_Y], p[LEAN_X]) = (-0.085 * a, 0.008 * shake);
                mouth(&mut p, STRAIN, a);
                (p[BLINK], p[LID_CURVE], p[LID_TILT], p[MOUTH_SIZE]) = (0.9 * a, -0.15, -0.85 * a, 1.0 + 0.45 * a);
                (p[SWEAT], p[CHEVRON], p[BLUSH], p[SPLAY]) = (a, a, 1.0 + 1.4 * a, 0.014 * a);
                let out = REST + (64.0 + 8.0 * push) * a;
                arms(&mut p, [out, FWD + (48.0 + 5.0 * shake) * a, 0.0], [out, FWD + (48.0 - 5.0 * shake) * a, 0.0]);
                p
            }
            Self::Fear => {
                let a = on(0.2, 0.36);
                let shake = (TAU * 11.0 * t).sin() * a * (-(t - 0.36).max(0.0) / 0.18).exp();
                let mut p = calm(E_FEAR, t, a);
                p[SQUASHED] = 1.0 - 0.13 * a;
                (p[LEAN_Y], p[LEAN_X]) = (0.050 * a, 0.006 * shake);
                mouth(&mut p, AFRAID, a);
                (p[MOUTH_SIZE], p[EYE_SIZE], p[LID_TILT]) = (1.0 + 0.4 * a, 1.0 + 0.20 * a, 0.45 * a);
                (p[GAZE_X], p[BLUSH]) = (0.006 * a * (TAU * 0.9 * t).sin(), 1.0 - 0.8 * a);
                arms(&mut p, [REST - 16.0 * a, FWD + (96.0 + 4.0 * shake) * a, 0.0], [REST - 16.0 * a, FWD + (96.0 - 4.0 * shake) * a, 0.0]);
                p[HOP] = 0.020 * pulse(t, 0.2, 0.22);
                p
            }
            Self::Curious => {
                let a = on(0.15, 0.55);
                let mut p = calm(E_CURIOUS, t, a);
                (p[SQUASHED], p[ROLL], p[LEAN_Y]) = (1.0 + 0.045 * a, 0.21 * a, -0.052 * a);
                (p[MOUTH_SIZE], p[EYE_SIZE], p[EYE_ASYM], p[LID_TILT]) = (1.0 + 0.2 * a, 1.0 + 0.08 * a, 0.20 * a, 0.10 * a);
                mouth(&mut p, CURIOUS, a);
                p[GAZE_X] = keys(t, &[(0.0, 0.0), (0.5, 0.007), (1.3, 0.007), (1.65, -0.007), (2.4, -0.005)]);
                p[GAZE_Y] = 0.003 * a;
                arms(&mut p, [REST + 6.0 * a, FWD - 6.0 * a, 0.0], [REST + 30.0 * a, FWD + 82.0 * a, 0.0]);
                p
            }
            Self::Proud => {
                let a = on(0.15, 0.50);
                let bob = (TAU * 1.25 * (t - 0.5).max(0.0)).sin() * a;
                let mut p = calm(E_PROUD, t, a);
                p[SQUASHED] = 1.0 + 0.15 * a + 0.022 * bob;
                (p[LEAN_Y], p[ROLL]) = (0.125 * a, -0.075 * a);
                mouth(&mut p, PROUD, a);
                (p[MOUTH_SIZE], p[BLINK], p[LID_CURVE], p[LID_TILT]) = (1.0 + 0.55 * a, 0.94 * a, 1.0, -0.18 * a);
                (p[BLUSH], p[HOP], p[SPLAY], p[SPARK]) = (1.0 + 0.6 * a, 0.028 * pulse(t, 0.3, 0.4), 0.012 * a, a);
                both(&mut p, REST + (30.0 + 3.0 * bob) * a, FWD - 46.0 * a);
                p
            }
            Self::Shy => {
                let a = on(0.15, 0.55);
                let sway = (TAU * t / 1.3).sin() * a;
                let mut p = calm(E_SHY, t, a);
                (p[SQUASHED], p[ROLL], p[LEAN_Y]) = (1.0 - 0.065 * a, 0.06 * sway, -0.018 * a);
                mouth(&mut p, SHY, a);
                (p[BLINK], p[LID_TILT], p[LID_CURVE]) = (0.22 * a, 0.20 * a, -0.3);
                (p[GAZE_X], p[GAZE_Y], p[BLUSH]) = (0.0085 * a, -0.006 * a, 1.0 + 1.15 * a);
                arms(&mut p, [REST - 20.0 * a, FWD + (64.0 + 6.0 * sway) * a, 0.0], [REST - 20.0 * a, FWD + (64.0 - 6.0 * sway) * a, 0.0]);
                p
            }
        }
    }
}

fn blend(into: &mut Pose, other: &Pose, w: f32) {
    for (a, b) in into.iter_mut().zip(other) {
        *a += (b - *a) * w;
    }
}

// ---------------------------------------------------------------- springs
/// sq, arm_l xyz, arm_r xyz, arm swing, strand tips, trail of the top.
/// (freq, zeta, gain)
const SPRINGS: [(f32, f32, f32); 10] = [
    (4.3, 0.62, 0.80),
    (4.8, 0.82, 0.0), (4.8, 0.82, 0.0), (4.8, 0.82, 0.0), (4.8, 0.82, 0.0), (4.8, 0.82, 0.0), (4.8, 0.82, 0.0),
    (3.7, 0.66, 130.0),
    (4.1, 0.62, 0.14),
    (2.8, 0.55, 0.0),
];
/// Trail per m/s² of forward acceleration, and the range of its target.
const TRAIL_DRAG: f32 = 0.002;
const TRAIL_RANGE: (f32, f32) = (0.0, 0.04);
const SWING: (f32, f32) = (-7.0, 16.0);

// ---------------------------------------------------------------- uniforms
/// What the shaders read: see `PompliPose` in Scene.metal. All float4.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Uniform {
    /// Feet of the hero, scale.
    pub root: [f32; 4],
    /// sin and cos of the heading, time, strands to draw.
    pub turn: [f32; 4],
    /// sq, lean_x, lean_y, roll.
    pub shape: [f32; 4],
    /// hop, splay, hair_lag, hair_side.
    pub body: [f32; 4],
    /// Offset of each foot (model frame); w: hair_back, then wind.
    pub feet: [[f32; 4]; 2],
    /// Per arm: the three columns of its rotation.
    pub arms: [[[f32; 4]; 3]; 2],
    /// blink, lid_curve, lid_tilt, eye_size.
    pub face: [f32; 4],
    /// gaze x and y, eye_asym, blush.
    pub look: [f32; 4],
    /// sweat, zzz, spark, chevron.
    pub props: [f32; 4],
    /// Two mouth shapes, share of the second, size.
    pub mouth: [f32; 4],
    /// Heart colour, intensity.
    pub light: [f32; 4],
    /// Light centre offset, size, height of the ground, widening of the strands.
    pub halo: [f32; 4],
    /// Presence (dithered away close to the eye), indoors, height over the ground.
    pub extra: [f32; 4],
    /// x: how far skin and eyes are folded onto their far mesh (0..1); y: face groups to draw.
    pub lod: [f32; 4],
    /// Colour of the coat (linear multiplier; white for the hero).
    pub coat: [f32; 4],
}

#[derive(Clone, Copy, Debug)]
pub struct Input {
    /// Feet of the walker.
    pub at: V3,
    pub view_yaw: f32,
    pub airborne: bool,
    /// How much he swims, 0 to 1 (`swim::share`).
    pub swim: f32,
    pub ground: f32,
    /// The stick asks to move.
    pub pushing: bool,
    /// 1 under a roof.
    pub indoor: f32,
    /// Ran head first into a wall since the last frame.
    pub bump: bool,
    /// The inhabitant close by, if any.
    pub resident: Option<u8>,
    /// What is around (`Site::fit` of `HALF`): where to draw him, x and z from
    /// his axis, and the share of his width that fits there.
    pub room: [f32; 3],
}

/// Half width and half depth as drawn, arms included.
pub const HALF: [f32; 2] = [0.43, 0.30];
/// Share of that width with the arms tucked in, and the arms' angle then, degrees.
const TUCKED: f32 = 0.77;
const TUCK_OUT: f32 = 4.0;
/// The body itself is never drawn narrower than this.
const NARROWEST: f32 = 0.92;
/// The last `Site::fit` of `HALF`. It depends on nothing but where he is and
/// where he faces, in a village that does not change: standing costs nothing.
#[derive(Default)]
pub struct Room(Option<([u32; 4], [f32; 3])>);

impl Room {
    /// `Input::room` for `[x, z, feet, heading]`; `fit` only when one changed.
    pub fn around(&mut self, at: [f32; 4], fit: impl FnOnce([f32; 4]) -> [f32; 3]) -> [f32; 3] {
        let key = at.map(f32::to_bits);
        match self.0 {
            Some((was, room)) if was == key => room,
            _ => self.0.insert((key, fit(at))).1,
        }
    }
}

/// Seconds to follow the room: first order, so nothing overshoots or wobbles.
const ROOM_EASE: f32 = 0.12;

#[derive(Clone, Copy, Default)]
struct Foot {
    /// Where it stands, world, while it bears.
    anchor: Option<V3>,
    offset: V3,
    lifted_from: V3,
}

pub struct Pompli {
    pos: [f32; 10],
    vel: [f32; 10],
    carry: f32,
    last: Option<V3>,
    yaw: f32,
    speed: f32,
    /// Smoothed vertical speed, model metres per second.
    rise: f32,
    hop: f32,
    phase: f32,
    feet: [Foot; 2],
    time: f32,
    air: f32,
    was_airborne: bool,
    top: f32,
    /// Seconds since the reception and how hard it was.
    landed: (f32, f32),
    still: f32,
    pushed: f32,
    director: Director,
    priority: u8,
    dozed: bool,
    in_water: bool,
    inside: bool,
    near: Option<u8>,
    /// Height of the feet at take-off.
    took_off: f32,
    reaction: Option<(Reaction, f32)>,
    fading: (Reaction, f32, f32),
    seed: u32,
    blink: (f32, f32),
    /// `Input::room`, eased.
    room: [f32; 3],
    pub around: Room,
    pub uniform: Uniform,
    pub previous: Uniform,
    /// Model metres to world metres.
    scale: f32,
    coat: [f32; 3],
    /// Share of the hero's inner light, and its colour when not his own.
    glow: (f32, Option<[f32; 3]>),
    /// Set for a villager.
    pub script: Option<Script>,
    /// The gesture under way and how far it is taken up.
    busy: (Gesture, f32),
}

impl Default for Pompli {
    fn default() -> Self {
        let mut pos = [0.0; 10];
        (pos[0], pos[1], pos[2], pos[4], pos[5]) = (1.0, REST, FWD, REST, FWD);
        Self {
            pos,
            vel: [0.0; 10],
            carry: 0.0,
            last: None,
            yaw: 0.0,
            speed: 0.0,
            rise: 0.0,
            hop: 0.0,
            phase: 0.0,
            feet: Default::default(),
            time: 0.0,
            air: 0.0,
            was_airborne: false,
            top: 0.0,
            landed: (1.0, 0.0),
            still: 0.0,
            pushed: 0.0,
            director: Director::default(),
            priority: 0,
            dozed: false,
            in_water: false,
            inside: false,
            near: None,
            took_off: 0.0,
            reaction: None,
            fading: (Reaction::Joy, 0.0, 0.0),
            seed: 0x9e37_79b9,
            blink: (1.5, 1.0),
            room: [0.0, 0.0, 1.0],
            around: Room::default(),
            uniform: Uniform::default(),
            previous: Uniform::default(),
            scale: SCALE,
            coat: [1.0; 3],
            glow: (1.0, None),
            script: None,
            busy: (Gesture::Look, 0.0),
        }
    }
}

/// How much of the sprint shows at `speed`: none up to the running speed.
fn sprint_share(speed: f32) -> f32 {
    smooth((speed - 4.5) / 1.8)
}

/// Cycles per second of the steps, length of a cycle and share of it on one foot.
pub fn gait(speed: f32) -> (f32, f32) {
    gait_sized(speed, SCALE)
}

fn gait_sized(speed: f32, scale: f32) -> (f32, f32) {
    let cadence = (1.5 + 0.55 * speed).min(3.8);
    let length = (speed / cadence).max(0.25);
    (length, (2.0 * REACH * scale / length).min(0.5))
}

impl Pompli {
    /// A Pompli of the village. `rank` sets him out of step with the others
    /// (breath, blinks).
    pub fn villager(scale: f32, coat: [f32; 3], rank: u32) -> Self {
        Self {
            scale,
            coat,
            glow: (VILLAGER_GLOW.0, Some(VILLAGER_GLOW.1)),
            time: 1.7 * rank as f32,
            seed: 0x9e37_79b9 ^ (rank + 1).wrapping_mul(0x0100_0193),
            blink: (0.4 + 0.37 * rank as f32, 1.0),
            ..Self::default()
        }
    }

    /// Out of view: the next frame starts afresh, with no motion from before.
    pub fn forget(&mut self) {
        self.last = None;
    }

    /// Plays `r` at once (previews and tests); the game calls `notice`.
    pub fn react(&mut self, r: Reaction) {
        self.start(r, 0);
    }

    /// Something happened to him or around him.
    pub fn notice(&mut self, s: Situation) {
        self.director.notice(s);
    }

    fn start(&mut self, r: Reaction, priority: u8) {
        if let Some((old, t)) = self.reaction {
            self.fading = (old, t, 1.0);
        }
        (self.reaction, self.priority) = (Some((r, 0.0)), priority);
    }

    /// Where he faces, as `Site::fit` expects it.
    pub fn heading(&self) -> f32 {
        self.yaw
    }

    pub fn reaction(&self) -> Option<Reaction> {
        self.reaction.map(|r| r.0)
    }

    fn random(&mut self) -> f32 {
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        (self.seed >> 8) as f32 / (1u32 << 24) as f32
    }

    /// Reads the situations of this frame and plays what the table says. No
    /// cause, no reaction.
    fn mood(&mut self, dt: f32, input: &Input, moving: bool, landed: bool) {
        self.still = if moving || input.airborne || input.pushing { 0.0 } else { self.still + dt };
        let against = input.pushing && !moving && !input.airborne;
        self.pushed = if against { self.pushed + dt } else { 0.0 };

        if let Some((r, t)) = &mut self.reaction {
            *t += dt;
            let done = *t >= r.duration();
            let woken = *r == Reaction::Sleep && (moving || input.airborne || input.pushing);
            if done || woken || input.airborne || *r == Reaction::Effort && !against {
                self.fading = (*r, *t, 1.0);
                self.reaction = None;
                if woken && !input.airborne {
                    self.start(Reaction::Surprise, 2);
                }
            }
        }

        // Entering, not being there: with hysteresis at the water's edge.
        let under = input.at[1] < WATER_LEVEL - if self.in_water { 0.02 } else { 0.08 };
        if under && !self.in_water {
            self.director.notice(Situation::Water);
        }
        self.in_water = under;
        let inside = input.indoor > if self.inside { 0.3 } else { 0.7 };
        if inside && !self.inside {
            self.director.notice(Situation::Door);
        }
        self.inside = inside;
        if let Some(who) = input.resident.filter(|&who| self.near != Some(who)) {
            self.director.notice(Situation::Resident(who));
        }
        self.near = input.resident;
        if landed {
            let drop = self.took_off - input.at[1];
            if drop >= 2.5 {
                self.director.notice(Situation::HardFall);
            } else if drop >= 1.2 {
                self.director.notice(Situation::Fall);
            } else if self.top - self.took_off >= 1.0 {
                self.director.notice(Situation::HighJump);
            }
        }
        if input.bump {
            self.director.notice(Situation::WallBump);
        }
        if against {
            self.director.notice(Situation::PushWall);
        } else {
            self.director.forget(Situation::PushWall);
        }
        if self.still == 0.0 {
            self.dozed = false;
            self.director.forget(Situation::LongIdle);
        } else if self.still >= IDLE_AFTER && !self.dozed {
            self.dozed = true;
            self.director.notice(Situation::LongIdle);
        }

        let playing = self.reaction.map(|_| self.priority);
        if let Some(rule) = self.director.step(dt, input.airborne, playing) {
            self.start(rule.reaction, rule.priority);
        }
    }

    /// Share of his width he is drawn at (the shader scales model x and y).
    fn drawn_width(&self) -> f32 {
        (self.room[2] / TUCKED).clamp(NARROWEST, 1.0)
    }

    fn steps(&mut self, dt: f32, input: &Input, moved: [f32; 2], turned: f32, run_share: f32) {
        let (sin, cos) = self.yaw.sin_cos();
        let dist = moved[0].hypot(moved[1]);
        let travelling = self.speed > 0.15;
        // A villager also steps when he turns on the spot.
        let walking = !input.airborne && (travelling || self.script.is_some() && turned.abs() > 1e-4);
        let (length, duty) = gait_sized(self.speed, self.scale);
        let scale = self.scale;
        if walking {
            // Turning on the spot moves the hips too: step as fast as they go,
            // or a bearing foot is dragged in a tight turn.
            self.phase = (self.phase + (dist + turned.abs() * HOME * scale) / length).fract();
        }
        // The feet bear where they are drawn, narrowed with the rest of him.
        let unit = scale * self.drawn_width();
        let dir = if dist > 1e-5 { [moved[0] / dist, moved[1] / dist] } else { [sin, cos] };
        for (i, foot) in self.feet.iter_mut().enumerate() {
            let side = if i == 0 { -1.0 } else { 1.0 };
            // Model x is the engine's left-right, model y is backwards.
            let home = [input.at[0] + cos * side * HOME * unit, input.at[1], input.at[2] - sin * side * HOME * unit];
            let local = |w: V3| -> V3 {
                let d: V3 = std::array::from_fn(|c| (w[c] - home[c]) / if c == 1 { scale } else { unit });
                [cos * d[0] - sin * d[2], -(sin * d[0] + cos * d[2]), d[1].clamp(-0.05, 0.05)]
            };
            if input.airborne {
                foot.anchor = None;
                let k = 1.0 - (-dt * 14.0).exp();
                for (c, goal) in [0.0, 0.0, 0.032].into_iter().enumerate() {
                    foot.offset[c] += (goal - foot.offset[c]) * k;
                }
                foot.lifted_from = foot.offset;
                continue;
            }
            if !walking {
                // A small step home, never a slide.
                foot.anchor = None;
                let k = 1.0 - (-dt * 14.0).exp();
                foot.offset[0] -= foot.offset[0] * k;
                foot.offset[1] -= foot.offset[1] * k;
                let away = foot.offset[0].hypot(foot.offset[1]);
                foot.offset[2] = if away > 0.004 { (away * 0.6).min(0.03) } else { 0.0 };
                foot.lifted_from = foot.offset;
                continue;
            }
            let p = (self.phase + 0.5 * i as f32).fract();
            // Where the support starts: half of its travel ahead of the hip.
            let stride = if travelling { length } else { 0.0 };
            let half = 0.5 * duty * stride;
            let ahead = [home[0] + dir[0] * half, home[1], home[2] + dir[1] * half];
            if p < duty {
                let anchor = *foot.anchor.get_or_insert_with(|| {
                    let back = p * stride;
                    [ahead[0] - dir[0] * back, ahead[1], ahead[2] - dir[1] * back]
                });
                let o = local(anchor);
                let far = o[0].hypot(o[1]);
                let k = if far > 1.6 * REACH { 1.6 * REACH / far } else { 1.0 };
                foot.offset = [o[0] * k, o[1] * k, o[2]];
                foot.lifted_from = foot.offset;
            } else {
                foot.anchor = None;
                let s = (p - duty) / (1.0 - duty);
                let goal = local(ahead);
                let lift = 0.070 + 0.035 * run_share + 0.020 * sprint_share(self.speed);
                let u = smooth(s);
                foot.offset = [
                    foot.lifted_from[0] + (goal[0] - foot.lifted_from[0]) * u,
                    foot.lifted_from[1] + (goal[1] - foot.lifted_from[1]) * u,
                    lift * (PI * s).sin(),
                ];
            }
        }
    }

    /// One frame. `strands`: what the asset holds; `eye`: the camera.
    pub fn update(&mut self, dt: f32, input: &Input, eye: V3, strands: u32) {
        let dt = dt.clamp(0.0, 0.1);
        let from = self.last.unwrap_or(input.at);
        let moved = [input.at[0] - from[0], input.at[2] - from[2]];
        let teleport = self.last.is_none() || moved[0].hypot(moved[1]) > 2.0;
        self.last = Some(input.at);
        let moved = if teleport { [0.0; 2] } else { moved };
        if teleport {
            let yaw = self.script.map_or(PI - input.view_yaw, |s| s.heading);
            (self.yaw, self.speed, self.rise, self.feet) = (yaw, 0.0, 0.0, Default::default());
            // Where he appears is not something he enters.
            (self.in_water, self.inside, self.near) = (input.at[1] < WATER_LEVEL - 0.08, input.indoor > 0.7, input.resident);
            self.director.clear();
        }
        self.time = (self.time + dt) % 600.0;
        let share = if teleport { 1.0 } else { 1.0 - (-dt / ROOM_EASE).exp() };
        for (now, want) in self.room.iter_mut().zip(input.room) {
            *now += (want - *now) * share;
        }
        let mut turned = 0.0;
        let mut vertical = 0.0;
        let mut forward = 0.0;
        if dt > 0.0 {
            let now = moved[0].hypot(moved[1]) / dt;
            let was = self.speed;
            self.speed += (now - self.speed) * (1.0 - (-dt * 12.0).exp());
            if !teleport {
                forward = (self.speed - was) / dt;
            }
            if let Some(s) = self.script {
                // The walker turns him, at its own rate.
                turned = (s.heading - self.yaw + PI).rem_euclid(TAU) - PI;
                self.yaw = s.heading;
            } else if now > 0.3 {
                let want = moved[0].atan2(moved[1]);
                let gap = (want - self.yaw + PI).rem_euclid(TAU) - PI;
                let most = 12.0 * dt;
                turned = gap.clamp(-most, most);
                self.yaw += turned;
            }
            if !teleport {
                vertical = (input.at[1] - from[1]) / dt;
            }
        }
        let moving = self.speed > 0.15;

        // Take-off, flight and reception, read from the walker's physics.
        let landed = self.was_airborne && !input.airborne;
        if input.airborne {
            if !self.was_airborne {
                (self.air, self.top, self.took_off) = (0.0, input.at[1], if teleport { input.at[1] } else { from[1] });
            }
            self.air += dt;
            self.top = self.top.max(input.at[1]);
        } else if landed {
            // A step down is no jump.
            let hard = smooth((self.air - 0.12) / 0.4);
            self.landed = (0.0, hard);
        }
        self.was_airborne = input.airborne;
        if self.script.is_none() {
            self.mood(dt, input, moving, landed);
        }

        let walk_share = smooth((self.speed - 0.1) / 0.6);
        let run_share = smooth((self.speed - 2.0) / 1.4);
        // Drawn aside of what is around: the feet bear where he is drawn.
        let at = [input.at[0] + self.room[0], input.at[1], input.at[2] + self.room[1]];
        let shown = Input { at, ..*input };
        // No foot bears while swimming.
        self.steps(dt, &Input { airborne: input.airborne || input.swim > 0.5, ..shown }, moved, turned, run_share);

        // Targets: standing, walking, running, then the air and the reaction.
        let (_, duty) = gait_sized(self.speed, self.scale);
        let w = TAU * (self.phase - 0.5 * duty - 0.25);
        let mut pose = idle(self.time);
        if walk_share > 0.0 {
            let mut steps = walk(w, self.time);
            blend(&mut steps, &run(w, self.time), run_share);
            let fast = sprint_share(self.speed);
            if fast > 0.0 {
                blend(&mut steps, &sprint(w, self.time), fast);
            }
            // The hero arcs; the villagers keep their lean.
            if self.script.is_none() {
                steps[LEAN_Y] = 0.0;
            } else {
                (steps[BOW], steps[TRAIL], steps[PUSH]) = (0.0, 0.0, 0.0);
            }
            blend(&mut pose, &steps, walk_share);
        }
        if let Some(s) = self.script {
            if let Some(g) = s.busy {
                self.busy.0 = g;
            }
            let goal = f32::from(u8::from(s.busy.is_some()));
            // Coming into view, he is already at it.
            let step = if teleport { 1.0 } else { dt / TAKE_UP };
            self.busy.1 += (goal - self.busy.1).clamp(-step, step);
            if self.busy.1 > 0.0 {
                blend(&mut pose, &task(self.busy.0, self.time), smooth(self.busy.1));
            }
        }
        let stance = 1.0 - walk_share;
        if self.fading.2 > 0.0 {
            self.fading.1 += dt;
            self.fading.2 = (self.fading.2 - dt / 0.2).max(0.0);
            let target = self.fading.0.pose(self.fading.1);
            react_over(&mut pose, &target, self.fading.2, stance);
        }
        if let Some((r, t)) = self.reaction {
            let target = r.pose(t);
            react_over(&mut pose, &target, smooth(t / 0.15), stance);
        }
        if input.airborne {
            let up = smooth(0.5 + vertical / 8.0);
            let target = airborne(self.air, up);
            blend(&mut pose, &target, smooth(self.air / 0.08));
        } else if self.landed.0 < 0.4 {
            self.landed.0 += dt;
            land(&mut pose, self.landed.0, self.landed.1);
        }
        if input.swim > 0.0 {
            let go = smooth(self.speed.max(vertical.abs()) / 2.0);
            blend(&mut pose, &stroke(self.time, go), smooth(input.swim));
        }
        // Blinks on their own.
        self.blink.0 -= dt;
        if self.blink.0 < -0.18 {
            self.blink = (if self.random() < 0.18 { 0.12 } else { 1.8 + 2.8 * self.random() }, 1.0);
        }
        if self.blink.0 < 0.0 {
            pose[BLINK] = pose[BLINK].max((PI * (-self.blink.0 / 0.18)).sin().powi(2));
        }
        pose[SQUASHED] = 1.0 + (pose[SQUASHED] - 1.0) * SQUASH;

        // Springs, at their own step; the body feels the vertical acceleration.
        let height = pose[HOP];
        let v = vertical / self.scale + if dt > 0.0 { (height - self.hop) / dt } else { 0.0 };
        self.hop = height;
        let rise = self.rise + (v - self.rise) * (1.0 - (-dt / 0.03).exp());
        let acc = if dt > 0.0 && !teleport { ((rise - self.rise) / dt).clamp(-40.0, 40.0) } else { 0.0 };
        self.rise = rise;
        let mut goal = [0.0; 10];
        goal[0] = pose[SQUASHED];
        goal[1..4].copy_from_slice(&pose[ARM_L..ARM_L + 3]);
        goal[4..7].copy_from_slice(&pose[ARM_R..ARM_R + 3]);
        if self.script.is_none() {
            goal[9] = (pose[TRAIL] + TRAIL_DRAG * forward).clamp(TRAIL_RANGE.0, TRAIL_RANGE.1);
        }
        if teleport {
            (self.pos, self.vel) = (goal, [0.0; 10]);
        }
        self.carry += dt;
        while self.carry >= DT {
            self.carry -= DT;
            for i in 0..10 {
                let (freq, zeta, gain) = SPRINGS[i];
                let w = TAU * freq;
                self.vel[i] += (w * w * (goal[i] - self.pos[i]) - 2.0 * zeta * w * self.vel[i] - gain * acc) * DT;
                self.pos[i] += self.vel[i] * DT;
            }
        }
        self.write(&pose, &shown, eye, strands, teleport);
    }

    fn write(&mut self, pose: &Pose, input: &Input, eye: V3, strands: u32, teleport: bool) {
        let sq = self.pos[0].clamp(SQ.0, SQ.1);
        let swing = self.pos[7].clamp(SWING.0, SWING.1);
        let (sin, cos) = self.yaw.sin_cos();
        let distance = (0..3).map(|c| (eye[c] - input.at[c]).powi(2)).sum::<f32>().sqrt();
        let (count, widen) = level(distance, strands);
        let lift = [0.0, 0.25 * self.scale, 0.0];
        let middle = (0..3).map(|c| (eye[c] - input.at[c] - lift[c]).powi(2)).sum::<f32>().sqrt();
        // Short of room the arms come in first; the body hardly narrows.
        let wide = self.room[2];
        let tuck = ((1.0 - wide) / (1.0 - TUCKED)).clamp(0.0, 1.0);
        let mut arms = [[[0.0; 4]; 3]; 2];
        for (k, side) in [-1.0f32, 1.0].into_iter().enumerate() {
            let a = 1 + 3 * k;
            let out = self.pos[a] + swing;
            let out = out + (out.min(TUCK_OUT) - out) * tuck;
            let m = arm_matrix(side, out, self.pos[a + 1], self.pos[a + 2], pose[ROLL]);
            for c in 0..3 {
                arms[k][c] = [m[0][c], m[1][c], m[2][c], 0.0];
            }
        }
        // Free column: how wide the whole of him is drawn.
        arms[0][0][3] = self.drawn_width();
        // The next two: the walking arc.
        arms[0][1][3] = pose[BOW];
        arms[0][2][3] = self.pos[9];
        arms[1][0][3] = pose[PUSH];
        // The two heaviest mouth shapes.
        let (mut a, mut b) = (0, 0);
        let weight = |i: usize| pose[MOUTH + i];
        for i in 1..MOUTHS {
            if weight(i) > weight(a) {
                (b, a) = (a, i);
            } else if b == a || weight(i) > weight(b) {
                b = i;
            }
        }
        let share = if a == b { 0.0 } else { weight(b) / (weight(a) + weight(b)).max(1e-6) };
        let foot = |i: usize, w: f32| {
            let mut o = self.feet[i].offset;
            // The legs beat one after the other.
            let beat = (TAU * 1.6 * self.time + PI * i as f32).sin() * input.swim;
            (o[1], o[2]) = (o[1] + 0.025 * beat, o[2] + 0.018 * beat);
            // The hop lifts the body, not the foot that bears.
            [o[0], o[1], o[2] - if input.airborne { 0.0 } else { pose[HOP] }, w]
        };
        let next = Uniform {
            root: [input.at[0], input.at[1], input.at[2], self.scale],
            turn: [sin, cos, self.time, count],
            shape: [sq, pose[LEAN_X], pose[LEAN_Y], pose[ROLL]],
            body: [pose[HOP], pose[SPLAY], pose[HAIR_LAG] + self.pos[8], pose[HAIR_SIDE]],
            feet: [foot(0, pose[HAIR_BACK]), foot(1, pose[WIND])],
            arms,
            face: [pose[BLINK].clamp(0.0, 1.0), pose[LID_CURVE], pose[LID_TILT], pose[EYE_SIZE] * EYE_SCALE],
            look: [pose[GAZE_X], pose[GAZE_Y], pose[EYE_ASYM], pose[BLUSH] * CHEEKS],
            props: [pose[SWEAT], pose[ZZZ], pose[SPARK], pose[CHEVRON]],
            mouth: [a as f32, b as f32, share, pose[MOUTH_SIZE] * MOUTH_SCALE],
            light: {
                let [r, g, b] = self.glow.1.unwrap_or([pose[TINT], pose[TINT + 1], pose[TINT + 2]]);
                // The villagers keep their share of the hero's light, lift included.
                [r, g, b, (pose[LIGHT] + GLOW_LIFT) * self.glow.0]
            },
            halo: [pose[LIGHT_DZ], pose[LIGHT_SIZE], input.ground, widen],
            // Gone at 0.45 m from the eye to his middle, whole from 0.9 m.
            extra: [smooth((middle - 0.45) / 0.45), input.indoor, (input.at[1] - input.ground).max(0.0), strands as f32],
            lod: [fold(distance), 0.0, 0.0, 0.0],
            // w: 1 for a villager, whose halo and pool are warm white, not the hero's orange.
            coat: [self.coat[0], self.coat[1], self.coat[2], f32::from(u8::from(self.script.is_some()))],
        };
        let mut next = next;
        let head = [input.at[0], input.at[1] + 0.25 * self.scale, input.at[2]];
        let to: V3 = std::array::from_fn(|c| eye[c] - head[c]);
        let away = (sin * to[0] + cos * to[2]) / to.iter().map(|x| x * x).sum::<f32>().sqrt().max(1e-6);
        next.lod[1] = f32::from(groups(&next, away));
        self.previous = if teleport { next } else { self.uniform };
        self.uniform = next;
    }

    /// World position of the sole of a foot, as the shader places it.
    pub fn sole(&self, i: usize) -> V3 {
        let u = &self.uniform;
        let side = if i == 0 { -1.0 } else { 1.0 };
        let wide = u.arms[0][0][3];
        let (x, y) = ((side * HOME + u.feet[i][0]) * wide, u.feet[i][1] * wide);
        let (sin, cos) = (u.turn[0], u.turn[1]);
        [
            u.root[0] + (cos * x - sin * y) * self.scale,
            u.root[1] + self.feet[i].offset[2] * self.scale,
            u.root[2] + (-sin * x - cos * y) * self.scale,
        ]
    }

    /// The foot touches the ground: bearing while walking, or standing.
    pub fn grounded(&self, i: usize, airborne: bool) -> bool {
        let still = self.speed <= 0.15 && self.feet[i].offset[2] < 0.004;
        !airborne && (self.bearing(i) || still)
    }

    pub fn bearing(&self, i: usize) -> bool {
        self.feet[i].anchor.is_some()
    }
}

/// Strands drawn at `distance` metres, and how much wider each is: continuous.
pub fn level(distance: f32, strands: u32) -> (f32, f32) {
    let share = (3.2 / distance.max(0.1)).powf(1.3).clamp(0.12, 1.0);
    (share * strands as f32, share.sqrt().recip())
}

/// Nearest distance where the far skin is within half a pixel of the full one
/// (0.8 mm x SCALE, iPhone 13, 52 degrees), and where the slide ends: before
/// the closest the following camera stands (boom of 4.6 m, `player.rs`).
pub const FOLD: (f32, f32) = (2.9, 4.4);

pub fn fold(distance: f32) -> f32 {
    smooth((distance - FOLD.0) / (FOLD.1 - FOLD.0))
}

/// Below this cosine between his front and the eye, the head hides the whole face.
pub const BEHIND: f32 = -0.75;

/// Face groups worth sending (bits: mouth, eyes, glints, chevrons, drops, stars,
/// Z), by the very tests of `pompli_face_vertex`: the rest would be thrown away.
pub fn groups(u: &Uniform, away: f32) -> u8 {
    let squeezed = u.props[3] > 0.5;
    let front = away > BEHIND;
    let shown = [
        front,
        front && !squeezed,
        front && !squeezed && u.face[0] <= 0.45,
        front && squeezed,
        u.props[0] >= 0.05,
        u.props[2] >= 0.05,
        u.props[1] >= 0.05,
    ];
    shown.iter().enumerate().fold(0, |mask, (i, &on)| mask | (u8::from(on) << i))
}

/// `Rb · rotation_between(rest, dir) · frame(rest) · Rz`, rows (model frame, Z up).
fn arm_matrix(side: f32, out: f32, fwd: f32, roll: f32, body_roll: f32) -> [[f32; 3]; 3] {
    let dir = |out: f32, fwd: f32| -> V3 {
        let (so, co) = out.to_radians().sin_cos();
        let (sf, cf) = fwd.to_radians().sin_cos();
        [side * so * cf, -sf, -co * cf]
    };
    let unit = |v: V3| {
        let l = v.iter().map(|x| x * x).sum::<f32>().sqrt().max(1e-9);
        v.map(|x| x / l)
    };
    let cross = |a: V3, b: V3| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    // `rest_axis`: x without the cosine of the forward angle.
    let rest = {
        let (so, co) = REST.to_radians().sin_cos();
        let (sf, cf) = FWD.to_radians().sin_cos();
        unit([side * so, -sf, -co * cf])
    };
    let side_axis = unit(cross([0.0, 1.0, 0.0], rest));
    let other = cross(rest, side_axis);
    let frame = [
        [side_axis[0], other[0], rest[0]],
        [side_axis[1], other[1], rest[1]],
        [side_axis[2], other[2], rest[2]],
    ];
    let to = unit(dir(out, fwd));
    let v = cross(rest, to);
    let c: f32 = (0..3).map(|i| rest[i] * to[i]).sum();
    let turn = if c < -0.9999 {
        [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]]
    } else {
        let k = [[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]];
        let k2 = product(k, k);
        std::array::from_fn(|r| std::array::from_fn(|col| f32::from(u8::from(r == col)) + k[r][col] + k2[r][col] / (1.0 + c)))
    };
    let (sr, cr) = (roll.to_radians() * side).sin_cos();
    let rz = [[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]];
    let (sb, cb) = body_roll.sin_cos();
    let rb = [[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]];
    product(product(product(rb, turn), frame), rz)
}

fn product(a: [[f32; 3]; 3], b: [[f32; 3]; 3]) -> [[f32; 3]; 3] {
    std::array::from_fn(|r| std::array::from_fn(|c| a[r][0] * b[0][c] + a[r][1] * b[1][c] + a[r][2] * b[2][c]))
}
