//! Water on the character: immersion, wetness by height, run-off, drips,
//! drying, footprints, ripples and splashes. See `docs/tech/eau.md`.
//!
//! Independent of any mesh: the body is `BANDS` slices of normalised height.
//! Fixed arrays only; `step` never allocates.

pub const BANDS: usize = 16;
pub const PRINTS: usize = 48;
pub const DROPS: usize = 96;
pub const RIPPLES: usize = 16;
pub const LAMPS: usize = 6;
pub const SPOTS: usize = 8;
/// Splashes never reach the face.
const SPOT_TOP: f32 = 0.58;

const BAND: f32 = 1.0 / BANDS as f32;
/// Seconds a ring stays visible.
pub const RIPPLE_LIFE: f32 = 4.0;

/// Game choices, not physics: a real pelt dries far more slowly.
#[derive(Clone, Copy, Debug)]
pub struct Tuning {
    /// Run-off: flux = `drain` * film^3, in bands per second.
    pub drain: f32,
    /// Water the fur holds without giving it back, 0..1.
    pub hold: f32,
    /// Share of the excess above `hold` released per second.
    pub release: f32,
    /// Water lost per second by a saturated band standing still.
    pub dry: f32,
    /// Below this content, drying slows down.
    pub critical: f32,
    /// Water in one falling drop (one full band is 1).
    pub drop: f32,
    /// Share of the water of the feet left in a footprint.
    pub step_share: f32,
    /// Seconds for a full footprint to dry.
    pub print_life: f32,
    /// How strongly water shows on the coat: 0 none, 1 as shipped.
    pub look: f32,
}

impl Default for Tuning {
    fn default() -> Self {
        Self { drain: 1.4, hold: 0.6, release: 0.06, dry: 1.0 / 100.0, critical: 0.35, drop: 0.05, step_share: 0.18, print_life: 45.0, look: 1.0 }
    }
}

/// The character for one frame.
#[derive(Clone, Copy, Debug)]
pub struct Actor {
    /// World position of the feet.
    pub at: [f32; 3],
    pub yaw: f32,
    /// Horizontal speed, m/s.
    pub speed: f32,
    /// Level of the water here (the surface only exists where the ground is below it).
    pub water: f32,
}

