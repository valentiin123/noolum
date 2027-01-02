//! The fingers. Left part of the screen: the stick. Right part: the first
//! finger turns the camera and jumps with a tap, or when held still; any other
//! finger on the right jumps as soon as it touches. Points and seconds.

/// Share of the width that belongs to the stick.
const LEFT: f32 = 0.45;
/// Travel of the stick from the centre.
const REACH: f32 = 55.0;
/// Sprint: the thumb pulled this far past `REACH` (as a share of it), until it
/// comes back under the second.
const SPRINT_ON: f32 = 1.7;
const SPRINT_OFF: f32 = 1.35;
/// A tap: lifted this soon, never this far from where it landed.
const TAP_TIME: f64 = 0.3;
const TAP_SLIP: f32 = 18.0;
/// A finger held still this long jumps, and holds the jump until lifted.
const HOLD: f64 = 0.18;
const STILL: f32 = 12.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Phase {
    Began,
    Moved,
    Ended,
    Cancelled,
}

#[derive(Clone, Copy, Debug)]
struct Finger {
    id: u64,
    start: [f32; 2],
    at: [f32; 2],
    since: f64,
    /// Furthest it has been from its start.
    slip: f32,
    jumping: bool,
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Read {
    /// Right and forward, -1..1.
    pub stick: [f32; 2],
    /// Points dragged since the last read, right and up.
    pub drag: [f32; 2],
    pub jump: bool,
    pub touched: bool,
    pub sprint: bool,
}

#[derive(Default)]
pub struct Touches {
    stick: Option<Finger>,
    look: Option<Finger>,
    extra: Option<u64>,
    drag: [f32; 2],
    /// A jump asked and not yet read: a tap between two frames is not lost.
    asked: bool,
    sprint: bool,
}

impl Touches {
    pub fn event(&mut self, id: u64, phase: Phase, at: [f32; 2], width: f32, time: f64) {
        let finger = Finger { id, start: at, at, since: time, slip: 0.0, jumping: false };
        if phase == Phase::Began {
            if at[0] < width * LEFT {
                self.stick.get_or_insert(finger);
            } else if self.look.is_none() {
                self.look = Some(finger);
            } else {
                self.extra = Some(id);
                self.asked = true;
            }
            return;
        }
        let lifted = matches!(phase, Phase::Ended | Phase::Cancelled);
        if let Some(f) = self.stick.as_mut().filter(|f| f.id == id) {
            f.at = at;
            if lifted {
                self.stick = None;
            }
        } else if let Some(f) = self.look.as_mut().filter(|f| f.id == id) {
            self.drag[0] += at[0] - f.at[0];
            self.drag[1] += f.at[1] - at[1];
            f.at = at;
            f.slip = f.slip.max((at[0] - f.start[0]).hypot(at[1] - f.start[1]));
            if lifted {
                if phase == Phase::Ended && !f.jumping && f.slip <= TAP_SLIP && time - f.since <= TAP_TIME {
                    self.asked = true;
                }
                self.look = None;
            }
        } else if self.extra == Some(id) && lifted {
            self.extra = None;
        }
    }

    /// As of the last `read`.
    pub fn sprinting(&self) -> bool {
        self.sprint
    }

    /// Forgets every finger (the game left the screen).
    pub fn clear(&mut self) {
        *self = Self::default();
    }

