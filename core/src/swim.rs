//! Swimming: where the water is and how a body floats in it. No drowning.
//!
//! One continuous rule: the feet rest at `max(ground, level - DRAUGHT)`. At the
//! surface a critically damped spring (exact solution, stable at any step)
//! holds them there; under water the speed eases to what is asked.
//! Cost: a few float operations per tick, no allocation, nothing per vertex.

use crate::village;
use crate::world::noise::smoothstep;
use crate::world::terrain::WATER_LEVEL;

/// Feet under the surface when afloat, m (Pompli is 0.72 m, eyes about 0.45 m).
pub const DRAUGHT: f32 = 0.33;
/// The stream of the village, under its ground (`WATER_Y` of `build.py`).
const STREAM: f32 = -0.1;
/// Water he still stands in, in the village: its stream is about 0.36 m deep,
/// waded and never swum (a stroke from rest there read as being stuck).
const STREAM_STAND: f32 = 0.40;
/// Spring of the float, rad/s.
const OMEGA: f32 = 5.0;
/// Climb and dive with the buttons, m/s; rise when nothing is asked.
pub const DIVE: f32 = 1.6;
pub const BUOYANCY: f32 = 0.15;

/// Level of the water at `(x, z)`; it only shows where the ground is lower.
pub fn level(x: f32, z: f32) -> f32 {
    match village::site() {
        Some(v) if v.outside(x, z) == 0.0 => village::LEVEL + STREAM,
        _ => WATER_LEVEL,
    }
}

/// Deepest water the feet stand in at `(x, z)`, m; he swims in deeper.
pub fn stand(x: f32, z: f32) -> f32 {
    match village::site() {
        Some(v) if v.outside(x, z) == 0.0 => STREAM_STAND,
        _ => DRAUGHT,
    }
}

/// How much a body `depth` metres under the surface (feet) swims, 0 to 1:
/// for animation and camera only, the physics has no threshold.
pub fn share(depth: f32) -> f32 {
    smoothstep(0.30, 0.45, depth)
}

/// Critically damped spring: offset and speed after `dt`.
pub fn float(x: f32, v: f32, dt: f32) -> (f32, f32) {
    let b = v + OMEGA * x;
    let e = (-OMEGA * dt).exp();
    ((x + b * dt) * e, (v - b * OMEGA * dt) * e)
}
