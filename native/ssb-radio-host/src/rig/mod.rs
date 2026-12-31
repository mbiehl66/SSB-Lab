//! Radio control. One of CI-V, Hamlib and flrig holds the radio's serial port.
//! The addresses and answers are those of the application (`ssb/radio/routes.py`
//! and `ownership.py`), so that its page works without a change.

mod civ;
mod flrig;
mod hamlib;
mod port;

use crate::settings;
use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const HAMLIB: [&str; 2] = ["kx2", "kx3"];

/// Rounds as the application does.
fn tenths(v: f64) -> f64 {
    format!("{v:.1}").parse().unwrap_or(v)
}
fn hundredths(v: f64) -> f64 {
    format!("{v:.2}").parse().unwrap_or(v)
}
fn to_u8(v: i64) -> u8 {
    v.clamp(0, 255) as u8
}

/// An answer that several pages ask for shortly after one another. It is read
/// from the radio once, so that more pages do not slow the serial connection.
#[derive(Default)]
struct Shared(Mutex<Option<(Instant, u64, Value)>>);

pub struct Rig {
    civ: Arc<civ::Civ>,
    hamlib: hamlib::Hamlib,
    flrig: Arc<flrig::Flrig>,
    /// Held while the serial port changes hands.
    switch: Mutex<()>,
    /// Counts changes. Shared answers from before a change are not used.
    changes: AtomicU64,
    levels: Shared,
    meters: Shared,
    receiver: Shared,
    transmitter: Shared,
    /// The transmitter is on, or may be.
    keyed: AtomicBool,
    ending: AtomicBool,
}

type Answer = Result<Value, String>;

fn number(v: &Value) -> Option<f64> {
    v.as_f64().or_else(|| v.as_str()?.trim().parse().ok()).filter(|v| v.is_finite())
}
fn truth(v: &Value) -> bool {
    !(v.is_null() || *v == false || v.as_f64() == Some(0.0) || v == "")
}
fn preferred() -> String {
    settings::get("radio_owner").as_str().unwrap_or("auto").into()
}

impl Rig {
    pub fn new(application: Option<PathBuf>) -> Arc<Rig> {
        Arc::new(Rig {
            civ: Default::default(),
            hamlib: hamlib::Hamlib::new(application),
            flrig: Default::default(),
            switch: Mutex::default(),
            changes: AtomicU64::new(0),
            levels: Shared::default(),
            meters: Shared::default(),
            receiver: Shared::default(),
            transmitter: Shared::default(),
            keyed: AtomicBool::new(false),
            ending: AtomicBool::new(false),
        })
    }

    /// Whether this program answers these addresses.
    pub fn serves(path: &str) -> bool {
        path == "/api/rig" || path.starts_with("/api/rig/") || path.starts_with("/api/radio/") || path == "/api/scope" || path == "/api/scope/window"
    }

    fn open_civ(&self) -> bool {
        for _ in 0..4 {
            if self.ending.load(Ordering::SeqCst) {
                return false;
            }
            if self.civ.start() {
                return true;
            }
            // The program that had the port needs a moment to release it.
            std::thread::sleep(Duration::from_millis(250));
        }
        false
    }

    /// Connects the radio and keeps it connected.
    pub fn start(self: &Arc<Self>) {
        let wanted = preferred();
        if HAMLIB.contains(&wanted.as_str()) {
            match self.hamlib.start(Some(&wanted), None) {
                Ok(_) => println!("Radio: Hamlib {wanted}"),
                Err(e) => println!("Radio: Hamlib {wanted} is not connected: {e}"),
            }
        } else {
            if wanted == "civ" {
                self.flrig.quit();
            }
            if wanted != "flrig" && !flrig::running() && self.civ.start() {
                println!("Radio: CI-V on {}, with band scope", self.civ.path());
            } else {
                let ports = port::candidates().join(", ");
                let reason = if wanted == "flrig" { "as chosen" } else if ports.is_empty() { "no serial port of an IC-7300 found" } else { &ports };
                println!("Radio: using flrig if it is installed ({reason}). A radio that is connected later is found by itself.");
                self.flrig.ensure();
            }
        }
        let me = self.clone();
        std::thread::spawn(move || me.watch());
    }

