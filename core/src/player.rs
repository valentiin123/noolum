//! The point the camera follows, moved by the fingers or by the trial path.

use crate::math::{V3, add, scale};
use crate::world::noise::{lerp, smoothstep};
use crate::swim::{self, DRAUGHT};
use crate::village;
use crate::world::solids;
use crate::world::terrain::World;

/// The one zoom setting of the walking camera (1 is 0.23.0).
const CAMERA_DISTANCE: f32 = 0.87;
/// Sprint: share of the running speed, and how fast it builds beyond it, m/s².
pub const SPRINT: f32 = 1.6;
const SPRINT_PICKUP: f32 = 6.0;
/// Run-up speed a wall must stop to count as a knock, m/s.
const BUMP: f32 = 3.0;
/// Speed (m/s) of the slide out of a slot.
const SLIDE: f32 = 4.0;
const RADIANS: f32 = std::f32::consts::PI / 180.0;
/// Simulation step: longer frames are cut into these.
const TICK: f32 = 1.0 / 60.0;
/// Jump 1.1 m in 0.32 s (`docs/design/camera-mouvement.md` §3).
const GRAVITY: f32 = 21.5;
const JUMP: f32 = 6.9;
const COYOTE: f32 = 0.12;
const BUFFER: f32 = 0.15;
/// Shortest distance of the eye from the head, in the street, in a room, under
/// an upper floor, and against furniture: what is nearer is cut out of the
/// picture instead. Set by the robot against the camera of `main`.
const MIN_ARM: f32 = 1.02;
const MIN_ARM_IN: f32 = 0.81;
const MIN_ARM_UP: f32 = 0.22;
const MIN_ARM_TIGHT: f32 = 0.55;
/// Room behind (m) under which furniture counts as against the back.
const TIGHT_SWEEP: f32 = 0.17;
/// Room kept under a ceiling.
const CEILING_MARGIN: f32 = 0.6;
/// The view is cut open when something comes this close to the sight line.
const SEEN_NEAR: f32 = 0.17;
/// Outdoors the body is watched too: a second sight line from this far under
/// the head (0.3 m above the feet), opened only when something really crosses
/// it, since the ground runs close by.
const LOW_DROP: f32 = 0.45;
const LOW_NEAR: f32 = 0.05;
/// Height of the chest above the feet: where the view is cut to.
const CHEST: f32 = 0.6;
/// Room about a trunk for its crown, and about a rock, within which a sight
/// line opens the view. Opening over nothing changes no pixel.
const CROWN: f32 = 1.6;
const ROCK_ROOM: f32 = 0.45;
/// Open country: shares of the arm, from the chest, where the land is tried
/// against the sight line, and the room kept over it.
const RIDGE: [f32; 3] = [0.25, 0.5, 0.75];
const RIDGE_ROOM: f32 = 0.15;
/// Steepest look down of a camera the ground has pushed up.
const STEEPEST: f32 = 80.0 * RADIANS;
/// Seconds to open the view, to hold it once clear, and to close it again.
const CUT_IN: f32 = 0.15;
const SEEN_WIDE: f32 = 0.25;
const CUT_HOLD: f32 = 0.25;
const CUT_OUT: f32 = 0.35;
/// How far ahead (s) the motion is followed to open the view before it is
/// blocked: up to a little more than the time to open.
const AHEAD: [f32; 4] = [0.05, 0.1, 0.15, 0.2];
/// Fastest the arm lengthens and shortens, and the eye moves around the head, m/s.
const ARM_SPEED: f32 = 9.0;
const SHORTEN: f32 = 15.0;
const EYE_SPEED: f32 = 21.0;
/// How fast the eye climbs towards ground it is about to be over (m/s), and
/// how far ahead it looks for it: enough for a 1.2 m terrace.
const CLIMB: f32 = 4.0;
const CLIMB_AHEAD: [f32; 6] = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3];
/// Indoors the eye looks down this much more, over the walls and under no
/// ceiling: what is in the way is cut out (`room_cut`).
const ROOM_DIVE: f32 = 30.0 * RADIANS;
/// Share of indoors from which walls no longer hold the camera.
const ROOM_FREE: f32 = 0.5;

#[derive(Clone, Copy, Debug)]
pub struct Player {
    pub x: f32,
    pub z: f32,
    pub yaw: f32,
    pub pitch: f32,
    velocity: [f32; 2],
    /// Height of the feet, and its speed when in the air.
    height: f32,
    rise: f32,
    grounded: bool,
    coyote: f32,
    buffer: f32,
    held: bool,
    pressed: bool,
    /// Heading the stick is read in: kept while the camera turns by itself.
    heading: f32,
    since_look: f32,
    sprint: bool,
    /// Ran into a wall since `take_bump`.
    bumped: bool,
    camera: Camera,
    /// Where the walker is sliding to, out of a slot they jumped into.
    way_out: Option<(f32, f32)>,
    swimming: bool,
    /// Fallen in: the spring takes the dive back up.
    plunge: bool,
    /// The dive buttons: -1 down, 1 up.
    dive: f32,
}

#[derive(Clone, Copy, Debug, Default)]
struct Camera {
    /// Length of the arm, and how long there has been room to let it out.
    arm: f32,
    boom: f32,
    clear_for: f32,
    /// How much less the camera dives, under a low ceiling; how high the
    /// street has pushed the eye up.
    lid: f32,
    raise: f32,
    /// Smoothed share of indoors.
    inside: f32,
    /// Head and heading of the last step: the motion the cut looks ahead with.
    was: Option<(V3, f32)>,
    /// How far the view is cut open, 0 to 1, and the seconds it is still held.
    cut: f32,
    hold: f32,
    /// Smoothed share of the sprint, for the arm and the lens.
    rush: f32,
    /// Offset of the point looked at, ahead of the walker.
    ahead: [f32; 2],
    /// Smoothed height followed.
    anchor: f32,
    /// The room the view is opened into, and how far (0 to 1).
    room: Option<village::Block>,
    open: f32,
    /// The eye goes under the surface with the head, and how far it has (0 to 1).
    sunk: bool,
    dip: f32,
    /// Level of the water over the eye, when it is under.
    sea: Option<f32>,
    focus: V3,
    /// How far the focus sits from the head.
    reach: f32,
    eye: V3,
    /// From the head to the eye at the last step.
    offset: V3,
    dir: V3,
}

#[derive(Clone, Copy, Debug)]
pub struct View {
    pub eye: V3,
    pub target: V3,
}

pub fn forward(yaw: f32) -> [f32; 2] {
    [yaw.sin(), -yaw.cos()]
}

fn direction(yaw: f32, pitch: f32) -> V3 {
    let f = forward(yaw);
    [f[0] * pitch.cos(), pitch.sin(), f[1] * pitch.cos()]
}

/// Share of a gap closed in `dt` with half-life `half`.
fn ease(dt: f32, half: f32) -> f32 {
    1.0 - (-dt / half).exp2()
}

impl Player {
    pub fn new(world: &World) -> Self {
        // With a village, the walk starts at its way in, looking up the lane.
        let (x, z, yaw, pitch) = if village::site().is_some() {
            (village::ORIGIN.0 + 0.2, village::ORIGIN.1 + 21.0, 0.0, -0.08)
        } else {
            (0.0, 0.0, -0.06, -0.11)
        };
        let mut p = Self {
            x,
            z,
            yaw,
            pitch,
            velocity: [0.0; 2],
            height: 0.0,
            rise: 0.0,
            grounded: true,
            coyote: 0.0,
            buffer: 0.0,
            held: false,
            pressed: false,
            heading: yaw,
            since_look: 0.0,
            sprint: false,
            bumped: false,
            way_out: None,
            swimming: false,
            plunge: false,
            dive: 0.0,
            camera: Camera::default(),
        };
        p.place(world, x, z, yaw, pitch);
        p
    }

    /// World position of the feet.
    pub fn feet(&self) -> V3 {
        [self.x, self.height, self.z]
    }

