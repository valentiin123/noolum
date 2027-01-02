//! Where the walker may stand, on any number of levels. A position is only ever
//! taken when it is free, so the walker cannot end up inside a shape or shut in
//! by two of them. No allocation; a step costs a few passes over some 300 boxes.

use super::{Block, DOOR_RADIUS, DOOR_REACH, INDOOR_RADIUS, PLAYER_RADIUS, STOREY_RADIUS, Site, WALL_RADIUS};

/// Highest rise walked onto without jumping, in the street.
pub const STEP: f32 = 0.3;
/// The same on built floors and stairs: enough to get onto the side of the first
/// steps, where a flight starts against a wall with no room in front of it.
pub const INNER_STEP: f32 = 0.25;
/// Highest drop walked off: beyond it an edge holds like a railing. Never more
/// than what can be walked up again, so that no walk is one way.
const DROP: f32 = INNER_STEP - 0.01;
/// Furthest a fall is nudged out of a shape it comes down on.
const PUSH: f32 = 0.2;
const FIT_PASSES: u32 = 4;
/// The body is never drawn narrower than this share of its width.
const NARROWEST: f32 = 0.7;
/// How far the body is from a box it touches, as the move that separates them.
/// Corners are round, so a body that meets a door jamb is led into the door.
fn contact(b: &Block, x: f32, z: f32, radius: f32) -> Option<(f32, f32)> {
    let p = b.local(x, z);
    let over = [(p[0].abs() - b.half[0]).max(0.0), (p[1].abs() - b.half[1]).max(0.0)];
    // Out on one axis alone: out, without the square root.
    if over[0] >= radius || over[1] >= radius {
        return None;
    }
    let d = over[0].hypot(over[1]);
    if d >= radius {
        return None;
    }
    let mut push = [0.0; 2];
    if d > 1e-5 {
        let k = (radius - d) / d;
        push = [over[0] * k * p[0].signum(), over[1] * k * p[1].signum()];
    } else {
        // The axis is inside: out by the nearest face.
        let deep = [b.half[0] + radius - p[0].abs(), b.half[1] + radius - p[1].abs()];
        let k = usize::from(deep[1] < deep[0]);
        push[k] = deep[k] * p[k].signum();
    }
    Some((b.cos * push[0] + b.sin * push[1], -b.sin * push[0] + b.cos * push[1]))
}

/// Whether a body of `radius` at `(x, z)` overlaps `b`.
fn touches(b: &Block, x: f32, z: f32, radius: f32) -> bool {
    let p = b.local(x, z);
    (p[0].abs() - b.half[0]).max(0.0).hypot((p[1].abs() - b.half[1]).max(0.0)) < radius - 0.004
}

/// `dx.hypot(dz) < d`, the square root only for what is near on both axes.
fn closer(dx: f32, dz: f32, d: f32) -> bool {
    dx.abs() < d && dz.abs() < d && dx.hypot(dz) < d
}

/// Height of the walker, from its feet.
pub const HEIGHT: f32 = 0.9;

/// A walkable surface above or inside the ground: a floor or a landing
/// (`rise` 0), or a flight of stairs whose top goes from `block.height[1] - rise`
/// at local -z to `block.height[1]` at local +z. `block.height[0]` is the
/// underside of a floor. `holes` are cut out of floors of the same height.
pub struct Deck {
    pub(super) block: Block,
    pub(super) rise: f32,
}

impl Deck {
    fn top(&self, holes: &[Block], x: f32, z: f32) -> Option<f32> {
        let p = self.block.local(x, z);
        if p[0].abs() > self.block.half[0] || p[1].abs() > self.block.half[1] {
            return None;
        }
        let holed = self.rise == 0.0 && holes.iter().any(|h| (h.height[1] - self.block.height[1]).abs() < 0.01 && overlaps(h, x, z, 0.0));
        let along = (p[1] / self.block.half[1].max(1e-3) + 1.0) * 0.5;
        (!holed).then(|| self.block.height[1] - self.rise * (1.0 - along))
    }
}