    fn watch(&self) {
        while !self.ending.load(Ordering::SeqCst) {
            std::thread::sleep(Duration::from_secs(3));
            let _one = self.switch.lock().unwrap();
            let wanted = preferred();
            if HAMLIB.contains(&wanted.as_str()) {
                if self.civ.available() {
                    self.civ.close();
                }
                continue;
            }
            let running = flrig::running();
            if self.civ.available() && running {
                println!("Radio: flrig was started and gets the serial port.");
                self.release();
                self.civ.close();
            } else if !self.civ.available() && !running && wanted != "flrig" && self.open_civ() {
                println!("Radio: CI-V on {}, with band scope", self.civ.path());
                // The connection was lost while transmitting.
                if self.keyed.load(Ordering::SeqCst) {
                    self.key(false);
                }
            }
        }
    }

    fn owner(&self) -> String {
        let wanted = preferred();
        if HAMLIB.contains(&wanted.as_str()) {
            wanted
        } else if self.civ.available() {
            "civ".into()
        } else if self.hamlib.running() {
            Some(self.hamlib.selected()).filter(|s| !s.is_empty()).unwrap_or("hamlib".into())
        } else {
            "flrig".into()
        }
    }

    fn give_port(&self, owner: &str, device: Option<&str>) -> Result<(), String> {
        const BUSY: &str = "flrig would not quit; close it and try again";
        match owner {
            "civ" => {
                self.hamlib.stop();
                if !self.flrig.quit() {
                    return Err(BUSY.into());
                }
                if !self.civ.available() && !self.open_civ() {
                    let error = Some(self.civ.error()).filter(|e| !e.is_empty()).unwrap_or("no serial device".into());
                    return Err(format!("Cannot open the CI-V port: {error}"));
                }
            }
            "flrig" => {
                self.hamlib.stop();
                self.civ.close();
                self.flrig.ensure();
            }
            _ => {
                self.civ.close();
                if !self.flrig.quit() {
                    return Err(BUSY.into());
                }
                self.hamlib.start(Some(owner), device)?;
            }
        }
        Ok(())
    }

    fn set_owner(&self, owner: &str, device: Option<&str>) -> Result<(), String> {
        let _one = self.switch.lock().unwrap();
        self.release();
        let before = preferred();
        settings::save(json!({"radio_owner": owner}));
        self.give_port(owner, device).inspect_err(|_| {
            // A failed change must not leave the radio without a connection.
            settings::save(json!({"radio_owner": before}));
            self.civ.close();
            if before == "auto" {
                self.open_civ();
            } else {
                let _ = self.give_port(&before, None);
            }
        })
    }

    /* ---- transmit ---- */
    pub fn keyed(&self) -> bool {
        self.keyed.load(Ordering::SeqCst)
    }

    pub fn key(&self, on: bool) -> bool {
        if on && self.ending.load(Ordering::SeqCst) {
            return false;
        }
        // Before the command: a lost answer can still leave the radio transmitting.
        if on {
            self.keyed.store(true, Ordering::SeqCst);
        }
        self.changes.fetch_add(1, Ordering::SeqCst);
        let done = if self.civ.available() {
            self.civ.set_ptt(on)
        } else if self.hamlib.running() {
            self.hamlib.set_ptt(on).is_ok()
        } else {
            self.flrig.set_ptt(on).is_ok()
        };
        self.changes.fetch_add(1, Ordering::SeqCst);
        if !on && done {
            self.keyed.store(false, Ordering::SeqCst);
        }
        done
    }

