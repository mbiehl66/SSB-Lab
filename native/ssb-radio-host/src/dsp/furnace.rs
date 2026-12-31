//! The spectrum for finding furnace and heater interference (furnace_spectrum.js).
//! The page searches it for the comb and sends back the notches.

use super::{cf::Fft, Block, FS};
use std::f64::consts::PI;

const N: usize = 1024;
pub const BINS: usize = N / 2;
const TAPS: usize = 97;

pub struct Furnace {
    fir: Vec<f64>,
    history: Vec<f64>,
    ring: Vec<f64>,
    window: Vec<f64>,
    fft: Fft,
    average: Vec<f64>,
    pub db: Vec<f32>,
    history_at: usize,
    ring_at: usize,
    phase: usize,
    hop: usize,
}

impl Default for Furnace {
    fn default() -> Self {
        let mut fir: Vec<f64> = (0..TAPS)
            .map(|i| {
                let (m, fc) = (i as f64 - 48.0, 4500.0 / FS);
                let v = if m == 0.0 { 2.0 * fc } else { libm::sin(2.0 * PI * fc * m) / (PI * m) };
                v * (0.54 - 0.46 * libm::cos(2.0 * PI * i as f64 / 96.0))
            })
            .collect();
        let sum: f64 = fir.iter().sum();
        fir.iter_mut().for_each(|v| *v /= sum);
        let angle = |i: usize| i as f64 / (N as f64 - 1.0);
        Furnace {
            fir,
            history: vec![0.0; TAPS],
            ring: vec![0.0; N],
            window: (0..N)
                .map(|i| 0.42 - 0.5 * libm::cos(2.0 * PI * angle(i)) + 0.08 * libm::cos(4.0 * PI * angle(i)))
                .collect(),
            fft: Fft::new(N, false),
            average: vec![0.0; BINS],
            db: vec![-240.0; BINS],
            history_at: 0,
            ring_at: 0,
            phase: 0,
            hop: 0,
        }
    }
}

impl Furnace {
    /// Returns true when `db` holds a new spectrum, at most every 384 samples.
    pub fn push(&mut self, block: &Block) -> bool {
        let mut ready = false;
        for &x in block {
            self.history[self.history_at] = x as f64;
            self.history_at = (self.history_at + 1) % TAPS;
            self.phase += 1;
            if self.phase < 4 {
                continue;
            }
            self.phase = 0;
            let (new, old) = self.history.split_at(self.history_at);
            let newest_first = new.iter().rev().chain(old.iter().rev());
            self.ring[self.ring_at] = self.fir.iter().zip(newest_first).fold(0.0, |s, (h, x)| s + h * x);
            self.ring_at = (self.ring_at + 1) % N;
            self.hop += 1;
            if self.hop < 96 {
                continue;
            }
            self.hop = 0;
            ready = true;
            let mut re: Vec<f64> =
                (0..N).map(|i| self.ring[(self.ring_at + i) % N] * self.window[i]).collect();
            let mut im = vec![0.0; N];
            self.fft.run(&mut re, &mut im);
            for i in 0..BINS {
                let magnitude = (re[i] * re[i] + im[i] * im[i]).sqrt() / N as f64;
                self.average[i] = 0.2 * self.average[i] + 0.8 * magnitude;
                self.db[i] = (20.0 * libm::log10(self.average[i] + 1e-12)) as f32;
            }
        }
        ready
    }
}
