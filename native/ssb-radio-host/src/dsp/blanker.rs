//! Adaptive blanker v3 with 12 ms look-ahead: burst_blanker_v2.js and
//! adaptive_ring_blanker_v3.js at 48 kHz.

use super::FS;
use std::f64::consts::PI;

const SIZE: usize = 8192;
const WINDOW: i64 = 576;
const HALF: i64 = 288;
const DELAY: i64 = 576;
const SHORT_GAP: i64 = 48;
const PRE: i64 = 20;
const POST: i64 = 48;
const SHORT_MAX: i64 = 288;
const HF_SHORT: i64 = 29;
const LAG_A: i64 = 672;
const LAG_B: i64 = 2112;
const HF_GAP: i64 = 31;
const HF_PRE: i64 = 14;
const HF_POST: i64 = 22;
const HF_MAX: i64 = 696;
const HF_MIN: i64 = 82;
const LEAD: usize = 32;
const TAIL: usize = 260;
const LEN: usize = LEAD + TAIL;

#[inline(always)]
fn m(n: i64) -> usize {
    (n & (SIZE as i64 - 1)) as usize
}

pub struct Blanker {
    input: Vec<f32>,
    output: Vec<f32>,
    hp_sq: Vec<f64>,
    correction: Vec<f64>,
    template: [f64; LEN],
    hp_x: [f64; 4],
    hp_y: [f64; 4],
    tags: Vec<i64>,
    pending: Vec<i64>,
    repairs: [(i64, i64); 64],
    time: i64,
    first: i64,
    last: i64,
    hf_first: i64,
    hf_last: i64,
    best_pos: i64,
    last_repair: i64,
    sum_sq: f64,
    hf_now: f64,
    hf_old: f64,
    alpha: f64,
    template_power: f64,
    best_r: f64,
    best_amp: f64,
    repair_count: usize,
    template_count: i32,
    ready: bool,
    pub detected: u32,
}

impl Blanker {
    pub fn new() -> Self {
        Blanker {
            input: vec![0.0; SIZE],
            output: vec![0.0; SIZE],
            hp_sq: vec![0.0; SIZE],
            correction: vec![0.0; SIZE],
            template: [0.0; LEN],
            hp_x: [0.0; 4],
            hp_y: [0.0; 4],
            tags: vec![-1; SIZE],
            pending: Vec::with_capacity(16),
            repairs: [(0, 0); 64],
            time: 0,
            first: -1,
            last: -1,
            hf_first: -1,
            hf_last: -1,
            best_pos: -1,
            last_repair: -999999,
            sum_sq: 0.0,
            hf_now: 0.0,
            hf_old: 0.0,
            alpha: 1.0 / (1.0 + 2.0 * PI * 5100.0 / FS),
            template_power: 0.0,
            best_r: 0.0,
            best_amp: 0.0,
            repair_count: 0,
            template_count: 0,
            ready: false,
            detected: 0,
        }
    }

    fn repair(&mut self, a: i64, e: i64, short: bool) {
        if a >= 1 && e < self.time - 1 {
            let old = self.input[m(a - 1)] as f64;
            let next = self.input[m(e + 1)] as f64;
            let end = f64::max(1.0, (e - a + 2) as f64);
            for k in a..=e {
                self.output[m(k)] = (old + (next - old) * ((k - a + 1) as f64 / end)) as f32;
            }
            self.detected += 1;
        }
        if short {
            self.repairs[self.repair_count & 63] = (a, e);
            self.repair_count += 1;
            if self.pending.len() < 16 {
                self.pending.push(a + PRE);
            }
        }
    }

    fn close_short(&mut self) {
        if self.first < 0 {
            return;
        }
        let (a, e) = ((self.first - PRE).max(1), self.last + POST);
        if e - a <= SHORT_MAX {
            self.repair(a, e, true);
        }
        self.first = -1;
    }

    fn close_long(&mut self) {
        if self.hf_first < 0 {
            return;
        }
        let (a, e) = ((self.hf_first - HF_PRE).max(1), self.hf_last + HF_POST);
        if (HF_MIN..=HF_MAX).contains(&(e - a)) {
            self.repair(a, e, false);
        }
        self.hf_first = -1;
    }