    /// Ends a transmission, if there may be one.
    pub fn release(&self) {
        for _ in 0..5 {
            if !self.keyed() || self.key(false) {
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        println!("The radio did not confirm the end of the transmission. Check the radio.");
    }

    /// The program ends soon.
    pub fn no_more_keying(&self) {
        self.ending.store(true, Ordering::SeqCst);
        self.release();
    }

    pub fn end(&self) {
        self.release();
        self.civ.close();
        self.hamlib.stop();
    }

    /// The frequency as last reported over CI-V.
    pub fn vfo(&self) -> Option<u64> {
        self.civ.vfo().filter(|_| self.civ.available())
    }

    /// The serial port that the application must use to end a transmission if
    /// this program is no longer there.
    pub fn port(&self) -> Option<String> {
        self.civ.available().then(|| self.civ.path())
    }

    /// For the application's own transmitter control.
    pub fn status(&self) -> Value {
        if self.civ.available() {
            json!({"available": true, "host": "ci-v", "info": "Icom CI-V", "vfo_hz": self.civ.vfo()})
        } else if self.hamlib.running() {
            json!({"available": true, "host": "hamlib", "info": format!("Hamlib {}", self.hamlib.selected()), "vfo_hz": self.hamlib.vfo().ok()})
        } else {
            self.flrig.status()
        }
    }

    /* ---- the page's requests ---- */
    fn shared(&self, kept: &Shared, age: u64, read: impl Fn() -> Value) -> Value {
        let mut kept = kept.0.lock().unwrap();
        // An answer from CI-V does not fit after a change to another connection.
        let now = self.changes.load(Ordering::SeqCst) * 2 + self.civ.available() as u64;
        if let Some((at, change, v)) = &*kept {
            if *change == now && at.elapsed() < Duration::from_millis(age) {
                return v.clone();
            }
        }
        let started = Instant::now();
        let v = read();
        *kept = Some((started, now, v.clone()));
        v
    }

    fn overview(&self) -> Value {
        if self.civ.available() {
            let v = self.shared(&self.levels, 1000, || json!([self.civ.power(), self.civ.tuner()]));
            return json!({"available": true, "hz": self.civ.vfo(), "source": "ci-v", "port": self.civ.path(), "power": v[0], "tuner": v[1], "swr": null});
        }
        if self.hamlib.running() {
            return self.shared(&self.levels, 1000, || {
                let hz = self.hamlib.vfo();
                let error = hz.as_ref().err().cloned().unwrap_or_default();
                let source = Some(self.hamlib.selected()).filter(|s| !s.is_empty()).unwrap_or("hamlib".into());
                json!({"available": true, "hz": hz.ok(), "source": source, "error": error, "power": self.hamlib.power().ok(), "tuner": self.hamlib.tuner().ok(), "swr": self.hamlib.swr().ok()})
            });
        }
        let wanted = preferred();
        if HAMLIB.contains(&wanted.as_str()) {
            let error = Some(self.hamlib.error()).filter(|e| !e.is_empty()).unwrap_or("Hamlib is not running".into());
            return json!({"available": false, "hz": null, "source": wanted, "error": error});
        }
        self.shared(&self.levels, 1000, || {
            let s = self.flrig.status();
            let mut v = json!({"available": s["available"], "hz": s["vfo_hz"], "source": "flrig", "power": null, "tuner": null, "swr": null});
            if s["available"] == true {
                v["power"] = json!(self.flrig.power());
                v["tuner"] = json!(self.flrig.tuner());
                v["swr"] = json!(self.flrig.swr());
            }
            v
        })
    }

    fn meter(&self) -> Value {
        if self.civ.available() {
            self.civ.meters()
        } else if self.hamlib.running() {
            // 6 dB for each S unit.
            self.hamlib.strength().map_or(json!({"raw": null}), |db| {
                json!({"raw": db, "s": hundredths((9.0 + db / 6.0).clamp(0.0, 9.0)), "over_s9": db.max(0.0), "source": "hamlib"})
            })
        } else {
            self.flrig.s_units().map_or(json!({"raw": null}), |s| json!({"sunits": s}))
        }
    }

    pub fn get(&self, path: &str) -> Option<Answer> {
        let civ = self.civ.available();
        Some(Ok(match path {
            "/api/rig" => self.overview(),
            "/api/rig/meter" => self.shared(&self.meters, 180, || self.meter()),
            "/api/rig/rx-controls" if civ => self.shared(&self.receiver, 2000, || self.civ.rx_controls()),
            "/api/rig/rx-controls" => json!({"rf_gain": null, "preamp": null, "att": null}),
            "/api/rig/tx-controls" if civ => self.shared(&self.transmitter, 3000, || {
                json!({"mic_gain": self.civ.tx_control("mic_gain"), "comp_level": self.civ.tx_control("comp_level"), "comp_on": self.civ.tx_control("comp_on")})
            }),
            "/api/rig/tx-controls" => json!({"mic_gain": null, "comp_level": null, "comp_on": null}),
            "/api/rig/swr" if civ && self.civ.transmitting() == Some(true) => json!({"swr": self.civ.swr()}),
            "/api/rig/swr" => json!({"swr": null}),
            "/api/rig/mode" if civ => self.civ.get_mode(),
            "/api/rig/mode" if self.hamlib.running() => self.hamlib.mode().unwrap_or_else(|e| json!({"mode": null, "error": e})),
            "/api/rig/mode" => json!({"mode": self.flrig.mode().ok()}),
            "/api/scope" => self.civ.scope(if civ { "ci-v".into() } else { self.owner() }.as_str()),
            "/api/radio/owner" => json!({"owner": self.owner(), "preferred": preferred()}),
            "/api/radio/hamlib" => json!({"hamlib": self.hamlib.status()}),
            _ => return None,
        }))
    }

    pub fn post(&self, path: &str, body: &Value) -> Option<Answer> {
        self.changes.fetch_add(1, Ordering::SeqCst);
        let answer = self.change(path, body).transpose();
        self.changes.fetch_add(1, Ordering::SeqCst);
        answer
    }

    /// None for an unknown address.
    fn change(&self, path: &str, body: &Value) -> Result<Option<Value>, String> {
        let civ = self.civ.available();
        let hamlib = !civ && self.hamlib.running();
        let text = |name: &str| body[name].as_str().unwrap_or("");
        Ok(Some(match path {
            "/api/rig/set" => {
                let hz = number(&body["hz"]).filter(|hz| (100_000.0..=150_000_000.0).contains(hz)).ok_or("Frequency out of range")?;
                if civ {
                    if !self.civ.set_vfo(hz as u64) {
                        return Err(format!("CI-V did not accept the frequency: {}", self.civ.error()));
                    }
                } else if hamlib {
                    self.hamlib.set_vfo(hz).map_err(|e| format!("Hamlib did not accept the frequency: {e}"))?;
                } else {
                    self.flrig.set_vfo(hz).map_err(|e| format!("flrig did not accept the frequency: {e}"))?;
                }
                json!({"hz": hz})
            }
            "/api/rig/mode" => {
                let mode = text("mode").to_lowercase();
                let filter = number(&body["filter"]).filter(|f| *f != 0.0).unwrap_or(1.0) as i64;
                if civ {
                    if !self.civ.set_mode(&mode, filter)? {
                        return Err(format!("CI-V did not accept the mode: {}", self.civ.error()));
                    }
                } else if hamlib {
                    self.hamlib.set_mode(&mode).map_err(|e| format!("Hamlib did not accept the mode: {e}"))?;
                } else {
                    self.flrig.set_mode(&mode).map_err(|e| format!("flrig did not accept the mode: {e}"))?;
                }
                json!({"mode": mode, "filter": filter})
            }
            "/api/rig/power" => {
                let percent = number(&body["percent"]).ok_or("Power must be a percentage")?.clamp(0.0, 100.0);
                let power = if civ {
                    self.civ.set_power(percent)
                } else if hamlib {
                    Some(self.hamlib.set_power(percent).map_err(|e| format!("Hamlib did not accept power: {e}"))?)
                } else {
                    self.flrig.set_power(percent)
                };
                json!({"power": power.ok_or("The radio did not report RF power")?})
            }
            "/api/rig/tuner" => {
                let on = truth(&body["on"]);
                let start = body.get("start").map_or(on, truth);
                let tuner = if civ {
                    self.civ.set_tuner(on, start).map(i64::from)
                } else if hamlib {
                    Some(self.hamlib.set_tuner(on).map_err(|e| format!("Hamlib did not accept the tuner command: {e}"))?.into())
                } else {
                    self.flrig.set_tuner(on)
                };
                let tuner = tuner.ok_or("The radio did not report tuner state")?;
                json!({"tuner": tuner, "on": tuner != 0})
            }
            "/api/rig/rx-controls" => {
                if !civ {
                    return Err("Receiver controls require the native IC-7300 CI-V connection".into());
                }
                let (name, value) = (text("name"), &body["value"]);
                let accepted = if name == "gain_mode" { self.civ.set_gain_mode(value.as_str().unwrap_or(""))? } else { self.civ.set_rx_control(name, value)? };
                if !accepted {
                    return Err("The radio did not acknowledge the receiver setting".into());
                }
                // The attenuator can change the preamplifier and the other way round.
                let mut state = self.civ.rx_controls();
                let confirmed = match (name, value.as_str()) {
                    ("gain_mode", Some(mode)) => state["att"] == (mode == "att") && state["preamp"] == ["off", "pre1", "pre2"].iter().position(|m| *m == mode).unwrap_or(0),
                    _ => state[name] == *value,
                };
                if !confirmed {
                    state["error"] = json!("The radio did not confirm the requested setting");
                }
                state
            }
            "/api/rig/tx-controls" => {
                if !civ {
                    return Err("TX controls require native IC-7300 CI-V".into());
                }
                let (name, value) = (text("name"), &body["value"]);
                if !self.civ.set_tx_control(name, value)? {
                    return Err("Radio did not acknowledge TX setting".into());
                }
                if self.civ.tx_control(name).as_ref() != Some(value) {
                    return Err("Radio did not confirm TX setting".into());
                }
                json!({name: value})
            }
            "/api/rig/ensure" => self.ensure(),
            "/api/scope/window" => {
                if !civ {
                    return Err("CI-V scope unavailable".into());
                }
                if truth(&body["auto"]) {
                    return Ok(Some(json!({"applied": self.civ.clear_scope_window(), "lo": null, "hi": null, "edge": null})));
                }
                let edge = |name: &str| number(&body[name]).unwrap_or(0.0);
                let (lo, hi) = (edge("lo"), edge("hi"));
                if !(100_000.0 <= lo && lo < hi && hi <= 150_000_000.0) {
                    return Err("Invalid scope window".into());
                }
                let which = number(&body["edge"]).filter(|e| *e != 0.0).unwrap_or(1.0) as i64;
                let applied = self.civ.set_scope_window(lo, hi, which);
                json!({"applied": applied, "lo": lo, "hi": hi, "edge": which, "error": if applied { String::new() } else { self.civ.error() }})
            }
            "/api/radio/owner" => {
                let owner = text("owner").to_lowercase();
                if owner != "civ" && owner != "flrig" && !HAMLIB.contains(&owner.as_str()) {
                    return Err("owner must be civ, flrig, kx2 or kx3".into());
                }
                self.set_owner(&owner, body["device"].as_str())?;
                self.changes.fetch_add(1, Ordering::SeqCst);
                json!({"owner": self.owner(), "rig": self.overview()})
            }
            "/api/radio/hamlib/select" => self.hamlib.select(text("profile"))?,
            "/api/radio/hamlib/start" => {
                let given = |name| Some(text(name)).filter(|t: &&str| !t.is_empty());
                if self.civ.available() && given("profile").unwrap_or(&self.hamlib.selected()) == "ic7300" {
                    return Err("CI-V owns the IC-7300 serial port for band scope; release it before starting Hamlib on this rig".into());
                }
                json!({"hamlib": self.hamlib.start(given("profile"), given("device"))?})
            }
            "/api/radio/hamlib/stop" => {
                self.hamlib.stop();
                json!({"hamlib": self.hamlib.status()})
            }
            _ => return Ok(None),
        }))
    }

    /// Connects the radio if it is not, when a page opens or changes the band.
    fn ensure(&self) -> Value {
        let ready = |source: &str| json!({"available": true, "starting": false, "error": "", "source": source});
        let _one = self.switch.lock().unwrap();
        if self.civ.available() {
            return ready("ci-v");
        }
        let wanted = preferred();
        if HAMLIB.contains(&wanted.as_str()) {
            return match self.hamlib.start(Some(&wanted), None) {
                Ok(_) => ready(&wanted),
                Err(e) => json!({"available": false, "starting": false, "error": e, "source": wanted}),
            };
        }
        if wanted != "flrig" && !flrig::running() && self.civ.start() {
            return ready("ci-v");
        }
        self.flrig.ensure();
        json!({"available": self.flrig.available(), "starting": self.flrig.starting.load(Ordering::SeqCst), "error": *self.flrig.start_error.lock().unwrap(), "source": "flrig"})
    }
}
