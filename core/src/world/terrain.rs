//! The land of noolum: one height function for the whole world, in metres.
//! Sea level is 0. The start meadow and its lake sit at the origin.

use super::noise::{Batch, lerp, noise, ridged, smoothstep};

pub const WATER_LEVEL: f32 = 0.0;
pub const LAKE: (f32, f32) = (30.0, -48.0);
/// The great tree of the start meadow.
pub const GREAT_TREE: (f32, f32) = (-24.0, -46.0);

#[derive(Clone, Copy, Debug)]
pub struct World {
    pub seed: u32,
}

/// Ground cover weights at a point, each 0..=1.
#[derive(Clone, Copy, Debug)]
pub struct Cover {
    pub forest: f32,
    pub dry: f32,
    pub sand: f32,
    pub snow: f32,
}

impl World {
    pub fn height(&self, x: f32, z: f32) -> f32 {
        let natural = self.natural_height(x, z);
        crate::village::site().map_or(natural, |v| v.terrain(x, z, natural))
    }

    /// The land without what was built on it.
    fn natural_height(&self, x: f32, z: f32) -> f32 {
        let s = self.seed;
        let d0 = (x * x + z * z).sqrt();
        // Every independent noise is gathered and evaluated four at a time.
        let mut b = Batch::<28>::new();
        let fine = b.octaves::<3>(x / 34.0, z / 34.0, s ^ 11);
        let grain = b.noise(x / 6.5, z / 6.5, s ^ 12);
        let continent = b.octaves::<3>(x / 1900.0, z / 1900.0, s ^ 1);
        let hills = b.octaves::<4>(x / 270.0, z / 270.0, s ^ 2);
        let massif = b.noise(x / 1500.0, z / 1500.0, s ^ 3);
        let gentle = b.octaves::<3>(x / 62.0, z / 62.0, s ^ 5);
        let warp_x = b.octaves::<3>(x / 240.0, z / 240.0, s ^ 6);
        let warp_z = b.octaves::<3>(x / 240.0, z / 240.0, s ^ 7);
        let shore = b.octaves::<3>(x / 17.0, z / 17.0, s ^ 9);
        b.run();
        let detail = b.fbm::<3>(fine) * 1.1 + b.value(grain) * 0.14;
        let continent = b.fbm::<3>(continent);
        let hills = b.fbm::<4>(hills);
        let mut h = 14.0 + continent * 26.0 + hills * 19.0 + detail;

        // Mountains: scattered massifs, plus one range that frames the start view.
        let range = {
            let dx = (x - 150.0) / 900.0;
            let dz = (z + 1150.0) / 420.0;
            (-(dx * dx + dz * dz)).exp()
        };
        let massif = smoothstep(0.08, 0.5, b.value(massif))
            * smoothstep(500.0, 1100.0, d0);
        let mask = (massif + range * 1.25).min(1.0);
        if mask > 0.001 {
            let r = ridged(x / 520.0, z / 520.0, 6, s ^ 4);
            h += mask * (r * r * 330.0 + r * 55.0);
        }

        // Sheltered start meadow, rolling gently.
        let meadow = 3.2 + b.fbm::<3>(gentle) * 4.2 + detail * 0.55;
        h = lerp(meadow, h, smoothstep(70.0, 260.0, d0));

        // Winding rivers in wide soft valleys.
        let wx = x + b.fbm::<3>(warp_x) * 130.0;
        let wz = z + b.fbm::<3>(warp_z) * 130.0;
        let river = noise(wx / 830.0 + 0.37, wz / 830.0 + 0.11, s ^ 8).abs();
        let lowland = (1.0 - mask) * smoothstep(90.0, 200.0, d0);
        let valley = smoothstep(0.2, 0.02, river) * lowland;
        h = lerp(h, h.min(2.4 + detail * 0.6), valley);
        let bed = smoothstep(0.045, 0.008, river) * lowland;
        h = lerp(h, -2.4 + detail * 0.3, bed);

        // The start lake, with an irregular shore.
        let lx = x - LAKE.0;
        let lz = z - LAKE.1;
        let ld = (lx * lx + lz * lz).sqrt() + b.fbm::<3>(shore) * 9.0;
        h = lerp(h, h.min(0.9), smoothstep(44.0, 27.0, ld));
        h = lerp(h, -2.8 + detail * 0.2, smoothstep(31.0, 15.0, ld));
        h
    }