/// Whether a body standing at `feet` meets the height range of `b`.
fn level(b: &Block, feet: f32) -> bool {
    b.height[0] < feet + HEIGHT && b.height[1] > feet + STEP
}

fn overlaps(b: &Block, x: f32, z: f32, radius: f32) -> bool {
    let p = b.local(x, z);
    p[0].abs() < b.half[0] + radius - 0.004 && p[1].abs() < b.half[1] + radius - 0.004
}

impl Site {
    /// Every upright shape near `(x, z)` at this height, with the radius to keep.
    fn solids(&self, x: f32, z: f32, feet: f32) -> impl Iterator<Item = (&Block, f32)> {
        // In the way through a door walls are kept at the door's radius.
        let door = self.rooms.iter().any(|r| closer(x - r.door_at[0], z - r.door_at[1], DOOR_REACH));
        let (wall, storey) = if door { (DOOR_RADIUS, DOOR_RADIUS) } else { (WALL_RADIUS, STOREY_RADIUS) };
        let rooms = self
            .rooms
            .iter()
            .filter(move |r| closer(r.inside.x - x, r.inside.z - z, 8.0))
            // Walls hold until the storey above takes over, halfway up a flight too.
            .flat_map(move |r| {
                let walls = r.walls.iter().filter(move |b| b.height[0] < feet + HEIGHT && b.height[1] > feet - 0.05);
                let furniture = r.furniture.iter().filter(move |b| level(b, feet));
                walls.map(move |b| (b, wall)).chain(furniture.map(|b| (b, INDOOR_RADIUS)))
            });
        // Upper storeys: walls and railings of whoever has their feet in them, or
        // a step below: a rail beside the last treads is met before, not inside.
        let storeys = self.storeys.iter().filter(move |b| feet >= b.height[0] - INNER_STEP && feet < b.height[1]).map(move |b| (b, storey));
        let lintels = self.lintels.iter().filter(move |b| level(b, feet)).map(|b| (b, INDOOR_RADIUS));
        self.boxes.iter().filter(move |b| level(b, feet)).map(|b| (b, PLAYER_RADIUS)).chain(rooms).chain(storeys).chain(lintels)
    }

