//! The output stage with fixed gain, as used for SSB: rms.js and time_gate.js.
//! Level matching, loudness control and the voice detector's gate protection,
//! which the page uses for digital modes and trial options, are not ported.

use super::{js_round, rate, Biquad, Block, Lift, BLOCK, FS, Q4, Q8};
use serde_json::{json, Value};
use std::f64::consts::PI;

/// Shared receive time gate: closes in quiet intervals.
struct Gate {
    enabled: bool,
    threshold: f64,
    depth: f64,
    hold: f64,
    release: f64,
    power: f64,
    gain: f64,
    opened: bool,
    count: f64,
    up: f64,
    down: f64,
    open_alpha: f64,
}

impl Gate {
    fn reset(&mut self) {
        self.power = 0.0;
        self.gain = 1.0;
        self.opened = true;
        self.count = 0.0;
    }
    fn configure(&mut self, p: &Value) {
        let limit = |name: &str, value: &mut f64, low, high| {
            if let Some(v) = p[name].as_f64() {
                *value = v.clamp(low, high);
            }
        };
        limit("gateThreshold", &mut self.threshold, -65.0, -10.0);
        limit("gateDepth", &mut self.depth, 0.0, 40.0);
        limit("gateHold", &mut self.hold, 0.0, 240.0);
        limit("gateRelease", &mut self.release, 20.0, 1000.0);
        if let Some(enabled) = p["gateEnabled"].as_bool() {
            if enabled != self.enabled {
                self.reset();
            }
            self.enabled = enabled;
        }
    }
}

/// The final bandpass, equal to the one in the front end.
struct Band {
    /// 4th order (2 high-pass, 2 low-pass), then 8th order (4 and 4).
    filters: [Biquad; 12],
    low: f64,
    low_target: f64,
    high: f64,
    high_target: f64,
    enabled: bool,
    sharp: bool,
    sharp_blend: f64,
    sharp_rested: bool,
    mix: f64,
    mix_alpha: f64,
    sharp_alpha: f64,
}

impl Band {
    fn coefficients(&mut self) {
        for (i, f) in self.filters.iter_mut().enumerate() {
            let (q, high_pass) = match i {
                0..=1 => (Q4[i], true),
                2..=3 => (Q4[i - 2], false),
                4..=7 => (Q8[i - 4], true),
                _ => (Q8[i - 8], false),
            };
            let w = 2.0 * PI * (if high_pass { self.low } else { self.high }) / FS;
            let (co, sn) = (libm::cos(w), libm::sin(w));
            let a = sn / (2.0 * q);
            let d = 1.0 + a;
            f.b0 = (if high_pass { 1.0 + co } else { 1.0 - co }) / (2.0 * d);
            f.b1 = (if high_pass { -(1.0 + co) } else { 1.0 - co }) / d;
            f.b2 = f.b0;
            f.a1 = -2.0 * co / d;
            f.a2 = (1.0 - a) / d;
        }
    }
    /// Cutoffs move gradually, once per block.
    fn prepare(&mut self) {
        let high = self.high + (self.high_target - self.high) * 0.08;
        let low = self.low + (self.low_target - self.low) * 0.08;
        if (high - self.high).abs() > 0.02 || (low - self.low).abs() > 0.02 {
            self.high = high;
            self.low = low;
            self.coefficients();
        }
    }
    fn tick(&mut self, x: f64) -> f64 {
        let (standard, sharp) = self.filters.split_at_mut(4);
        let mut y = standard.iter_mut().fold(x, |y, f| f.tick(y));
        if self.sharp || self.sharp_blend >= 1e-6 {
            let steep = sharp.iter_mut().fold(x, |y, f| f.tick(y));
            self.sharp_rested = false;
            self.sharp_blend += ((if self.sharp { 1.0 } else { 0.0 }) - self.sharp_blend) * self.sharp_alpha;
            y += (steep - y) * self.sharp_blend;
        } else if !self.sharp_rested {
            self.sharp_blend = 0.0;
            self.sharp_rested = true;
            sharp.iter_mut().for_each(Biquad::rest);
        }
        self.mix += ((if self.enabled { 1.0 } else { 0.0 }) - self.mix) * self.mix_alpha;
        x + (y - x) * self.mix
    }
}