    /// Height of the feet.
    pub fn foot_height(&self) -> f32 {
        self.height
    }

    /// In a jump or a fall.
    /// What holds up the walker here, or would: a floor upstairs, a step, the
    /// ground under a jump.
    pub fn floor_below(&self, world: &World) -> f32 {
        support(world, self.x, self.z, self.height)
    }

    pub fn airborne(&self) -> bool {
        !self.grounded && !self.swimming
    }

    pub fn swimming(&self) -> bool {
        self.swimming
    }

    /// Feet under the surface, m (negative above it).
    pub fn depth(&self) -> f32 {
        swim::level(self.x, self.z) - self.height
    }

    /// How much he looks and moves like a swimmer, 0 to 1: nothing while wading.
    pub fn afloat(&self) -> f32 {
        if self.swimming { swim::share(self.depth()) } else { 0.0 }
    }

    /// Well under the float line: the stick then follows the look.
    pub fn diving(&self) -> bool {
        self.swimming && self.depth() > DRAUGHT + 0.15
    }

    /// Vertical speed while swimming, m/s.
    pub fn climb(&self) -> f32 {
        if self.swimming { self.rise } else { 0.0 }
    }

    /// The dive buttons: -1 down, 1 up, 0 none.
    pub fn dive(&mut self, way: f32) {
        self.dive = way.clamp(-1.0, 1.0);
    }

    /// Level of the water the eye is under.
    pub fn sea(&self) -> Option<f32> {
        self.camera.sea
    }

    /// Horizontal speed, m/s.
    pub fn speed(&self) -> f32 {
        self.velocity[0].hypot(self.velocity[1])
    }

    /// The point the camera looks at, on the walker.
    pub fn focus(&self) -> V3 {
        self.camera.focus
    }

    /// The jump finger, down or up.
    pub fn jump(&mut self, held: bool) {
        self.pressed |= held && !self.held;
        self.held = held;
    }

    /// The thumb asks to sprint.
    pub fn sprint(&mut self, on: bool) {
        self.sprint = on;
    }

    /// Whether a wall stopped him dead since the last call.
    pub fn take_bump(&mut self) -> bool {
        std::mem::take(&mut self.bumped)
    }

    /// How much of the sprint the camera shows, 0 to 1, none indoors.
    pub fn rush(&self) -> f32 {
        self.camera.rush * (1.0 - self.camera.inside)
    }

    /// `stick`: right and forward, each -1..1. `look`: yaw and pitch radians.
    /// `speed`: the running speed.
    pub fn step(&mut self, world: &World, dt: f32, stick: [f32; 2], look: [f32; 2], speed: f32) {
        self.yaw = (self.yaw + look[0]).rem_euclid(std::f32::consts::TAU);
        // Further up and down under water; back gently on the way out.
        let (low, high) = if self.diving() { (-65.0 * RADIANS, 55.0 * RADIANS) } else { (-40.0 * RADIANS, 15.0 * RADIANS) };
        let pitch = (self.pitch + look[1]).clamp(low.min(self.pitch), high.max(self.pitch));
        self.pitch = pitch + (pitch.clamp(low, high) - pitch) * ease(dt, 0.15);
        let looking = look[0].abs() + look[1].abs() > 1e-5;
        self.since_look = if looking { 0.0 } else { self.since_look + dt };
        let ticks = (dt / TICK - 0.01).ceil().max(1.0);
        for _ in 0..ticks as u32 {
            self.tick(world, dt / ticks, stick, looking, speed);
        }
    }

    fn tick(&mut self, world: &World, dt: f32, stick: [f32; 2], looking: bool, speed: f32) {
        let push = stick[0].hypot(stick[1]);
        // The stick keeps its frame while only the camera turns by itself.
        if looking || push < 0.05 || self.since_look < 1.5 {
            self.heading = self.yaw;
        }
        let pace = if self.sprint && push > 0.95 { speed * SPRINT } else { speed };
        let l = push.max(1.0);
        let f = forward(self.heading);
        let r = [-f[1], f[0]];
        let want = [(r[0] * stick[0] + f[0] * stick[1]) / l * pace, (r[1] * stick[0] + f[1] * stick[1]) / l * pace];
        // Water holds the legs back, down to the pace of the stroke when afloat:
        // 60 % of the run, 85 % at a sprint.
        let deep = (self.depth() / DRAUGHT).clamp(0.0, 1.0);
        let stroke = if pace > speed { 0.85 / SPRINT } else { 0.6 };
        let mut want = want.map(|w| w * (1.0 - (1.0 - stroke) * deep));
        // Under water, forward follows the look, past 12 degrees.
        let mut follow = 0.0;
        if self.diving() && stick[1] > 0.05 {
            let tilt = (self.pitch.abs() - 12.0 * RADIANS).max(0.0).copysign(self.pitch);
            follow = tilt.sin() * pace * stroke * (stick[1] / l);
            want = want.map(|w| w * tilt.cos());
        }
        // Accelerate at 14 m/s² up to the run and gently beyond, brake at 20,
        // half of it in the air.
        let now = self.velocity[0].hypot(self.velocity[1]);
        let faster = want[0].hypot(want[1]) > now;
        let grip = if self.grounded { dt } else { dt * 0.5 };
        let most = if faster { 14.0 } else { 20.0 } * grip;
        let gap = [want[0] - self.velocity[0], want[1] - self.velocity[1]];
        let mut share = (most / gap[0].hypot(gap[1]).max(1e-6)).min(1.0);
        if self.swimming {
            // 5 m/s² in the stroke, and a glide when it stops.
            share = if faster { (5.0 * dt / gap[0].hypot(gap[1]).max(1e-6)).min(1.0) } else { ease(dt, 0.35) };
        }
        for (v, g) in self.velocity.iter_mut().zip(gap) {
            *v += g * share;
        }
        // Beyond the run only the length builds gently: a turn stays as quick.
        let cap = now.max(speed) + SPRINT_PICKUP * grip;
        let fit = (cap / self.velocity[0].hypot(self.velocity[1]).max(1e-6)).min(1.0);
        self.velocity = self.velocity.map(|v| v * fit);
        if let Some((x, z)) = self.way_out {
            // Over a few frames, never in one jump.
            let (dx, dz) = (x - self.x, z - self.z);
            let share = (SLIDE * dt / dx.hypot(dz).max(1e-6)).min(1.0);
            (self.x, self.z) = (self.x + dx * share, self.z + dz * share);
            // Walked, not slid: the feet follow the speed.
            self.velocity = if share < 1.0 { [dx * share / dt, dz * share / dt] } else { [0.0; 2] };
            if share == 1.0 {
                self.way_out = None;
            }
            self.follow(world, dt, stick, speed);
            return;
        }
        let (ox, oz) = (self.x, self.z);
        let before = (self.x, self.height, self.z);
        self.walk(world, self.velocity[0] * dt, self.velocity[1] * dt);
        // Against a wall, only what was really covered is kept.
        if dt > 1e-4 {
            let run_up = self.velocity[0].hypot(self.velocity[1]);
            let covered = (self.x - ox).hypot(self.z - oz) / dt;
            self.bumped |= self.grounded && run_up > BUMP && covered < 0.35 * run_up;
            self.velocity = [(self.x - ox) / dt, (self.z - oz) / dt];
        }
        let airborne = self.airborne();
        if !self.swim(world, dt, follow) {
            self.fall(world, dt);
        }
        self.keep_out(before);
        if let (true, true, Some(v)) = (airborne, self.grounded, village::site()) {
            let to = v.out_of_slot(self.x, self.z, self.height);
            self.way_out = (to != (self.x, self.z)).then_some(to);
        }
        // Shut in a notch between shapes, where no turn gets a step: slid out.
        if self.grounded && before.0 == self.x && before.2 == self.z && stick != [0.0; 2] && let Some(v) = village::site() {
            let to = v.out_of_wedge(self.x, self.z, self.height);
            // Never cancels the way out of a slot found on landing just above.
            if to != (self.x, self.z) {
                self.way_out = Some(to);
            }
        }
        self.follow(world, dt, stick, speed);
    }

