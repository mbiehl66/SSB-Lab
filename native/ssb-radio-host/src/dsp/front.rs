//! The receive filters: impulse blanker, bandpass and notches
//! (interference_suppression.js, receiver_notch_bank.js, noise_blanking.js).

use super::{blanker::Blanker, furnace::Furnace, js_round, rate, Biquad, Block, Lift, BLOCK, FS, Q4, Q8};
use serde_json::{json, Value};
use std::f64::consts::PI;

struct Pass {
    q: Biquad,
    quality: f64,
    high: bool,
    freq: f64,
}

impl Pass {
    fn new(high: bool, quality: f64, freq: f64) -> Self {
        let mut p = Pass { q: Biquad::default(), quality, high, freq: 0.0 };
        p.set(freq);
        p
    }
    fn set(&mut self, freq: f64) {
        let freq = f64::min(0.45 * FS, f64::max(40.0, freq));
        if (freq - self.freq).abs() < 0.5 {
            return;
        }
        self.freq = freq;
        let w = 2.0 * PI * freq / FS;
        let (c, sn) = (libm::cos(w), libm::sin(w));
        let a = sn / (2.0 * self.quality);
        let d = 1.0 + a;
        let q = &mut self.q;
        q.b0 = ((if self.high { 1.0 + c } else { 1.0 - c }) / 2.0) / d;
        q.b1 = (if self.high { -(1.0 + c) } else { 1.0 - c }) / d;
        q.b2 = q.b0;
        q.a1 = (-2.0 * c) / d;
        q.a2 = (1.0 - a) / d;
    }
}

#[derive(Clone)]
struct Notch {
    q: Biquad,
    freq: f64,
    width: Option<f64>,
    depth: f64,
    mix: f64,
}

impl Notch {
    fn new() -> Self {
        Notch { q: Biquad { b0: 1.0, ..Default::default() }, freq: 0.0, width: None, depth: 0.0, mix: 0.0 }
    }
    fn set(&mut self, freq: f64, width: f64) {
        let freq = f64::max(50.0, f64::min(FS * 0.45, freq));
        let width = f64::max(2.0, f64::min(800.0, width));
        if (freq - self.freq).abs() < 0.15 && self.width == Some(width) {
            return;
        }
        self.freq = freq;
        self.width = Some(width);
        let w = 2.0 * PI * freq / FS;
        let a = libm::sin(w) / (2.0 * (freq / width));
        let d = 1.0 + a;
        self.q.b0 = 1.0 / d;
        self.q.b1 = -2.0 * libm::cos(w) / d;
        self.q.b2 = 1.0 / d;
        self.q.a1 = -2.0 * libm::cos(w) / d;
        self.q.a2 = (1.0 - a) / d;
    }
}

/// Order, selection limit and the depth below which a removed notch may stop.
const KINDS: [(&str, usize, f64); 5] = [
    ("furnace", 48, 0.05),
    ("solar", 60, 0.002),
    ("tone", 8, 0.002),
    ("manual", 1, 0.002),
    ("adjacent", 1, 0.002),
];

pub struct FrontEnd {
    lift: Lift,
    blanker: Blanker,
    v3_mode: bool,
    enable_blanker: bool,
    threshold: f64,
    max_run: f64,
    env_alpha: f64,
    envelope: f64,
    last_sample: f64,
    blank_run: f64,
    impulses: u32,
    hp: Vec<Pass>,
    lp: Vec<Pass>,
    hp_sharp: Vec<Pass>,
    lp_sharp: Vec<Pass>,
    enable_bandpass: bool,
    sharp: bool,
    sharp_blend: f64,
    sharp_rested: bool,
    fade: f64,
    enable_notch: bool,
    notch_strength: f64,
    notches: [Vec<Notch>; 5],
    samples: usize,
    input_power: f64,
    output_power: f64,
    furnace: Option<Furnace>,
    /// The sound after the furnace notches and after the solar notches, for the display.
    pub after_furnace: Block,
    pub after_solar: Block,
}

