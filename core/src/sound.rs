//! What should be heard: the core decides, the app only plays. One small step
//! per frame, no allocation. Events are edges (a foot landing, a door starting
//! to open); levels are targets the app ramps to. The world is only sampled
//! twice a second: the nearest water (72 samples at most) and, out of the
//! village, how wooded the place is (7 samples).
//!
//! Music: four loops of the same length play together and only their levels
//! move. Each zone has a weight from the position, the weights add up to 1,
//! they glide (`GLIDE`) and each level is the square root of its weight, so
//! the loudness holds through a crossfade.

use crate::math::V3;
use crate::world::noise::smoothstep;

pub const MAX_EVENTS: usize = 6;

pub mod kind {
    pub const STEP: u32 = 1; // variant: surface
    pub const SPLASH: u32 = 2;
    pub const DOOR_OPEN: u32 = 3;
    pub const DOOR_CLOSE: u32 = 4;
    pub const VOICE: u32 = 5; // variant: `super::voice`
    pub const ANIMAL: u32 = 6; // variant: 0 owl, 1 frog, 2 bird
    pub const JUMP: u32 = 7;
    pub const LAND: u32 = 8; // variant: surface
}

pub mod voice {
    pub const SURPRISE: u32 = 0;
    pub const CONTENT: u32 = 1;
    pub const LAUGH: u32 = 2;
    pub const EFFORT: u32 = 3;
    pub const OUCH: u32 = 4;
    pub const FEAR: u32 = 5;
    pub const CURIOUS: u32 = 6;
    pub const SLEEP: u32 = 7;
}

pub mod surface {
    pub const GRASS: u32 = 0;
    pub const STONE: u32 = 1;
    pub const WOOD: u32 = 2;
    pub const SAND: u32 = 3;
    pub const WATER: u32 = 4;
}

#[repr(C)]
#[derive(Clone, Copy, Default, Debug)]
pub struct Event {
    pub kind: u32,
    pub variant: u32,
    pub at: [f32; 3],
    pub gain: f32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct Frame {
    pub events: [Event; MAX_EVENTS],
    pub event_count: u32,
    /// village, forest, water, night.
    pub music: [f32; 4],
    /// wind, stream, fire, crickets, leaves.
    pub ambience: [f32; 5],
    pub stream_at: [f32; 3],
    pub fire_at: [f32; 3],
    pub listener: [f32; 3],
    pub listener_yaw: f32,
}

/// What the world says this frame.
pub struct Scene<'a> {
    pub at: V3,
    pub yaw: f32,
    pub eye: V3,
    pub speed: f32,
    pub planted: [bool; 2],
    pub surface: u32,
    pub indoors: f32,
    /// Nearest hearth.
    pub hearth: Option<V3>,
    pub room: Option<usize>,
    /// Doors wanted open, in a stable order, and where door `i` stands.
    pub doors: &'a mut dyn Iterator<Item = bool>,
    pub door_at: &'a dyn Fn(usize) -> V3,
    pub water_at: &'a dyn Fn(f32, f32) -> bool,
    /// Forest cover of the land, 0 to 1.
    pub forest_at: &'a dyn Fn(f32, f32) -> f32,
    /// Metres outside the village square, 0 inside.
    pub outside: f32,
    /// Night, 0 to 1: plays the night theme. 0 until the game has a time of day.
    pub night: f32,
    /// Off the ground: a jump or a fall.
    pub airborne: bool,
    /// What the hero's reaction under way says (`voice`), if it says anything.
    pub voice: Option<u32>,
}

/// Seconds for the zone weights to cover 63 % of a change.
const GLIDE: f32 = 2.5;
/// A door further than this is not heard.
const DOOR_EARSHOT: f32 = 15.0;
/// Metres out of the village over which its theme lets go.
const VILLAGE_EDGE: f32 = 20.0;

#[derive(Default)]
pub struct Sound {
    started: bool,
    time: f32,
    seed: u32,
    planted: [bool; 2],
    /// Earliest time of the next step heard.
    next_step: f32,
    /// One bit per door.
    doors: u64,
    wet: bool,
    /// Earliest time of the next splash.
    next_splash: f32,
    /// Seconds off the ground, highest point there, height of the last frame.
    air: f32,
    top: f32,
    height: f32,
    voice: Option<u32>,
    next_voice: f32,
    next_animal: f32,
    next_water: f32,
    water: Option<V3>,
    /// Village, forest, water, night: what the place asks, and where the
    /// music has got to.
    wanted: [f32; 4],
    zones: [f32; 4],
}

