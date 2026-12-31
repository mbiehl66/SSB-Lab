//! Automatic decoder for the radio's 12 kHz IF output (if_demod_worklet.js).
//! Normal receiver sound passes through unchanged.

use super::{js_round, rate, Biquad, Block, BLOCK, FS, Q4};
use serde_json::{json, Value};
use std::f64::consts::PI;

const HISTORY: usize = 2048;
const TAPS: usize = 255;
/// Samples between two decisions.
const EVERY: usize = 4800;

fn filter(high: bool, freq: f64, q: f64) -> Biquad {
    let w = 2.0 * PI * freq / FS;
    let (c, sn) = (libm::cos(w), libm::sin(w));
    let a = sn / (2.0 * q);
    let inv = 1.0 / (1.0 + a);
    let b0 = ((if high { 1.0 + c } else { 1.0 - c }) * 0.5) * inv;
    let b1 = (if high { -(1.0 + c) } else { 1.0 - c }) * inv;
    Biquad { b0, b1, b2: b0, a1: -2.0 * c * inv, a2: (1.0 - a) * inv, z1: 0.0, z2: 0.0 }
}

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Detecting,
    Af,
    If,
}

impl Mode {
    fn name(self) -> &'static str {
        match self {
            Mode::Detecting => "detecting",
            Mode::Af => "af",
            Mode::If => "if",
        }
    }
}

/// Measures whether the input holds receiver sound or the 12 kHz IF.
struct Classifier {
    filters: [Biquad; 6],
    af_energy: f64,
    if_energy: f64,
    samples: usize,
    update_at: usize,
    mode: Mode,
    manual: Option<Mode>,
    db: f64,
    votes: usize,
    proposed: Option<Mode>,
}

impl Classifier {
    fn new() -> Self {
        let set = |high, freq| Q4.map(|q| filter(high, freq, q));
        let (af, high, low) = (set(false, 4000.0), set(true, 8400.0), set(false, 15800.0));
        Classifier {
            filters: [af[0], af[1], high[0], high[1], low[0], low[1]],
            af_energy: 0.0,
            if_energy: 0.0,
            samples: 0,
            update_at: 0,
            mode: Mode::Detecting,
            manual: None,
            db: 0.0,
            votes: 0,
            proposed: None,
        }
    }

    fn measure(&mut self, sound: &[f32]) {
        let k = rate(0.09);
        let [a1, a2, h1, h2, l1, l2] = &mut self.filters;
        for &x in sound {
            let x = x as f64;
            let a = a2.tick(a1.tick(x));
            let b = l2.tick(l1.tick(h2.tick(h1.tick(x))));
            self.af_energy += k * (a * a - self.af_energy);
            self.if_energy += k * (b * b - self.if_energy);
        }
    }

    /// Returns whether the mode changed and whether a signal is present.
    fn decide(&mut self) -> (bool, bool) {
        self.update_at = self.samples;
        self.db = 10.0 * libm::log10(f64::max(self.if_energy, 1e-16) / f64::max(self.af_energy, 1e-16));
        if let Some(mode) = self.manual {
            self.mode = mode;
            return (false, true);
        }
        let loud = f64::max(self.if_energy, self.af_energy) > 1e-11;
        let proposed = match self.db {
            _ if !loud => None,
            db if db > 13.0 => Some(Mode::If),
            db if db < -13.0 => Some(Mode::Af),
            _ => None,
        };
        if proposed.is_some() && proposed == self.proposed {
            self.votes += 1;
        } else {
            self.proposed = proposed;
            self.votes = proposed.is_some() as usize;
        }
        let mut changed = false;
        if self.mode == Mode::Detecting {
            if let (Some(mode), 2..) = (proposed, self.votes) {
                self.mode = mode;
                changed = true;
            } else if self.samples >= 36000 {
                self.mode = Mode::Af;
                changed = true;
            }
        } else if let Some(mode) = proposed {
            if mode != self.mode && self.votes >= 7 && self.db.abs() > 18.0 {
                self.mode = mode;
                changed = true;
            }
        }
        (changed, loud)
    }
}

pub struct IfDemod {
    detect: Classifier,
    base: [Biquad; 5],
    /// Upper and lower sideband.
    fir: [Vec<f32>; 2],
    line: [Vec<f32>; 2],
    line_at: usize,
    history: Vec<f32>,
    history_at: usize,
    phase: f64,
    omega: f64,
    carrier: f64,
    side: usize,
    mix: f64,
    decoding: bool,
}

fn side_filter(low: f64, high: f64) -> Vec<f32> {
    let mid = (TAPS as f64 - 1.0) / 2.0;
    (0..TAPS)
        .map(|k| {
            let m = k as f64 - mid;
            let w = 0.54 - 0.46 * libm::cos(2.0 * PI * k as f64 / (TAPS as f64 - 1.0));
            let v = if m == 0.0 {
                2.0 * (high - low) / FS
            } else {
                (libm::sin(2.0 * PI * high * m / FS) - libm::sin(2.0 * PI * low * m / FS)) / (PI * m)
            };
            (v * w) as f32
        })
        .collect()
}