    fn walk(&mut self, world: &World, dx: f32, dz: f32) {
        let long = dx.hypot(dz);
        if long < 1e-6 {
            return;
        }
        // Short moves: nothing is thin enough to be stepped over.
        let parts = (long / 0.08).ceil();
        let (dx, dz) = (dx / parts, dz / parts);
        for _ in 0..parts as u32 {
            let (nx, nz) = match village::site() {
                Some(v) => v.walk(self.x, self.z, self.height, dx, dz),
                None => (self.x + dx, self.z + dz),
            };
            // Round the trees and the rocks, sliding along them.
            (self.x, self.z) = solids::slide(world, (self.x, self.z), (nx, nz), self.height);
        }
    }

    /// Swims if the water is deep enough here; `false` leaves the tick to `fall`.
    fn swim(&mut self, world: &World, dt: f32, follow: f32) -> bool {
        let floor = support(world, self.x, self.z, self.height);
        let line = swim::level(self.x, self.z) - DRAUGHT;
        let deep = swim::level(self.x, self.z) - swim::stand(self.x, self.z);
        if !self.swimming {
            // Walked or fallen in.
            let falling = !self.grounded;
            if floor >= deep || self.rise > 0.0 || self.height > line + if falling { 0.0 } else { 0.05 } {
                // Off a bank over deep water: a fall, not a step down.
                self.grounded &= !(floor < line && self.height > line + 0.05);
                return false;
            }
            (self.swimming, self.plunge) = (true, falling && self.rise < -1.0);
            self.rise = self.rise.max(-6.0);
        } else if floor >= line {
            // Back in one's depth.
            (self.swimming, self.grounded, self.rise, self.height) = (false, true, 0.0, floor);
            return false;
        }
        (self.grounded, self.coyote, self.buffer) = (false, 0.0, 0.0);
        let x = self.height - line;
        if std::mem::take(&mut self.pressed) {
            if x > -0.15 {
                // A small hop out, 70 % of the jump.
                (self.swimming, self.rise) = (false, JUMP * 0.7);
                return false;
            }
            self.rise = self.rise.max(1.2);
        }
        // A finger held still swims up; so does the button.
        let way = if self.dive != 0.0 { self.dive } else { f32::from(u8::from(self.held && x < -0.15)) };
        if way < 0.0 || follow < 0.0 {
            self.plunge = false;
        }
        let near = way >= 0.0 && follow <= 0.0 && (self.plunge || x > if way > 0.0 || follow > 0.0 { -0.15 } else { -0.25 });
        if near {
            let (x, v) = swim::float(x, self.rise, dt);
            (self.height, self.rise) = (line + x, v);
            self.plunge &= x.abs() > 0.02 || v.abs() > 0.05;
        } else {
            let want = if way != 0.0 { way * swim::DIVE } else if follow != 0.0 { follow } else { swim::BUOYANCY };
            self.rise += (want - self.rise) * ease(dt, 0.12);
            self.height += self.rise * dt;
        }
        if self.height < floor {
            (self.height, self.rise, self.plunge) = (floor, self.rise.max(0.0), false);
        }
        true
    }

    fn fall(&mut self, world: &World, dt: f32) {
        let support = support(world, self.x, self.z, self.height);
        self.buffer = if std::mem::take(&mut self.pressed) { BUFFER } else { (self.buffer - dt).max(0.0) };
        // Down a step or a slope, the feet stay on the ground.
        if self.grounded && self.height - support <= 0.35 {
            self.height = support;
            self.coyote = COYOTE;
        } else {
            self.grounded = false;
            self.coyote = (self.coyote - dt).max(0.0);
        }
        if self.buffer > 0.0 && self.coyote > 0.0 {
            (self.rise, self.grounded, self.coyote, self.buffer) = (JUMP, false, 0.0, 0.0);
        }
        if self.grounded {
            self.rise = 0.0;
            return;
        }
        // Lighter at the top while held, heavier on the way down.
        let pull = if self.held && self.rise.abs() < 1.0 { 0.5 } else if self.rise < 0.0 { 1.4 } else { 1.0 };
        if !self.held && self.rise > JUMP * 0.5 {
            self.rise = JUMP * 0.5;
        }
        self.rise = (self.rise - GRAVITY * pull * dt).max(-15.0);
        let mut height = self.height + self.rise * dt;
        let ceiling = village::site().map_or(f32::INFINITY, |v| v.ceiling(self.x, self.z, self.height));
        if self.rise > 0.0 && height + village::walk::HEIGHT > ceiling {
            height = (ceiling - village::walk::HEIGHT).max(self.height);
            self.rise = 0.0;
        }
        // The head and body stop under what juts out too.
        let shut = |v: &village::Site| v.in_solid(self.x, height, self.z) || !v.passable(self.x, self.z, height) && v.passable(self.x, self.z, self.height);
        if self.rise > 0.0 && village::site().is_some_and(shut) {
            (height, self.rise) = (self.height, 0.0);
        }
        let deep = swim::level(self.x, self.z) - swim::stand(self.x, self.z);
        if self.rise <= 0.0 && height <= support && support >= deep {
            (height, self.rise, self.grounded) = (support, 0.0, true);
        }
        self.height = height;
    }

    /// The height changed after the walk: the walker is put back somewhere it
    /// may be (`Site::landing`), so that the next walk never has to jump it out.
    fn keep_out(&mut self, before: (f32, f32, f32)) {
        let Some(v) = village::site() else { return };
        let (x, height, z) = v.landing(before, (self.x, self.height, self.z));
        if (x, z) != (self.x, self.z) {
            self.velocity = [0.0; 2];
        }
        if height != self.height {
            self.rise = 0.0;
        }
        (self.x, self.height, self.z) = (x, height, z);
    }

