//! The time of day: the clock, the path of the sun and of the moon, and the
//! table of moments the light and the sky are drawn from.
//!
//! Per frame: one search in 14 keys and 30 interpolations, no allocation. Time
//! advances by whole game minutes (0.25° of sun, 1 s in a 24 minute day), so
//! shadow maps are drawn again at most once a second. The sky is baked again
//! every `SKY_MINUTES`, by tiles, and the shader cross-fades (see Renderer).

use crate::math::{V3, norm};

/// The dusk of before the day moved: 10.1° going down. Its key holds exactly
/// the numbers the shaders had then.
pub const DUSK_HOUR: f32 = 18.0418;
pub const DUSK_SUN: V3 = [-0.74, 0.15, 0.40];
/// Game minutes between two baked skies (2° of sun).
pub const SKY_MINUTES: f32 = 8.0;
/// Between these hours the sun lights, outside them the moon. The table has
/// no direct light at both ends, so the swap is not seen.
const SUNLIT: (f32, f32) = (4.7, 19.3);

/// What the sky bake reads (`SkyParams` in Scene.metal). `sun` stays first:
/// the pinned shaders read only that.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SkyParams {
    /// Direction to the sun for the air; w: strength of the scattering.
    pub sun: [f32; 4],
    /// Direction of what lights the clouds (sun or moon).
    pub key: [f32; 4],
    pub band_sun: [f32; 4],
    pub band_away: [f32; 4],
    pub zenith: [f32; 4],
    pub veil_away: [f32; 4],
    pub veil_sun: [f32; 4],
    pub cloud_lit: [f32; 4],
    pub cloud_shade: [f32; 4],
    /// Added everywhere: the night is never black.
    pub floor: [f32; 4],
}

#[derive(Clone, Copy)]
pub struct Moment {
    pub hour: f32,
    pub name: &'static str,
    /// Direct light and sky ambient, as ratios to the dusk.
    pub direct: V3,
    pub ambient: V3,
    /// Colour of the disc (sun or moon), linear.
    pub disc: V3,
    pub exposure: f32,
    /// air, band towards the sun, band opposite, zenith, veil away, veil
    /// towards the sun, lit cloud, shaded cloud, floor.
    pub air: f32,
    pub sky: [V3; 8],
}

const ONE: V3 = [1.0, 1.0, 1.0];
const DUSK_SKY: [V3; 8] = [
    [1.10, 0.40, 0.10], [0.20, 0.08, 0.16], [0.02, 0.03, 0.09], [0.55, 0.45, 0.62],
    [1.5, 0.70, 0.40], [3.1, 1.40, 0.72], [0.13, 0.13, 0.27], [0.0, 0.0, 0.0],
];
const DUSK_DISC: V3 = [26.0, 12.0, 4.5];
const MOON_DISC: V3 = [3.2, 3.6, 4.4];

const NIGHT_SKY: [V3; 8] = [
    [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.004, 0.008, 0.035], [0.05, 0.07, 0.14],
    [0.10, 0.13, 0.22], [0.30, 0.38, 0.60], [0.035, 0.050, 0.11], [0.030, 0.055, 0.130],
];
const BLUE_SKY: [V3; 8] = [
    [0.35, 0.16, 0.14], [0.10, 0.07, 0.18], [0.02, 0.05, 0.18], [0.22, 0.22, 0.45],
    [0.65, 0.35, 0.40], [0.60, 0.45, 0.62], [0.09, 0.11, 0.28], [0.022, 0.040, 0.105],
];

const fn night(hour: f32, name: &'static str) -> Moment {
    Moment { hour, name, direct: [0.12, 0.25, 0.62], ambient: [0.50, 0.66, 0.92], disc: MOON_DISC, exposure: 1.10, air: 0.0, sky: NIGHT_SKY }
}

const fn swap(hour: f32, name: &'static str) -> Moment {
    Moment { hour, name, direct: [0.0, 0.0, 0.0], ambient: [1.30, 1.20, 1.35], disc: [0.0, 0.0, 0.0], exposure: 1.14, air: 0.7, sky: BLUE_SKY }
}

