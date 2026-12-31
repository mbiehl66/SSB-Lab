//! Radio sound -> receive filters -> CF -> output, in the order of the page,
//! and the page's settings for normal SSB reception.

use super::{cf::Cf, front::FrontEnd, js_round, output::Output, Block};
use serde_json::{json, Value};

#[derive(Default)]
pub struct Chain {
    pub front: FrontEnd,
    pub cf: Cf,
    pub output: Output,
}

impl Chain {
    pub fn process(&mut self, block: &mut Block) {
        self.front.process(block);
        let mut reference = self.cf.process(block);
        self.output.process(block, &mut reference);
    }

    /// Delay of the filters themselves, in samples.
    pub fn latency_samples(&self, settings: &Settings) -> usize {
        self.cf.latency_samples() + if settings.contest { 0 } else { 576 }
    }

    pub fn message(&mut self, target: &str, m: &Value) -> Result<(), String> {
        match target {
            "front" => self.front.message(m),
            "cf" => self.cf.message(m),
            "output" => self.output.message(m),
            _ => Err(format!("unknown target {target}")),
        }
    }
}

/// The controls that every connected browser shares.
#[derive(Clone, Debug, PartialEq)]
pub struct Settings {
    pub suppression: bool,
    pub level: f64,
    pub contest: bool,
    pub band_low: f64,
    pub band_high: f64,
    pub volume_db: f64,
}

impl Default for Settings {
    /// As the page starts.
    fn default() -> Self {
        Settings { suppression: true, level: 3.0, contest: false, band_low: 80.0, band_high: 3000.0, volume_db: 0.0 }
    }
}

/// spectralStrengthForLevel in interface.html.
pub fn spectral_strength(level: f64) -> f64 {
    const ALPHA: [f64; 15] = [
        0.95, 0.93214, 0.91429, 0.9, 0.9, 0.9, 0.85, 0.725, 0.6, 0.50714, 0.43571, 0.36429, 0.30714, 0.25357, 0.2,
    ];
    let v = js_round(level).clamp(1.0, 10.0);
    let pos = (v - 1.0) * 14.0 / 9.0;
    let lo = pos.floor();
    let frac = pos - lo;
    let alpha = ALPHA[lo as usize] * (1.0 - frac) + ALPHA[(lo as usize + 1).min(14)] * frac;
    (0.8 * ((1.0 - alpha) / 0.8) + 0.2 * ((v - 1.0) / 9.0)).clamp(0.0, 1.0)
}

impl Settings {
    /// Applies the values that a browser sent; anything invalid is ignored.
    pub fn update(&mut self, m: &Value) {
        let number = |name: &str, value: &mut f64, low, high| {
            if let Some(v) = m[name].as_f64() {
                *value = js_round(v).clamp(low, high);
            }
        };
        number("level", &mut self.level, 1.0, 10.0);
        number("bandLow", &mut self.band_low, 80.0, 1800.0);
        number("bandHigh", &mut self.band_high, 1200.0, 3000.0);
        number("volumeDb", &mut self.volume_db, -12.0, 12.0);
        if self.band_high - self.band_low < 100.0 {
            self.band_low = self.band_high - 100.0;
        }
        if let Some(v) = m["suppression"].as_bool() {
            self.suppression = v;
        }
        if let Some(v) = m["contest"].as_bool() {
            self.contest = v;
        }
    }

    pub fn json(&self) -> Value {
        json!({"suppression": self.suppression, "level": self.level, "contest": self.contest,
               "bandLow": self.band_low, "bandHigh": self.band_high, "volumeDb": self.volume_db})
    }

    /// The messages that the page's sendLiveSettings() posts for these controls.
    pub fn messages(&self) -> Vec<(&'static str, Value)> {
        let gain = libm::pow(10.0, (6.0 + self.volume_db) / 20.0);
        vec![
            ("front", json!({"type": "parameters", "params": {
                "enable_blanker": true, "blanker_mode": if self.contest { "classic" } else { "v3" },
                "blank_threshold": 11, "blank_max_ms": 2,
                "enable_bandpass": true, "band_low": self.band_low, "band_high": self.band_high, "band_order": 4,
                "enable_notch": true, "notch": 0.95, "notch_width": 8}})),
            ("cf", json!({"type": "parameters", "bypass": !self.suppression, "params": {
                "enable_blanker": false, "enable_bandpass": false, "enable_notch": false, "enable_gate": false,
                "enable_nr": true, "low_latency": self.contest, "fast_path": false,
                "chain_order": ["spectral"], "chain_enabled": {"spectral": true, "mask": false, "multi": false},
                "chain_strength": {"spectral": spectral_strength(self.level), "mask": 0, "multi": 0}}})),
            ("cf", json!({"type": "mix", "wet": 0.95})),
            ("output", json!({"type": "settings", "fixedOutput": true, "gateEnabled": false, "lufsTarget": false,
                "gain": gain, "bypass": !self.suppression, "finalBandLimit": true, "finalBandOrder": 4,
                "finalBandLow": self.band_low, "finalBandHigh": self.band_high})),
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strength_follows_the_page() {
        // The page's start value for level 3 is .14444444444444443.
        assert!((spectral_strength(3.0) - 0.144444444).abs() < 1e-5, "{}", spectral_strength(3.0));
        assert!((spectral_strength(10.0) - 1.0).abs() < 1e-9);
    }

    #[test]
    fn unsupported_settings_are_refused() {
        let mut chain = Chain::default();
        assert!(chain.message("cf", &json!({"type": "parameters", "params": {"mvdr_candidate": true}})).is_err());
        assert!(chain.message("output", &json!({"type": "settings", "fixedOutput": false})).is_err());
        for (target, m) in Settings::default().messages() {
            chain.message(target, &m).unwrap();
        }
    }

    #[test]
    fn invalid_settings_are_limited() {
        let mut s = Settings::default();
        s.update(&json!({"level": 99, "bandLow": 1800, "bandHigh": 0, "volumeDb": "loud", "contest": 1}));
        assert_eq!((s.level, s.band_low, s.band_high, s.volume_db, s.contest), (10.0, 1100.0, 1200.0, 0.0, false));
    }
}