fn soft_limit(y: f64, knee: f64, range: f64) -> f64 {
    let peak = y.abs();
    if peak > knee {
        (if y < 0.0 { -1.0 } else { 1.0 }) * (knee + range * (1.0 - libm::exp(-(peak - knee) / range)))
    } else {
        y
    }
}

pub struct Output {
    lift: Lift,
    gate: Gate,
    band: Band,
    fixed: bool,
    bypass: bool,
    gain: f64,
    manual_gain: f64,
    manual_alpha: f64,
    fade: f64,
    fade_target: f64,
    fade_rate: f64,
    peak_gain: f64,
    peak_attack: f64,
    peak_release: f64,
    level_alpha: f64,
    input_power: f64,
    output_power: f64,
    limited: usize,
    samples: usize,
    /// The sound before volume and limiter, for the display.
    pub before_gain: Block,
}

impl Default for Output {
    fn default() -> Self {
        let mut band = Band {
            filters: Default::default(),
            low: 250.0,
            low_target: 250.0,
            high: 2950.0,
            high_target: 2950.0,
            enabled: true,
            sharp: false,
            sharp_blend: 0.0,
            sharp_rested: false,
            mix: 0.0,
            mix_alpha: rate(0.035),
            sharp_alpha: rate(0.03),
        };
        band.coefficients();
        Output {
            lift: Lift::default(),
            gate: Gate {
                enabled: false,
                threshold: -45.0,
                depth: 6.0,
                hold: 150.0,
                release: 450.0,
                power: 0.0,
                gain: 1.0,
                opened: true,
                count: 0.0,
                up: rate(0.006),
                down: rate(0.035),
                open_alpha: rate(0.003),
            },
            band,
            fixed: false,
            bypass: false,
            gain: 1.0,
            manual_gain: 1.0,
            manual_alpha: rate(0.02),
            fade: 0.0,
            fade_target: 1.0,
            fade_rate: 1.0 / (FS * 0.085),
            peak_gain: 1.0,
            peak_attack: rate(0.003),
            peak_release: rate(0.25),
            level_alpha: rate(0.45),
            input_power: 1e-7,
            output_power: 1e-7,
            limited: 0,
            samples: 0,
            before_gain: [0.0; BLOCK],
        }
    }
}

impl Output {
    /// Messages as the page sends them to the browser's output processor.
    pub fn message(&mut self, m: &Value) -> Result<(), String> {
        match m["type"].as_str() {
            Some("fade") => {
                self.fade_target = m["target"].as_f64().unwrap_or(0.0).clamp(0.0, 1.0);
                let ms = m["ms"].as_f64().filter(|v| *v != 0.0).unwrap_or(80.0);
                self.fade_rate = 1.0 / (FS * (ms / 1000.0).clamp(0.015, 0.5));
            }
            Some("reset_matching") => self.reset(),
            Some("settings") => return self.settings(m),
            other => return Err(format!("output: unknown message {other:?}")),
        }
        Ok(())
    }

    fn reset(&mut self) {
        self.peak_gain = 1.0;
        self.gate.reset();
    }

    fn settings(&mut self, m: &Value) -> Result<(), String> {
        for name in ["gateVadEnabled", "vadEnabled", "lufsTarget"] {
            if m[name] == true {
                return Err(format!("output: {name} is not available in the Rust version"));
            }
        }
        if m["fixedOutput"] == false {
            return Err("output: digital output matching is not available in the Rust version".into());
        }
        if m["fixedOutput"] == true && !self.fixed {
            self.fixed = true;
            self.reset();
        }
        self.gate.configure(m);
        if let Some(v) = m["finalBandLimit"].as_bool() {
            self.band.enabled = v;
        }
        if let Some(v) = m["finalBandHigh"].as_f64() {
            self.band.high_target = v.clamp(1200.0, 3900.0);
        }
        if let Some(v) = m["finalBandLow"].as_f64() {
            self.band.low_target = v.clamp(80.0, 1800.0);
        }
        match m["finalBandOrder"].as_f64() {
            Some(4.0) => self.band.sharp = false,
            Some(8.0) => self.band.sharp = true,
            _ => {}
        }
        if let Some(v) = m["bypass"].as_bool() {
            self.bypass = v;
        }
        if let Some(v) = m["gain"].as_f64() {
            self.gain = v.clamp(0.2, 8.0);
        }
        Ok(())
    }