/// In order of the hour; the first is repeated after the last one.
pub const MOMENTS: [Moment; 14] = [
    night(0.0, "nuit"),
    night(3.6, "fin de nuit"),
    swap(4.7, "heure bleue"),
    Moment {
        hour: 5.25, name: "aube", direct: [0.55, 0.50, 0.60], ambient: [1.10, 0.90, 0.95], disc: [22.0, 10.0, 7.0], exposure: 1.06, air: 1.0,
        sky: [[0.95, 0.42, 0.24], [0.28, 0.14, 0.24], [0.03, 0.05, 0.13], [0.55, 0.48, 0.68], [1.4, 0.75, 0.62], [2.8, 1.45, 1.10], [0.17, 0.17, 0.33], [0.0, 0.0, 0.0]],
    },
    Moment {
        hour: 6.6, name: "matin", direct: [0.95, 1.18, 1.35], ambient: [1.15, 1.10, 1.02], disc: [28.0, 20.0, 11.0], exposure: 0.96, air: 1.0,
        sky: [[0.40, 0.26, 0.12], [0.08, 0.08, 0.14], [0.02, 0.05, 0.11], [0.60, 0.62, 0.75], [1.2, 0.95, 0.70], [2.6, 2.0, 1.40], [0.28, 0.32, 0.48], [0.0, 0.0, 0.0]],
    },
    Moment {
        hour: 12.0, name: "midi", direct: [0.98, 1.44, 2.05], ambient: [1.30, 1.28, 1.10], disc: [30.0, 27.0, 22.0], exposure: 0.84, air: 1.05,
        sky: [[0.03, 0.04, 0.05], [0.02, 0.03, 0.05], [0.01, 0.04, 0.11], [0.70, 0.75, 0.85], [0.95, 0.95, 0.95], [2.1, 2.05, 1.95], [0.36, 0.44, 0.62], [0.0, 0.0, 0.0]],
    },
    Moment {
        hour: 15.5, name: "après-midi", direct: [1.00, 1.30, 1.60], ambient: [1.18, 1.14, 1.05], disc: [29.0, 22.0, 13.0], exposure: 0.90, air: 1.0,
        sky: [[0.20, 0.13, 0.07], [0.05, 0.05, 0.10], [0.01, 0.04, 0.11], [0.65, 0.62, 0.72], [1.2, 0.95, 0.70], [2.5, 1.90, 1.30], [0.28, 0.31, 0.48], [0.0, 0.0, 0.0]],
    },
    Moment {
        hour: 17.0, name: "heure dorée", direct: [1.03, 1.12, 1.15], ambient: [1.05, 1.04, 1.02], disc: [28.0, 16.0, 7.0], exposure: 0.97, air: 1.0,
        sky: [[0.75, 0.30, 0.09], [0.14, 0.07, 0.14], [0.02, 0.035, 0.10], [0.58, 0.50, 0.66], [1.45, 0.80, 0.48], [3.0, 1.65, 0.90], [0.18, 0.19, 0.35], [0.0, 0.0, 0.0]],
    },
    Moment { hour: DUSK_HOUR, name: "crépuscule", direct: ONE, ambient: ONE, disc: DUSK_DISC, exposure: 1.0, air: 1.0, sky: DUSK_SKY },
    Moment {
        hour: 18.8, name: "couchant", direct: [0.72, 0.55, 0.42], ambient: [1.05, 0.88, 0.96], disc: [22.0, 6.5, 2.0], exposure: 1.04, air: 1.0,
        sky: [[1.35, 0.36, 0.08], [0.34, 0.10, 0.20], [0.015, 0.025, 0.10], [0.50, 0.30, 0.55], [1.6, 0.52, 0.30], [3.0, 0.95, 0.48], [0.13, 0.10, 0.27], [0.002, 0.003, 0.012]],
    },
    swap(19.3, "après le couchant"),
    Moment {
        hour: 19.9, name: "heure bleue du soir", direct: [0.06, 0.12, 0.30], ambient: [0.90, 0.95, 1.20], disc: MOON_DISC, exposure: 1.12, air: 0.35, sky: BLUE_SKY,
    },
    night(21.0, "soir"),
    night(23.0, "nuit claire"),
];