impl Default for IfDemod {
    #[allow(clippy::approx_constant)] // the digits of the original
    fn default() -> Self {
        let low = |q| filter(false, 3400.0, q);
        let high = |q| filter(true, 165.0, q);
        IfDemod {
            detect: Classifier::new(),
            base: [low(0.51763809), low(0.70710678), low(1.93185165), high(Q4[0]), high(Q4[1])],
            fir: [side_filter(12300.0, 16000.0), side_filter(8000.0, 11700.0)],
            line: [vec![0.0; TAPS], vec![0.0; TAPS]],
            line_at: 0,
            history: vec![0.0; HISTORY],
            history_at: 0,
            phase: 0.0,
            omega: 2.0 * PI * 12000.0 / FS,
            carrier: 12000.0,
            side: 0,
            mix: 0.0,
            decoding: false,
        }
    }
}

impl IfDemod {
    pub fn message(&mut self, m: &Value) -> Result<(), String> {
        match m["type"].as_str() {
            Some("reset") => {
                self.detect = Classifier::new();
                self.mix = 0.0;
            }
            Some("carrier") => {
                if let Some(hz) = m["hz"].as_f64() {
                    self.carrier = hz.clamp(8000.0, 16000.0);
                    self.omega = 2.0 * PI * self.carrier / FS;
                }
            }
            Some("sideband") => match m["side"].as_str() {
                Some("usb" | "auto") => self.side = 0,
                Some("lsb") => self.side = 1,
                _ => {}
            },
            Some("mode") => {
                let mode = match m["mode"].as_str() {
                    Some("af") => Mode::Af,
                    Some("if") => Mode::If,
                    Some("auto") => {
                        if self.detect.manual.is_some() {
                            self.detect = Classifier::new();
                        }
                        return Ok(());
                    }
                    _ => return Ok(()),
                };
                self.detect.manual = Some(mode);
                self.detect.mode = mode;
            }
            other => return Err(format!("IF decoder: unknown message {other:?}")),
        }
        Ok(())
    }

    fn advance(&mut self) {
        self.phase += self.omega;
        if self.phase > 2.0 * PI {
            self.phase -= 2.0 * PI;
        }
    }

    fn demodulate(&mut self, x: f64) -> f64 {
        self.advance();
        let (line, h, i) = (&mut self.line[self.side], &self.fir[self.side], self.line_at);
        line[i] = x as f32;
        let mut y = 0.0;
        // Newest sample first, in the order of the original sum.
        for (h, x) in h.iter().zip(line[..=i].iter().rev().chain(line[i + 1..].iter().rev())) {
            y += *h as f64 * *x as f64;
        }
        self.line_at = (i + 1) % TAPS;
        y *= 2.0 * libm::cos(self.phase);
        self.base.iter_mut().fold(y, |y, f| f.tick(y))
    }

    fn decode(&mut self, sound: &mut [f32]) {
        let target = if self.detect.mode == Mode::If { 1.0 } else { 0.0 };
        let level = if self.detect.mode == Mode::Detecting { 0.0 } else { 1.0 };
        let alpha = rate(0.015);
        for sample in sound {
            let x = *sample as f64;
            self.mix += (target - self.mix) * alpha;
            if target == 0.0 && self.mix < 1e-7 {
                self.mix = 0.0;
                self.decoding = false;
            } else if !self.decoding {
                // Start with settled filters.
                self.base.iter_mut().for_each(Biquad::rest);
                let phase = self.phase - HISTORY as f64 * self.omega;
                self.phase = phase - 2.0 * PI * (phase / (2.0 * PI)).trunc();
                for j in 0..HISTORY {
                    self.demodulate(self.history[(self.history_at + j) % HISTORY] as f64);
                }
                self.decoding = true;
            }
            let mut decoded = 0.0;
            if self.decoding {
                decoded = self.demodulate(x);
            } else {
                self.advance();
            }
            self.history[self.history_at] = *sample;
            self.history_at = (self.history_at + 1) % HISTORY;
            *sample = (level * ((1.0 - self.mix) * x + self.mix * decoded)) as f32;
        }
    }

    /// Returns what the page is told about the input.
    pub fn process(&mut self, block: &mut Block) -> Option<Value> {
        let input = *block;
        let (mut at, mut decoded, mut report) = (0, 0, None);
        while at < BLOCK {
            let count = (BLOCK - at).min((EVERY - (self.detect.samples - self.detect.update_at)).max(1));
            self.detect.measure(&input[at..at + count]);
            at += count;
            self.detect.samples += count;
            if self.detect.samples - self.detect.update_at < EVERY {
                continue;
            }
            // The decision applies from this sample on.
            if at - 1 > decoded {
                self.decode(&mut block[decoded..at - 1]);
                decoded = at - 1;
            }
            let (changed, present) = self.detect.decide();
            if changed || self.detect.samples % 24000 < BLOCK {
                report = Some(json!({"type": "input-mode", "mode": self.detect.mode.name(),
                    "confidenceDb": js_round(self.detect.db * 10.0) / 10.0, "present": present,
                    "carrierHz": js_round(self.carrier)}));
            }
        }
        self.decode(&mut block[decoded..]);
        report
    }
}