    fn tops<'a>(&'a self, x: f32, z: f32) -> impl Iterator<Item = f32> + 'a {
        self.decks.iter().filter_map(move |d| d.top(&self.holes, x, z))
    }

    /// The height stood on at `(x, z)` by someone whose feet are at `feet`: the
    /// highest surface not above a step, `land` standing for the ground itself.
    pub fn support(&self, x: f32, z: f32, feet: f32, land: f32) -> f32 {
        let ground = self.surface(x, z).unwrap_or(land);
        self.tops(x, z).filter(|&t| t <= feet + INNER_STEP).fold(ground, f32::max)
    }

    /// The lowest ceiling above someone at `(x, z, feet)`.
    pub fn ceiling(&self, x: f32, z: f32, feet: f32) -> f32 {
        let floors = self.decks.iter().filter(|d| d.rise == 0.0 && d.top(&self.holes, x, z).is_some()).map(|d| d.block.height[0]);
        let rooms = self
            .volumes
            .iter()
            .filter(|v| overlaps(v, x, z, 0.0) && feet >= v.height[0] - 0.1 && feet < v.height[1])
            .map(|v| v.height[1]);
        let doors = self.lintels.iter().filter(|b| overlaps(b, x, z, INDOOR_RADIUS)).map(|b| b.height[0]);
        floors.chain(rooms).chain(doors).filter(|&c| c >= feet + HEIGHT - 0.05).fold(f32::INFINITY, f32::min)
    }

    /// Where to draw a body wider than the walker's radius so that it stays
    /// out of what is around: the offset from its axis, and its width (1, or
    /// less between two shapes closer than it is wide). `half` is its half width
    /// and half depth, `heading` where it faces. Never moves the walker.
    pub fn fit(&self, x: f32, z: f32, feet: f32, heading: f32, half: [f32; 2]) -> ([f32; 2], f32) {
        let (sin, cos) = heading.sin_cos();
        // Half extent of the body, an ellipse, towards the unit vector (nx, nz).
        let reach = |nx: f32, nz: f32| (half[0] * (nx * cos - nz * sin)).hypot(half[1] * (nx * sin + nz * cos));
        let most = half[0].max(half[1]);
        let (mut px, mut pz, mut wide) = (x, z, 1.0_f32);
        // What every pass has asked for, along x and along z.
        let (mut low, mut high) = ([f32::NEG_INFINITY; 2], [f32::INFINITY; 2]);
        for pass in 0..=FIT_PASSES {
            // The deepest way in from each side: +x, -x, +z, -z.
            let mut deep = [0.0_f32; 4];
            wide = 1.0;
            // `push` is the move that takes a disc of `most` out of one shape.
            let mut meet = |push: (f32, f32)| {
                let len = push.0.hypot(push.1);
                if len < 1e-5 {
                    return;
                }
                let (nx, nz) = (push.0 / len, push.1 / len);
                let (d, h) = ((most - len).max(0.0), reach(nx, nz));
                if d < h {
                    wide = wide.min(d / h);
                    for (side, v) in [nx, -nx, nz, -nz].into_iter().enumerate() {
                        deep[side] = deep[side].max((h - d) * v);
                    }
                }
            };
            for (b, _) in self.solids(px, pz, feet) {
                if let Some(push) = contact(b, px, pz, most) {
                    meet(push);
                }
            }
            for &[cx, cz, radius] in &self.circles {
                let (dx, dz) = (px - cx, pz - cz);
                let r = radius + most;
                if dx.abs() >= r || dz.abs() >= r {
                    continue;
                }
                let d = dx.hypot(dz);
                if d < r && d > 1e-4 && feet < self.surface(cx, cz).unwrap_or(feet) + 1.5 {
                    meet((dx / d * (r - d), dz / d * (r - d)));
                }
            }
            if !self.at_home(px, pz)
                && let Some(push) = self.voxel_contact(px, pz, feet, most)
            {
                meet(push);
            }
            if pass == FIT_PASSES || deep == [0.0; 4] {
                break;
            }
            // As near the axis as both sides allow; halfway if they cannot.
            let mut at = [px, pz];
            for (k, (axis, own)) in at.iter_mut().zip([x, z]).enumerate() {
                if deep[2 * k] > 0.0 {
                    low[k] = low[k].max(*axis + deep[2 * k]);
                }
                if deep[2 * k + 1] > 0.0 {
                    high[k] = high[k].min(*axis - deep[2 * k + 1]);
                }
                *axis = if low[k] > high[k] { (low[k] + high[k]) * 0.5 } else { own.clamp(low[k], high[k]) };
            }
            [px, pz] = at;
        }
        ([px - x, pz - z], wide.max(NARROWEST))
    }

    /// Whether the walker may be at `(x, z)` with its feet at `feet`.
    /// Water is out of bounds here: the routes of robot and inhabitants.
    pub fn free(&self, x: f32, z: f32, feet: f32) -> bool {
        !self.watery(x, z) && self.passable(x, z, feet)
    }

    /// The same for the player, who may go in the water (`swim.rs`).
    pub fn passable(&self, x: f32, z: f32, feet: f32) -> bool {
        if self.outside(x, z) > 2.0 {
            return true;
        }
        !self.in_solid(x, feet, z) && self.surface(x, z).is_none_or(|g| g <= feet + STEP)
            // A floor or a flight at body height: its edge, its side.
            && !self.tops(x, z).any(|t| t > feet + INNER_STEP && t < feet + HEIGHT)
            && !self.circles.iter().any(|&[cx, cz, r]| feet < self.surface(cx, cz).unwrap_or(feet) + 1.5 && (x - cx).hypot(z - cz) < r + PLAYER_RADIUS - 0.004)
            && !self.solids(x, z, feet).any(|(b, r)| touches(b, x, z, r))
            && (self.at_home(x, z) || self.voxel_contact(x, z, feet, PLAYER_RADIUS).is_none())
    }

    /// Free, and for someone on the ground, not off the edge of something high.
    fn allowed(&self, x: f32, z: f32, feet: f32, grounded: bool) -> bool {
        if !self.passable(x, z, feet) {
            return false;
        }
        if !grounded || self.outside(x, z) > 0.0 {
            return true;
        }
        // Free at the height stepped to as well: a rail that starts just above
        // the last stair is never stepped into (and then pushed through).
        let to = self.support(x, z, feet, feet);
        (to >= feet - DROP || to < crate::swim::level(x, z) - crate::swim::DRAUGHT) && (to == feet || self.passable(x, z, to))
    }

    /// `(x, z)` pushed out of the shapes it overlaps.
    fn pushed(&self, mut x: f32, mut z: f32, feet: f32) -> (f32, f32) {
        for _ in 0..4 {
            let from = (x, z);
            for &[cx, cz, radius] in &self.circles {
                if feet >= self.surface(cx, cz).unwrap_or(feet) + 1.5 {
                    continue;
                }
                let (dx, dz) = (x - cx, z - cz);
                let (d, r) = (dx.hypot(dz), radius + PLAYER_RADIUS);
                if d < r && d > 1e-4 {
                    (x, z) = (cx + dx / d * r, cz + dz / d * r);
                }
            }
            for (b, r) in self.solids(x, z, feet) {
                if let Some((dx, dz)) = contact(b, x, z, r) {
                    (x, z) = (x + dx, z + dz);
                }
            }
            if !self.at_home(x, z)
                && let Some((dx, dz)) = self.voxel_contact(x, z, feet, PLAYER_RADIUS)
            {
                (x, z) = (x + dx, z + dz);
            }
            if (x, z) == from {
                break;
            }
        }
        (x, z)
    }

    /// One short move (under the radius of the walker), sliding along what is in
    /// the way. Returns a free position, or the one it started from.
    pub fn walk(&self, x: f32, z: f32, feet: f32, dx: f32, dz: f32) -> (f32, f32) {
        if !self.passable(x, z, feet) {
            // Just inside a shape: out by the shortest way before looking far.
            let (px, pz) = self.pushed(x, z, feet);
            if (px - x).hypot(pz - z) <= PUSH && self.passable(px, pz, feet) {
                return (px, pz);
            }
            return self.nearest_free(x, z, feet);
        }
        let grounded = self.outside(x, z) == 0.0 && feet - self.support(x, z, feet, feet) < 0.05;
        // Straight and pushed back; then turned more and more, both ways, which
        // runs along walls the push cannot solve and slips round corners.
        const TURNS: [(f32, f32); 7] = [(1.0, 0.0), (0.866, 0.5), (0.866, -0.5), (0.5, 0.866), (0.5, -0.866), (0.17, 0.985), (0.17, -0.985)];
        let mut shut = None;
        for (c, s) in TURNS {
            let (mx, mz) = ((dx * c - dz * s) * c, (dx * s + dz * c) * c);
            let (px, pz) = self.pushed(x + mx, z + mz, feet);
            // Never backwards: a corner does not throw the walker about.
            if (px - x).hypot(pz - z) <= dx.hypot(dz) * 1.5 && (px - x) * dx + (pz - z) * dz >= 0.0 && self.allowed(px, pz, feet, grounded)
                && (!self.enters((x, feet, z), (px, feet, pz)) || *shut.get_or_insert_with(|| self.shut_in(x, z, feet)))
            {
                return (px, pz);
            }
        }
        (x, z)
    }

    /// Where a move that changed the height, from `before` to `now` (x, feet,
    /// z), may end: there if it is free and nothing was entered; else at the new
    /// height in the old place, or pushed out of the shapes; else, going up, not
    /// at all. Going down with nowhere to go, gravity wins.
    pub fn landing(&self, before: (f32, f32, f32), now: (f32, f32, f32)) -> (f32, f32, f32) {
        let may = |p: (f32, f32, f32)| {
            // Not over something thin either: the half way is free too.
            !self.enters(before, p) && self.passable(p.0, p.2, p.1) && self.passable((before.0 + p.0) * 0.5, (before.2 + p.2) * 0.5, p.1)
        };
        if may(now) {
            return now;
        }
        let back = (before.0, now.1, before.2);
        if may(back) {
            return back;
        }
        let (px, pz) = self.pushed(now.0, now.2, now.1);
        if (px - before.0).hypot(pz - before.2) <= PUSH && may((px, now.1, pz)) {
            return (px, now.1, pz);
        }
        // A ledge or a corner caught on the way is slid off, as far as 0.15 m
        // (camera-mouvement.md, "Coin au plafond ou rebord").
        for r in [0.08, 0.15] {
            for k in 0..8 {
                let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
                let p = (now.0 + r * c, now.1, now.2 + r * s);
                if may(p) {
                    return p;
                }
            }
        }
        // Falling into something (a rail, the lip of a floor): land further
        // out, on the first free ring round the arrival.
        if now.1 <= before.1 && (self.enters(before, now) || before.1 - now.1 > 0.04) {
            for r in [0.2, 0.25, 0.3, 0.4] {
                for k in 0..16 {
                    let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_8).sin_cos();
                    let p = (now.0 + r * c, now.1, now.2 + r * s);
                    if may(p) {
                        return p;
                    }
                }
            }
        }
        if now.1 > before.1 && self.passable(before.0, before.2, before.1) { before } else { now }
    }

    /// Whether the straight way there, at this height, enters nothing.
    fn clear(&self, from: (f32, f32), to: (f32, f32), feet: f32) -> bool {
        let steps = ((to.0 - from.0).hypot(to.1 - from.1) / 0.08).ceil().max(1.0) as u32;
        let at = |i: u32| {
            let t = i as f32 / steps as f32;
            (from.0 + (to.0 - from.0) * t, feet, from.1 + (to.1 - from.1) * t)
        };
        // Once out in the open, nothing shut is gone through again.
        let mut open = false;
        (0..steps).all(|i| {
            let (x, feet, z) = at(i + 1);
            let free = self.passable(x, z, feet);
            let through = open && !free;
            open |= free;
            !through && !self.enters(at(i), at(i + 1))
        })
    }

    /// Whether the voxel rule leaves no straight way of 0.4 m out of here. Such
    /// a pocket lifts the rule: a wall gone through is bad, a walker shut in
    /// for good is worse.
    fn shut_in(&self, x: f32, z: f32, feet: f32) -> bool {
        // Judged on the floor below: a jump does not open a pocket.
        let feet = self.support(x, z, feet, feet);
        !(0..8).any(|k| {
            let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
            let at = |i: u32| (x + c * 0.08 * i as f32, feet, z + s * 0.08 * i as f32);
            // The bits first: the shapes are the dear part.
            (1..=5).all(|i| !self.enters(at(i - 1), at(i))) && (1..=5).all(|i| self.passable(at(i).0, at(i).2, feet))
        })
    }

    /// Whether there is no walking 1 m away from here: a slot between shapes,
    /// that only a jump leads into. Flood over 0.1 m cells, at most 441 of
    /// them; in the open it ends after a few dozen.
    fn sealed(&self, x: f32, z: f32, feet: f32) -> bool {
        const R: i32 = 10;
        const SIDE: usize = 2 * R as usize + 1;
        let mut seen = [false; SIDE * SIDE];
        let mut stack = [(0_i32, 0_i32); SIDE * SIDE];
        let mut len = 1;
        seen[SIDE * SIDE / 2] = true;
        while len > 0 {
            len -= 1;
            let (i, j) = stack[len];
            for (a, b) in [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)] {
                let (i, j) = (i + a, j + b);
                if i.abs() >= R || j.abs() >= R {
                    if self.passable(x + i as f32 * 0.1, z + j as f32 * 0.1, feet) {
                        return false;
                    }
                    continue;
                }
                let at = (j + R) as usize * SIDE + (i + R) as usize;
                if !seen[at] && self.passable(x + i as f32 * 0.1, z + j as f32 * 0.1, feet) {
                    seen[at] = true;
                    stack[len] = (i, j);
                    len += 1;
                }
            }
        }
        true
    }

    /// Where someone who just landed stands: there, or, out of a slot with no
    /// way out, the closest open place.
    pub fn out_of_slot(&self, x: f32, z: f32, feet: f32) -> (f32, f32) {
        if !self.sealed(x, z, feet) {
            return (x, z);
        }
        let rings = || {
            (2..10).flat_map(|ring| (0..16).map(move |k| {
                let (r, (s, c)) = (ring as f32 * 0.1, (k as f32 * std::f32::consts::FRAC_PI_8).sin_cos());
                (x + r * c, z + r * s)
            }))
        };
        let open = |p: &(f32, f32)| self.passable(p.0, p.1, feet) && !self.sealed(p.0, p.1, feet);
        // Without going into anything if there is such a way.
        rings().find(|p| open(p) && self.clear((x, z), *p, feet)).unwrap_or((x, z))
    }

    /// Whether the centre of a walker would be inside something, not only closer
    /// to it than its radius.
    fn walled(&self, x: f32, z: f32, feet: f32) -> bool {
        self.in_solid(x, feet, z)
            || self.circles.iter().any(|&[cx, cz, r]| feet < self.surface(cx, cz).unwrap_or(feet) + 1.5 && (x - cx).hypot(z - cz) < r)
            || self.solids(x, z, feet).any(|(b, _)| touches(b, x, z, 0.005))
    }

    /// Whether the straight way there, every 2 cm, keeps the centre out of
    /// shapes and water, over nothing more than a step down. `clear` lets a way
    /// start through what is not `free`, a thin fence included.
    fn level_and_unwalled(&self, from: (f32, f32), to: (f32, f32), feet: f32) -> bool {
        let steps = ((to.0 - from.0).hypot(to.1 - from.1) / 0.02).ceil().max(1.0) as u32;
        (1..=steps).all(|i| {
            let t = i as f32 / steps as f32;
            let (x, z) = (from.0 + (to.0 - from.0) * t, from.1 + (to.1 - from.1) * t);
            !self.walled(x, z, feet)
                && (self.flag(x, z) & 2 == 0 || self.on_bridge(x, z))
                && self.support(x, z, feet, feet) >= feet - DROP
        })
    }

    /// `(x, z)`, or, from a wedge (fewer than 3 of the 8 places 6 cm around it
    /// are free), the nearest open place within 0.9 m reached in a straight line
    /// that never takes the centre into a shape, into water or over a drop. Asked only of a walker that did not move at all:
    /// against a wall or in a room corner it ends after a few `free`.
    pub fn out_of_wedge(&self, x: f32, z: f32, feet: f32) -> (f32, f32) {
        let open = |p: (f32, f32)| {
            (0..8)
                .filter(|&k| {
                    let (s, c) = (k as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
                    self.free(p.0 + 0.06 * c, p.1 + 0.06 * s, feet)
                })
                .nth(2)
                .is_some()
        };
        if open((x, z)) {
            return (x, z);
        }
        (2..10)
            .flat_map(|ring| (0..16).map(move |k| {
                let (r, (s, c)) = (ring as f32 * 0.1, (k as f32 * std::f32::consts::FRAC_PI_8).sin_cos());
                (x + r * c, z + r * s)
            }))
            .find(|&p| self.free(p.0, p.1, feet) && open(p) && self.clear((x, z), p, feet) && self.level_and_unwalled((x, z), p, feet))
            .unwrap_or((x, z))
    }

    /// The closest free place, searched on growing rings: one reached without
    /// going through anything if there is one.
    pub fn nearest_free(&self, x: f32, z: f32, feet: f32) -> (f32, f32) {
        if self.passable(x, z, feet) {
            return (x, z);
        }
        let rings = || {
            (1..60).flat_map(move |ring| {
                (0..24).map(move |k| {
                    let (r, (s, c)) = (ring as f32 * 0.1, (k as f32 * std::f32::consts::TAU / 24.0).sin_cos());
                    (x + r * c, z + r * s)
                })
            })
        };
        let free = |p: &(f32, f32)| self.passable(p.0, p.1, feet);
        rings().find(|p| free(p) && self.clear((x, z), *p, feet)).or_else(|| rings().find(free)).unwrap_or((x, z))
    }
}