/// Direction to the sun at `hour`: the arc of a summer day at 45° north
/// (declination 15°), turned so that it goes through `DUSK_SUN` at the dusk.
fn arc(hour: f32) -> V3 {
    let at = |hour: f32| {
        let (lat, dec) = (45f32.to_radians(), 15f32.to_radians());
        let angle = ((hour - 12.0) * 15.0).to_radians();
        let up = lat.sin() * dec.sin() + lat.cos() * dec.cos() * angle.cos();
        let east = -dec.cos() * angle.sin();
        let north = lat.cos() * dec.sin() - lat.sin() * dec.cos() * angle.cos();
        (up, (-north).atan2(east), east.hypot(north))
    };
    let (up, heading, flat) = at(hour);
    let turn = DUSK_SUN[2].atan2(DUSK_SUN[0]) - at(DUSK_HOUR).1;
    norm([flat * (heading + turn).cos(), up, flat * (heading + turn).sin()])
}

/// `hour` on a whole game minute counted from the dusk, in [0, 24).
pub fn step(hour: f32) -> f32 {
    let minutes = ((hour - DUSK_HOUR) * 60.0).round();
    if minutes == 0.0 { DUSK_HOUR } else { (DUSK_HOUR + minutes / 60.0).rem_euclid(24.0) }
}

pub fn sun_at(hour: f32) -> V3 {
    if hour == DUSK_HOUR { norm(DUSK_SUN) } else { arc(hour) }
}

/// Direction of the light that casts the shadows: the sun, or the moon.
pub fn light_at(hour: f32) -> V3 {
    if hour == DUSK_HOUR { return norm(DUSK_SUN); }
    let v = if hour >= SUNLIT.0 && hour < SUNLIT.1 { sun_at(hour) } else { arc((hour + 12.0).rem_euclid(24.0)) };
    // Never under 2°: shadows would grow without end.
    norm([v[0], v[1].max(0.035), v[2]])
}

/// The table at `hour`, eased between the two keys around it.
pub fn moment(hour: f32) -> Moment {
    let hour = hour.rem_euclid(24.0);
    let i = MOMENTS.iter().rposition(|m| m.hour <= hour).unwrap_or(0);
    let (a, b) = (MOMENTS[i], MOMENTS[(i + 1) % MOMENTS.len()]);
    let end = if b.hour > a.hour { b.hour } else { b.hour + 24.0 };
    let x = (hour - a.hour) / (end - a.hour);
    let t = x * x * (3.0 - 2.0 * x);
    let f = |a: f32, b: f32| a + (b - a) * t;
    let v = |a: V3, b: V3| [f(a[0], b[0]), f(a[1], b[1]), f(a[2], b[2])];
    Moment {
        hour,
        name: if t < 0.5 { a.name } else { b.name },
        direct: v(a.direct, b.direct),
        ambient: v(a.ambient, b.ambient),
        disc: v(a.disc, b.disc),
        exposure: f(a.exposure, b.exposure),
        air: f(a.air, b.air),
        sky: std::array::from_fn(|k| v(a.sky[k], b.sky[k])),
    }
}

pub fn sky(hour: f32) -> SkyParams {
    let m = moment(hour);
    let v = |d: V3, w: f32| [d[0], d[1], d[2], w];
    let [band_sun, band_away, zenith, veil_away, veil_sun, cloud_lit, cloud_shade, floor] = m.sky.map(|c| v(c, 0.0));
    SkyParams { sun: v(sun_at(m.hour), m.air), key: v(light_at(m.hour), 0.0), band_sun, band_away, zenith, veil_away, veil_sun, cloud_lit, cloud_shade, floor }
}

/// The game clock, in hours: starts at `start` (the dusk if negative) and a
/// day lasts `day_minutes` (0 stops the time).
pub fn hour(start: f32, day_minutes: f32, seconds: f32) -> f32 {
    let start = if start < 0.0 { DUSK_HOUR } else { start };
    let passed = if day_minutes > 0.0 { seconds / (day_minutes * 60.0) * 24.0 } else { 0.0 };
    (start + passed).rem_euclid(24.0)
}