    /// Unit normal from central differences over `e` metres.
    pub fn normal(&self, x: f32, z: f32, e: f32) -> [f32; 3] {
        let nx = self.height(x - e, z) - self.height(x + e, z);
        let nz = self.height(x, z - e) - self.height(x, z + e);
        let ny = 2.0 * e;
        let l = (nx * nx + ny * ny + nz * nz).sqrt();
        [nx / l, ny / l, nz / l]
    }

    pub fn cover(&self, x: f32, z: f32, h: f32) -> Cover {
        let s = self.seed;
        let d0 = (x * x + z * z).sqrt();
        let mut b = Batch::<16>::new();
        let wide = b.octaves::<3>(x / 190.0, z / 190.0, s ^ 21);
        let small = b.octaves::<2>(x / 31.0, z / 31.0, s ^ 22);
        let parched = b.octaves::<3>(x / 95.0, z / 95.0, s ^ 23);
        let cove = b.noise(x / 11.0, z / 11.0, s ^ 27);
        let beach = b.noise(x / 4.0, z / 4.0, s ^ 24);
        let grit = b.noise(x / 1.3, z / 1.3, s ^ 26);
        let cap = b.octaves::<3>(x / 70.0, z / 70.0, s ^ 25);
        b.run();
        let woods = b.fbm::<3>(wide) + b.fbm::<2>(small) * 0.22;
        // A grove west of the start, a clearing around the start itself.
        let grove = {
            let dx = x + 70.0;
            let dz = z + 40.0;
            (-(dx * dx + dz * dz) / 2000.0).exp()
        };
        let forest = (smoothstep(0.02, 0.22, woods) + grove).min(1.0)
            * smoothstep(20.0, 48.0, d0)
            * smoothstep(0.9, 2.4, h)
            * (1.0 - smoothstep(75.0, 110.0, h));
        // The west wood stands over it, its own ragged edge and openings.
        let forest = forest + (super::forest::shape(x, z, forest) - forest) * smoothstep(0.9, 2.4, h);
        let dry = smoothstep(-0.05, 0.4, b.fbm::<3>(parched));
        // The beach comes and goes: wide coves, then grass down to the water.
        let sand = 1.0
            - smoothstep(0.05, 0.75, h + b.value(cove) * 0.9 + b.value(beach) * 0.5 + b.value(grit) * 0.25);
        let snow = smoothstep(82.0, 140.0, h + b.fbm::<3>(cap) * 45.0);
        Cover {
            forest,
            dry,
            sand,
            snow,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn deterministic_and_finite_over_kilometres() {
        for i in -200..200 {
            let (x, z) = (i as f32 * 37.3, i as f32 * -19.7);
            let h = W.height(x, z);
            assert!(h.is_finite() && (-20.0..700.0).contains(&h), "{h}");
            assert_eq!(h.to_bits(), W.height(x, z).to_bits());
        }
    }

    #[test]
    fn start_is_dry_land_next_to_water() {
        assert!(W.height(0.0, 0.0) > 0.5);
        assert!(W.height(LAKE.0, LAKE.1) < -1.5);
        assert!(W.height(GREAT_TREE.0, GREAT_TREE.1) > 0.5);
    }

    #[test]
    fn mountains_north_of_the_start() {
        let top = (0..60)
            .map(|i| W.height(i as f32 * 20.0 - 400.0, -1150.0))
            .fold(0.0_f32, f32::max);
        assert!(top > 110.0, "{top}");
    }

    #[test]
    fn height_is_continuous() {
        for i in 0..4000 {
            let x = i as f32 * 0.25 - 500.0;
            assert!((W.height(x, 33.0) - W.height(x + 0.25, 33.0)).abs() < 1.5);
        }
    }
}