    /// Moves the camera after the walker.
    fn follow(&mut self, world: &World, dt: f32, stick: [f32; 2], speed: f32) {
        let pace = self.velocity[0].hypot(self.velocity[1]);
        let inside = village::site().map_or(0.0, |v| v.indoors(self.x, self.z));
        // Left alone for a while, the camera swings behind a walker going on.
        if self.since_look > 1.5 && pace > 1.0 && inside == 0.0 && stick[1] > -0.7 {
            let to = self.velocity[0].atan2(-self.velocity[1]);
            let turn = (to - self.yaw + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
            let most = 60.0 * RADIANS * dt;
            self.yaw = (self.yaw + (turn * ease(dt, 1.2)).clamp(-most, most)).rem_euclid(std::f32::consts::TAU);
        }
        let mut c = self.camera;
        // Distance outdoors: 4.6 m still, 5 running, 5.6 sprinting, all brought
        // closer by `CAMERA_DISTANCE`. The same indoors: there the walls give way
        // (`room_cut`), not the camera.
        let over = ((pace / speed.max(0.1) - 1.0) / (SPRINT - 1.0)).clamp(0.0, 1.0);
        let boom = CAMERA_DISTANCE * if pace <= speed { 4.6 + 0.4 * pace / speed.max(0.1) } else { 5.0 + 0.6 * over };
        c.rush += (over - c.rush) * ease(dt, 0.25);
        c.boom += (boom - c.boom) * ease(dt, 0.4);
        let lead = if inside > 0.0 { 0.0 } else { 0.25 / (pace * 0.25).max(1.0) };
        for k in 0..2 {
            c.ahead[k] += (self.velocity[k] * lead - c.ahead[k]) * ease(dt, 0.35);
        }
        // In the air the height is held, within a window.
        if self.grounded || self.swimming {
            c.anchor += (self.height - c.anchor) * ease(dt, 0.1);
        }
        c.anchor = c.anchor.clamp(self.height - 1.2, self.height + 0.6).clamp(self.height - 0.5, f32::MAX);
        self.aim(world, &mut c, inside, dt);
        self.camera = c;
    }

    /// Places focus and eye; `dt` of 0 settles at once. The camera does not run
    /// from obstacles: it keeps its distance, and what is in the way is cut out
    /// by the shader (`cut`). Algorithm: `docs/tech/camera-collisions.md`.
    fn aim(&mut self, world: &World, c: &mut Camera, inside: f32, dt: f32) {
        let settle = dt == 0.0;
        let most = ARM_SPEED * dt;
        c.inside = if settle { inside } else { c.inside + (inside - c.inside) * ease(dt, 0.25) };
        let immersed = self.afloat();
        let lift = lerp(1.15, 0.35, immersed);
        // The same arm indoors as out: walls give way, not the camera.
        let longest = c.boom;
        let free_of_walls = smoothstep(0.0, ROOM_FREE, c.inside);
        let site = village::site();
        // From the head to the point looked at, never through anything.
        let head = [self.x, self.height + 0.75, self.z];
        let to = [c.ahead[0], c.anchor + lift - head[1], c.ahead[1]];
        let far = (to[0] * to[0] + to[1] * to[1] + to[2] * to[2]).sqrt();
        c.focus = head;
        if far > 1e-4 {
            let unit = scale(to, 1.0 / far);
            let clear = site.map_or(far, |v| v.sweep(head, unit, far));
            let half = if clear < c.reach { 0.05 } else { 0.35 };
            c.reach = if settle { clear } else { c.reach + ((clear - c.reach) * ease(dt, half)).clamp(-most, most) };
            c.focus = add(head, scale(unit, c.reach));
        }
        let mut pitch = self.pitch - ROOM_DIVE * c.inside;
        // Half way through a door, the eye stays under what is overhead.
        let ceiling = site.map_or(f32::INFINITY, |v| v.ceiling(self.x, self.z, self.height));
        let mut lid = 0.0;
        if inside > 0.5 && ceiling.is_finite() {
            let room = (ceiling - CEILING_MARGIN - c.focus[1]) / c.arm.max(MIN_ARM_IN);
            lid = (-room.clamp(-0.3, 0.95).asin() - pitch).max(0.0);
        }
        lid *= 1.0 - free_of_walls;
        c.lid = if settle { lid } else { c.lid + ((lid - c.lid) * ease(dt, 0.1)).clamp(-2.0 * dt, 2.0 * dt) };
        pitch += c.lid;
        // A side about to close turns the camera gently to the other one.
        if !settle && c.inside == 0.0 && self.since_look > 1.0 && self.velocity[0].hypot(self.velocity[1]) > 0.5 {
            let side = |yaw: f32| site.map_or(longest, |v| v.sweep(c.focus, scale(direction(yaw, pitch), -1.0), longest));
            let (left, right) = (side(self.yaw - 18.0 * RADIANS), side(self.yaw + 18.0 * RADIANS));
            if (left - right).abs() > 0.8 {
                self.yaw = (self.yaw + 45.0 * RADIANS * dt * (right - left).signum()).rem_euclid(std::f32::consts::TAU);
            }
        }
        c.dir = direction(self.yaw, pitch);
        let back = scale(c.dir, -1.0);
        let swept = if free_of_walls < 1.0 { site.map_or(longest, |v| v.sweep(c.focus, back, longest)) } else { longest };
        let free = lerp(swept, longest, free_of_walls);
        // The shortest arm leaves the eye `least` metres from the walker's head,
        // wherever the focus is (ahead of them, or above).
        let upstairs = site.and_then(|v| v.surface(self.x, self.z)).is_some_and(|g| self.height > g + 0.5);
        let room_least = if upstairs { MIN_ARM_UP } else if free < TIGHT_SWEEP {
            // Not in the doorway: a room's arm until well inside.
            lerp(MIN_ARM_IN, MIN_ARM_TIGHT, smoothstep(0.75, 1.0, c.inside))
        } else {
            MIN_ARM_IN
        };
        let least = lerp(MIN_ARM, room_least, c.inside);
        let off = [c.focus[0] - head[0], c.focus[1] - head[1], c.focus[2] - head[2]];
        let along = off[0] * back[0] + off[1] * back[1] + off[2] * back[2];
        let across = off[0] * off[0] + off[1] * off[1] + off[2] * off[2] - along * along;
        let least = (least * least - across).max(0.0).sqrt() - along;
        let want = free.max(least).min(longest.max(least));
        if settle {
            (c.arm, c.clear_for) = (want, 0.0);
        } else {
            if c.arm < least {
                c.arm += (least - c.arm).min(most);
            }
            if want < c.arm {
                c.arm -= ((c.arm - want) * ease(dt, 0.005)).min(SHORTEN * dt);
                c.clear_for = 0.0;
            } else if want > c.arm + 0.15 {
                c.clear_for += dt;
            }
            if c.clear_for > 0.3 {
                c.arm += ((want - c.arm) * ease(dt, 0.35)).min(most);
            }
        }
        c.eye = add(c.focus, scale(back, c.arm));
        // Speed of the walker and of the turn, from the last step.
        let motion = c.was.filter(|_| !settle).map(|(was, yaw)| {
            let v = scale([head[0] - was[0], head[1] - was[1], head[2] - was[2]], 1.0 / dt);
            let turn = ((self.yaw - yaw + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI) / dt;
            (v, turn)
        });
        let moving = motion.filter(|(v, turn)| v[0].abs() + v[1].abs() + v[2].abs() > 0.1 || turn.abs() > 0.05);
        // Where the head and the eye will be `t` seconds on.
        let later = |offset: V3, v: V3, turn: f32, t: f32| {
            let next = add(head, scale(v, t));
            let (sin, cos) = (turn * t).sin_cos();
            let [x, y, z] = offset;
            (next, add(next, [x * cos - z * sin, y, x * sin + z * cos]))
        };
        // Never under the land, which the field only knows inside the village.
        let (bed, water) = (world.height(c.eye[0], c.eye[2]), swim::level(c.eye[0], c.eye[2]));
        let low = if bed < water { bed + 0.2 } else { bed.max(0.0) + 0.35 };
        // The highest ground around, less 2 m per metre away: the eye starts
        // rising before a terrace edge instead of jumping onto it.
        let ground = |v: &village::Site| {
            let here = v.surface(c.eye[0], c.eye[2])?;
            let mut high = here;
            for r in [0.3, 0.6, 0.9] {
                for (dx, dz) in [(r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)] {
                    if let Some(g) = v.surface(c.eye[0] + dx, c.eye[2] + dz) {
                        if inside == 0.0 {
                            high = high.max(g - 2.0 * r);
                        }
                    }
                }
            }
            Some(high)
        };
        let floor = match site.and_then(ground) {
            // Under the street; indoors, higher than the focus is another storey.
            Some(ground) if ground < c.focus[1] || inside == 0.0 => ground + 0.2,
            Some(_) => f32::MIN,
            None => low,
        };
        // Ground about to be under the eye: climb towards it beforehand.
        let floor = match (site, moving) {
            (Some(v), Some((speed, turn))) if inside == 0.0 => CLIMB_AHEAD.iter().fold(floor, |floor, &t| {
                let (_, eye) = later(c.offset, speed, turn, t);
                v.surface(eye[0], eye[2]).map_or(floor, |g| floor.max(g + 0.2 - CLIMB * t))
            }),
            _ => floor,
        };
        // Open country, where the village knows no ground: look ahead in the
        // same way, and stay above any crest between the chest and the eye.
        // At most ten reads of the land's height.
        let open_land = inside == 0.0 && site.and_then(|v| v.surface(c.eye[0], c.eye[2])).is_none();
        let floor = if open_land {
            let land = |x: f32, z: f32| world.height(x, z).max(0.0);
            let mut floor = floor;
            if let Some((speed, turn)) = moving {
                for t in CLIMB_AHEAD {
                    let (_, eye) = later(c.offset, speed, turn, t);
                    floor = floor.max(land(eye[0], eye[2]) + 0.35 - CLIMB * t);
                }
            }
            let chest = [self.x, self.height + CHEST, self.z];
            RIDGE.iter().fold(floor, |floor, &s| {
                let crest = land(lerp(chest[0], c.eye[0], s), lerp(chest[2], c.eye[2], s)) + RIDGE_ROOM;
                floor.max((chest[1] + (crest - chest[1]) / s).min(chest[1] + c.arm))
            })
        } else {
            floor
        };
        // Up quickly but not in one go: a terrace edge is no jump.
        let raise = (floor - c.eye[1]).max(0.0);
        // Down no faster than it climbs: stopping short of an edge is no drop.
        c.raise = if settle { raise } else { raise.clamp((c.raise - CLIMB * dt).max(0.0), c.raise + 1.5) };
        c.eye[1] += c.raise;
        // The eye is above the water or under it with the head, never on the line.
        let head_under = water - (self.height + 0.72);
        c.sunk = self.swimming && head_under > if c.sunk { 0.1 } else { 0.2 };
        let to_dip = f32::from(u8::from(c.sunk));
        c.dip = if settle { to_dip } else { c.dip + (to_dip - c.dip).clamp(-dt / 0.2, dt / 0.2) };
        let under_ground = site.and_then(|v| v.surface(c.eye[0], c.eye[2])).unwrap_or(bed);
        let wet = under_ground < water - 0.05;
        if wet && (immersed > 0.0 || c.dip > 0.0) {
            let above = c.eye[1].max(water + 0.25);
            let below = c.eye[1].min(water - 0.15).max(under_ground + 0.1);
            c.eye[1] = lerp(c.eye[1].max(lerp(c.eye[1], above, immersed)), below, smoothstep(0.0, 1.0, c.dip));
        }
        // Whatever moved it, the eye never crosses the picture in one step.
        let from = [c.eye[0] - head[0], c.eye[1] - head[1], c.eye[2] - head[2]];
        let step = [from[0] - c.offset[0], from[1] - c.offset[1], from[2] - c.offset[2]];
        let long = (step[0] * step[0] + step[1] * step[1] + step[2] * step[2]).sqrt();
        let limit = EYE_SPEED * dt;
        if !settle && long > limit {
            c.eye = add(head, add(c.offset, scale(step, limit / long)));
        }
        // Never under the ground seen, even for the frame the step is held back.
        if inside == 0.0 {
            let g = site.and_then(|v| v.surface(c.eye[0], c.eye[2])).unwrap_or_else(|| {
                let h = world.height(c.eye[0], c.eye[2]);
                // Over water the swimming eye may go under the surface.
                if wet { h } else { h.max(0.0) }
            });
            c.eye[1] = c.eye[1].max(g + 0.11);
        }
        // The ground pushed the eye up: look down by as much as the point looked
        // at moved, so that the walker stays where it was in the picture.
        let lifted = (c.eye[1] - (c.focus[1] - c.dir[1] * c.arm)).max(0.0) * (1.0 - c.inside);
        if lifted > 1e-3 {
            let to = [c.focus[0] - c.eye[0], c.focus[1] - c.eye[1], c.focus[2] - c.eye[2]];
            let flat = to[0].hypot(to[2]).max(0.1);
            let dip = to[1].atan2(flat) - (to[1] + lifted).atan2(flat);
            c.dir = direction(self.yaw, (pitch + dip).max(-STEEPEST));
        }
        c.sea = (wet && c.eye[1] < water).then_some(water);
        let offset = [c.eye[0] - head[0], c.eye[1] - head[1], c.eye[2] - head[2]];
        c.offset = offset;
        // The eye close to geometry, or the line to it meeting some.
        let outdoors = c.inside == 0.0;
        let gets_in = |head: V3, eye: V3, room: f32, near: f32| {
            let village = site.is_some_and(|v| {
                let crossed = |from: V3, near: f32| {
                    let to = [eye[0] - from[0], eye[1] - from[1], eye[2] - from[2]];
                    let far = (to[0] * to[0] + to[1] * to[1] + to[2] * to[2]).sqrt().max(1e-4);
                    crosses_near(v, from, scale(to, 1.0 / far), far, near)
                };
                v.clearance(eye).is_some_and(|f| f < room)
                    || crossed(head, near)
                    || (outdoors && crossed([head[0], head[1] - LOW_DROP, head[2]], LOW_NEAR))
            });
            // Trees and rocks are not in the village's field.
            village || screened(world, head, eye)
        };
        let in_the_way = |room: f32, near: f32| free < c.arm - 0.02 || gets_in(head, c.eye, room, near);
        // In a room the view to the walker is always kept open: furniture and
        // beams in front of them give way too.
        let mut blocked = c.open > 0.5 || in_the_way(0.3, SEEN_NEAR);
        // About to be: the same test where the motion leads, so that the view
        // is open on arrival (`docs/tech/camera-collisions.md`).
        if let (false, true, Some((v, turn))) = (blocked, c.cut < 1.0 || c.hold <= dt, moving) {
            blocked = AHEAD.iter().any(|&t| {
                let (next, eye) = later(c.offset, v, turn, t);
                gets_in(next, eye, 0.3, SEEN_NEAR)
            });
        }
        c.was = Some((head, self.yaw));
        // The room being walked in; on stairs or in a doorway, the last one.
        if let Some(room) = site.and_then(|v| v.room_box(self.x, self.height, self.z)) {
            let share = if settle || c.open == 0.0 { 1.0 } else { ease(dt, 0.15) };
            c.room = Some(c.room.map_or(room, |was| was.towards(&room, share)));
        }
        c.open = if c.room.is_some() { free_of_walls } else { 0.0 };
        if c.inside < 0.01 {
            (c.room, c.open) = (None, 0.0);
        }
        // Hysteresis: once open, it takes more room to start closing.
        c.hold = if blocked || (c.cut > 0.0 && in_the_way(0.4, SEEN_WIDE)) { CUT_HOLD } else { (c.hold - dt).max(0.0) };
        c.cut = if settle {
            f32::from(u8::from(blocked))
        } else if blocked {
            (c.cut + dt / CUT_IN).min(1.0)
        } else if c.hold > 0.0 {
            c.cut
        } else {
            (c.cut - dt / CUT_OUT).max(0.0)
        };
    }

    /// The point on the walker to clear the view to and how far it is open,
    /// while something is or was just in it.
    pub fn cut(&self) -> Option<(V3, f32)> {
        // The hole is aimed at the chest: the focus, above the walker, would
        // leave the legs behind whatever stands just in front of them.
        let c = &self.camera;
        (c.cut > 0.0).then(|| ([self.x, self.height + CHEST, self.z], c.cut))
    }

    /// The walls and ceiling of the room to dissolve, as `Uniforms.room`:
    /// centre and heading of the room; how much each of its four sides goes
    /// (+x, -x, +z, -z); half sizes and the largest share; height kept below,
    /// ceiling, how much what is above goes, and how far around.
    pub fn room_cut(&self) -> [[f32; 4]; 4] {
        let c = &self.camera;
        let Some(room) = c.room.filter(|_| c.open > 0.0) else { return [[0.0; 4]; 4] };
        let [ex, ez] = room.local(c.eye[0], c.eye[2]);
        // A side goes as the eye comes near it from inside, or is beyond it.
        let side = |at: f32, half: f32| c.open * smoothstep(half - 0.6, half, at);
        let sides = [side(ex, room.half[0]), side(-ex, room.half[0]), side(ez, room.half[1]), side(-ez, room.half[1])];
        let lid = c.open * smoothstep(room.height[1] - 0.5, room.height[1] - 0.1, c.eye[1]);
        let most = sides.into_iter().fold(lid, f32::max);
        [
            [room.x, room.z, room.cos, room.sin],
            sides,
            [room.half[0], room.half[1], most, 0.0],
            [room.height[0] + 0.2, room.height[1], lid, room.half[0].hypot(room.half[1]) + 5.0],
        ]
    }

    /// `cut_room` of `Scene.metal`.
    #[cfg(test)]
    pub(crate) fn room_cover(&self, at: V3) -> f32 {
        let [room, sides, half, lid] = self.room_cut();
        let d = [at[0] - room[0], at[2] - room[1]];
        if half[2] <= 0.0 || at[1] < lid[0] {
            return 0.0;
        }
        let near = 1.0 - smoothstep(lid[3] - 1.0, lid[3], d[0].hypot(d[1]));
        let q = [room[2] * d[0] - room[3] * d[1], room[3] * d[0] + room[2] * d[1]];
        let mut most = smoothstep(lid[1] - 0.3, lid[1] - 0.15, at[1]) * lid[2];
        for (k, at) in [q[0], -q[0], q[1], -q[1]].into_iter().enumerate() {
            most = most.max(smoothstep(half[k / 2] - 0.3, half[k / 2] - 0.12, at) * sides[k]);
        }
        near * most
    }

    /// Jumps to a place (trial path, teleport): on the ground, at rest.
    pub fn place(&mut self, world: &World, x: f32, z: f32, yaw: f32, pitch: f32) {
        let ground = support(world, x, z, f32::MIN);
        self.settle(world, x, ground, z, yaw, pitch);
    }

    fn settle(&mut self, world: &World, x: f32, y: f32, z: f32, yaw: f32, pitch: f32) {
        (self.x, self.z) = village::site().map_or((x, z), |v| v.nearest_free(x, z, y));
        (self.x, self.z) = solids::nearest_free(world, self.x, self.z, world.height(self.x, self.z).max(y));
        (self.yaw, self.heading, self.pitch) = (yaw, yaw, pitch);
        (self.velocity, self.rise, self.grounded) = ([0.0; 2], 0.0, true);
        self.way_out = None;
        let floor = support(world, self.x, self.z, y);
        let line = swim::level(self.x, self.z) - DRAUGHT;
        self.swimming = floor < swim::level(self.x, self.z) - swim::stand(self.x, self.z);
        self.height = if self.swimming { line } else { floor };
        self.grounded = !self.swimming;
        (self.plunge, self.dive) = (false, 0.0);
        (self.since_look, self.buffer, self.coyote) = (0.0, 0.0, COYOTE);
        (self.sprint, self.bumped) = (false, false);
        let inside = village::site().map_or(0.0, |v| v.indoors(self.x, self.z));
        let mut c = Camera { boom: 4.6 * CAMERA_DISTANCE, anchor: self.height, ..Camera::default() };
        // Twice: the dive under a ceiling depends on the arm the first finds.
        self.aim(world, &mut c, inside, 0.0);
        self.aim(world, &mut c, inside, 0.0);
        self.camera = c;
    }

    pub fn view(&self, _world: &World) -> View {
        let c = &self.camera;
        View { eye: c.eye, target: add(c.eye, scale(c.dir, 5.2)) }
    }
}

/// Whether the sight line passes close enough to geometry to meet it.
fn crosses_near(v: &village::Site, from: V3, dir: V3, far: f32, near: f32) -> bool {
    let mut d = 0.1;
    while d < far {
        let room = v.clearance(add(from, scale(dir, d))).unwrap_or(9.0);
        if room < near {
            return true;
        }
        d += (room - near).max(0.1);
    }
    false
}

/// Whether a tree or a rock of the open country may stand between the walker
/// and the eye (`world::solids`, the same shapes as the collisions).
fn screened(world: &World, head: V3, eye: V3) -> bool {
    let d = [eye[0] - head[0], eye[2] - head[2]];
    let long = (d[0] * d[0] + d[1] * d[1]).max(1e-6);
    let mut found = false;
    solids::near(world, head[0] + d[0] * 0.5, head[2] + d[1] * 0.5, |s| {
        if found {
            return;
        }
        let [x, z] = s.centre();
        let t = (((x - head[0]) * d[0] + (z - head[2]) * d[1]) / long).clamp(0.0, 1.0);
        let off = (x - head[0] - d[0] * t).hypot(z - head[2] - d[1] * t);
        found = match *s {
            solids::Solid::Trunk { radius, .. } => off < radius + CROWN,
            solids::Solid::Rock { radius, middle, rise, .. } => {
                let top = middle + rise;
                off < radius + ROCK_ROOM && top > head[1] - LOW_DROP && lerp(head[1], eye[1], t) - LOW_DROP < top
            }
        };
    });
    found
}

/// Height under the feet: what the village built, else the land and its rocks.
fn support(world: &World, x: f32, z: f32, feet: f32) -> f32 {
    let ground = match village::site() {
        Some(v) if v.outside(x, z) == 0.0 => v.support(x, z, feet, 0.0),
        _ => world.height(x, z),
    };
    ground.max(solids::support(world, x, z, feet))
}

/// The walk through the village: lane, bridge, square, then out to the meadow.
const VILLAGE_PATH: [[f32; 2]; 10] = [
    [0.0, 21.0],
    [-0.4, 13.5],
    [-0.4, 9.4],
    [0.9, 1.0],
    [0.6, -4.8],
    [-4.8, -6.0],
    [-6.6, -3.2],
    [-2.6, 0.9],
    [0.0, 4.4],
    [0.2, 16.0],
];

/// Waypoints of the automatic walk: meadow, great tree, grove, lake shore.
const PATH: [[f32; 2]; 10] = [
    [0.0, 0.0],
    [-6.0, -22.0],
    [-18.0, -36.0],
    [-40.0, -44.0],
    [-58.0, -28.0],
    [-50.0, 2.0],
    [-26.0, 26.0],
    [6.0, 34.0],
    [26.0, 18.0],
    [18.0, 2.0],
];

/// Position and heading after `t` seconds: a closed Catmull-Rom loop walked at
/// about 2.5 m/s, with a slow look to both sides.
pub fn path(t: f32) -> ([f32; 2], f32, f32) {
    if village::site().is_some() {
        village_path(t)
    } else {
        around(&PATH, (0.0, 0.0), t)
    }
}

pub fn village_path(t: f32) -> ([f32; 2], f32, f32) {
    around(&VILLAGE_PATH, village::ORIGIN, t)
}

fn around(path: &[[f32; 2]; 10], origin: (f32, f32), t: f32) -> ([f32; 2], f32, f32) {
    const SEGMENT: f32 = 9.0;
    let at = |t: f32| {
        let u = (t / SEGMENT).rem_euclid(path.len() as f32);
        let i = u as usize;
        let f = u - i as f32;
        let p = |k: usize| path[(i + k + path.len() - 1) % path.len()];
        let (a, b, c, d) = (p(0), p(1), p(2), p(3));
        std::array::from_fn::<f32, 2, _>(|k| {
            0.5 * (2.0 * b[k]
                + (c[k] - a[k]) * f
                + (2.0 * a[k] - 5.0 * b[k] + 4.0 * c[k] - d[k]) * f * f
                + (3.0 * b[k] - a[k] - 3.0 * c[k] + d[k]) * f * f * f)
        })
    };
    let here = at(t);
    let ahead = at(t + 1.2);
    let heading = (ahead[0] - here[0]).atan2(-(ahead[1] - here[1]));
    ([here[0] + origin.0, here[1] + origin.1], heading + (t * 0.21).sin() * 0.55, -0.13 + (t * 0.13).sin() * 0.07)
}

#[cfg(test)]
impl Player {
    fn restore(&mut self, world: &World, x: f32, y: f32, z: f32, yaw: f32) {
        self.settle(world, x, y, z, yaw, -0.14);
    }
}

#[cfg(test)]
#[path = "robot.rs"]
mod robot;

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    /// Walks at every tree and rock of the open country, from eight sides,
    /// through the real walk and fall: never inside one, never shut in.
    #[test]
    fn trees_and_rocks_are_solid() {
        let w = World { seed: crate::game::SEED };
        let mut targets = Vec::new();
        for (cx, cz) in [(-24.0, -46.0), (-96.0, 32.0), (60.0, 90.0), (150.0, -120.0), (-200.0, -180.0)] {
            solids::near(&w, cx, cz, |s| {
                let [x, z] = s.centre();
                if (x - cx).hypot(z - cz) < 45.0 && w.height(x, z) > 0.5 {
                    targets.push(*s);
                }
            });
        }
        let (mut walks, mut inside, mut shut, mut met) = (0, 0, 0, [0, 0]);
        let mut p = Player::new(&w);
        for s in &targets {
            let [x, z] = s.centre();
            for k in 0..8 {
                let (sin, cos) = (k as f32 * std::f32::consts::TAU / 8.0).sin_cos();
                let (sx, sz) = (x + cos * 7.5, z + sin * 7.5);
                let ground = support(&w, sx, sz, w.height(sx, sz));
                if w.height(sx, sz) < 0.5 || !solids::free(&w, sx, sz, ground) {
                    continue;
                }
                (p.x, p.z, p.height, p.rise, p.grounded) = (sx, sz, ground, 0.0, true);
                walks += 1;
                // Straight at its middle for 9 m, at the run.
                for _ in 0..270 {
                    p.walk(&w, -cos / 30.0, -sin / 30.0);
                    p.fall(&w, 1.0 / 120.0);
                    if !solids::free(&w, p.x, p.z, p.height + 0.01) {
                        inside += 1;
                        break;
                    }
                }
                met[usize::from(matches!(s, solids::Solid::Rock { .. }))] += 1;
                // The way back is open.
                let at = (p.x, p.z);
                for _ in 0..30 {
                    p.walk(&w, cos / 30.0, sin / 30.0);
                    p.fall(&w, 1.0 / 120.0);
                }
                shut += usize::from((p.x - at.0).hypot(p.z - at.1) < 0.1);
            }
        }
        println!("SOLIDS targets {} walks {walks} (trunks {}, rocks {}) inside {inside} shut {shut}", targets.len(), met[0], met[1]);
        assert!(walks > 500 && met[0] > 0 && met[1] > 0);
        assert_eq!((inside, shut), (0, 0));
    }

    #[test]
    fn a_climber_finds_the_limbs_of_a_tree() {
        let w = World { seed: crate::game::SEED };
        let (x, z) = crate::world::terrain::GREAT_TREE;
        let great = solids::trees(&w, x - 1.0, z - 1.0, 2.0).into_iter().find(|t| t.species == 3).unwrap();
        let limbs: Vec<_> = great.limbs().collect();
        assert_eq!(limbs.len(), 17);
        assert!(limbs.iter().all(|&(a, b, r)| a[1] > great.base[1] + 8.0 && b[1] > a[1] - 3.0 && r > 0.2));
    }

    /// Where a point falls on the screen: up and right of the centre, as a
    /// share of the half height of a 52 degree lens.
    fn on_screen(v: View, at: V3) -> [f32; 2] {
        let sub = |a: V3, b: V3| [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
        let dot = |a: V3, b: V3| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        let d = sub(v.target, v.eye);
        let d = scale(d, 1.0 / dot(d, d).sqrt());
        let flat = d[0].hypot(d[2]);
        let right = [-d[2] / flat, 0.0, d[0] / flat];
        let up = [right[1] * d[2] - right[2] * d[1], right[2] * d[0] - right[0] * d[2], right[0] * d[1] - right[1] * d[0]];
        let p = sub(at, v.eye);
        let z = dot(p, d);
        assert!(z > 0.0, "behind the eye");
        let t = (26.0 * RADIANS).tan() * z;
        [dot(p, right) / t, dot(p, up) / t]
    }

    /// Back to every slope of the open country, the walker stays in the
    /// picture, head and feet.
    #[test]
    fn the_walker_stays_in_the_picture_on_slopes() {
        let w = World { seed: crate::game::SEED };
        let (mut tried, mut out, mut worst, mut steep) = (0, 0, 0.0_f32, 0.0_f32);
        let mut p = Player::new(&w);
        for i in -60..60 {
            for j in -60..60 {
                let (x, z) = (i as f32 * 5.0, j as f32 * 5.0);
                let h = w.height(x, z);
                let g = [(w.height(x + 2.0, z) - w.height(x - 2.0, z)) / 4.0, (w.height(x, z + 2.0) - w.height(x, z - 2.0)) / 4.0];
                let slope = g[0].hypot(g[1]).atan();
                if !(1.0..100.0).contains(&h) || slope < 10.0 * RADIANS || slope > 45.0 * RADIANS {
                    continue;
                }
                // Facing downhill: the eye is uphill, behind.
                p.place(&w, x, z, (-g[0]).atan2(g[1]), -0.14);
                if (p.x - x).hypot(p.z - z) > 0.1 {
                    continue;
                }
                let v = p.view(&w);
                let feet = p.feet();
                let low = on_screen(v, feet)[1].abs().max(on_screen(v, [feet[0], feet[1] + 0.9, feet[2]])[1].abs());
                tried += 1;
                out += usize::from(low > 1.0);
                worst = worst.max(low);
                steep = steep.max(slope / RADIANS);
            }
        }
        println!("SLOPES tried {tried} out of the picture {out} worst {worst:.2} steepest {steep:.0}");
        assert!(tried > 200, "{tried}");
        assert_eq!(out, 0, "worst {worst}");
    }

    /// Behind a tree or a rock, the view is cut open to the chest.
    #[test]
    fn the_view_opens_behind_trees_and_rocks() {
        let w = World { seed: crate::game::SEED };
        let mut shapes = Vec::new();
        solids::near(&w, -96.0, 32.0, |s| shapes.push(*s));
        let (mut tried, mut shut) = ([0, 0], 0);
        let mut p = Player::new(&w);
        for s in &shapes {
            let [x, z] = s.centre();
            let (kind, radius) = match *s {
                solids::Solid::Trunk { radius, .. } => (0, radius),
                solids::Solid::Rock { radius, middle, rise, .. } if middle + rise > w.height(x, z) + 1.0 => (1, radius),
                _ => continue,
            };
            // South of it, looking south: the shape is behind, before the eye.
            let stand = z + radius + 0.6;
            if w.height(x, stand) < 1.0 {
                continue;
            }
            p.place(&w, x, stand, std::f32::consts::PI, -0.14);
            if (p.x - x).hypot(p.z - stand) > 0.1 {
                continue;
            }
            tried[kind] += 1;
            let chest = [p.x, p.foot_height() + CHEST, p.z];
            shut += usize::from(p.cut().is_none_or(|(at, open)| open < 1.0 || at != chest));
        }
        println!("BEHIND trunks {} rocks {} not opened {shut}", tried[0], tried[1]);
        assert!(tried[0] > 10, "{tried:?}");
        assert_eq!(shut, 0);
    }

    const LAKE: (f32, f32) = crate::world::terrain::LAKE;

    fn run(p: &mut Player, frames: u32, stick: f32, dive: f32) {
        for _ in 0..frames {
            p.dive(dive);
            p.step(&W, 1.0 / 60.0, [0.0, stick], [0.0, 0.0], 4.2);
        }
    }

    fn towards_the_lake(from: f32) -> Player {
        let mut p = Player::new(&W);
        p.place(&W, LAKE.0 - from, LAKE.1, std::f32::consts::FRAC_PI_2, 0.0);
        p
    }

    #[test]
    fn the_lake_is_crossed_from_shore_to_shore_without_a_limit_or_a_jolt() {
        let mut p = towards_the_lake(30.0);
        let (mut swam, mut last, mut worst) = (0, p.feet()[1], 0.0f32);
        for _ in 0..1500 {
            run(&mut p, 1, 1.0, 0.0);
            swam += u32::from(p.swimming());
            worst = worst.max((p.feet()[1] - last).abs());
            last = p.feet()[1];
        }
        assert!(swam > 200, "{swam} {:?}", p.feet());
        assert!(p.x > LAKE.0 + 20.0 && !p.swimming(), "{:?}", p.feet());
        assert!(worst < 0.1, "{worst}");
    }

    #[test]
    fn every_swimming_place_of_the_wild_has_a_way_out() {
        let (mut wet, mut held) = (0, Vec::new());
        for i in -60..=60 {
            for j in -60..=60 {
                let (x, z) = (LAKE.0 + i as f32 * 2.5, LAKE.1 + j as f32 * 2.5);
                let mut q = Player::new(&W);
                q.place(&W, x, z, 0.0, 0.0);
                if !q.swimming() { continue; }
                wet += 1;
                let out = (0..8).any(|k| {
                    let mut p = q;
                    p.place(&W, x, z, k as f32 * std::f32::consts::FRAC_PI_4, 0.0);
                    for f in 0..60 * 120 {
                        p.jump(f % 40 < 10);
                        p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0; 2], 4.2);
                        if !p.swimming() && !p.airborne() && p.feet()[1] > -0.34 { return true; }
                    }
                    false
                });
                if !out { held.push((x, z)); }
            }
        }

        assert!(wet > 500 && held.is_empty(), "{wet} {held:?}");
    }