/// How far into the night the music is, 0 to 1: the evening theme comes in from
/// 18:30 to 19:54 and leaves from 04:42 to 05:54. 0 at the dusk the game opens on.
pub fn nightness(hour: f32) -> f32 {
    let ramp = |from: f32, to: f32| {
        let x = ((hour - from) / (to - from)).clamp(0.0, 1.0);
        x * x * (3.0 - 2.0 * x)
    };
    if hour < 12.0 { 1.0 - ramp(4.7, 5.9) } else { ramp(18.5, 19.9) }
}

/// The three skies the renderer keeps: shown, next, and the one being baked.
/// Returns them with their slot and how far the fade from the first to the
/// second is. Slots are counted in game minutes from the dusk.
pub fn skies(hour: f32) -> (u32, f32, [SkyParams; 3]) {
    let slots = (24.0 * 60.0 / SKY_MINUTES) as u32;
    let x = ((hour - DUSK_HOUR).rem_euclid(24.0)) * 60.0 / SKY_MINUTES;
    let slot = (x as u32) % slots;
    let at = |n: u32| sky(step(DUSK_HOUR + ((slot + n) % slots) as f32 * SKY_MINUTES / 60.0));
    (slot, x.fract(), [at(0), at(1), at(2)])
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::dot;

    #[test]
    fn the_dusk_is_unchanged() {
        let m = moment(step(hour(-1.0, 24.0, 0.3)));
        assert_eq!((m.direct, m.ambient, m.exposure, m.disc), (ONE, ONE, 1.0, DUSK_DISC));
        assert_eq!(m.sky, DUSK_SKY);
        assert_eq!(light_at(DUSK_HOUR), norm(DUSK_SUN));
        // The arc itself goes through the same point, going down.
        assert!(dot(arc(DUSK_HOUR), norm(DUSK_SUN)) > 0.999_999);
        assert!(arc(DUSK_HOUR + 0.1)[1] < arc(DUSK_HOUR)[1]);
        assert_eq!(skies(DUSK_HOUR).2[0], sky(DUSK_HOUR));
    }

    #[test]
    fn a_whole_day_has_no_jump() {
        assert!(MOMENTS.windows(2).all(|w| w[0].hour < w[1].hour));
        let light = |h: f32| {
            let m = moment(h);
            [m.direct, m.ambient, [m.exposure, m.air, 0.0]].concat()
        };
        for minute in 0..24 * 60 {
            let (a, b) = (step(minute as f32 / 60.0), step((minute + 1) as f32 / 60.0));
            for (x, y) in light(a).iter().zip(light(b)) {
                assert!((x - y).abs() < 0.04, "jump at {a}: {x} {y}");
            }
            // The light turns by less than half a degree, except at the swap of
            // sun and moon, where it lights (almost) nothing.
            if dot(light_at(a), light_at(b)) < 0.5f32.to_radians().cos() {
                assert!(moment(a).direct.iter().chain(&moment(b).direct).all(|&c| c < 0.01), "swap seen at {a}");
            }
            assert!(light_at(a)[1] > -0.02, "light from below at {a}");
        }
    }

    #[test]
    fn the_evening_theme_follows_the_hour() {
        assert_eq!([DUSK_HOUR, 12.0, 23.0, 2.0].map(nightness), [0.0, 0.0, 1.0, 1.0]);
        assert!(nightness(19.2) > 0.0 && nightness(19.2) < 1.0);
        assert!((0..24 * 60).all(|m| (nightness(m as f32 / 60.0) - nightness((m + 1) as f32 % 1440.0 / 60.0)).abs() < 0.03));
    }

    #[test]
    fn a_day_lasts_what_it_says() {
        assert_eq!(hour(12.0, 24.0, 60.0), 13.0);
        assert_eq!(hour(12.0, 24.0, 24.0 * 60.0), 12.0);
        assert_eq!(hour(-1.0, 0.0, 999.0), DUSK_HOUR);
    }
}