impl Default for FrontEnd {
    fn default() -> Self {
        let bank = |high, q: &[f64], f| q.iter().map(|&q| Pass::new(high, q, f)).collect::<Vec<_>>();
        FrontEnd {
            lift: Lift::default(),
            blanker: Blanker::new(),
            v3_mode: false,
            enable_blanker: true,
            threshold: 11.0,
            max_run: 96.0,
            env_alpha: rate(0.085),
            envelope: 0.015,
            last_sample: 0.0,
            blank_run: 0.0,
            impulses: 0,
            hp: bank(true, &Q4, 250.0),
            lp: bank(false, &Q4, 2950.0),
            hp_sharp: bank(true, &Q8, 250.0),
            lp_sharp: bank(false, &Q8, 2950.0),
            enable_bandpass: true,
            sharp: false,
            sharp_blend: 0.0,
            sharp_rested: false,
            fade: rate(0.03),
            enable_notch: true,
            notch_strength: 0.7,
            notches: Default::default(),
            samples: 0,
            input_power: 1e-7,
            output_power: 1e-7,
            furnace: None,
            after_furnace: [0.0; BLOCK],
            after_solar: [0.0; BLOCK],
        }
    }
}

impl FrontEnd {
    /// Messages as the page sends them to the browser's front end.
    pub fn message(&mut self, m: &Value) -> Result<(), String> {
        match m["type"].as_str() {
            Some("resetBlanker") => self.blanker = Blanker::new(),
            Some("notches") => self.set_notches(&m["notches"]),
            Some("parameters") => self.parameters(&m["params"]),
            other => return Err(format!("front end: unknown message {other:?}")),
        }
        Ok(())
    }

    fn parameters(&mut self, p: &Value) {
        let old = (self.v3_mode, self.enable_blanker);
        let flag = |name: &str, value: &mut bool| if let Some(v) = p[name].as_bool() { *value = v };
        flag("enable_blanker", &mut self.enable_blanker);
        flag("enable_bandpass", &mut self.enable_bandpass);
        flag("enable_notch", &mut self.enable_notch);
        if let Some(mode) = p["blanker_mode"].as_str() {
            self.v3_mode = mode == "v3";
        }
        if let Some(v) = p["blank_threshold"].as_f64() {
            self.threshold = v;
        }
        if let Some(v) = p["blank_max_ms"].as_f64() {
            self.max_run = f64::max(1.0, js_round(v * FS / 1000.0));
        }
        if let Some(v) = p["band_order"].as_f64() {
            self.sharp = v == 8.0;
        }
        if let Some(v) = p["notch"].as_f64() {
            self.notch_strength = v.clamp(0.0, 1.0);
        }
        if let Some(v) = p["band_low"].as_f64() {
            self.hp.iter_mut().chain(&mut self.hp_sharp).for_each(|f| f.set(v));
        }
        if let Some(v) = p["band_high"].as_f64() {
            self.lp.iter_mut().chain(&mut self.lp_sharp).for_each(|f| f.set(v));
        }
        match p["furnace_detector"].as_bool() {
            Some(true) if self.furnace.is_none() => self.furnace = Some(Furnace::default()),
            Some(false) => self.furnace = None,
            _ => {}
        }
        if old != (self.v3_mode, self.enable_blanker) {
            self.blanker = Blanker::new();
        }
    }

    /// A notch that moves a little keeps its filter memory; a removed one fades out.
    fn set_notches(&mut self, items: &Value) {
        let mut incoming: [Vec<(f64, f64, f64)>; 5] = Default::default();
        for v in items.as_array().into_iter().flatten() {
            let Some(freq) = v.as_f64().or_else(|| v["freq"].as_f64()) else { continue };
            let kind = KINDS.iter().position(|k| v["kind"].as_str() == Some(k.0)).unwrap_or(2);
            if incoming[kind].len() < KINDS[kind].1 {
                let width = v["width"].as_f64().filter(|w| *w != 0.0).unwrap_or(8.0);
                incoming[kind].push((freq, width, v["depth"].as_f64().unwrap_or(1.0).clamp(0.0, 1.0)));
            }
        }
        for (kind, wanted) in incoming.iter().enumerate() {
            let old = std::mem::take(&mut self.notches[kind]);
            let mut claimed = vec![false; old.len()];
            let mut next = Vec::with_capacity(2 * KINDS[kind].1);
            for &(freq, width, depth) in wanted {
                let near = |n: &Notch| {
                    (n.freq - freq).abs() < f64::max(16.0, f64::min(n.width.unwrap_or(width), width) * 0.25)
                };
                let mut n = match (0..old.len()).find(|&i| !claimed[i] && near(&old[i])) {
                    Some(i) => {
                        claimed[i] = true;
                        old[i].clone()
                    }
                    None => Notch::new(),
                };
                n.set(freq, width);
                n.depth = depth;
                next.push(n);
            }
            for (i, mut n) in old.into_iter().enumerate() {
                if !claimed[i] && n.mix > KINDS[kind].2 && next.len() < 2 * KINDS[kind].1 {
                    n.depth = 0.0;
                    next.push(n);
                }
            }
            self.notches[kind] = next;
        }
    }

