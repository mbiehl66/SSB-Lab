//! CF, the conventional noise suppression: conventional_suppression.js and
//! live_controller.js with the spectral stage. The trial options (mask,
//! multi-frame, MVDR, wideband noise) and the CF stage's own gate are not ported.

use super::{js_round, Block, Lift, BLOCK, FS};
use serde_json::{json, Value};
use std::f64::consts::PI;

pub struct Fft {
    re: Vec<f64>,
    im: Vec<f64>,
}

impl Fft {
    pub fn new(n: usize, inverse: bool) -> Self {
        let mut t = Fft { re: vec![0.0; n], im: vec![0.0; n] };
        let mut size = 2;
        while size <= n {
            let h = size / 2;
            let theta = (if inverse { 2.0 } else { -2.0 }) * PI / size as f64;
            let (wr, wi) = (libm::cos(theta), libm::sin(theta));
            let (mut cr, mut ci) = (1.0, 0.0);
            for j in 0..h {
                t.re[h + j] = cr;
                t.im[h + j] = ci;
                let q = cr * wr - ci * wi;
                ci = cr * wi + ci * wr;
                cr = q;
            }
            size *= 2;
        }
        t
    }
    pub fn run(&self, re: &mut [f64], im: &mut [f64]) {
        let n = self.re.len();
        let (re, im) = (&mut re[..n], &mut im[..n]);
        let mut j = 0;
        for i in 1..n {
            let mut b = n >> 1;
            while j & b != 0 {
                j ^= b;
                b >>= 1;
            }
            j ^= b;
            if i < j {
                re.swap(i, j);
                im.swap(i, j);
            }
        }
        let mut size = 2;
        while size <= n {
            let h = size / 2;
            let (tr, ti) = (&self.re[h..size], &self.im[h..size]);
            for (re, im) in re.chunks_exact_mut(size).zip(im.chunks_exact_mut(size)) {
                let (ra, rb) = re.split_at_mut(h);
                let (ia, ib) = im.split_at_mut(h);
                for j in 0..h {
                    let vr = rb[j] * tr[j] - ib[j] * ti[j];
                    let vi = rb[j] * ti[j] + ib[j] * tr[j];
                    rb[j] = ra[j] - vr;
                    ib[j] = ia[j] - vi;
                    ra[j] += vr;
                    ia[j] += vi;
                }
            }
            size *= 2;
        }
    }
}

/// Everything that is cleared when the frame length changes.
struct Frames {
    n: usize,
    ring: Vec<f64>,
    /// The filtered receiver sound without suppression, delayed equally.
    reference: Vec<f32>,
    out: Vec<f64>,
    norm: Vec<f64>,
    window: Vec<f64>,
    re: Vec<f64>,
    im: Vec<f64>,
    forward: Fft,
    inverse: Fft,
}

impl Frames {
    fn new(n: usize) -> Self {
        Frames {
            n,
            ring: vec![0.0; n],
            reference: vec![0.0; 2 * n],
            out: vec![0.0; 4 * n],
            norm: vec![0.0; 4 * n],
            window: (0..n).map(|i| 0.5 - 0.5 * libm::cos(2.0 * PI * i as f64 / n as f64)).collect(),
            re: vec![0.0; n],
            im: vec![0.0; n],
            forward: Fft::new(n, false),
            inverse: Fft::new(n, true),
        }
    }
    fn clear(&mut self) {
        self.ring.fill(0.0);
        self.reference.fill(0.0);
        self.out.fill(0.0);
        self.norm.fill(0.0);
    }
}

struct Noise {
    noise: Vec<f64>,
    smooth: Vec<f64>,
    gain: Vec<f64>,
    started: bool,
}

impl Noise {
    fn new(n: usize) -> Self {
        let bins = n / 2 + 1;
        Noise { noise: vec![0.0; bins], smooth: vec![0.0; bins], gain: vec![1.0; bins], started: false }
    }
}

pub struct Cf {
    lift: Lift,
    frames: Frames,
    noise: Noise,
    samples: usize,
    fast_path: bool,
    low_latency: bool,
    enable_nr: bool,
    /// The settings whose change restarts the noise estimate.
    stages: [Value; 2],
    strength: f64,
    wet: f64,
    wet_target: f64,
    dry_wet: f64,
    dry_wet_target: f64,
    guide: Option<(f64, usize)>,
    pub attenuation_db: f64,
}