    fn burst(&mut self, x: f64) -> f64 {
        let n = self.time;
        self.time += 1;
        if n >= WINDOW {
            let old = self.input[m(n - WINDOW)] as f64;
            self.sum_sq -= old * old;
        }
        self.sum_sq += x * x;
        self.input[m(n)] = x as f32;
        self.output[m(n)] = x as f32;
        let mut hp = x;
        for s in 0..4 {
            let y = self.alpha * (self.hp_y[s] + hp - self.hp_x[s]);
            self.hp_x[s] = hp;
            self.hp_y[s] = y;
            hp = y;
        }
        let power = hp * hp;
        self.hp_sq[m(n)] = power;
        self.hf_now += power;
        if n >= HF_SHORT {
            self.hf_now -= self.hp_sq[m(n - HF_SHORT)];
        }
        if n >= LAG_A {
            self.hf_old += self.hp_sq[m(n - LAG_A)];
        }
        if n >= LAG_B {
            self.hf_old -= self.hp_sq[m(n - LAG_B)];
        }
        if n > LAG_B {
            let rms = (f64::max(0.0, self.hf_now) / HF_SHORT as f64).sqrt();
            let old = (f64::max(0.0, self.hf_old) / (LAG_B - LAG_A) as f64).sqrt();
            let t = n - HF_SHORT / 2;
            if rms > f64::max(0.007, 3.0 * old) {
                if self.hf_first < 0 {
                    self.hf_first = t;
                }
                self.hf_last = t;
            } else if self.hf_first >= 0 {
                if !(rms < f64::max(0.007 * 0.75, 2.1 * old)) {
                    self.hf_last = t;
                } else if t - self.hf_last > HF_GAP {
                    self.close_long();
                }
            }
            if self.hf_first >= 0 && t - self.hf_first > HF_MAX + HF_GAP {
                self.hf_first = -1;
            }
        }
        if n >= WINDOW {
            let t = n - HALF;
            let mid = self.input[m(t)] as f64;
            let rms = f64::max(1e-8, self.sum_sq / WINDOW as f64).sqrt();
            if mid.abs() > f64::max(0.035, 5.0 * rms) {
                if self.first >= 0 && t - self.last > SHORT_GAP {
                    self.close_short();
                }
                if self.first < 0 {
                    self.first = t;
                }
                self.last = t;
            } else if self.first >= 0 && t - self.last > SHORT_GAP {
                self.close_short();
            }
        }
        if n >= DELAY {
            self.output[m(n - DELAY)] as f64
        } else {
            0.0
        }
    }

    /// Learns the shape of the ringing that follows a pulse.
    fn observe(&mut self, t: i64, n: i64) {
        if t < 64 || t > n - 300 {
            return;
        }
        let (lead, tail, len) = (LEAD as i64, TAIL as i64, LEN as f64);
        let at = |k: i64| self.input[m(k)] as f64;
        let (mut p, mut largest) = (t - 8, 0.0);
        for k in t - 8..t + 48 {
            let a = at(k).abs();
            if a > largest {
                largest = a;
                p = k;
            }
        }
        if p < lead || p + tail >= n || largest < 0.025 {
            return;
        }
        let (mut s0, mut s1) = (0.0, 0.0);
        for k in 0..22 {
            s0 += at(p - lead + k);
        }
        for k in 0..30 {
            s1 += at(p + tail - 30 + k);
        }
        s0 /= 22.0;
        s1 /= 30.0;
        let amp = at(p) - (s0 * (len - 1.0 - lead as f64) + s1 * lead as f64) / (len - 1.0);
        if amp.abs() < 0.025 {
            return;
        }
        let (mut corr, mut a2, mut b2) = (0.0, 0.0, 0.0);
        let mut candidate = [0.0; LEN];
        for (k, c) in candidate.iter_mut().enumerate() {
            let bias = s0 + (s1 - s0) * k as f64 / (len - 1.0);
            let v = (at(p - lead + k as i64) - bias) / amp;
            *c = v;
            if k < LEAD + 144 {
                corr += v * self.template[k];
                a2 += v * v;
                b2 += self.template[k] * self.template[k];
            }
        }
        if self.template_count == 0 {
            self.template = candidate;
            self.template_count = 1;
            return;
        }
        if corr / ((a2 * b2).sqrt() + 1e-12) < 0.71 {
            return;
        }
        let weight = 1.0 / f64::min(12.0, (self.template_count + 1) as f64);
        for k in 0..LEN {
            self.template[k] += (candidate[k] - self.template[k]) * weight;
        }
        self.template_count += 1;
        if self.template_count >= 3 {
            let (mut ta, mut ma) = (0.0, 0.0);
            for v in &self.template[LEAD..LEAD + 24] {
                ma += v * v;
            }
            for v in &self.template[LEAD + 24..LEAD + 120] {
                ta += v * v;
            }
            if ta / (ma + 1e-12) >= 0.055 {
                for k in 0..16 {
                    let s = libm::sin(0.5 * PI * k as f64 / 16.0);
                    self.template[k] *= s * s;
                }
                for k in 0..50 {
                    let c = libm::cos(0.5 * PI * k as f64 / 50.0);
                    self.template[LEN - 50 + k] *= c * c;
                }
                self.ready = true;
            }
        }
    }