    /// Average level before and after this stage, in dBFS.
    pub fn levels_db(&self) -> (f64, f64) {
        let db = |p: f64| 10.0 * libm::log10(f64::max(p, 1e-14));
        (db(self.input_power), db(self.output_power))
    }

    /// The values that the page shows for SSB, twice a second.
    pub fn meter(&self) -> Option<Value> {
        let db = |gain: f64| 20.0 * libm::log10(f64::max(gain, 1e-8));
        let gate = if self.gate.enabled && !self.bypass { -db(self.gate.gain) } else { 0.0 };
        (self.samples % 24000 < BLOCK).then(|| {
            json!({"type": "meter", "qso_active": false, "qso_delay_ms": 0, "vad_enabled": false, "vad_fraction": null,
                   "fixed_output": self.fixed, "rms_speaker_db": js_round(self.levels_db().1 * 10.0) / 10.0, "rms_gain_db": 0, "lufs_gain_db": 0,
                   "manual_gain_db": db(self.manual_gain), "gate_attenuation_db": gate, "pause_attenuation_db": gate,
                   "peak_guard_db": js_round(200.0 * libm::log10(self.peak_gain)) / 10.0,
                   "limited_samples": self.limited, "clipped_samples": 0})
        })
    }

    /// `reference` is only metered: with fixed gain it does not affect the sound.
    pub fn process(&mut self, block: &mut Block, reference: &mut Block) {
        self.lift.apply(&mut [block, reference]);
        self.band.prepare();
        let g = &mut self.gate;
        let gating = !self.bypass && g.enabled && g.depth != 0.0;
        let threshold = libm::pow(10.0, g.threshold / 20.0);
        let close = threshold * libm::pow(10.0, -3.0 / 20.0);
        let floor = libm::pow(10.0, -g.depth / 20.0);
        let hold = js_round(g.hold * FS / 1000.0);
        let close_alpha = 1.0 - libm::exp(-1.0 / (FS * g.release / 1000.0));
        self.samples += BLOCK;
        for (i, (sample, r)) in block.iter_mut().zip(reference.iter()).enumerate() {
            // One invalid sample would stay in the filters and silence all later ones.
            let x = if sample.is_finite() { *sample as f64 } else { 0.0 };
            let r = if r.is_finite() { *r as f64 } else { x };
            self.input_power += (r * r - self.input_power) * self.level_alpha;
            let mut y = x;
            if gating {
                let e = x * x;
                g.power += (e - g.power) * (if e > g.power { g.up } else { g.down });
                let env = f64::max(g.power, 1e-14).sqrt();
                if env >= threshold {
                    g.opened = true;
                    g.count = 0.0;
                } else if g.opened {
                    if env < close {
                        g.count += 1.0;
                        if g.count > hold {
                            g.opened = false;
                        }
                    } else {
                        g.count = 0.0;
                    }
                }
                let target = if g.opened { 1.0 } else { floor };
                g.gain += (target - g.gain) * (if target > g.gain { g.open_alpha } else { close_alpha });
                y = x * g.gain;
            }
            self.before_gain[i] = y as f32;
            self.manual_gain += (self.gain - self.manual_gain) * self.manual_alpha;
            y *= self.manual_gain;
            if self.fade_target > self.fade {
                self.fade = f64::min(self.fade_target, self.fade + self.fade_rate);
            } else if self.fade_target < self.fade {
                self.fade = f64::max(self.fade_target, self.fade - self.fade_rate);
            }
            y *= self.fade;
            let demand = y.abs();
            let target = if demand > 0.87 { 0.87 / demand } else { 1.0 };
            self.peak_gain +=
                (target - self.peak_gain) * (if target < self.peak_gain { self.peak_attack } else { self.peak_release });
            y *= self.peak_gain;
            self.limited += (y.abs() > 0.82) as usize;
            y = soft_limit(y, 0.82, 0.165);
            y = soft_limit(self.band.tick(y), 0.90, 0.084);
            *sample = y as f32;
            self.output_power += (*sample as f64 * *sample as f64 - self.output_power) * self.level_alpha;
        }
    }
}