#[cfg(test)]
mod tests {
    use super::super::{LEVEL, ORIGIN, tests::tiny};
    use super::*;

    /// `floors.sample()` of the art side (civilisation.md 3.7), put beside the
    /// tiny village: a 4 x 4 m house with a loft and one straight flight.
    const AT: (f32, f32) = (-12.0, -4.0);

    fn two_levels() -> Site {
        let mut s = Site::parse(&tiny()).unwrap();
        let block = |x: f32, z: f32, hx: f32, hz: f32, yaw: f32, y0: f32, y1: f32| {
            let (sin, cos) = yaw.sin_cos();
            Block { x: x + AT.0 + ORIGIN.0, z: z + AT.1 + ORIGIN.1, half: [hx, hz], sin, cos, height: [LEVEL + y0, LEVEL + y1] }
        };
        // The loft floor, its opening, the flight, the walls and the two rails.
        s.decks.push(Deck { block: block(0.0, 0.0, 2.0, 2.0, 0.0, 1.8 - 0.0, 1.8), rise: 0.0 });
        s.holes.push(block(-1.55, -0.15, 0.45, 1.05, 0.0, 1.8, 1.8));
        s.decks.push(Deck { block: block(-1.55, 0.05, 0.4, 1.25, std::f32::consts::PI, 0.045, 1.8), rise: 1.755 });
        let walls = [(0.0, -2.1, 2.2, 0.1), (-2.1, 0.0, 0.1, 2.0), (2.1, 0.0, 0.1, 2.0), (-1.3, 2.1, 0.9, 0.1), (1.3, 2.1, 0.9, 0.1)];
        for (i, &(x, z, hx, hz)) in walls.iter().enumerate() {
            s.storeys.push(block(x, z, hx, hz, 0.0, -0.015, 1.74));
            if i < 3 {
                s.storeys.push(block(x, z, hx, hz, 0.0, 1.74, 3.34));
            }
        }
        s.storeys.push(block(-1.07, -0.15, 0.03, 1.05, 0.0, 1.74, 3.34));
        s.storeys.push(block(-1.55, 0.93, 0.45, 0.03, 0.0, 1.74, 3.34));
        s.volumes.push(block(0.0, 0.0, 2.0, 2.0, 0.0, 0.045, 1.8));
        s.volumes.push(block(0.0, 0.0, 2.0, 2.0, 0.0, 1.8, 3.4));
        s
    }