    pub fn impulses(&self) -> u32 {
        self.impulses
    }

    /// The levels that the page shows, about three times a second.
    pub fn meter(&self) -> Option<Value> {
        let db = |p: f64| 10.0 * libm::log10(f64::max(p, 1e-14));
        (self.samples % 15360 < BLOCK).then(|| {
            json!({"type": "meter", "impulses": self.impulses, "notches": self.notches.iter().map(Vec::len).sum::<usize>(),
                   "rms_demod_db": db(self.input_power), "rms_stage12_db": db(self.output_power)})
        })
    }

    /// The spectrum of the last block, if the page asked for the detector and a new one is ready.
    pub fn furnace_spectrum(&mut self, input: &Block) -> Option<&[f32]> {
        let furnace = self.furnace.as_mut()?;
        furnace.push(input).then_some(&furnace.db)
    }

    fn classic(&mut self, x: f64) -> f64 {
        let mag = x.abs();
        let safe = f64::min(mag, self.envelope * 6.0 + 0.004);
        self.envelope += (safe - self.envelope) * self.env_alpha;
        let mut raw = x;
        if self.enable_blanker
            && self.threshold > 0.0
            && mag > self.threshold * f64::max(self.envelope, 0.00015)
            && self.blank_run < self.max_run
        {
            raw = self.last_sample;
            if self.blank_run == 0.0 {
                self.impulses += 1;
            }
            self.blank_run += 1.0;
        } else {
            self.blank_run = 0.0;
        }
        self.last_sample = raw;
        raw
    }

    /// Filters `block` and returns the unfiltered input, in which silence is lifted.
    pub fn process(&mut self, block: &mut Block) -> Block {
        self.lift.apply(&mut [block]);
        let input = *block;
        let alpha = rate(0.45);
        let v3 = self.enable_blanker && self.v3_mode;
        let strength = if self.enable_notch { self.notch_strength } else { 0.0 };
        for (i, sample) in block.iter_mut().enumerate() {
            let x = *sample as f64;
            let raw = if v3 { self.blanker.tick(x) } else { self.classic(x) };
            let bp = self.hp.iter_mut().chain(&mut self.lp).fold(raw, |y, f| f.q.tick(y));
            let mut bs = bp;
            let sharp = self.hp_sharp.iter_mut().chain(&mut self.lp_sharp);
            if !self.sharp && self.sharp_blend < 1e-6 {
                if self.sharp_blend != 0.0 || !self.sharp_rested {
                    self.sharp_blend = 0.0;
                    self.sharp_rested = true;
                    sharp.for_each(|f| f.q.rest());
                }
            } else {
                self.sharp_rested = false;
                bs = sharp.fold(raw, |y, f| f.q.tick(y));
                self.sharp_blend += ((if self.sharp { 1.0 } else { 0.0 }) - self.sharp_blend) * self.fade;
            }
            let mut y = if self.enable_bandpass { bp + (bs - bp) * self.sharp_blend } else { raw };
            for (kind, notches) in self.notches.iter_mut().enumerate() {
                for n in notches {
                    n.mix += self.fade * (n.depth - n.mix);
                    let filtered = n.q.tick(y);
                    y += (filtered - y) * strength * n.mix;
                }
                match kind {
                    0 => self.after_furnace[i] = y as f32,
                    1 => self.after_solar[i] = y as f32,
                    _ => {}
                }
            }
            *sample = y as f32;
            self.input_power += (x * x - self.input_power) * alpha;
            self.output_power += (y * y - self.output_power) * alpha;
        }
        if v3 {
            self.impulses = self.blanker.detected;
        }
        self.samples += BLOCK;
        input
    }
}