    /// What the fingers ask of this frame.
    pub fn read(&mut self, time: f64) -> Read {
        if let Some(f) = self.look.as_mut()
            && !f.jumping
            && f.slip < STILL
            && time - f.since >= HOLD
        {
            f.jumping = true;
        }
        let stick = self.stick.map_or([0.0; 2], |f| {
            let v = [(f.at[0] - f.start[0]) / REACH, (f.start[1] - f.at[1]) / REACH];
            let long = v[0].hypot(v[1]).max(1.0);
            [v[0] / long, v[1] / long]
        });
        let pull = self.stick.map_or(0.0, |f| (f.at[0] - f.start[0]).hypot(f.at[1] - f.start[1]) / REACH);
        self.sprint = pull >= if self.sprint { SPRINT_OFF } else { SPRINT_ON };
        Read {
            sprint: self.sprint,
            stick,
            drag: std::mem::take(&mut self.drag),
            jump: std::mem::take(&mut self.asked) || self.look.is_some_and(|f| f.jumping) || self.extra.is_some(),
            touched: self.stick.is_some() || self.look.is_some() || self.extra.is_some(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Phase::*, *};

    const W: f32 = 844.0;

    #[test]
    fn a_tap_on_the_right_jumps_once_even_between_two_frames() {
        let mut t = Touches::default();
        t.event(1, Began, [700.0, 200.0], W, 0.0);
        t.event(1, Moved, [706.0, 195.0], W, 0.05);
        t.event(1, Ended, [706.0, 195.0], W, 0.1);
        assert!(t.read(0.11).jump);
        assert!(!t.read(0.13).jump);
    }

    #[test]
    fn it_jumps_while_the_left_thumb_steers_and_the_stick_stays() {
        let mut t = Touches::default();
        t.event(1, Began, [100.0, 300.0], W, 0.0);
        t.event(1, Moved, [100.0, 200.0], W, 0.5);
        t.event(2, Began, [700.0, 200.0], W, 1.0);
        t.event(2, Ended, [701.0, 200.0], W, 1.08);
        let r = t.read(1.1);
        assert!(r.jump && r.touched && r.stick == [0.0, 1.0] && r.drag[1] == 0.0, "{r:?}");
        assert_eq!(t.read(1.12).stick, [0.0, 1.0]);
    }

    #[test]
    fn the_sprint_needs_a_long_pull_and_holds_a_little() {
        let mut t = Touches::default();
        t.event(1, Began, [100.0, 300.0], W, 0.0);
        for (y, want) in [(245.0, false), (215.0, false), (200.0, true), (220.0, true), (235.0, false), (215.0, false)] {
            t.event(1, Moved, [100.0, y], W, 0.1);
            assert_eq!(t.read(0.1).sprint, want, "{y}");
        }
        t.event(1, Moved, [100.0, 100.0], W, 0.2);
        assert!(t.read(0.2).sprint);
        t.event(1, Ended, [100.0, 100.0], W, 0.3);
        assert!(!t.read(0.3).sprint);
    }

    #[test]
    fn turning_the_camera_does_not_jump() {
        let mut t = Touches::default();
        t.event(1, Began, [600.0, 200.0], W, 0.0);
        for k in 1..30 {
            let time = f64::from(k) / 60.0;
            t.event(1, Moved, [600.0 + 8.0 * k as f32, 200.0], W, time);
            assert!(!t.read(time).jump);
        }
        t.event(1, Ended, [832.0, 200.0], W, 0.5);
        assert!(!t.read(0.52).jump);
        // A quick flick neither.
        t.event(2, Began, [600.0, 200.0], W, 1.0);
        t.event(2, Ended, [660.0, 200.0], W, 1.1);
        let r = t.read(1.11);
        assert!(!r.jump && r.drag == [60.0, 0.0], "{r:?}");
    }

    #[test]
    fn a_still_finger_holds_the_jump_and_a_second_one_jumps_at_once() {
        let mut t = Touches::default();
        t.event(1, Began, [700.0, 200.0], W, 0.0);
        assert!(!t.read(0.1).jump);
        assert!(t.read(0.2).jump && t.read(0.5).jump);
        t.event(1, Ended, [700.0, 200.0], W, 0.6);
        assert!(!t.read(0.61).jump);
        // Turning with one finger, jumping with another.
        t.event(2, Began, [600.0, 200.0], W, 1.0);
        t.event(2, Moved, [650.0, 200.0], W, 1.05);
        t.event(3, Began, [760.0, 300.0], W, 1.1);
        assert!(t.read(1.11).jump);
        t.event(3, Ended, [760.0, 300.0], W, 1.4);
        t.event(2, Moved, [700.0, 200.0], W, 1.41);
        let r = t.read(1.42);
        assert!(!r.jump && r.drag == [50.0, 0.0], "{r:?}");
    }

    #[test]
    fn a_cancelled_touch_does_nothing() {
        let mut t = Touches::default();
        t.event(1, Began, [700.0, 200.0], W, 0.0);
        t.event(1, Cancelled, [700.0, 200.0], W, 0.05);
        let r = t.read(0.06);
        assert!(!r.jump && !r.touched);
    }
}