impl Sound {
    fn random(&mut self) -> f32 {
        let mut x = self.seed.max(1);
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.seed = x;
        (x >> 8) as f32 / (1u32 << 24) as f32
    }

    pub fn step(&mut self, dt: f32, s: Scene) -> Frame {
        let mut out = Frame { listener: s.eye, listener_yaw: s.yaw, ..Frame::default() };
        let first = !self.started;
        if first {
            self.started = true;
            self.seed = 0x9e37_79b9;
            self.next_animal = 8.0;
        }
        let dt = dt.clamp(0.0, 0.1);
        self.time += dt;
        let mut push = |kind, variant, at, gain| {
            if (out.event_count as usize) < MAX_EVENTS {
                out.events[out.event_count as usize] = Event { kind, variant, at, gain };
                out.event_count += 1;
            }
        };

        // Feet: a step when a foot comes down while walking, but not each time:
        // the gait lands 7 a second, far too busy to hear.
        for i in 0..2 {
            if !first && s.planted[i] && !self.planted[i] && s.speed > 0.15 && self.time >= self.next_step {
                self.next_step = self.time + if s.surface == surface::WATER { 0.33 } else { 0.25 };
                let gain = (0.45 + s.speed * 0.15).min(1.0);
                push(kind::STEP, s.surface, s.at, gain);
            }
        }
        self.planted = s.planted;

        let wet = s.surface == surface::WATER;
        if wet && !self.wet && !first && self.time >= self.next_splash {
            self.next_splash = self.time + 3.0;
            push(kind::SPLASH, 0, s.at, 0.9);
        }
        self.wet = wet;

        for (i, wanted) in s.doors.take(64).enumerate() {
            if wanted != (self.doors >> i & 1 != 0) {
                if !first {
                    let door = (s.door_at)(i);
                    if (door[0] - s.at[0]).hypot(door[2] - s.at[2]) <= DOOR_EARSHOT {
                        push(if wanted { kind::DOOR_OPEN } else { kind::DOOR_CLOSE }, 0, door, 0.8);
                    }
                }
                self.doors ^= 1 << i;
            }
        }

        // Jump when he leaves the ground going up; landing after a real stay
        // in the air (a stair step is not one), louder the higher the fall.
        if s.airborne {
            if self.air == 0.0 {
                self.top = self.height.max(s.at[1]);
                if !first && s.at[1] > self.height + 0.005 {
                    push(kind::JUMP, 0, s.at, 0.8);
                }
            }
            self.air += dt;
            self.top = self.top.max(s.at[1]);
        } else {
            if self.air >= 0.15 {
                let drop = (self.top - s.at[1]).max(0.0);
                push(kind::LAND, s.surface, s.at, (0.6 + drop * 0.2).min(1.0));
            }
            self.air = 0.0;
        }
        self.height = s.at[1];

        // His voice: once when a reaction starts, again while effort or sleep last.
        let again = match s.voice {
            Some(voice::EFFORT) => 2.5,
            Some(voice::SLEEP) => 4.5,
            _ => f32::INFINITY,
        };
        if let Some(v) = s.voice {
            if s.voice != self.voice || self.time >= self.next_voice {
                if !first {
                    push(kind::VOICE, v, s.at, 0.7);
                }
                self.next_voice = self.time + again;
            }
        }
        self.voice = s.voice;

        if self.time >= self.next_animal {
            self.next_animal = self.time + 15.0 + self.random() * 25.0;
            let (angle, far) = (self.random() * std::f32::consts::TAU, 6.0 + self.random() * 14.0);
            let near_water = self.water.is_some();
            let pick = self.random();
            // The owl at night, birds by day.
            let variant = if near_water && pick < 0.45 { 1 } else if s.night > 0.5 { 0 } else { 2 };
            let at = match (variant, self.water) {
                (1, Some(w)) => w,
                _ => [s.at[0] + angle.cos() * far, s.at[1] + 3.0, s.at[2] + angle.sin() * far],
            };
            push(kind::ANIMAL, variant, at, 0.5 * (1.0 - 0.85 * s.indoors));
        }

        if self.time >= self.next_water {
            self.next_water = self.time + 0.5;
            self.water = nearest_water(s.at, s.water_at);
            self.wanted = zones(&s, self.water);
            // The game opens on the theme of where it starts, not on a fade.
            if first {
                self.zones = self.wanted;
            }
        }
        let k = 1.0 - (-dt / GLIDE).exp();
        for i in 0..4 {
            self.zones[i] += (self.wanted[i] - self.zones[i]) * k;
            out.music[i] = if self.zones[i] < 0.001 { 0.0 } else { self.zones[i].sqrt() };
        }

        let outside = 1.0 - 0.8 * s.indoors;
        let leaves = self.zones[1].clamp(0.0, 1.0);
        out.ambience[0] = 0.5 * outside * (1.0 - leaves);
        out.ambience[4] = 0.6 * outside * leaves;
        if let Some(w) = self.water {
            out.stream_at = w;
            out.ambience[1] = 0.9 * outside;
        }
        if let Some(h) = s.hearth {
            out.fire_at = h;
            out.ambience[2] = s.indoors;
        }
        out.ambience[3] = 0.55 * outside * s.night.clamp(0.0, 1.0);
        out
    }
}

