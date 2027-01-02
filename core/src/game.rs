//! One frame of the game: input or automatic walk, camera, sun cascades,
//! temporal jitter, quality, and what to draw. The renderer only executes it.

use crate::daytime::{self, SkyParams};
use crate::math::{M4, V3, add, apply, dot, invert, look_at, mul, norm, orthographic, perspective_reversed, cross, scale};
use crate::planner::{Plan, Planner};
use crate::player::{Player, path};
use crate::settings::{Mode, Settings};
use crate::trial::{Cause, Governor, Hitch, Hitches, Live, Run, Sample, thermal_name};
use crate::water::{Actor, Water};
use crate::world::terrain::World;

pub const SEED: u32 = 7;
/// Height of the character until a hero is in the engine, metres.
pub const HERO_HEIGHT: f32 = 0.9;
/// Half widths of the two shadow boxes, metres.
pub const SHADOW_NEAR: f32 = 22.0;
pub const SHADOW_FAR: f32 = 240.0;
pub const SHADOW_SIZE: f32 = 2048.0;

/// Shader constants. Only `float4x4` and `float4`, so the layout is the same in
/// Rust, C and MSL.
#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct Uniforms {
    /// Jittered: what is rasterised.
    pub view_projection: M4,
    /// Without jitter, this frame and the previous one, for motion vectors.
    pub current: M4,
    pub previous: M4,
    pub inverse: M4,
    pub shadow_near: M4,
    pub shadow_far: M4,
    /// xyz, time in seconds.
    pub eye: [f32; 4],
    /// xyz of the previous frame, previous time.
    pub previous_eye: [f32; 4],
    /// Direction to the sun, exposure.
    pub sun: [f32; 4],
    /// Jitter in pixels, render size.
    pub screen: [f32; 4],
    /// Player position, wind strength.
    pub player: [f32; 4],
    /// Mip bias of the material textures; the rest is unused.
    pub detail: [f32; 4],
    /// Point on the walker to cut the view open to, and how far it is (0 to 1).
    pub cut: [f32; 4],
    /// The room opened around the walker (`Player::room_cut`).
    pub room: [[f32; 4]; 4],
    /// The moment of the day (`daytime`): direct light as a ratio to the dusk;
    /// ambient ratio; colour of the disc.
    pub tint_sun: [f32; 4],
    pub tint_sky: [f32; 4],
    pub disc: [f32; 4],
    /// Moving casters (docs/tech/ombres-mobiles.md): tight box on the hero,
    /// wider one for inhabitants and animals.
    pub shadow_hero: M4,
    pub shadow_crowd: M4,
    /// Level of the water over the eye, 1 when it is under, 1 while the walker
    /// swims (shows the dive buttons).
    pub sea: [f32; 4],
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Input {
    pub dt: f32,
    pub stick: [f32; 2],
    /// Yaw and pitch change, radians.
    pub look: [f32; 2],
    /// Native size of the target.
    pub width: u32,
    pub height: u32,
    pub thermal: u32,
    pub touched: u32,
    pub temporal_supported: u32,
    pub spatial_supported: u32,
    /// The jump finger is down.
    pub jump: u32,
    /// The dive buttons: -1 down, 1 up.
    pub dive: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RunKind {
    Trial,
    Modes,
    Tiers,
}

pub struct Settled {
    pub uniforms: Uniforms,
    pub mode: Mode,
    pub tier: u32,
    pub render_width: u32,
    pub render_height: u32,
    pub msaa: u32,
    pub fps: u32,
    pub update_far_shadow: bool,
    pub update_near_shadow: bool,
    pub reset_history: bool,
    pub level: u32,
    pub sky_slot: u32,
    /// How far the fade from the shown sky to the next is.
    pub sky_phase: f32,
    /// Shown, next, and the one to bake.
    pub sky: [SkyParams; 3],
}

pub struct Game {
    pub world: World,
    pub settings: Settings,
    pub errors: Vec<String>,
    pub player: Player,
    pub water: Water,
    pub planner: Planner,
    pub plan: Plan,
    pub live: Live,
    pub hitches: Hitches,
    governor: Governor,
    /// Cadence forced from the panel (30 or 60), 0 for automatic.
    forced: u32,
    /// Cadence of the last frame and why.
    fps: u32,
    why: &'static str,
    /// When heat slowed the running measurement, seconds into it, and why.
    slowed_at: Option<(f32, &'static str)>,
    /// Cadence held through a comparison, set on its first frame.
    held: Option<u32>,
    /// Game time when the last run ended: heat builds up from run to run.
    last_run_end: Option<f32>,
    rest_before_run: Option<f32>,
    run: Option<(RunKind, Run)>,
    pub report: String,
    pub csv: String,
    time: f32,
    idle: f32,
    frame: u64,
    jitter_index: u32,
    previous: Option<(M4, V3, f32)>,
    shadow_far: M4,
    /// Where the near cascade is centred (light space), and what each cascade
    /// held when it was last drawn.
    near_centre: Option<V3>,
    /// The light the shadow maps were placed for.
    light: V3,
    near_key: u64,
    far_key: u64,
    last_slice: usize,
    reset: bool,
}

/// Radical inverse: the Halton sequence of the temporal jitter.
fn halton(mut i: u32, base: u32) -> f32 {
    let (mut f, mut out) = (1.0, 0.0);
    while i > 0 {
        f /= base as f32;
        out += f * (i % base) as f32;
        i /= base;
    }
    out
}

/// Direction to the sun at the dusk (`daytime` moves it through the day).
pub fn sun() -> V3 {
    norm(daytime::DUSK_SUN)
}

/// Sun matrix for a box centred near `focus`, moved by whole texels so that
/// shadow edges do not crawl when walking.
fn cascade(sun: V3, focus: V3, half: f32) -> M4 {
    around(sun, light_space(sun, focus, 2.0 * half / SHADOW_SIZE), half)
}

fn light_axes(sun: V3) -> [V3; 3] {
    let side = norm(cross(scale(sun, -1.0), [0.0, 1.0, 0.0]));
    [side, cross(side, scale(sun, -1.0)), sun]
}

/// `focus` along the axes of the light, on the texel grid across it.
fn light_space(sun: V3, focus: V3, texel: f32) -> V3 {
    let [side, up, sun] = light_axes(sun);
    let snap = |v: f32| (v / texel).floor() * texel;
    [snap(dot(focus, side)), snap(dot(focus, up)), dot(focus, sun)]
}

fn world_of(sun: V3, at: V3) -> V3 {
    let [side, up, sun] = light_axes(sun);
    add(add(scale(side, at[0]), scale(up, at[1])), scale(sun, at[2]))
}

fn around(sun: V3, at: V3, half: f32) -> M4 {
    let centre = world_of(sun, at);
    mul(&orthographic(half, 1.0, 900.0), &look_at(add(centre, scale(sun, 400.0)), centre))
}

/// Half widths of the boxes of the moving casters, across the light: a body and
/// its whole shadow fall on the same point of that plane, however low the sun.
const HERO_BOX: f32 = 1.2;
const CROWD_BOX: f32 = 15.0;

/// Light matrix of a moving caster map of `size` texels, on the texel grid.
fn mobile_box(light: V3, focus: V3, half: f32, size: f32) -> M4 {
    let centre = world_of(light, light_space(light, focus, 2.0 * half / size));
    mul(&orthographic(half, 1.0, 180.0), &look_at(add(centre, scale(light, 60.0)), centre))
}

/// The near map is wider than what it shows, at the same texel size (2560 for
/// 2048): it stays put until the focus has used up this margin.
const NEAR_WIDER: f32 = 1.25;
const NEAR_MARGIN: f32 = 4.5;

fn supported(mode: Mode, temporal: bool, spatial: bool) -> Mode {
    match mode {
        Mode::Temporal if !temporal => Mode::Msaa,
        Mode::Spatial if !spatial => Mode::Msaa,
        _ => mode,
    }
}

fn render_size(output: u32, scale: f32) -> u32 {
    (((output as f32 * scale) as u32) & !1).max(64)
}

/// What the first frame will ask of the renderer, known from the settings
/// alone so the targets can be made while the world loads:
/// mode, render width, render height, MSAA samples.
pub fn first_targets(settings_text: &str, width: u32, height: u32, temporal: bool, spatial: bool) -> [u32; 4] {
    let s = Settings::parse(settings_text).0;
    let mode = supported(s.mode, temporal, spatial);
    [mode as u32, render_size(width, s.render_scale), render_size(height, s.render_scale), s.msaa_samples]
}

impl Game {
    pub fn new(settings_text: &str) -> Self {
        let (settings, errors) = Settings::parse(settings_text);
        let world = World { seed: SEED };
        Self {
            world,
            settings,
            errors,
            player: Player::new(&world),
            water: Water::new(crate::pompli::HEIGHT),
            planner: Planner::new(),
            plan: Plan::default(),
            live: Live::default(),
            hitches: Hitches::default(),
            governor: Governor::default(),
            forced: 0,
            fps: 60,
            why: "auto",
            slowed_at: None,
            held: None,
            last_run_end: None,
            rest_before_run: None,
            run: None,
            report: String::new(),
            csv: String::new(),
            time: 0.0,
            idle: 0.0,
            frame: 0,
            jitter_index: 0,
            previous: None,
            shadow_far: [0.0; 16],
            near_centre: None,
            light: sun(),
            near_key: 0,
            far_key: 0,
            last_slice: 0,
            reset: true,
        }
    }

    /// Direction of the light that casts the shadows in the last frame.
    pub fn light(&self) -> V3 {
        self.light
    }

    pub fn running(&self) -> Option<RunKind> {
        self.run.as_ref().map(|(k, _)| *k)
    }

    pub fn start(&mut self, kind: RunKind) {
        let run = match kind {
            RunKind::Trial => Run::trial().at(self.wanted_fps()),
            RunKind::Modes => Run::comparison(&["tempor.", "MSAA", "spatial"]),
            RunKind::Tiers => Run::comparison(&["sobre", "moyen", "riche"]),
        };
        self.run = Some((kind, run));
        self.slowed_at = None;
        self.held = None;
        self.rest_before_run = self.last_run_end.map(|end| (self.time - end) as f32);
        self.report.clear();
        self.csv.clear();
        self.reset = true;
        self.last_slice = 0;
    }

    /// Buttons of the panel: 0 next display mode, 1 next triangle tier.
    pub fn cycle(&mut self, what: u32) {
        match what {
            0 => self.settings.mode = Mode::from_index((self.settings.mode as u32 + 1) % 3),
            2 => self.settings.lean_village = !self.settings.lean_village,
            3 => self.forced = match self.forced { 0 => 30, 30 => 60, _ => 0 },
            _ => self.settings.tier = (self.settings.tier + 1) % 3,
        }
        self.reset = true;
    }

    pub fn describe(&self) -> String {
        format!(
            "{} · {} i/s ({}) · palier {} · village {} · 3D {:.0} %",
            self.settings.mode.label(),
            self.fps,
            self.why,
            ["sobre", "moyen", "riche"][self.settings.tier.min(2) as usize],
            if self.settings.lean_village { "lean" } else { "full" },
            self.settings.render_scale * 100.0
        )
    }

    /// Report filled with made-up frames, to check its layout on a screenshot.
    pub fn demo_report(&mut self) {
        let mut run = Run::trial();
        while !run.done() {
            run.push(Sample { frame_ms: 1000.0 / 60.0, gpu_ms: 8.9, cpu_ms: 2.1, thermal: 0, triangles: 1_000_000 });
        }
        self.report = run.report("EXEMPLE (chiffres fictifs, mise en page seulement)");
    }

    fn wanted_fps(&self) -> u32 {
        if self.forced != 0 { self.forced } else { self.settings.fps }
    }

    pub fn stop(&mut self) {
        // A cancelled run heats the phone as much as a finished one.
        if self.run.take().is_some() {
            self.last_run_end = Some(self.time);
        }
        self.reset = true;
    }

    /// Teleports, for tests and the launch image.
    pub fn place(&mut self, x: f32, z: f32, yaw: f32, pitch: f32) {
        self.player.place(&self.world, x, z, yaw, pitch);
        self.planner.reload();
        self.reset = true;
    }

    /// The scanned kits of the app; the game draws them from then on.
    pub fn set_kits(&mut self, kits: &[crate::world::nature::Kit]) {
        self.planner.set_kits(kits);
        self.reset = true;
    }

    /// Scanned or procedural nature, to compare them on the device.
    pub fn set_nature(&mut self, on: bool) {
        self.planner.set_nature(on);
        self.reset = true;
    }

    pub fn green_vertices(&self) -> u32 {
        self.plan.green_vertices
    }

    /// The last frame never reached the screen (no drawable, encoding or GPU
    /// error): what it should have drawn in the shadow maps is not there.
    pub fn forget_shadows(&mut self) {
        (self.near_key, self.far_key) = (0, 0);
    }

    /// How far into the night the hour is, for the music (`daytime::nightness`).
    pub fn night(&self) -> f32 {
        daytime::nightness(daytime::hour(self.settings.start_hour, self.settings.day_minutes, self.time))
    }

    /// Eye of the last frame.
    pub fn last_eye(&self) -> Option<V3> {
        self.previous.map(|p| p.1)
    }

    pub fn frame(&mut self, input: &Input) -> Settled {
        let dt = input.dt.clamp(0.0, 0.1);
        self.time += dt;
        self.frame += 1;
        let heat = if self.settings.adaptive { self.governor.update(input.thermal, dt, self.fps > 30) } else { None };

        let mut mode = self.settings.mode;
        let mut tier = self.settings.tier;
        if let Some((kind, run)) = &self.run {
            let (slice, t) = run.position();
            let variant = run.variant(slice);
            let walk = if *kind == RunKind::Trial { run.elapsed() } else { t };
            let (p, yaw, pitch) = path(walk);
            self.player.place(&self.world, p[0], p[1], yaw, pitch);
            match kind {
                RunKind::Modes => mode = Mode::from_index(variant as u32),
                RunKind::Tiers => tier = variant as u32,
                RunKind::Trial => {}
            }
            if slice != self.last_slice && *kind != RunKind::Trial {
                self.reset = true;
                self.last_slice = slice;
            }
            self.idle = 0.0;
        } else {
            self.player.jump(input.jump != 0);
            self.player.dive(input.dive);
            self.player.step(&self.world, dt, input.stick, input.look, self.settings.move_speed);
            self.idle = if input.touched != 0 { 0.0 } else { self.idle + dt };
        }
        self.water.step(dt, Actor { at: self.player.feet(), yaw: self.player.yaw, speed: self.player.speed(), water: crate::swim::level(self.player.x, self.player.z) });
        mode = supported(mode, input.temporal_supported != 0, input.spatial_supported != 0);
        let render = self.settings.render_scale;
        let (w, h) = (render_size(input.width, render), render_size(input.height, render));

        let jitter = if mode == Mode::Temporal {
            let phases = ((8.0 / (render * render)).ceil() as u32).max(8);
            self.jitter_index = self.jitter_index % phases + 1;
            [halton(self.jitter_index, 2) - 0.5, halton(self.jitter_index, 3) - 0.5]
        } else {
            [0.0, 0.0]
        };

        let view = self.player.view(&self.world);
        let aspect = input.width as f32 / input.height.max(1) as f32;
        // The lens opens a little with the sprint.
        let fov = (self.settings.fov_degrees + 4.0 * self.player.rush()).to_radians();
        // Very wide screens keep the same vertical field; narrow ones (iPad)
        // see a little more height rather than less width.
        let fov = if aspect < 1.7 { 2.0 * ((fov * 0.5).tan() * (1.7 / aspect).sqrt()).atan() } else { fov };
        let projection = perspective_reversed(fov, aspect, 0.15, 6000.0);
        let current = mul(&projection, &look_at(view.eye, view.target));
        let mut jittered = projection;
        // Third column: offsets proportional to -w, hence the signs.
        jittered[8] -= 2.0 * jitter[0] / w as f32;
        jittered[9] += 2.0 * jitter[1] / h as f32;
        let view_projection = mul(&jittered, &look_at(view.eye, view.target));

        let forward = norm([view.target[0] - view.eye[0], 0.0, view.target[2] - view.eye[2]]);
        let near_focus = add(view.eye, scale(forward, SHADOW_NEAR * 0.7));
        // Centred on the eye: turning does not move the far shadows.
        let far_focus = view.eye;
        // The hour of the day, by whole game minutes.
        let hour = daytime::step(daytime::hour(self.settings.start_hour, self.settings.day_minutes, self.time));
        let moment = daytime::moment(hour);
        let light = daytime::light_at(hour);
        // A new direction of light has new axes: the near box is placed again.
        if light != self.light {
            self.light = light;
            self.near_centre = None;
        }
        // Near cascade: moved only when the margin is used up.
        let focus = light_space(light, near_focus, 2.0 * SHADOW_NEAR / SHADOW_SIZE);
        let centre = match self.near_centre {
            Some(c) if !self.reset && (0..3).all(|k| (focus[k] - c[k]).abs() <= NEAR_MARGIN) => c,
            _ => focus,
        };
        self.near_centre = Some(centre);
        let shadow_near = around(light, centre, SHADOW_NEAR * NEAR_WIDER);
        let offset = apply(&shadow_near, world_of(light, focus));
        let shadow_shown = cascade(light, near_focus, SHADOW_NEAR);
        let update_far = self.reset || self.frame.is_multiple_of(6);
        if update_far {
            self.shadow_far = cascade(light, far_focus, SHADOW_FAR);
        }

        let reset = std::mem::take(&mut self.reset);
        let (previous, previous_eye, previous_time) = match self.previous {
            Some(p) if !reset => p,
            _ => (current, view.eye, self.time),
        };
        self.previous = Some((current, view.eye, self.time));

        self.plan.hero = [self.player.x, self.player.z];
        self.plan.village.focus = Some(self.player.focus());
        self.plan.village.step = if reset { 1.0 } else { dt / 0.35 };
        self.planner.lean = self.settings.lean_village;
        self.planner.wind = self.settings.wind;
        self.plan.village.cut = self.player.cut().map_or([0.0; 4], |(p, open)| [p[0], p[1], p[2], open]);
        self.plan.village.opened = self.player.room_cut();
        self.planner.plan(
            &self.world,
            &mut self.plan,
            tier,
            view.eye,
            &current,
            &shadow_near,
            &self.shadow_far,
            &shadow_shown,
            update_far,
        );
        // A cascade is drawn again only when what it would hold has changed.
        let near_key = self.plan.shadow_key(&shadow_near, false);
        let update_near = reset || near_key != self.near_key;
        self.near_key = near_key;
        let mut draw_far = false;
        if update_far {
            let key = self.plan.shadow_key(&self.shadow_far, true);
            draw_far = reset || key != self.far_key;
            self.far_key = key;
        }

        let idle = self.run.is_none() && self.idle > self.settings.idle_after_s;
        let wanted = self.wanted_fps();
        let (fps, why) = match heat {
            _ if idle => (self.settings.idle_fps.min(wanted), "à l'arrêt"),
            _ if self.forced != 0 => (wanted, "forcée au toucher"),
            Some(Cause::Serious) => (wanted.min(30), "auto : chaleur élevée"),
            Some(Cause::Stutter) => (wanted.min(30), "auto : chaleur modérée et saccades"),
            None => (wanted, "auto"),
        };
        // A comparison keeps the cadence of its first frame: the stutter rule
        // would change it halfway. Real heat (serious) still lowers it.
        let comparing = self.run.as_ref().is_some_and(|(k, _)| *k != RunKind::Trial);
        let (fps, why) = match self.held {
            Some(held) if comparing && heat != Some(Cause::Serious) => (held, "cadence tenue pour la comparaison"),
            _ => (fps, why),
        };
        if comparing && self.held.is_none() {
            self.held = Some(fps);
            if let Some((_, run)) = &mut self.run {
                run.hold(fps);
            }
        }
        (self.fps, self.why) = (fps, why);
        if let Some((_, run)) = &self.run
            && self.slowed_at.is_none()
            && fps < wanted
        {
            self.slowed_at = Some((run.elapsed(), why));
        }
        let (sky_slot, sky_phase, sky) = daytime::skies(hour);
        let tint = |c: V3, w: f32| [c[0], c[1], c[2], w];
        Settled {
            uniforms: Uniforms {
                view_projection,
                current,
                previous,
                inverse: invert(&current),
                shadow_near,
                shadow_far: self.shadow_far,
                eye: [view.eye[0], view.eye[1], view.eye[2], self.time],
                previous_eye: [previous_eye[0], previous_eye[1], previous_eye[2], previous_time],
                sun: [light[0], light[1], light[2], self.settings.exposure * moment.exposure],
                screen: [jitter[0] * self.settings.jitter_sign_x, jitter[1] * self.settings.jitter_sign_y, w as f32, h as f32],
                player: [self.player.x, view.target[1], self.player.z, self.settings.wind],
                // With temporal accumulation the textures can be read finer
                // than the render size; without it that would shimmer.
                detail: [if mode == Mode::Temporal { (render.log2() - 0.5).max(-1.3) } else { 0.0 }, offset[0], offset[1], f32::from(u8::from(self.planner.nature()))],
                cut: self.player.cut().map_or([0.0; 4], |(p, open)| [p[0], p[1], p[2], open]),
                room: self.player.room_cut(),
                sea: {
                    let sea = self.player.sea();
                    [sea.unwrap_or(0.0), f32::from(u8::from(sea.is_some())), f32::from(u8::from(self.player.swimming())), 0.0]
                },
                tint_sun: tint(moment.direct, 0.0),
                tint_sky: tint(moment.ambient, 0.0),
                disc: tint(moment.disc, 0.0),
                shadow_hero: mobile_box(light, [self.player.x, self.player.foot_height() + 0.5, self.player.z], HERO_BOX, 512.0),
                shadow_crowd: mobile_box(
                    light,
                    [view.eye[0] + forward[0] * 12.0, self.player.foot_height(), view.eye[2] + forward[2] * 12.0],
                    CROWD_BOX,
                    1024.0,
                ),
            },
            mode,
            tier,
            render_width: w,
            render_height: h,
            msaa: self.settings.msaa_samples,
            fps,
            update_far_shadow: draw_far,
            update_near_shadow: update_near,
            reset_history: reset,
            level: u32::from(heat.is_some()),
            sky_slot,
            sky_phase,
            sky,
        }
    }

    /// Records a presented frame. Returns true when a run has just ended and
    /// `report` and `csv` are ready.
    pub fn sample(&mut self, s: Sample, hitch: Hitch) -> bool {
        self.live.push(s);
        self.hitches.push(hitch);
        let Some((kind, run)) = &mut self.run else { return false };
        run.push(s);
        if !run.done() {
            return false;
        }
        let title = match kind {
            RunKind::Trial => format!(
                "Essai 10 min : {}  ({}, {} i/s visés, palier {}, 3D {:.0} %)",
                run.verdict().label(),
                self.settings.mode.label(),
                if self.forced != 0 { self.forced } else { self.settings.fps },
                ["sobre", "moyen", "riche"][self.settings.tier.min(2) as usize],
                self.settings.render_scale * 100.0
            ),
            RunKind::Modes => "Comparaison des modes (30 s chacun)".to_string(),
            RunKind::Tiers => "Comparaison des paliers (30 s chacun)".to_string(),
        };
        let mut title = title;
        if let Some((at, why)) = self.slowed_at {
            title += &format!("\n30 i/s à partir de {at:.0} s ({why})");
        }
        if *kind != RunKind::Trial {
            // The cadence changed if it left the held one after the first frame.
            let changed = self.slowed_at.is_some_and(|(at, _)| at > 0.0);
            title += &comparability(run.heat.unwrap_or_default(), self.held, changed, self.rest_before_run);
        }
        self.report = run.report(&title);
        self.csv = run.csv();
        self.stop();
        true
    }

    /// Live state of the run, one line.
    pub fn progress(&self) -> String {
        match &self.run {
            Some((_, run)) => {
                let slice = run.variant(run.position().0);
                format!(
                    "mesure {} ({:.0} / {:.0} s) : ne pas toucher",
                    run.labels.get(slice).map_or("", |s| s.trim()),
                    run.elapsed(),
                    run.duration()
                )
            }
            None => String::new(),
        }
    }
}

/// Lines of a comparison report saying whether its rows, and two captures, can
/// be set side by side.
fn comparability((start, max): (u32, u32), held: Option<u32>, changed: bool, rest: Option<f32>) -> String {
    let mut out = String::new();
    if changed {
        out += "\nNON COMPARABLE : cadence abaissée pendant l'essai (chaleur élevée)";
    } else if max > start {
        out += "\nPRUDENCE : la chaleur a monté pendant l'essai (l'ordre aller-retour compense en partie)";
    } else {
        out += "\nlignes comparables : cadence et état thermique inchangés";
    }
    out += &format!("\nchaleur {} → {}", thermal_name(start), thermal_name(max));
    match rest {
        Some(s) => out += &format!(" · {s:.0} s de jeu après l'essai précédent"),
        None => out += " · premier essai de la séance",
    }
    if held == Some(30) {
        out += "\n30 i/s tenus : i/s et >20 % ne départagent rien";
    }
    if start > 0 {
        out += "\npour comparer à une autre capture : partir téléphone froid (nominal)";
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_body_and_its_shadow_share_their_place_in_a_moving_box() {
        let feet = [13.0, 2.0, -7.0];
        let s = sun();
        let m = mobile_box(s, feet, HERO_BOX, 512.0);
        let head = [feet[0], feet[1] + 0.9, feet[2]];
        // Where the head's shadow lands on flat ground.
        let tip: V3 = std::array::from_fn(|k| head[k] - s[k] * 0.9 / s[1]);
        let (a, b) = (apply(&m, head), apply(&m, tip));
        assert!((a[0] - b[0]).abs() < 1e-3 && (a[1] - b[1]).abs() < 1e-3);
        assert!(a[0].abs() < 0.9 && a[1].abs() < 0.9);
        assert!(a[2] > 0.0 && a[2] < b[2] && b[2] < 1.0);
    }

    #[test]
    fn a_moving_sun_draws_each_shadow_map_at_most_once_a_second() {
        let mut g = Game::new("");
        assert!(g.settings.day_minutes > 0.0, "the day goes by");
        let input = Input { dt: 1.0 / 60.0, width: 844, height: 390, ..Default::default() };
        // The first two seconds: first draw, everything settles.
        (0..121).for_each(|_| {
            g.frame(&input);
        });
        let mut total = (0, 0);
        for second in 0..10 {
            let (near, far) = (0..60).fold((0, 0), |n, _| {
                let s = g.frame(&input);
                (n.0 + u32::from(s.update_near_shadow), n.1 + u32::from(s.update_far_shadow))
            });
            assert!(near <= 1 && far <= 1, "second {second}: {near} near, {far} far");
            total = (total.0 + near, total.1 + far);
        }
        assert!(total.0 > 0 && total.1 > 0, "the shadows follow the sun: {total:?}");
    }

    #[test]
    fn shadows_are_drawn_again_only_when_something_moved() {
        let mut g = Game::new("");
        // The clock stopped: nothing moves, not even the sun.
        g.settings.day_minutes = 0.0;
        let mut input = Input { dt: 1.0 / 60.0, width: 844, height: 390, ..Default::default() };
        let run = |g: &mut Game, input: &Input, frames: usize| {
            (0..frames).fold((0, 0), |n, _| {
                let s = g.frame(input);
                (n.0 + u32::from(s.update_near_shadow), n.1 + u32::from(s.update_far_shadow))
            })
        };
        assert!(run(&mut g, &input, 1).0 == 1, "the first frame draws");
        run(&mut g, &input, 120);
        assert_eq!(run(&mut g, &input, 120), (0, 0), "standing still draws nothing");
        g.forget_shadows();
        let again = run(&mut g, &input, 6);
        assert_eq!(again, (1, 1), "a dropped frame is drawn again, once");
        input.stick = [0.0, 1.0];
        let (near, _) = run(&mut g, &input, 240);
        println!("near cascade drawn {near} frames out of 240 while walking");
        assert!(near > 0 && near < 120, "{near}");
    }
    use crate::math::apply;

    /// The app shows the dive buttons while `sea[2]` is over 0.5.
    #[test]
    fn the_dive_buttons_show_while_he_floats_at_rest() {
        let mut g = Game::new("");
        let input = Input { dt: 1.0 / 60.0, width: 844, height: 390, ..Default::default() };
        let (x, z) = crate::world::terrain::LAKE;
        g.place(x, z, 0.0, 0.0);
        let sea = (0..120).map(|_| g.frame(&input).uniforms.sea).last().unwrap();
        assert!(g.player.swimming() && sea[2] > 0.5, "afloat, at rest: {sea:?}");
        g.place(0.0, 0.0, 0.0, 0.0);
        let sea = g.frame(&input).uniforms.sea;
        assert!(!g.player.swimming() && sea[2] <= 0.5, "on dry land: {sea:?}");
    }

    fn input() -> Input {
        Input { dt: 1.0 / 60.0, width: 2532, height: 1170, temporal_supported: 1, spatial_supported: 1, ..Default::default() }
    }

    #[test]
    fn jitter_moves_the_image_by_the_announced_pixels() {
        let mut g = Game::new("");
        for _ in 0..5 {
            let f = g.frame(&input());
            let u = f.uniforms;
            let p = [1.0, f64::from(u.player[1]) as f32, -20.0];
            let (a, b) = (apply(&u.current, p), apply(&u.view_projection, p));
            // Texture coordinates grow to the right and downwards.
            let dx = (b[0] / b[3] - a[0] / a[3]) * 0.5 * u.screen[2];
            let dy = -(b[1] / b[3] - a[1] / a[3]) * 0.5 * u.screen[3];
            assert!((dx - u.screen[0]).abs() < 0.01 && (dy - u.screen[1]).abs() < 0.01, "{dx} {dy} {:?}", u.screen);
            assert_eq!((f.render_width, f.render_height), (1696, 782));
        }
    }

    #[test]
    fn first_targets_match_the_first_frame() {
        for text in ["", "mode = spatial\nrender_scale = 0.5", "mode = msaa\nrender_scale = 1\nmsaa_samples = 2"] {
            for supported in [0, 1] {
                let mut game = Game::new(text);
                let input = Input { dt: 1.0 / 60.0, width: 2532, height: 1170, temporal_supported: supported, spatial_supported: supported, ..Default::default() };
                let f = game.frame(&input);
                let want = first_targets(text, 2532, 1170, supported != 0, supported != 0);
                assert_eq!(want, [f.mode as u32, f.render_width, f.render_height, f.msaa]);
            }
        }
    }

    #[test]
    fn unsupported_modes_fall_back_to_msaa() {
        let mut g = Game::new("mode = temporal");
        let mut i = input();
        i.temporal_supported = 0;
        let f = g.frame(&i);
        assert_eq!(f.mode, Mode::Msaa);
        assert_eq!(f.uniforms.screen[0], 0.0);
    }

    #[test]
    fn heat_keeps_the_content_and_lowers_resolution_and_rate() {
        let mut g = Game::new("triangles = 1.5\nidle_after_s = 5");
        let cool = g.frame(&input());
        let mut hot = input();
        hot.thermal = 3;
        let f = g.frame(&hot);
        assert_eq!((cool.tier, f.tier, cool.fps, f.fps), (2, 2, 60, 30));
        assert_eq!((f.render_width, f.render_height), (cool.render_width, cool.render_height));
        // Forced from the panel: 30, then 60 whatever the heat, then automatic.
        for (wanted, thermal) in [(30, 0), (60, 3), (30, 3)] {
            g.cycle(3);
            hot.thermal = thermal;
            assert_eq!(g.frame(&hot).fps, wanted);
        }
        let mut g = Game::new("idle_after_s = 5");
        let mut slow = input();
        slow.dt = 0.1;
        for _ in 0..60 {
            g.frame(&slow);
        }
        assert_eq!(g.frame(&slow).fps, 30);
        slow.touched = 1;
        assert_eq!(g.frame(&slow).fps, 60);
    }

    #[test]
    fn the_mode_comparison_runs_each_mode_and_reports() {
        let mut g = Game::new("");
        g.start(RunKind::Modes);
        let mut modes = Vec::new();
        let mut i = input();
        i.dt = 0.1;
        loop {
            let f = g.frame(&i);
            if modes.last() != Some(&f.mode) {
                modes.push(f.mode);
            }
            let s = Sample { frame_ms: 100.0, gpu_ms: 5.0, cpu_ms: 1.0, thermal: 0, triangles: 1 };
            if g.sample(s, Hitch::default()) {
                break;
            }
        }
        // Forth then back, the middle variant running twice in a row.
        assert_eq!(modes, [Mode::Temporal, Mode::Msaa, Mode::Spatial, Mode::Msaa, Mode::Temporal]);
        assert_eq!(g.report.lines().count(), 7);
        assert!(g.report.contains("lignes comparables"));
        assert!(g.running().is_none());
    }

    #[test]
    fn normal_play_gets_its_cadence_back_after_a_run() {
        let mut i = input();
        i.dt = 0.1;
        i.thermal = 1;
        // A finger down: the idle rate is not what is tested.
        i.touched = 1;
        let slow = Sample { frame_ms: 100.0, gpu_ms: 5.0, cpu_ms: 1.0, thermal: 1, triangles: 1 };
        // Finished, then cancelled half way (as when the app is left).
        for finish in [true, false] {
            let mut g = Game::new("");
            g.start(RunKind::Modes);
            for n in 0.. {
                assert_eq!(g.frame(&i).fps, 60);
                if g.sample(slow, Hitch::default()) || (!finish && n == 300) {
                    break;
                }
            }
            if !finish {
                g.stop();
            }
            // Outside a run nothing is held: serious heat then nominal.
            i.thermal = 2;
            assert_eq!(g.frame(&i).fps, 30);
            i.thermal = 0;
            for _ in 0..700 {
                g.frame(&i);
            }
            assert_eq!(g.frame(&i).fps, 60);
            i.thermal = 1;
            // The next run knows the phone was not at rest before it.
            g.start(RunKind::Tiers);
            assert!(g.rest_before_run.is_some());
        }
    }

    #[test]
    fn a_comparison_holds_its_cadence_unless_the_heat_is_serious() {
        let mut g = Game::new("");
        g.start(RunKind::Tiers);
        let mut i = input();
        i.dt = 0.1;
        i.thermal = 1;
        let s = |thermal| Sample { frame_ms: 100.0, gpu_ms: 5.0, cpu_ms: 1.0, thermal, triangles: 1 };
        // Every frame is slow: the stutter rule trips, the run stays at 60.
        for _ in 0..300 {
            assert_eq!(g.frame(&i).fps, 60);
            g.sample(s(1), Hitch::default());
        }
        i.thermal = 2;
        assert_eq!(g.frame(&i).fps, 30);
        while !g.sample(s(2), Hitch::default()) {
            g.frame(&i);
        }
        assert!(g.report.contains("NON COMPARABLE"), "{}", g.report);
    }
}