impl Default for Cf {
    fn default() -> Self {
        Cf {
            lift: Lift::default(),
            frames: Frames::new(2048),
            noise: Noise::new(2048),
            samples: 0,
            fast_path: false,
            low_latency: false,
            enable_nr: true,
            stages: [Value::Null, Value::Null],
            strength: 0.3,
            wet: 0.95,
            wet_target: 0.95,
            dry_wet: 1.0,
            dry_wet_target: 1.0,
            guide: None,
            attenuation_db: 0.0,
        }
    }
}

impl Cf {
    /// Messages as the page sends them to the browser's CF processor.
    pub fn message(&mut self, m: &Value) -> Result<(), String> {
        match m["type"].as_str() {
            Some("mix") => {
                if let Some(wet) = m["wet"].as_f64() {
                    self.wet_target = wet.clamp(0.0, 1.0);
                }
            }
            Some("vad_guidance") => {
                self.guide = (m["enabled"] == true)
                    .then(|| (m["agreement"].as_f64().unwrap_or(0.0).clamp(0.0, 1.0), self.samples));
            }
            // The shared front end has the blanker.
            Some("resetBlanker") => {}
            Some("bypass") => self.dry_wet_target = if m["enabled"] == true { 0.0 } else { 1.0 },
            Some("parameters") => return self.parameters(&m["params"], m["bypass"] == true),
            other => return Err(format!("CF: unknown message {other:?}")),
        }
        Ok(())
    }

    fn parameters(&mut self, p: &Value, bypass: bool) -> Result<(), String> {
        let on = |v: &Value| v.as_f64().is_some_and(|v| v != 0.0);
        // The shared front end does these three before CF, as in the page.
        for name in ["enable_blanker", "enable_bandpass", "enable_notch", "enable_gate", "mvdr_candidate", "adaptive_wide_noise"] {
            if p[name] == true {
                return Err(format!("CF: {name} is not available in the Rust version"));
            }
        }
        for stage in ["mask", "multi"] {
            if p["chain_enabled"][stage] == true && on(&p["chain_strength"][stage]) {
                return Err(format!("CF: the {stage} stage is not available in the Rust version"));
            }
        }
        let old = (self.low_latency, self.fast_path, self.enable_nr, self.stages.clone());
        let flag = |name: &str, value: &mut bool| if let Some(v) = p[name].as_bool() { *value = v };
        flag("fast_path", &mut self.fast_path);
        flag("low_latency", &mut self.low_latency);
        flag("enable_nr", &mut self.enable_nr);
        for (i, name) in ["chain_order", "chain_enabled"].iter().enumerate() {
            if !p[name].is_null() {
                self.stages[i] = p[name].clone();
            }
        }
        if !p["chain_strength"].is_null() {
            self.strength = p["chain_strength"]["spectral"].as_f64().unwrap_or(0.0).clamp(0.0, 1.0);
        }
        if old.0 != self.low_latency {
            // Contest: 21 ms instead of 43 ms frames.
            self.frames = Frames::new(if self.low_latency { 1024 } else { 2048 });
        } else if old.1 != self.fast_path {
            self.frames.clear();
        }
        let restarted = old.0 != self.low_latency || old.1 != self.fast_path;
        if restarted {
            self.samples = 0;
            self.guide = None;
            self.attenuation_db = 0.0;
        }
        if restarted || old.2 != self.enable_nr || old.3 != self.stages {
            self.noise = Noise::new(self.frames.n);
        }
        self.dry_wet_target = if bypass { 0.0 } else { 1.0 };
        Ok(())
    }

    fn spectral_strength(&self) -> f64 {
        let enabled = self.stages[1].is_null() || self.stages[1]["spectral"] == true;
        let ordered = self.stages[0].as_array().is_none_or(|a| a.iter().any(|v| v == "spectral"));
        if self.enable_nr && enabled && ordered { self.strength } else { 0.0 }
    }

    /// What the page shows, every 20 frames.
    pub fn meter(&self) -> Option<Value> {
        (self.samples % (5 * self.frames.n) < BLOCK).then(|| {
            json!({"type": "meter", "impulses": 0, "notches": 0, "gate_attenuation_db": 0, "multi_attenuation_db": 0,
                   "nr_attenuation_db": js_round(self.attenuation_db * 10.0) / 10.0,
                   "latency_ms": js_round(1000.0 * self.latency_samples() as f64 / FS)})
        })
    }

    pub fn latency_samples(&self) -> usize {
        if self.fast_path { 0 } else { self.frames.n }
    }