    fn at(x: f32, z: f32, y: f32) -> (f32, f32, f32) {
        (x + AT.0 + ORIGIN.0, z + AT.1 + ORIGIN.1, y + LEVEL)
    }

    fn go(s: &Site, p: &mut (f32, f32, f32), dx: f32, dz: f32, steps: usize) {
        for _ in 0..steps {
            (p.0, p.1) = s.walk(p.0, p.1, p.2, dx, dz);
            p.2 = s.support(p.0, p.1, p.2, LEVEL);
        }
    }

    #[test]
    fn stairs_lead_to_the_loft_and_back_and_nothing_is_walked_off() {
        let s = two_levels();
        // In through the door, over to the foot of the stairs, up.
        let mut p = at(0.0, 3.0, 0.0);
        go(&s, &mut p, 0.0, -0.05, 26);
        go(&s, &mut p, -0.05, 0.0, 31);
        go(&s, &mut p, 0.0, -0.05, 70);
        assert!((p.2 - LEVEL - 1.8).abs() < 0.02, "{p:?}");
        let top = p;
        // Against every wall and rail, straight and aslant: it stays up there.
        for k in 0..16 {
            let (sin, cos) = (k as f32 * std::f32::consts::TAU / 16.0).sin_cos();
            go(&s, &mut p, 0.05 * cos, 0.05 * sin, 160);
            assert!(s.free(p.0, p.1, p.2), "{k} {p:?}");
            if p.2 < LEVEL + 1.7 {
                // Only the stairs lead down.
                assert!((p.0 - at(-1.55, 0.0, 0.0).0).abs() < 0.45, "{k} {p:?}");
                p = top;
            }
        }
        p = top;
        go(&s, &mut p, 0.0, 0.05, 90);
        assert!(p.2 < LEVEL + 0.1, "{p:?}");
    }