/// Weights of village, forest, water, night; they add up to 1. Water comes
/// first (nearer, stronger), forest takes its share of what is left outside the
/// village, and the rest is the village theme, turning into the night one as
/// the night falls.
fn zones(s: &Scene, water: Option<V3>) -> [f32; 4] {
    let [x, _, z] = s.at;
    let village = 1.0 - smoothstep(0.0, VILLAGE_EDGE, s.outside);
    let near = water.map_or(0.0, |w| 1.0 - smoothstep(2.0, 20.0, (w[0] - x).hypot(w[2] - z)));
    // The village brook colours its theme without taking it over.
    let water = near * (1.0 - 0.5 * village);
    let mut cover = 0.0;
    if village < 1.0 {
        cover = (s.forest_at)(x, z);
        for i in 0..6 {
            let a = i as f32 * std::f32::consts::TAU / 6.0;
            cover += (s.forest_at)(x + a.cos() * 8.0, z + a.sin() * 8.0);
        }
        cover /= 7.0;
    }
    let forest = smoothstep(0.05, 0.6, cover) * (1.0 - village) * (1.0 - water);
    let rest = 1.0 - water - forest;
    let night = s.night.clamp(0.0, 1.0);
    [rest * (1.0 - night), forest, water, rest * night]
}

/// Rings outwards, 12 directions: at most 72 samples, twice a second.
fn nearest_water(at: V3, water: &dyn Fn(f32, f32) -> bool) -> Option<V3> {
    for r in [1.5f32, 3.0, 5.0, 8.0, 12.0, 18.0] {
        for i in 0..12 {
            let a = i as f32 * std::f32::consts::TAU / 12.0;
            let (x, z) = (at[0] + a.cos() * r, at[2] + a.sin() * r);
            if water(x, z) {
                return Some([x, at[1], z]);
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn step(s: &mut Sound, speed: f32, planted: [bool; 2], surface: u32, door: bool) -> Frame {
        let mut doors = [door].into_iter();
        let dry = |_: f32, _: f32| false;
        s.step(1.0 / 60.0, Scene { at: [0.0; 3], yaw: 0.0, eye: [0.0; 3], speed, planted, surface, indoors: 0.0,
            hearth: None, room: None, doors: &mut doors, door_at: &|_| [0.0; 3], water_at: &dry,
            forest_at: &|_, _| 0.0, outside: 0.0, night: 0.0,
            airborne: false, voice: None })
    }

    fn kinds(f: &Frame) -> Vec<u32> {
        f.events[..f.event_count as usize].iter().map(|e| e.kind).collect()
    }

    #[test]
    fn edges_only() {
        let mut s = Sound::default();
        assert!(kinds(&step(&mut s, 1.0, [true, true], 0, false)).is_empty());
        step(&mut s, 1.0, [false, true], 0, false);
        let f = step(&mut s, 1.0, [true, true], surface::WOOD, true);
        assert_eq!(kinds(&f), [kind::STEP, kind::DOOR_OPEN]);
        assert_eq!(f.events[0].variant, surface::WOOD);
        assert!(kinds(&step(&mut s, 1.0, [true, true], surface::WOOD, true)).is_empty());
        assert_eq!(kinds(&step(&mut s, 1.0, [true, true], surface::WATER, true)), [kind::SPLASH]);
        // Back in at once: no second splash within 3 s.
        step(&mut s, 1.0, [true, true], surface::WOOD, true);
        assert!(kinds(&step(&mut s, 1.0, [true, true], surface::WATER, true)).is_empty());
    }

    #[test]
    fn jump_landing_and_voice() {
        let mut s = Sound::default();
        let mut frame = |height: f32, airborne: bool, voice: Option<u32>| {
            let mut doors = std::iter::empty();
            s.step(1.0 / 60.0, Scene { at: [0.0, height, 0.0], yaw: 0.0, eye: [0.0; 3], speed: 1.0,
                planted: [true; 2], surface: surface::STONE, indoors: 0.0, hearth: None, room: None,
                doors: &mut doors, door_at: &|_| [0.0; 3], water_at: &|_, _| false, forest_at: &|_, _| 0.0,
                outside: 0.0, night: 0.0, airborne, voice })
        };
        frame(0.0, false, None);
        assert_eq!(kinds(&frame(0.1, true, None)), [kind::JUMP]);
        for _ in 0..20 {
            assert!(kinds(&frame(1.0, true, None)).is_empty());
        }
        let down = frame(0.0, false, None);
        assert_eq!((kinds(&down), down.events[0].variant), (vec![kind::LAND], surface::STONE));
        assert!((down.events[0].gain - 0.8).abs() < 1e-3);
        // A stair step: off the ground for a frame, going down.
        assert!(kinds(&frame(-0.1, true, None)).is_empty());
        assert!(kinds(&frame(-0.2, false, None)).is_empty());
        let spoken = frame(-0.2, false, Some(voice::FEAR));
        assert_eq!((kinds(&spoken), spoken.events[0].variant), (vec![kind::VOICE], voice::FEAR));
        assert!(kinds(&frame(-0.2, false, Some(voice::FEAR))).is_empty());
    }

    /// Runs `seconds` at one place; returns the last music levels and the
    /// largest change of a level between two frames.
    fn stay(s: &mut Sound, seconds: f32, outside: f32, forest: f32, water: bool, night: f32) -> ([f32; 4], f32) {
        let (mut last, mut jump) = (None::<[f32; 4]>, 0.0f32);
        for _ in 0..(seconds * 60.0) as u32 {
            let mut doors = std::iter::empty();
            let music = s.step(1.0 / 60.0, Scene { at: [0.0; 3], yaw: 0.0, eye: [0.0; 3], speed: 1.0, planted: [true; 2],
                surface: 0, indoors: 0.0, hearth: None, room: None, doors: &mut doors, door_at: &|_| [0.0; 3],
                water_at: &|_, _| water, forest_at: &|_, _| forest, outside, night, airborne: false,
                voice: None }).music;
            if let Some(last) = last {
                jump = (0..4).fold(jump, |j, i| j.max((music[i] - last[i]).abs()));
            }
            last = Some(music);
        }
        (last.unwrap(), jump)
    }

    fn power(m: [f32; 4]) -> f32 {
        m.iter().map(|l| l * l).sum()
    }

    #[test]
    fn each_place_has_its_theme() {
        for (outside, forest, water, night, theme) in
            [(0.0, 1.0, false, 0.0, 0), (60.0, 1.0, false, 0.0, 1), (60.0, 0.0, true, 0.0, 2), (0.0, 0.0, false, 1.0, 3)]
        {
            let (m, _) = stay(&mut Sound::default(), 1.0, outside, forest, water, night);
            assert!(m[theme] > 0.99, "{theme}: {m:?}");
            assert!((power(m) - 1.0).abs() < 0.01);
        }
    }

    #[test]
    fn a_change_of_place_glides_at_a_steady_loudness() {
        let mut s = Sound::default();
        stay(&mut s, 1.0, 0.0, 0.0, false, 0.0);
        let (half, jump) = stay(&mut s, 2.0, 60.0, 1.0, false, 0.0);
        assert!(half[0] > 0.3 && half[1] > 0.3, "{half:?}");
        assert!((power(half) - 1.0).abs() < 0.01);
        // One frame moves a level by little (the app also limits it to 1/180).
        assert!(jump < 0.1, "{jump}");
        let (there, _) = stay(&mut s, 30.0, 60.0, 1.0, false, 0.0);
        assert!(there[1] > 0.99 && there[0] == 0.0, "{there:?}");
    }
}