/// Shader constants, only `float4`: the layout is the same in Rust, C and MSL.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct WaterFx {
    /// Feet x, y, z and body height.
    pub body: [f32; 4],
    /// Depth of immersion (m), mean wetness, time (s), water level.
    pub state: [f32; 4],
    /// Held water per band, feet first.
    pub wet: [[f32; 4]; BANDS / 4],
    /// Running water per band.
    pub film: [[f32; 4]; BANDS / 4],
    /// x, z, age (s), amplitude (0: none).
    pub ripples: [[f32; 4]; RIPPLES],
    /// Nearest lamps: position, strength (0: none).
    pub lamps: [[f32; 4]; LAMPS],
    /// x: phase of the rivulets, 0..1; y: 1 when any water is on the coat; z: `Tuning::look`.
    pub flow: [f32; 4],
    /// Splash marks: direction x, y in the model, height 0..1, water (0: none).
    pub spots: [[f32; 4]; SPOTS],
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Print {
    /// Ground position and heading.
    pub at: [f32; 4],
    /// Half length (m), water 0..1, rise per metre forward, unused.
    pub look: [f32; 4],
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Drop {
    /// Position and radius (m).
    pub at: [f32; 4],
    /// Velocity (m/s) and the height at which it lands.
    pub motion: [f32; 4],
}

#[derive(Clone, Copy, Default)]
struct Mark {
    at: [f32; 4],
    size: f32,
    wet: f32,
    /// Rise per metre along the walk.
    pitch: f32,
}

pub struct Water {
    pub tuning: Tuning,
    pub height: f32,
    film: [f32; BANDS],
    soak: [f32; BANDS],
    /// Water fallen off the lowest band, not yet a drop.
    pool: f32,
    /// Water the soles carry.
    feet: f32,
    /// Water of the last print: the next one is never larger.
    last_print: f32,
    walked: f32,
    /// Ground height at the last stride, for the slope of the prints.
    stride_y: f32,
    paddled: f32,
    still: f32,
    last: Option<[f32; 3]>,
    /// Phase of the running water, integrated so that it never jumps.
    phase: f32,
    /// Which feet touch the ground, once the character reports them.
    down: [bool; 2],
    own_feet: bool,
    /// Splashes on the coat above the line: direction x, y (model), height 0..1, water.
    spots: [[f32; 4]; SPOTS],
    /// Share of the height under water.
    immersed: f32,
    next_spot: usize,
    wading: bool,
    level: f32,
    time: f32,
    rng: u32,
    marks: [Mark; PRINTS],
    next_mark: usize,
    rings: [[f32; 4]; RIPPLES],
    next_ring: usize,
    drops: [Drop; DROPS],
    live: usize,
    next_drop: usize,
    lamps: Vec<[f32; 4]>,
    near: [[f32; 4]; LAMPS],
    chosen_at: Option<[f32; 2]>,
    prints: [Print; PRINTS],
    printed: usize,
}

impl Water {
    pub fn new(height: f32) -> Self {
        Self {
            tuning: Tuning::default(),
            height: height.max(0.1),
            film: [0.0; BANDS],
            soak: [0.0; BANDS],
            pool: 0.0,
            feet: 0.0,
            last_print: 1.0,
            walked: 0.0,
            stride_y: 0.0,
            paddled: 0.0,
            still: 0.0,
            last: None,
            phase: 0.0,
            down: [true; 2],
            own_feet: false,
            spots: [[0.0; 4]; SPOTS],
            next_spot: 0,
            immersed: 0.0,
            wading: false,
            level: 0.0,
            time: 0.0,
            rng: 0x9e37_79b9,
            marks: [Mark::default(); PRINTS],
            next_mark: 0,
            rings: [[0.0; 4]; RIPPLES],
            next_ring: 0,
            drops: [Drop::default(); DROPS],
            live: 0,
            next_drop: 0,
            lamps: Vec::new(),
            near: [[0.0; 4]; LAMPS],
            chosen_at: None,
            prints: [Print::default(); PRINTS],
            printed: 0,
        }
    }

    /// Lamps that the water may mirror (position, strength). At load only.
    pub fn set_lamps(&mut self, lamps: &[[f32; 4]]) {
        self.lamps = lamps.to_vec();
        self.chosen_at = None;
    }

    pub fn film(&self) -> &[f32; BANDS] {
        &self.film
    }

    pub fn soak(&self) -> &[f32; BANDS] {
        &self.soak
    }

    pub fn wetness(&self) -> f32 {
        self.soak.iter().sum::<f32>() * BAND
    }

    fn on_coat(&self) -> bool {
        self.soak.iter().chain(&self.film).any(|&w| w > 0.004) || self.spots.iter().any(|s| s[3] > 0.004)
    }

    /// `count` small marks just above the water line.
    fn spatter(&mut self, count: usize) {
        let line = self.immersed;
        for _ in 0..count {
            let angle = self.random() * std::f32::consts::TAU;
            let h = line + 0.03 + 0.17 * self.random();
            if h > SPOT_TOP {
                continue;
            }
            self.spots[self.next_spot] = [angle.cos(), angle.sin(), h, 0.7 + 0.3 * self.random()];
            self.next_spot = (self.next_spot + 1) % SPOTS;
        }
    }

    /// Footprints still visible.
    pub fn prints(&self) -> &[Print] {
        &self.prints[..self.printed]
    }

    /// Drops in the air.
    pub fn drops(&self) -> &[Drop] {
        &self.drops[..self.live]
    }

    fn random(&mut self) -> f32 {
        let mut x = self.rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.rng = x;
        (x >> 8) as f32 / 16_777_216.0
    }

    pub fn step(&mut self, dt: f32, actor: Actor) {
        let dt = dt.clamp(0.0, 0.1);
        self.time += dt;
        let [x, y, z] = actor.at;
        self.level = actor.water;
        let depth = (actor.water - y).max(0.0);
        let wading = depth > 0.01;
        let moved = self.last.map_or(0.0, |l| (x - l[0]).hypot(z - l[2]));
        // A jump of position (trial path, teleport) is not a walk.
        let moved = if moved > 1.0 { 0.0 } else { moved };
        self.last = Some(actor.at);

        for r in &mut self.rings {
            r[2] += dt;
            if r[2] > RIPPLE_LIFE {
                r[3] = 0.0;
            }
        }
        if wading {
            self.in_water(dt, actor, depth, moved);
        } else {
            self.walk(actor, moved);
        }
        self.wading = wading;

        let lamp = self.choose_lamps(x, z);
        self.flow(dt, depth / self.height);
        self.dry(dt, depth / self.height, actor.speed, lamp);
        self.drip(actor, depth);
        self.fall(dt, actor.water);
        let film = self.film.iter().sum::<f32>() * BAND;
        self.phase = (self.phase + dt * (0.2 + 0.8 * film * film)).fract();
        for s in &mut self.spots {
            s[3] = (s[3] - dt * self.tuning.dry * 1.5).max(0.0);
        }
        for m in &mut self.marks {
            m.wet = (m.wet - dt / self.tuning.print_life).max(0.0);
        }
        self.pack();
    }

    fn in_water(&mut self, dt: f32, actor: Actor, depth: f32, moved: f32) {
        let [x, _, z] = actor.at;
        let immersed = depth / self.height;
        self.immersed = immersed;
        for i in 0..BANDS {
            let part = ((immersed - i as f32 * BAND) / BAND).clamp(0.0, 1.0);
            // The coat drinks in about 0.3 s, not within one frame.
            self.soak[i] += (part - self.soak[i]).max(0.0) * (dt * 10.0).min(1.0);
            self.film[i] = self.film[i].max(part);
        }
        self.feet = 1.0;
        self.last_print = 1.0;
        let surface = [x, actor.water, z];
        // Wholly under: nothing on the surface, and a splash when he comes up.
        if depth > self.height {
            self.wading = false;
            return;
        }
        if !self.wading {
            self.ring(x, z, 1.0);
            self.splash(surface, actor.speed, 8 + (actor.speed * 4.0) as usize);
            self.paddled = 0.0;
            self.spatter(5);
        }
        self.paddled += moved;
        self.still += dt;
        if self.paddled >= 0.3 {
            self.paddled = 0.0;
            self.still = 0.0;
            self.ring(x, z, (0.25 + actor.speed * 0.15).min(0.8));
            if actor.speed > 1.0 {
                self.splash(surface, actor.speed, actor.speed as usize);
                // Spray wets the fur above the water line.
                let reach = immersed + actor.speed * 0.07;
                for i in 0..BANDS {
                    if i as f32 * BAND < reach && self.random() < 0.5 {
                        self.soak[i] = (self.soak[i] + 0.06).min(1.0);
                        self.film[i] = (self.film[i] + 0.04).min(1.0);
                    }
                }
            }
        } else if self.still >= 1.4 {
            self.still = 0.0;
            self.ring(x, z, 0.15);
        }
    }

    fn walk(&mut self, actor: Actor, moved: f32) {
        if self.own_feet {
            return;
        }
        self.walked += moved;
        let stride = 0.32 * self.height;
        if self.walked < stride {
            return;
        }
        self.walked %= stride;
        let right = [actor.yaw.cos(), actor.yaw.sin()];
        let side = if self.next_mark.is_multiple_of(2) { -1.0 } else { 1.0 };
        let apart = side * 0.11 * self.height;
        let [x, y, z] = actor.at;
        self.print([x + right[0] * apart, y, z + right[1] * apart], actor.yaw, stride);
    }

    /// One foot of the character, every frame: a print is left where it comes
    /// down on dry ground. From the first call on, strides are not guessed.
    pub fn foot(&mut self, side: usize, down: bool, sole: [f32; 3], yaw: f32) {
        self.own_feet = true;
        let landed = down && !self.down[side & 1];
        self.down[side & 1] = down;
        if landed && sole[1] >= self.level - 0.01 {
            self.print(sole, yaw, 0.32 * self.height);
        }
    }

    fn print(&mut self, at: [f32; 3], yaw: f32, stride: f32) {
        // Slope along the walk, from the previous print (none when too steep
        // to be one: first stride, teleport, stair).
        let rise = (at[1] - self.stride_y) / stride;
        let pitch = if rise.abs() < 0.6 { rise } else { 0.0 };
        self.stride_y = at[1];
        let water = self.feet.min(self.last_print).min(1.0);
        if water < 0.02 {
            return;
        }
        self.last_print = water;
        self.feet *= 1.0 - self.tuning.step_share;
        self.marks[self.next_mark] = Mark {
            at: [at[0], at[1], at[2], yaw],
            size: 0.09 * self.height * (0.45 + 0.55 * water.sqrt()),
            wet: water,
            pitch,
        };
        self.next_mark = (self.next_mark + 1) % PRINTS;
    }

    /// Thin film run-off, from the top of the body to the bottom.
    fn flow(&mut self, dt: f32, immersed: f32) {
        let t = self.tuning;
        // Bottom up: water moves one band per step, never through the body.
        for i in 0..BANDS {
            if (i as f32 + 0.5) * BAND < immersed {
                continue;
            }
            let held = (self.soak[i] - t.hold).max(0.0) * (t.release * dt).min(1.0);
            self.soak[i] -= held;
            self.film[i] += held;
            let f = self.film[i];
            let out = (t.drain * f * f * f * dt).min(0.5 * f);
            self.film[i] -= out;
            if i == 0 {
                self.pool += out;
            } else {
                self.film[i - 1] += out;
            }
            // Dry fur below drinks what runs over it, up to what it can hold.
            let drunk = self.film[i].min(t.hold - self.soak[i]).max(0.0) * (2.0 * dt).min(1.0);
            self.film[i] -= drunk;
            self.soak[i] += drunk;
            let over = (self.film[i] - 1.0).max(0.0);
            self.film[i] -= over;
            self.pool += over;
        }
    }

    /// Film first, then the fur: constant rate, then slower and slower.
    fn dry(&mut self, dt: f32, immersed: f32, speed: f32, lamp: f32) {
        let t = self.tuning;
        let air = (1.0 + 0.09 * speed.min(6.0)) * (1.0 + 0.6 * lamp);
        for i in 0..BANDS {
            let h = (i as f32 + 0.5) * BAND;
            if h < immersed {
                continue;
            }
            let mut loss = t.dry * air * (0.8 + 0.4 * h) * dt;
            let film = self.film[i].min(loss * 2.0);
            self.film[i] -= film;
            loss -= film * 0.5;
            let slow = (self.soak[i] / t.critical).clamp(0.2, 1.0);
            self.soak[i] = (self.soak[i] - loss * slow).max(0.0);
        }
    }

    fn drip(&mut self, actor: Actor, depth: f32) {
        if depth > 0.0 {
            self.pool = 0.0;
            return;
        }
        while self.pool >= self.tuning.drop {
            self.pool -= self.tuning.drop;
            let angle = self.random() * std::f32::consts::TAU;
            let low = self.random();
            let around = (0.43 - 0.08 * low) * self.height;
            let at = [
                actor.at[0] + angle.cos() * around,
                actor.at[1] + (0.06 + 0.3 * low) * self.height,
                actor.at[2] + angle.sin() * around,
            ];
            let radius = 0.006 + 0.005 * self.random();
            self.throw(at, [0.0, -0.1, 0.0], radius, actor.at[1]);
            self.feet = (self.feet + self.tuning.drop * 0.25).min(1.0);
        }
    }

    fn splash(&mut self, at: [f32; 3], speed: f32, count: usize) {
        for _ in 0..count.min(24) {
            let angle = self.random() * std::f32::consts::TAU;
            let out = 0.3 + 0.5 * self.random() + 0.08 * speed;
            let up = 0.7 + 0.9 * self.random() + 0.1 * speed;
            let radius = 0.006 + 0.008 * self.random();
            let start = [at[0] + angle.cos() * 0.42 * self.height, at[1] + 0.01, at[2] + angle.sin() * 0.42 * self.height];
            self.throw(start, [angle.cos() * out, up, angle.sin() * out], radius, at[1]);
        }
    }

    fn throw(&mut self, at: [f32; 3], v: [f32; 3], radius: f32, floor: f32) {
        let drop = Drop { at: [at[0], at[1], at[2], radius], motion: [v[0], v[1], v[2], floor] };
        if self.live < DROPS {
            self.drops[self.live] = drop;
            self.live += 1;
        } else {
            self.drops[self.next_drop] = drop;
            self.next_drop = (self.next_drop + 1) % DROPS;
        }
    }

    fn fall(&mut self, dt: f32, water: f32) {
        let mut i = 0;
        while i < self.live {
            let d = &mut self.drops[i];
            d.motion[1] -= 9.81 * dt;
            for k in 0..3 {
                d.at[k] += d.motion[k] * dt;
            }
            if d.motion[1] < 0.0 && d.at[1] <= d.motion[3] {
                let landed = *d;
                self.live -= 1;
                self.drops[i] = self.drops[self.live];
                // Landed on water: a small ring, for a few of them.
                if (landed.motion[3] - water).abs() < 1e-3 && self.random() < 0.3 {
                    self.ring(landed.at[0], landed.at[2], 0.08);
                }
            } else {
                i += 1;
            }
        }
    }

    fn ring(&mut self, x: f32, z: f32, amplitude: f32) {
        self.rings[self.next_ring] = [x, z, 0.0, amplitude];
        self.next_ring = (self.next_ring + 1) % RIPPLES;
    }

    /// Keeps the nearest lamps; returns how much one warms the character, 0..1.
    fn choose_lamps(&mut self, x: f32, z: f32) -> f32 {
        let far = |l: &[f32; 4]| (l[0] - x).hypot(l[2] - z);
        if self.chosen_at.is_none_or(|c| (c[0] - x).hypot(c[1] - z) > 1.5) {
            self.chosen_at = Some([x, z]);
            self.near = [[0.0; 4]; LAMPS];
            let mut distance = [f32::MAX; LAMPS];
            for l in &self.lamps {
                let d = far(l);
                if let Some(at) = distance.iter().position(|&o| d < o) {
                    distance.copy_within(at..LAMPS - 1, at + 1);
                    self.near.copy_within(at..LAMPS - 1, at + 1);
                    distance[at] = d;
                    self.near[at] = *l;
                }
            }
        }
        self.near.iter().filter(|l| l[3] > 0.0).map(|l| (1.0 - far(l) / 3.0).max(0.0)).fold(0.0, f32::max)
    }

    fn pack(&mut self) {
        self.printed = 0;
        for m in &self.marks {
            if m.wet > 0.015 {
                // The puddle draws back from its edge as it dries.
                let size = m.size * (0.6 + 0.4 * m.wet.sqrt());
                self.prints[self.printed] = Print { at: m.at, look: [size, m.wet, m.pitch, 0.0] };
                self.printed += 1;
            }
        }
    }

    /// What the shaders read this frame.
    pub fn fx(&self) -> WaterFx {
        let [x, y, z] = self.last.unwrap_or_default();
        let four = |v: &[f32; BANDS]| std::array::from_fn(|i| std::array::from_fn(|k| v[i * 4 + k]));
        let water = self.level;
        WaterFx {
            body: [x, y, z, self.height],
            state: [(water - y).max(0.0), self.wetness(), self.time, water],
            wet: four(&self.soak),
            film: four(&self.film),
            ripples: self.rings,
            lamps: self.near,
            flow: [self.phase, f32::from(u8::from(self.on_coat())), self.tuning.look, 0.0],
            spots: self.spots,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const DT: f32 = 1.0 / 60.0;

    fn at(x: f32, y: f32, speed: f32) -> Actor {
        Actor { at: [x, y, 0.0], yaw: 0.0, speed, water: 0.0 }
    }

    fn stand(w: &mut Water, seconds: f32, y: f32) {
        for _ in 0..(seconds / DT) as usize {
            w.step(DT, at(0.0, y, 0.0));
        }
    }

    fn total(w: &Water) -> f32 {
        w.film.iter().chain(&w.soak).sum::<f32>() + w.pool
    }

    #[test]
    fn immersion_wets_only_what_is_under_and_a_few_splashes() {
        let mut w = Water::new(0.9);
        stand(&mut w, 1.0, -0.45);
        assert!(w.soak[..8].iter().all(|&s| s > 0.99), "{:?}", w.soak);
        assert!(w.soak[9..].iter().all(|&s| s == 0.0), "{:?}", w.soak);
        assert!((w.fx().state[0] - 0.45).abs() < 1e-6);
        let spots = w.fx().spots;
        assert!(spots.iter().any(|s| s[3] > 0.0));
        assert!(spots.iter().all(|s| s[2] <= SPOT_TOP));
    }

    #[test]
    fn the_coat_dries_from_the_top_without_a_jump() {
        let mut w = Water::new(0.72);
        stand(&mut w, 2.0, -0.6);
        let mut last = *w.soak();
        let mut dried = [u32::MAX; BANDS];
        for frame in 0..60 * 400 {
            w.step(1.0 / 60.0, at(0.0, 0.0, 0.0));
            for i in 0..BANDS {
                assert!((w.soak()[i] - last[i]).abs() < 0.02, "band {i}");
                if w.soak()[i] < 0.05 && dried[i] == u32::MAX {
                    dried[i] = frame;
                }
            }
            last = *w.soak();
        }
        assert!(dried[13] < dried[2], "{dried:?}");
        assert_eq!(w.fx().flow[1], 0.0);
    }

    #[test]
    fn a_film_drains_like_jeffreys() {
        let mut w = Water::new(1.0);
        (w.tuning.dry, w.tuning.release) = (0.0, 0.0);
        (w.soak, w.film[15]) = ([1.0; BANDS], 1.0);
        stand(&mut w, 8.0, 0.1);
        let want = (1.0 + 2.0 * w.tuning.drain * 8.0).sqrt().recip();
        assert!((w.film[15] - want).abs() < 0.03 * want, "{} {want}", w.film[15]);
    }

    #[test]
    fn water_runs_down_and_is_never_created() {
        let mut w = Water::new(0.9);
        w.tuning.dry = 0.0;
        (w.film[15], w.soak[15]) = (1.0, 1.0);
        let start = total(&w);
        let mut reached = BANDS - 1;
        for _ in 0..600 {
            w.flow(DT, 0.0);
            let low = (0..BANDS).find(|&i| w.film[i] + w.soak[i] > 1e-3).unwrap();
            assert!(low + 1 >= reached, "no band is skipped");
            reached = low;
            assert!(total(&w) <= start + 1e-4);
        }
        assert!(reached < 15, "the water has run down, {reached}");
        assert!((total(&w) - start).abs() < 1e-3, "without drying nothing is lost");

        // A soaked body empties from the top, and what leaves it goes to drip.
        (w.soak, w.film, w.pool) = ([1.0; BANDS], [0.0; BANDS], 0.0);
        for _ in 0..1800 {
            w.flow(DT, 0.0);
        }
        assert!(w.soak[0] + w.film[0] > w.soak[15] + w.film[15], "{:?}", w.film);
        assert!(w.pool > 0.5 && (total(&w) - 16.0).abs() < 1e-2, "{}", w.pool);
    }

    #[test]
    fn it_drips_and_then_stops() {
        let mut w = Water::new(0.9);
        stand(&mut w, 1.0, -0.45);
        w.live = 0;
        let mut falling = 0;
        for _ in 0..(5.0 / DT) as usize {
            w.step(DT, at(0.0, 0.1, 0.0));
            falling = falling.max(w.live);
        }
        assert!(falling > 3, "{falling}");
        stand(&mut w, 240.0, 0.1);
        assert!(w.drops().is_empty() && w.pool < w.tuning.drop);
    }

    #[test]
    fn dries_slowly_top_first_and_faster_when_running() {
        let seconds = |speed: f32| {
            let mut w = Water::new(0.9);
            stand(&mut w, 1.0, -0.5);
            let mut t = 0.0;
            while w.wetness() > 0.005 {
                // Speed without moving: only the air changes.
                w.step(DT, at(0.0, 0.1, speed));
                t += DT;
                assert!(t < 600.0);
            }
            t
        };
        let (still, running) = (seconds(0.0), seconds(4.2));
        println!("sec : {still:.0} s à l'arrêt, {running:.0} s en courant");
        assert!((60.0..240.0).contains(&still), "{still}");
        assert!(running < 0.85 * still, "{running} {still}");

        let mut w = Water::new(0.9);
        (w.soak, w.film) = ([0.6; BANDS], [0.0; BANDS]);
        stand(&mut w, 30.0, 0.1);
        assert!(w.soak[15] < w.soak[8]);
    }

    #[test]
    fn a_lamp_dries_faster() {
        let wet_after = |lamp: bool| {
            let mut w = Water::new(0.9);
            if lamp {
                w.set_lamps(&[[0.5, 1.5, 0.0, 1.0]]);
            }
            stand(&mut w, 1.0, -0.5);
            stand(&mut w, 40.0, 0.1);
            w.wetness()
        };
        assert!(wet_after(true) < wet_after(false) - 0.02);
    }

    #[test]
    fn footprints_shrink_and_vanish() {
        let mut w = Water::new(0.9);
        stand(&mut w, 1.0, -0.4);
        let mut x = 0.0;
        for _ in 0..(3.0 / DT) as usize {
            x += 2.0 * DT;
            w.step(DT, at(x, 0.1, 2.0));
        }
        let sizes: Vec<f32> = w.marks.iter().take(w.next_mark).map(|m| m.size).collect();
        assert!(sizes.len() >= 10, "{sizes:?}");
        assert!(sizes.windows(2).all(|p| p[1] <= p[0]), "{sizes:?}");
        assert!(sizes[sizes.len() - 1] < 0.75 * sizes[0], "{sizes:?}");
        let before = w.prints()[w.prints().len() - 1].look;
        stand(&mut w, 10.0, 0.1);
        assert!(w.prints().last().is_none_or(|p| p.look[0] < before[0]));
        stand(&mut w, 60.0, 0.1);
        assert!(w.prints().is_empty());
    }

    #[test]
    fn prints_follow_the_feet_that_land() {
        let mut w = Water::new(0.72);
        stand(&mut w, 1.0, -0.4);
        w.step(1.0 / 60.0, at(2.0, 0.0, 1.0));
        w.foot(0, false, [2.0, 0.0, 0.0], 0.0);
        w.foot(0, true, [2.0, 0.0, 0.1], 0.0);
        w.foot(0, true, [2.0, 0.0, 0.1], 0.0); // still down: nothing more
        w.foot(1, false, [2.0, 0.0, 0.0], 0.0);
        w.foot(1, true, [2.2, 0.0, 0.3], 0.0);
        w.step(1.0 / 60.0, at(2.9, 0.0, 1.0)); // no guessed stride any more
        let p = w.prints();
        assert_eq!(p.len(), 2);
        assert_eq!([p[0].at[0], p[0].at[2], p[1].at[0], p[1].at[2]], [2.0, 0.1, 2.2, 0.3]);
        assert!(p[1].look[1] < p[0].look[1]);
    }

    #[test]
    fn the_coat_soaks_and_the_rivulets_run_without_a_jump() {
        let mut w = Water::new(0.72);
        w.step(1.0 / 60.0, at(0.0, -0.4, 0.0));
        assert!(w.soak()[0] > 0.0 && w.soak()[0] < 0.5);
        stand(&mut w, 1.0, -0.4);
        assert!(w.soak()[0] > 0.99);
        let mut last = w.fx().flow[0];
        for _ in 0..600 {
            w.step(1.0 / 60.0, at(0.0, 0.0, 0.0));
            let now = w.fx().flow[0];
            let moved = (now - last).rem_euclid(1.0);
            assert!(moved > 0.0 && moved <= 1.0 / 60.0 + 1e-5);
            last = now;
        }
    }

    #[test]
    fn wholly_under_nothing_stirs_the_surface() {
        let mut w = Water::new(1.0);
        for i in 0..600 {
            let mut a = at(i as f32 * 0.02, -1.5, 1.2);
            a.water = 0.0;
            w.step(DT, a);
        }
        let fx = w.fx();
        assert!(fx.ripples.iter().all(|r| r[3] == 0.0) && w.wetness() > 0.9, "{:?}", fx.ripples);
    }

    #[test]
    fn a_dry_walk_leaves_nothing() {
        let mut w = Water::new(0.9);
        for i in 0..600 {
            w.step(DT, at(i as f32 * 0.03, 1.0, 1.8));
        }
        assert!(w.prints().is_empty() && w.drops().is_empty());
        assert!(w.fx().ripples.iter().all(|r| r[3] == 0.0));
    }

    #[test]
    fn entering_splashes_and_rings_then_calms() {
        let mut w = Water::new(0.9);
        w.step(DT, at(0.0, 0.1, 2.0));
        w.step(DT, at(0.03, -0.2, 2.0));
        assert!(w.drops().len() >= 12);
        assert!(w.fx().ripples.iter().any(|r| r[3] == 1.0));
        assert!(w.drops().iter().all(|d| d.motion[1] > 0.0));
        stand(&mut w, 3.0, -0.2);
        assert!(w.drops().is_empty());
        stand(&mut w, 8.0, 0.2);
        assert!(w.fx().ripples.iter().all(|r| r[3] == 0.0));
    }

    #[test]
    fn keeps_the_nearest_lamps_in_order() {
        let mut w = Water::new(0.9);
        let lamps: Vec<[f32; 4]> = (0..20).rev().map(|i| [i as f32 * 2.0, 2.0, 0.0, 1.0]).collect();
        w.set_lamps(&lamps);
        w.step(DT, at(0.0, 0.1, 0.0));
        let near: Vec<f32> = w.fx().lamps.iter().map(|l| l[0]).collect();
        assert_eq!(near, [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]);
    }
}
