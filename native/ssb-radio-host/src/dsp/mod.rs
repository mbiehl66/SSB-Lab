//! The receive filters of SSB Speech Lab for normal SSB reception.
//!
//! This is a port of `ssb/kernel/kernel.c` and of the JavaScript that sets it
//! up. It keeps the statement order and the number formats of the original, so
//! that both give the same samples. `tests/compare.cjs` checks this against the
//! application's own worklets. Change both together.

// Written like the original, so that the two can be compared line by line.
#![allow(clippy::manual_clamp, clippy::needless_range_loop, clippy::neg_cmp_op_on_partial_ord)]

pub mod blanker;
pub mod cf;
pub mod chain;
pub mod front;
pub mod furnace;
pub mod graph;
pub mod if_demod;
pub mod output;

pub const FS: f64 = 48000.0;
/// Samples per processing step, as in the browser.
pub const BLOCK: usize = 128;
pub type Block = [f32; BLOCK];

/// Smoothing factor for a time constant in seconds.
pub fn rate(seconds: f64) -> f64 {
    1.0 - libm::exp(-1.0 / (FS * seconds))
}

/// JavaScript's Math.round.
pub fn js_round(x: f64) -> f64 {
    (x + 0.5).floor()
}

#[derive(Clone, Copy, Default)]
pub struct Biquad {
    pub b0: f64,
    pub b1: f64,
    pub b2: f64,
    pub a1: f64,
    pub a2: f64,
    pub z1: f64,
    pub z2: f64,
}

impl Biquad {
    #[inline(always)]
    pub fn tick(&mut self, x: f64) -> f64 {
        let y = self.b0 * x + self.z1;
        self.z1 = self.b1 * x - self.a1 * y + self.z2;
        self.z2 = self.b2 * x - self.a2 * y;
        y
    }
    pub fn rest(&mut self) {
        self.z1 = 0.0;
        self.z2 = 0.0;
    }
}

/// Quality factors of the 4th and 8th order Butterworth filters.
pub const Q4: [f64; 2] = [0.5411961001, 1.3065629649];
pub const Q8: [f64; 4] = [0.5097955791, 0.6013448869, 0.8999762231, 2.5629154477];

/// Replaces silence with noise at -180 dBFS (managed_processor.js). Recursive
/// filters that decay into subnormal numbers are very slow on Intel processors.
pub struct Lift {
    noise: Vec<f32>,
    at: usize,
}

impl Default for Lift {
    fn default() -> Self {
        let mut seed: u32 = 1;
        let noise = (0..8192)
            .map(|_| {
                seed = seed.wrapping_mul(1103515245).wrapping_add(12345);
                ((seed as f64 / 2147483648.0 - 1.0) * 1e-9) as f32
            })
            .collect();
        Lift { noise, at: 0 }
    }
}

impl Lift {
    pub fn apply(&mut self, channels: &mut [&mut Block]) {
        for channel in channels {
            for (i, x) in channel.iter_mut().enumerate() {
                if (*x as f64) < 1e-9 && (*x as f64) > -1e-9 {
                    *x = self.noise[(self.at + i) & 8191];
                }
            }
        }
        self.at = (self.at + BLOCK) & 8191;
    }
}