    fn match_at(&self, p: i64) -> Option<(f64, f64)> {
        let (mut dot, mut x2, mut rms) = (0.0, 0.0, 0.0);
        for (k, t) in self.template.iter().enumerate() {
            let x = self.input[m(p - LEAD as i64 + k as i64)] as f64;
            dot += x * t;
            x2 += x * x;
        }
        let r = dot.abs() / ((x2 + 1e-12) * (self.template_power + 1e-12)).sqrt();
        let amp = dot / self.template_power;
        for k in (0..1440).step_by(4) {
            let s = self.input[m(p - 360 - k)] as f64;
            rms += s * s;
        }
        rms = (rms / 360.0).sqrt();
        (r >= 0.75 && amp.abs() > f64::max(0.035, 1.4 * rms)).then_some((r, amp))
    }

    /// Subtracts the learned ringing, except where a repair already replaced it.
    fn apply(&mut self, p: i64, amp: f64) {
        for k in 0..LEN {
            let idx = p - LEAD as i64 + k as i64;
            let slot = m(idx);
            if self.tags[slot] != idx {
                self.tags[slot] = idx;
                self.correction[slot] = 0.0;
            }
            let mut protection = 1.0;
            for &(a, b) in &self.repairs[..self.repair_count.min(64)] {
                if idx >= a - 18 && idx <= b + 18 {
                    if idx >= a && idx <= b {
                        protection = 0.0;
                        break;
                    }
                    let distance = if idx < a { a - idx } else { idx - b };
                    protection = f64::min(protection, distance as f64 / 18.0);
                }
            }
            self.correction[slot] -= protection * amp * self.template[k];
        }
        self.last_repair = p;
    }

    pub fn tick(&mut self, x: f64) -> f64 {
        let y = self.burst(x);
        let n = self.time - 1;
        let mut i = 0;
        while i < self.pending.len() {
            if n - self.pending[i] < 310 {
                i += 1;
                continue;
            }
            if !self.ready {
                self.observe(self.pending[i], n);
            }
            self.pending.swap_remove(i);
        }
        if self.ready && self.template_power == 0.0 {
            for v in &self.template {
                self.template_power += v * v;
            }
        }
        if self.ready && n % 2 == 0 {
            let p = n - TAIL as i64 - 1;
            if p > LEAD as i64 && p - self.last_repair > 140 {
                if let Some((r, amp)) = self.match_at(p) {
                    if self.best_pos < 0 || r > self.best_r {
                        self.best_pos = p;
                        self.best_r = r;
                        self.best_amp = amp;
                    }
                }
                if self.best_pos >= 0 && p - self.best_pos > 160 {
                    self.apply(self.best_pos, self.best_amp);
                    self.best_pos = -1;
                    self.best_r = 0.0;
                }
            }
        }
        let z = n - DELAY;
        if z >= 0 && self.tags[m(z)] == z {
            y + self.correction[m(z)]
        } else {
            y
        }
    }
}