    /// In the village and 12 m round it: every place with water over the feet,
    /// swum or waded, leads back to dry ground. Alone: the village is global.
    #[test]
    fn village_water_and_its_rim_have_a_way_out() {
        let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
        if std::env::var_os("WATER_ALONE").is_none() {
            let name = "player::tests::village_water_and_its_rim_have_a_way_out";
            let status = std::process::Command::new(std::env::current_exe().unwrap())
                .args([name, "--exact", "--nocapture"]).env("WATER_ALONE", "1").status().unwrap();
            assert!(status.success());
            return;
        }
        let file = std::fs::read(path).unwrap();
        assert!(crate::village::install(&crate::pack::load(&file).unwrap()));
        let site = crate::village::site().unwrap();
        let (ox, oz) = crate::village::ORIGIN;
        let mut half = 0.0;
        while site.outside(ox + half + 0.5, oz) == 0.0 {
            half += 0.5;
        }
        let n = ((half + 12.0) / 0.5) as i32;
        let (mut swum, mut waded, mut held) = ([0; 2], [0; 2], Vec::new());
        let mut q = Player::new(&W);
        for i in -n..=n {
            for j in -n..=n {
                q.place(&W, ox + i as f32 * 0.5, oz + j as f32 * 0.5, 0.0, 0.0);
                let [x, y, z] = q.feet();
                if !q.swimming() && y > swim::level(x, z) - 0.05 {
                    continue;
                }
                let rim = usize::from(site.outside(x, z) > 0.0);
                if q.swimming() { swum[rim] += 1 } else { waded[rim] += 1 }
                let out = (0..16).any(|k| {
                    let mut p = q;
                    p.restore(&W, x, y, z, k as f32 * std::f32::consts::FRAC_PI_8);
                    (0..60 * 40).any(|f| {
                        p.jump(f % 40 < 10);
                        p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0; 2], 4.2);
                        let [x, y, z] = p.feet();
                        !p.swimming() && !p.airborne() && y > swim::level(x, z)
                    })
                });
                if !out {
                    held.push((x, y, z));
                }
            }
        }
        println!("WATER half {half} swum [in, rim] {swum:?} waded {waded:?} held {} {:?}", held.len(), &held[..held.len().min(8)]);
        assert!(swum[0] + swum[1] + waded[0] + waded[1] > 0 && held.is_empty());
    }

    #[test]
    fn he_floats_dives_to_the_bed_and_comes_back_up() {
        let mut p = towards_the_lake(0.0);
        let level = swim::level(p.x, p.z);
        run(&mut p, 120, 0.0, 0.0);
        assert!(p.swimming() && (p.depth() - DRAUGHT).abs() < 0.01 && !p.airborne(), "{}", p.depth());
        assert!(p.sea().is_none());
        run(&mut p, 180, 0.0, -1.0);
        let bed = W.height(p.x, p.z);
        assert!((p.feet()[1] - bed).abs() < 0.05 && p.diving(), "{:?} {bed}", p.feet());
        assert!(p.sea() == Some(level) && p.view(&W).eye[1] < level && p.view(&W).eye[1] > bed);
        // Nothing pressed: slowly up, as long as it takes, then afloat again.
        run(&mut p, 1500, 0.0, 0.0);
        assert!((p.depth() - DRAUGHT).abs() < 0.02, "{}", p.depth());
        assert!(p.sea().is_none() && p.view(&W).eye[1] > level + 0.2);
    }

    #[test]
    fn a_hop_at_the_surface_sinks_and_comes_back() {
        let mut p = towards_the_lake(0.0);
        p.jump(true);
        let (mut top, mut low) = (f32::MIN, f32::MAX);
        for i in 0..240 {
            run(&mut p, 1, 0.0, 0.0);
            p.jump(i < 6);
            top = top.max(p.feet()[1]);
            low = low.min(p.feet()[1]);
        }
        let line = swim::level(p.x, p.z) - DRAUGHT;
        assert!(top > line + 0.25 && low < line - 0.05 && low > line - 0.8, "{top} {low} {line}");
        assert!(p.swimming() && (p.feet()[1] - line).abs() < 0.02);
    }

    #[test]
    fn forward_follows_the_look_under_water_only() {
        let mut p = towards_the_lake(0.0);
        p.step(&W, 1.0 / 60.0, [0.0, 0.0], [0.0, -0.6], 4.2);
        run(&mut p, 60, 0.3, 0.0);
        assert!(!p.diving(), "looking down at the surface does not dive");
        run(&mut p, 30, 0.0, -1.0);
        let from = p.feet()[1];
        run(&mut p, 20, 1.0, 0.0);
        assert!(p.feet()[1] < from - 0.1, "{from} {:?}", p.feet());
    }

    #[test]
    fn pushing_forward_moves_towards_the_heading() {
        let mut p = Player::new(&W);
        for _ in 0..60 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.0);
        }
        assert!(p.z < -3.0 && p.x.abs() < 1.0, "{} {}", p.x, p.z);
    }

    #[test]
    fn the_sprint_builds_up_past_the_run_and_brakes() {
        let mut p = Player::new(&W);
        p.place(&W, -40.0, -44.0, 0.0, 0.0);
        let go = |p: &mut Player, frames: u32, stick: f32| {
            for _ in 0..frames {
                p.step(&W, 1.0 / 60.0, [0.0, stick], [0.0, 0.0], 4.2);
            }
            p.speed()
        };
        // Running straight for long is not a sprint.
        assert!((go(&mut p, 150, 1.0) - 4.2).abs() < 0.05);
        assert!(p.rush() < 0.01);
        p.sprint(true);
        let soon = go(&mut p, 12, 1.0);
        assert!(soon > 4.5 && soon < 6.0, "{soon}");
        assert!((go(&mut p, 90, 1.0) - 4.2 * SPRINT).abs() < 0.05);
        assert!(p.rush() > 0.9);
        p.sprint(false);
        assert!((go(&mut p, 30, 1.0) - 4.2).abs() < 0.05);
        assert!(go(&mut p, 30, 0.0) < 0.01);
        assert!(!p.take_bump(), "open ground");
    }

    #[test]
    fn a_sprint_turns_as_quickly_as_the_legs_grip() {
        let mut p = Player::new(&W);
        p.place(&W, -40.0, -44.0, 0.0, 0.0);
        p.sprint(true);
        for _ in 0..120 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.2);
        }
        for _ in 0..60 {
            p.step(&W, 1.0 / 60.0, [1.0, 0.0], [0.0, 0.0], 4.2);
        }
        assert!(p.velocity[0] > 6.0 && p.velocity[1].abs() < 0.3, "{:?}", p.velocity);
    }

    #[test]
    fn the_trial_path_is_dry_and_smooth() {
        let mut last = path(0.0).0;
        for i in 1..1200 {
            let p = path(i as f32 * 0.1).0;
            assert!(W.height(p[0], p[1]) > 0.35, "{p:?}");
            assert!((p[0] - last[0]).hypot(p[1] - last[1]) < 0.8);
            last = p;
        }
    }
}