    fn frame(&mut self) {
        let strength = self.spectral_strength();
        let guided = self
            .guide
            .is_some_and(|(agree, at)| ((self.samples - at) as f64) < FS * 0.35 && agree >= 0.80);
        let f = &mut self.frames;
        let n = f.n;
        let half = n / 2;
        let start = self.samples + 4 * n - n; // + 4n keeps it positive; every ring divides 4n
        let (re, im) = (&mut f.re[..], &mut f.im[..]);
        for i in 0..n {
            re[i] = f.ring[(start + i) & (n - 1)] * f.window[i];
            im[i] = 0.0;
        }
        f.forward.run(re, im);
        self.attenuation_db = 0.0;
        if strength > 0.0 {
            let s = &mut self.noise;
            let frame_seconds = (n / 4) as f64 / FS;
            for k in 0..=half {
                let p = re[k] * re[k] + im[k] * im[k] + 1e-13;
                if !s.started {
                    s.noise[k] = p;
                    s.smooth[k] = p;
                    continue;
                }
                s.smooth[k] = 0.85 * s.smooth[k] + 0.15 * p;
                let (ps, old) = (s.smooth[k], s.noise[k]);
                let ratio = ps / f64::max(old, 1e-12);
                let mut speed = if ratio < 1.0 {
                    0.035
                } else if ratio < 1.6 {
                    0.014
                } else if ratio < 2.5 {
                    0.003
                } else {
                    0.0003
                };
                if guided && ratio > 1.30 {
                    speed *= 0.35;
                }
                s.noise[k] = f64::max(1e-12, old + speed * (ps - old));
            }
            s.started = true;
            let gain_alpha = 1.0 - libm::pow(0.4, frame_seconds / 0.008);
            let mask_power = 0.5 + strength;
            let (mut sum, mut count) = (0.0, 0);
            for k in 0..=half {
                let (from, to) = (k.saturating_sub(1), (k + 1).min(half));
                let bins = (to - from + 1) as f64;
                let (mut energy, mut noise) = (0.0, 0.0);
                for j in from..=to {
                    energy += s.smooth[j];
                    noise += s.noise[j];
                }
                let snr = 10.0 * libm::log10(f64::max(energy / bins, 1e-12) / f64::max(noise / bins, 1e-12));
                let speech = 1.0 / (1.0 + libm::exp(-f64::max(-30.0, f64::min(30.0, (snr - 4.0) / 2.0))));
                let target = f64::max(0.10, libm::pow(speech, mask_power));
                let gain = s.gain[k] + gain_alpha * (target - s.gain[k]);
                s.gain[k] = gain;
                re[k] *= gain;
                im[k] *= gain;
                let hz = k as f64 * FS / n as f64;
                if (300.0..=3000.0).contains(&hz) {
                    sum += gain;
                    count += 1;
                }
            }
            self.attenuation_db = -20.0 * libm::log10(f64::max(1e-5, sum / count as f64));
        }
        im[0] = 0.0;
        im[half] = 0.0;
        for k in 1..half {
            re[n - k] = re[k];
            im[n - k] = -im[k];
        }
        f.inverse.run(re, im);
        for i in 0..n {
            let idx = (start + i) & (4 * n - 1);
            let w = f.window[i];
            f.out[idx] += re[i] / n as f64 * w;
            f.norm[idx] += w * w;
        }
    }

    /// Suppresses `block` and returns the equally delayed sound without suppression.
    pub fn process(&mut self, block: &mut Block) -> Block {
        self.lift.apply(&mut [block]);
        let n = self.frames.n;
        let mut reference = [0.0; BLOCK];
        // The hop (512 or 256) is a multiple of the block, so a frame is due only at its end.
        let first = self.samples;
        for (i, &x) in block.iter().enumerate() {
            self.frames.ring[(first + i) & (n - 1)] = x as f64;
            self.frames.reference[(first + i) & (2 * n - 1)] = x;
        }
        self.samples += BLOCK;
        if !self.fast_path && self.samples % (n / 4) == 0 {
            self.frame();
        }
        let f = &mut self.frames;
        for i in 0..BLOCK {
            let (mut wet, mut dry) = (0.0, 0.0);
            if self.fast_path {
                wet = block[i] as f64;
                dry = wet;
            } else if first + i + 1 >= n {
                let read = first + i + 1 - n;
                let k = read & (4 * n - 1);
                wet = if f.norm[k] > 1e-8 { f.out[k] / f.norm[k] } else { 0.0 };
                f.out[k] = 0.0;
                f.norm[k] = 0.0;
                dry = f.reference[read & (2 * n - 1)] as f64;
            }
            self.wet += 0.001 * (self.wet_target - self.wet);
            wet = dry * (1.0 - self.wet) + wet * self.wet;
            self.dry_wet += 0.001 * (self.dry_wet_target - self.dry_wet);
            block[i] = (dry * (1.0 - self.dry_wet) + wet * self.dry_wet) as f32;
            reference[i] = dry as f32;
        }
        reference
    }
}
