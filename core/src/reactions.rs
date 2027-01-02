//! What makes Pompli react: situations, priorities, delays, no repetition.
//! The table and the rules: `docs/design/reactions.md`. Fixed arrays, `O(1)` a
//! frame, no allocation.

use crate::pompli::Reaction;

/// Seconds without moving or jumping before he dozes off.
pub const IDLE_AFTER: f32 = 45.0;
/// Inhabitants remembered one by one.
pub const RESIDENTS: usize = 64;
/// Seconds between two greetings, whoever they are.
const RESIDENT_GAP: f32 = 12.0;
/// Seconds a situation may wait past its delay before it is forgotten.
const EXPIRY: f32 = 1.5;
const KINDS: usize = 10;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Situation {
    HardFall,
    Fall,
    WallBump,
    PushWall,
    HighJump,
    Water,
    /// An inhabitant came near: which one.
    Resident(u8),
    Door,
    /// Nothing sends it yet: the game has no night.
    Night,
    LongIdle,
}

#[derive(Clone, Copy, Debug)]
pub struct Rule {
    pub reaction: Reaction,
    pub priority: u8,
    pub delay: f32,
    pub cooldown: f32,
}

impl Situation {
    pub fn rule(self) -> Rule {
        let (reaction, priority, delay, cooldown) = match self {
            Self::HardFall => (Reaction::Fear, 9, 0.15, 6.0),
            Self::WallBump => (Reaction::Sad, 8, 0.0, 5.0),
            Self::Fall => (Reaction::Surprise, 8, 0.15, 6.0),
            Self::PushWall => (Reaction::Effort, 7, 0.35, 0.0),
            Self::HighJump => (Reaction::Joy, 4, 0.1, 20.0),
            Self::Water => (Reaction::Laugh, 4, 0.1, 30.0),
            Self::Resident(_) => (Reaction::Shy, 3, 0.4, 45.0),
            Self::Door => (Reaction::Curious, 2, 0.3, 40.0),
            Self::Night => (Reaction::Curious, 2, 1.0, 600.0),
            Self::LongIdle => (Reaction::Sleep, 1, 0.0, 0.0),
        };
        Rule { reaction, priority, delay, cooldown }
    }

    /// Where its cooldown is kept.
    fn slot(self) -> usize {
        match self {
            Self::HardFall => 0,
            Self::Fall => 1,
            Self::WallBump => 2,
            Self::PushWall => 3,
            Self::HighJump => 4,
            Self::Water => 5,
            Self::Resident(_) => 6,
            Self::Door => 7,
            Self::Night => 8,
            Self::LongIdle => 9,
        }
    }
}

pub struct Director {
    clock: f32,
    /// Clock from which each situation may play again.
    ready: [f32; KINDS],
    resident_ready: [f32; RESIDENTS],
    /// The one waiting and for how long.
    pending: Option<(Situation, f32)>,
}

impl Default for Director {
    fn default() -> Self {
        Self { clock: 0.0, ready: [0.0; KINDS], resident_ready: [0.0; RESIDENTS], pending: None }
    }
}

impl Director {
    fn ready_at(&mut self, s: Situation) -> &mut f32 {
        match s {
            Situation::Resident(i) => &mut self.resident_ready[usize::from(i) % RESIDENTS],
            _ => &mut self.ready[s.slot()],
        }
    }

    pub fn notice(&mut self, s: Situation) {
        if self.clock < *self.ready_at(s) || matches!(s, Situation::Resident(_)) && self.clock < self.ready[s.slot()] {
            return;
        }
        if self.pending.is_none_or(|(p, _)| p != s && s.rule().priority >= p.rule().priority) {
            self.pending = Some((s, 0.0));
        }
    }

    /// The cause has gone before he reacted.
    pub fn forget(&mut self, s: Situation) {
        if self.pending.is_some_and(|(p, _)| p == s) {
            self.pending = None;
        }
    }

    /// One frame. `playing`: priority of the reaction under way. Returns the
    /// rule to start now.
    pub fn step(&mut self, dt: f32, airborne: bool, playing: Option<u8>) -> Option<Rule> {
        self.clock += dt;
        let (s, age) = self.pending.as_mut()?;
        *age += dt;
        let (s, age, rule) = (*s, *age, s.rule());
        if age >= rule.delay && !airborne && playing.is_none_or(|p| rule.priority > p) {
            self.pending = None;
            *self.ready_at(s) = self.clock + rule.cooldown;
            if matches!(s, Situation::Resident(_)) {
                self.ready[s.slot()] = self.clock + RESIDENT_GAP;
            }
            return Some(rule);
        }
        if age > rule.delay + EXPIRY {
            self.pending = None;
        }
        None
    }

    /// Drops what waits (teleport).
    pub fn clear(&mut self) {
        self.pending = None;
    }
}