    #[test]
    fn a_walker_wedged_between_shapes_is_let_out() {
        let mut s = two_levels();
        let p = at(0.0, 6.0, 0.0);
        // Three round shapes just touching: only +z stays open, by millimetres.
        let d = 0.3 + PLAYER_RADIUS - 0.003;
        s.circles.extend([[p.0 + d, p.1, 0.3], [p.0 - d, p.1, 0.3], [p.0, p.1 - d, 0.3]]);
        assert!(s.free(p.0, p.1, p.2));
        // Pushing into the back of the wedge goes nowhere.
        assert_eq!(s.walk(p.0, p.1, p.2, 0.0, -0.06), (p.0, p.1));
        let to = s.out_of_wedge(p.0, p.1, p.2);
        assert!(s.free(to.0, to.1, p.2) && (to.0 - p.0).hypot(to.1 - p.1) >= 0.12, "{to:?}");
        // Out there, nothing more is asked; nor against a single flat side.
        assert_eq!(s.out_of_wedge(to.0, to.1, p.2), to);
        s.circles.truncate(s.circles.len() - 2);
        assert_eq!(s.out_of_wedge(p.0, p.1, p.2), (p.0, p.1));
    }

    #[test]
    fn a_wedged_walker_is_not_slid_through_a_fence() {
        let mut s = two_levels();
        let p = at(0.0, 6.0, 0.0);
        // Shut: three round shapes, and a thin fence across the open side.
        let d = 0.3 + PLAYER_RADIUS - 0.003;
        s.circles.extend([[p.0 + d, p.1, 0.3], [p.0 - d, p.1, 0.3], [p.0, p.1 - d, 0.3]]);
        s.circles.extend((-7..=7).map(|i| [p.0 + i as f32 * 0.08, p.1 + PLAYER_RADIUS + 0.047, 0.05]));
        assert!(s.free(p.0, p.1, p.2));
        assert_eq!(s.out_of_wedge(p.0, p.1, p.2), (p.0, p.1));
    }

    #[test]
    fn under_the_loft_there_is_a_ceiling_and_the_stairs_have_sides() {
        let s = two_levels();
        let p = at(0.5, 0.0, 0.045);
        assert!(s.free(p.0, p.1, p.2));
        assert_eq!(s.ceiling(p.0, p.1, p.2), LEVEL + 1.8);
        // Where the flight is at half height; further up one walks under it.
        let mut p = at(0.0, 0.5, 0.045);
        go(&s, &mut p, -0.05, 0.0, 100);
        assert!(p.0 > at(-1.15, 0.0, 0.0).0 && p.2 < LEVEL + 0.1, "{p:?}");
    }

    #[test]
    fn a_wide_body_is_drawn_clear_of_a_wall_and_squeezes_in_a_door() {
        let s = two_levels();
        let half = [0.41, 0.35];
        // Side on to the west wall (inner face at x = -2), 0.2 m from it.
        let p = at(-1.8, 1.0, 0.045);
        let ([dx, dz], wide) = s.fit(p.0, p.1, p.2, 0.0, half);
        assert!((dx - 0.21).abs() < 0.01 && dz.abs() < 0.01 && wide > 0.99, "{dx} {dz} {wide}");
        // In the 0.8 m door of the south wall, off its middle.
        let p = at(0.1, 2.1, 0.0);
        let ([dx, _], wide) = s.fit(p.0, p.1, p.2, 0.0, half);
        assert!((dx + 0.1).abs() < 0.02 && (wide - 0.4 / 0.41).abs() < 0.02, "{dx} {wide}");
    }
}
