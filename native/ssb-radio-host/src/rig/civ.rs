//! Icom CI-V for the IC-7300: control and the band scope. This is a port of the
//! application's `ssb/radio/ic7300/civ.py`; `tests/rig.py` compares the two.

use super::port::{candidates, Port};
use super::{to_u8, tenths};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const RADIO: u8 = 0x94;
const CONTROLLER: u8 = 0xE0;
const ACCEPTED: u8 = 0xFB;
const REFUSED: u8 = 0xFA;

const MODES: [(&str, u8); 9] =
    [("lsb", 0x00), ("usb", 0x01), ("am", 0x02), ("cw", 0x03), ("rtty", 0x04), ("fm", 0x05), ("cw-r", 0x07), ("rtty-r", 0x08), ("dv", 0x17)];

/// Which answer ends a request.
#[derive(Clone, Copy)]
enum Until {
    Confirmed,
    Command(u8),
    Sub(u8, u8),
}

impl Until {
    fn met(self, f: &[u8]) -> bool {
        match self {
            Until::Confirmed => f.len() > 2 && (f[2] == ACCEPTED || f[2] == REFUSED),
            Until::Command(c) => f.len() > 2 && f[2] == c,
            Until::Sub(c, s) => f.len() > 3 && f[2] == c && f[3] == s,
        }
    }
}

struct Wire {
    port: Port,
    held: Vec<u8>,
}

struct Sweep {
    lo: f64,
    hi: f64,
    span: f64,
    out_of_range: bool,
    levels: Vec<u8>,
    divisions: u8,
    next: u8,
}

#[derive(Default)]
struct Scope {
    ok: bool,
    reason: &'static str,
    vfo: Option<u64>,
    /// Lower and upper edge and span.
    window: Option<(f64, f64, f64)>,
    levels: Vec<u8>,
    at: Option<Instant>,
}

struct State {
    path: String,
    error: String,
    vfo: Option<u64>,
    mode: Option<String>,
    filter: u8,
    power: Option<i64>,
    tuner: Option<u8>,
    sweeps: HashMap<u8, Sweep>,
    scope: Scope,
}

pub struct Civ {
    wire: Mutex<Option<Wire>>,
    state: Mutex<State>,
    open: AtomicBool,
    /// Requests that wait for the port. The listener lets them go first.
    waiting: AtomicUsize,
    /// Counts connections, so that the listener of an earlier one ends.
    connection: AtomicUsize,
    gain: Mutex<()>,
    born: Instant,
}

/// Five bytes, the lowest decimal pair first.
fn bcd(hz: u64) -> [u8; 5] {
    let mut v = hz;
    std::array::from_fn(|_| {
        let pair = (v % 100) as u8;
        v /= 100;
        ((pair / 10) << 4) | (pair % 10)
    })
}

fn pair(b: u8) -> u8 {
    (b >> 4) * 10 + (b & 15)
}

fn hertz(b: &[u8]) -> u64 {
    b[..5].iter().rev().fold(0, |v, &b| v * 100 + pair(b) as u64)
}

/// A scope edge. The IC-7300 marks a negative one with F in the top digit.
fn edge(b: &[u8]) -> f64 {
    let negative = b[4] >> 4 == 15;
    let mut b: [u8; 5] = b[..5].try_into().unwrap();
    if negative {
        b[4] &= 15;
    }
    let mut hz = 0.0;
    for v in b.iter().rev() {
        hz = hz * 100.0 + (v >> 4) as f64 * 10.0 + (v & 15) as f64;
    }
    if negative { -hz } else { hz }
}

/// A level of 0 to 255 in two bytes, as sent.
fn level_bytes(raw: u32) -> [u8; 2] {
    let rest = (raw % 100) as u8;
    [(raw / 100) as u8, ((rest / 10) << 4) | (rest % 10)]
}

/// A level as received; None if it is not a valid number of 0 to 255.
fn level(b: &[u8]) -> Option<u32> {
    let digits = [b[0] >> 4, b[0] & 15, b[1] >> 4, b[1] & 15];
    let raw = pair(b[0]) as u32 * 100 + pair(b[1]) as u32;
    (digits.iter().all(|d| *d <= 9) && raw <= 255).then_some(raw)
}

impl Default for Civ {
    fn default() -> Self {
        let scope = Scope { reason: "CI-V not connected", ..Default::default() };
        let state = State { path: String::new(), error: String::new(), vfo: None, mode: None, filter: 1, power: None, tuner: None, sweeps: HashMap::new(), scope };
        Civ {
            wire: Mutex::new(None),
            state: Mutex::new(state),
            open: AtomicBool::new(false),
            waiting: AtomicUsize::new(0),
            connection: AtomicUsize::new(0),
            gain: Mutex::new(()),
            born: Instant::now(),
        }
    }
}

impl Civ {
    pub fn available(&self) -> bool {
        self.open.load(Ordering::SeqCst)
    }
    pub fn error(&self) -> String {
        self.state.lock().unwrap().error.clone()
    }
    pub fn path(&self) -> String {
        self.state.lock().unwrap().path.clone()
    }
    pub fn vfo(&self) -> Option<u64> {
        self.state.lock().unwrap().vfo
    }
    fn fail(&self, text: impl Into<String>) {
        self.state.lock().unwrap().error = text.into();
    }

    pub fn start(self: &Arc<Self>) -> bool {
        if self.available() {
            return true;
        }
        let mut opened = None;
        for path in candidates() {
            match Port::open(&path) {
                Ok(port) => {
                    opened = Some((path, port));
                    break;
                }
                Err(e) => self.fail(format!("{path}: {e}")),
            }
        }
        let Some((path, port)) = opened else { return false };
        *self.wire.lock().unwrap() = Some(Wire { port, held: Vec::new() });
        {
            let mut s = self.state.lock().unwrap();
            s.path = path;
            s.error.clear();
            s.vfo = None;
            s.sweeps.clear();
        }
        self.open.store(true, Ordering::SeqCst);
        let mine = self.connection.fetch_add(1, Ordering::SeqCst) + 1;
        self.request(&[0x27, 0x10, 0x01], 0.4, Until::Confirmed); // scope on
        self.request(&[0x27, 0x11, 0x01], 0.4, Until::Confirmed); // send its data
        self.ensure_span();
        self.get_vfo();
        let me = self.clone();
        std::thread::spawn(move || me.listen(mine));
        self.available()
    }

    pub fn close(&self) {
        self.connection.fetch_add(1, Ordering::SeqCst);
        self.open.store(false, Ordering::SeqCst);
        *self.wire.lock().unwrap() = None;
        let mut s = self.state.lock().unwrap();
        s.scope.ok = false;
        s.scope.reason = "CI-V not connected";
    }

    /// Reads the scope data that arrives between the requests.
    fn listen(&self, mine: usize) {
        let mut asked: Option<Instant> = None;
        while self.connection.load(Ordering::SeqCst) == mine && self.available() {
            if self.waiting.load(Ordering::SeqCst) > 0 {
                std::thread::sleep(Duration::from_millis(1));
                continue;
            }
            let frames = match self.wire.lock().unwrap().as_mut() {
                Some(wire) => self.frames(wire, Duration::from_millis(200), true),
                None => return,
            };
            match frames {
                Ok(frames) => frames.iter().for_each(|f| self.ingest(f)),
                Err(e) => return self.lost(e),
            }
            if asked.is_none_or(|t| t.elapsed() > Duration::from_secs(2)) {
                asked = Some(Instant::now());
                self.get_vfo();
            }
            let mut s = self.state.lock().unwrap();
            if s.scope.at.is_none_or(|t| t.elapsed() > Duration::from_secs(3)) {
                s.scope.ok = false;
                s.scope.reason = "no scope data — the radio is not sending 27 00 frames; check Set > Connectors > CI-V USB Port = Unlink from [REMOTE] and CI-V Transceive = ON";
            }
        }
    }

    /// The cable was unplugged. The watch in `rig/mod.rs` connects again.
    fn lost(&self, e: std::io::Error) {
        if self.available() {
            println!("The connection to the radio was lost ({e}).");
            self.close();
            self.fail("The connection to the radio was lost");
        }
    }

    fn frames(&self, wire: &mut Wire, wait: Duration, yielding: bool) -> std::io::Result<Vec<Vec<u8>>> {
        let end = Instant::now() + wait;
        let mut frames = Vec::new();
        loop {
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() || (yielding && self.waiting.load(Ordering::SeqCst) > 0) {
                return Ok(frames);
            }
            let part = wire.port.read(if yielding { left.min(Duration::from_millis(20)) } else { left })?;
            wire.held.extend(part);
            while let Some(start) = wire.held.windows(2).position(|w| w == [0xFE, 0xFE]) {
                let Some(length) = wire.held[start + 2..].iter().position(|b| *b == 0xFD) else {
                    wire.held.drain(..start);
                    break;
                };
                let frame: Vec<u8> = wire.held.drain(..start + 2 + length + 1).skip(start + 2).take(length).collect();
                // With "USB Echo Back" on, the radio repeats what was sent to it.
                if frame.get(..2) != Some(&[RADIO, CONTROLLER]) {
                    frames.push(frame);
                }
            }
            if wire.held.len() > 1 && !wire.held.windows(2).any(|w| w == [0xFE, 0xFE]) {
                let last = wire.held.pop().filter(|b| *b == 0xFE);
                wire.held.clear();
                wire.held.extend(last);
            }
            if !frames.is_empty() && !yielding {
                return Ok(frames);
            }
        }
    }

    /// Handles any frame, whoever read it: scope data and frequency answers.
    fn ingest(&self, f: &[u8]) {
        if f.len() >= 5 && f[2..4] == [0x27, 0x00] {
            self.scope_part(&f[4..]);
        } else if f.len() >= 9 && f[2..4] == [0x25, 0x00] {
            self.state.lock().unwrap().vfo = Some(hertz(&f[4..]));
        }
    }

    /// Sends one frame and returns what arrives until the expected answer.
    fn request(&self, payload: &[u8], timeout: f64, until: Until) -> Vec<Vec<u8>> {
        self.waiting.fetch_add(1, Ordering::SeqCst);
        let mut wire = self.wire.lock().unwrap();
        self.waiting.fetch_sub(1, Ordering::SeqCst);
        let Some(w) = wire.as_mut() else { return Vec::new() };
        let frame = [&[0xFE, 0xFE, RADIO, CONTROLLER], payload, &[0xFD]].concat();
        let end = Instant::now() + Duration::from_secs_f64(timeout);
        let mut all: Vec<Vec<u8>> = Vec::new();
        let mut result = w.port.write(&frame);
        while result.is_ok() {
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() {
                break;
            }
            match self.frames(w, left.min(Duration::from_millis(50)), false) {
                Ok(got) => {
                    got.iter().for_each(|f| self.ingest(f));
                    let done = got.iter().any(|f| until.met(f));
                    all.extend(got);
                    if done {
                        break;
                    }
                }
                Err(e) => result = Err(e),
            }
        }
        drop(wire);
        if let Err(e) = result {
            self.lost(e);
        }
        all.retain(|f| f.len() >= 3);
        all
    }

    /// Whether the radio accepted a command; None if it did not answer.
    fn command(&self, payload: &[u8], timeout: f64) -> Option<bool> {
        let frames = self.request(payload, timeout, Until::Confirmed);
        frames.iter().find(|f| f[2] == ACCEPTED || f[2] == REFUSED).map(|f| f[2] == ACCEPTED)
    }

    /// The data after a command and subcommand, at least `size` bytes.
    fn ask(&self, command: u8, sub: u8, size: usize, timeout: f64) -> Option<Vec<u8>> {
        let frames = self.request(&[command, sub], timeout, Until::Sub(command, sub));
        frames.into_iter().find(|f| f.len() >= 4 + size && f[2..4] == [command, sub]).map(|f| f[4..].to_vec())
    }

    /* ---- frequency, mode, transmit ---- */
    pub fn get_vfo(&self) -> Option<u64> {
        self.ask(0x25, 0x00, 5, 0.5); // kept by ingest()
        self.vfo()
    }

    pub fn set_vfo(&self, hz: u64) -> bool {
        self.fail("");
        let command = [&[0x25, 0x00][..], &bcd(hz)].concat();
        match self.command(&command, 0.9) {
            Some(true) => {
                self.state.lock().unwrap().vfo = Some(hz);
                return true;
            }
            Some(false) => {
                self.fail("radio rejected the frequency");
                return false;
            }
            None => {}
        }
        // Some configurations apply the command without confirming it, and the
        // scope data can hide the confirmation: read the frequency back.
        for _ in 0..2 {
            if self.ask(0x25, 0x00, 5, 0.4).is_some_and(|b| hertz(&b) == hz) {
                return true;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        self.fail("no acknowledgement from the radio");
        false
    }

    pub fn get_mode(&self) -> Value {
        let frames = self.request(&[0x04], 0.6, Until::Command(0x04));
        let mut s = self.state.lock().unwrap();
        if let Some(f) = frames.iter().find(|f| f.len() >= 5 && f[2] == 0x04) {
            let name = MODES.iter().find(|m| m.1 == f[3]).map_or(format!("mode-{:02x}", f[3]), |m| m.0.into());
            let answer = json!({"mode": name, "code": f[3], "filter": f[4]});
            s.mode = Some(name);
            s.filter = f[4];
            return answer;
        }
        match &s.mode {
            Some(mode) => json!({"mode": mode, "code": MODES.iter().find(|m| m.0 == mode).map(|m| m.1), "filter": s.filter, "cached": true}),
            None => json!({"mode": null}),
        }
    }

    pub fn set_mode(&self, mode: &str, filter: i64) -> Result<bool, String> {
        let code = MODES.iter().find(|m| m.0 == mode).ok_or(format!("unknown mode: {mode}"))?.1;
        let accepted = self.command(&[0x06, code, filter.clamp(1, 3) as u8], 0.9);
        if accepted == Some(false) {
            self.fail("radio rejected the mode");
            return Ok(false);
        }
        if accepted.is_none() {
            let mut confirmed = false;
            for _ in 0..2 {
                let frames = self.request(&[0x04], 0.6, Until::Command(0x04));
                if let Some(f) = frames.iter().find(|f| f.len() >= 5 && f[2] == 0x04 && f[3] == code) {
                    self.state.lock().unwrap().filter = f[4];
                    confirmed = true;
                    break;
                }
                std::thread::sleep(Duration::from_millis(100));
            }
            if !confirmed {
                self.fail("no acknowledgement from the radio");
                return Ok(false);
            }
        }
        self.state.lock().unwrap().mode = Some(mode.into());
        Ok(true)
    }

    pub fn set_ptt(&self, on: bool) -> bool {
        self.command(&[0x1C, 0x00, on as u8], 0.8) == Some(true)
    }

    /// Whether the radio transmits, as it reports itself.
    pub fn transmitting(&self) -> Option<bool> {
        match self.ask(0x1C, 0x00, 1, 0.4)?[0] {
            0 => Some(false),
            1 => Some(true),
            _ => None,
        }
    }

    /* ---- meters ---- */
    fn meter(&self, sub: u8) -> Option<u32> {
        self.request(&[0x15, sub], 0.5, Until::Sub(0x15, sub))
            .iter()
            .filter(|f| f.len() >= 6 && f[2..4] == [0x15, sub])
            .find_map(|f| level(&f[4..]))
    }

    /// The S meter while receiving; SWR, ALC and compression while transmitting.
    pub fn meters(&self) -> Value {
        let tx = self.transmitting();
        let mut m = json!({"raw": null, "s": null, "over_s9": null, "tx": tx, "alc_pct": null, "comp_db": null, "swr": null, "source": "ci-v"});
        if tx == Some(true) {
            let (alc, comp) = (self.meter(0x13), self.meter(0x14));
            m["swr"] = json!(self.swr());
            // 120 is the end of the ALC zone; values above it are shown too.
            m["alc_pct"] = json!(alc.map(|v| (100.0 * v as f64 / 120.0).round_ties_even() as i64));
            // Between 0, 130 (15 dB) and 241 (30 dB).
            m["comp_db"] = json!(comp.map(|v| v as f64).map(|v| tenths(if v <= 130.0 { v * 15.0 / 130.0 } else { 15.0 + (v - 130.0) * 15.0 / 111.0 })));
        } else if let Some(raw) = self.meter(0x02) {
            // 0 is S0, 120 is S9, 241 is S9+60 dB.
            let v = raw as f64;
            m["raw"] = json!(raw);
            m["s"] = json!(tenths((v * 9.0 / 120.0).min(9.0)));
            m["over_s9"] = json!(tenths((v - 120.0).max(0.0) * 60.0 / 121.0));
        }
        m
    }

    pub fn swr(&self) -> Option<f64> {
        let b = self.ask(0x15, 0x12, 2, 0.5)?;
        let raw = pair(b[0]) as f64 * 100.0 + pair(b[1]) as f64;
        let swr = match raw {
            r if r <= 0.0 => 1.0,
            r if r <= 48.0 => 1.0 + r / 48.0 * 0.5,
            r if r <= 80.0 => 1.5 + (r - 48.0) / 32.0 * 0.5,
            r if r <= 120.0 => 2.0 + (r - 80.0) / 40.0,
            r => (3.0 + (r - 120.0) / 135.0 * 7.0).min(99.0),
        };
        Some(super::hundredths(swr))
    }

    /* ---- receiver and transmitter settings ---- */
    /// The data of a setting. Only an answer of exactly this size is valid.
    fn setting(&self, command: &[u8], size: usize) -> Option<Vec<u8>> {
        let until = command.get(1).map_or(Until::Command(command[0]), |s| Until::Sub(command[0], *s));
        let start = [&[CONTROLLER, RADIO], command].concat();
        let frames = self.request(command, 0.4, until);
        frames.iter().find(|f| f.len() == start.len() + size && f.starts_with(&start)).map(|f| f[start.len()..].to_vec())
    }

    /// Whether the radio itself confirmed a setting.
    fn confirm(&self, payload: &[u8]) -> bool {
        let frames = self.request(payload, 0.5, Until::Confirmed);
        frames.iter().find(|f| f.len() == 3 && f[..2] == [CONTROLLER, RADIO] && f[2] >= REFUSED).is_some_and(|f| f[2] == ACCEPTED)
    }

    pub fn rx_controls(&self) -> Value {
        let gain = self.setting(&[0x14, 0x02], 2).and_then(|b| level(&b));
        let preamp = self.setting(&[0x16, 0x02], 1).map(|b| b[0]).filter(|v| *v <= 2);
        let att = self.setting(&[0x11], 1).and_then(|b| match b[0] {
            0 => Some(false),
            0x20 => Some(true),
            _ => None,
        });
        json!({"rf_gain": gain, "preamp": preamp, "att": att})
    }

    pub fn set_rx_control(&self, name: &str, value: &Value) -> Result<bool, String> {
        let payload = match (name, value.as_u64(), value.as_bool()) {
            ("rf_gain", Some(v), _) if v <= 255 => [&[0x14, 0x02][..], &level_bytes(v as u32)].concat(),
            ("preamp", Some(v), _) if v <= 2 => vec![0x16, 0x02, v as u8],
            ("att", _, Some(on)) => vec![0x11, if on { 0x20 } else { 0 }],
            _ => return Err("Invalid receiver control or value".into()),
        };
        Ok(self.confirm(&payload))
    }

    /// One of: off, a preamplifier, the attenuator. The other one is switched off first.
    pub fn set_gain_mode(&self, mode: &str) -> Result<bool, String> {
        let _one = self.gain.lock().unwrap();
        let steps = match mode {
            "off" => [("att", json!(false)), ("preamp", json!(0))],
            "pre1" => [("att", json!(false)), ("preamp", json!(1))],
            "pre2" => [("att", json!(false)), ("preamp", json!(2))],
            "att" => [("preamp", json!(0)), ("att", json!(true))],
            _ => return Err("Invalid receiver gain mode".into()),
        };
        for (name, value) in steps {
            if !self.set_rx_control(name, &value)? {
                return Ok(false);
            }
        }
        Ok(true)
    }

    pub fn tx_control(&self, name: &str) -> Option<Value> {
        if name == "comp_on" {
            return match self.setting(&[0x16, 0x44], 1)?[0] {
                0 => Some(json!(false)),
                1 => Some(json!(true)),
                _ => None,
            };
        }
        let (sub, most) = if name == "mic_gain" { (0x0B, 100.0) } else { (0x0E, 10.0) };
        let raw = level(&self.setting(&[0x14, sub], 2)?)?;
        Some(json!((raw as f64 * most / 255.0).round_ties_even() as i64))
    }

    pub fn set_tx_control(&self, name: &str, value: &Value) -> Result<bool, String> {
        let payload = match (name, value.as_i64(), value.as_bool()) {
            ("comp_on", _, Some(on)) => vec![0x16, 0x44, on as u8],
            ("mic_gain" | "comp_level", Some(v), _) => {
                let (sub, most) = if name == "mic_gain" { (0x0B, 100) } else { (0x0E, 10) };
                if !(0..=most).contains(&v) {
                    return Err("TX level out of range".into());
                }
                let raw = (v as f64 * 255.0 / most as f64).round_ties_even() as u32;
                [&[0x14, sub][..], &level_bytes(raw)].concat()
            }
            _ => return Err("Invalid TX control or value".into()),
        };
        Ok(self.confirm(&payload))
    }

    pub fn power(&self) -> Option<i64> {
        let read = self.ask(0x14, 0x0A, 2, 0.6);
        let mut s = self.state.lock().unwrap();
        if let Some(b) = read {
            let raw = pair(b[0]) as f64 * 100.0 + pair(b[1]) as f64;
            s.power = Some((raw * 100.0 / 255.0).round_ties_even() as i64);
        }
        s.power
    }

    pub fn set_power(&self, percent: f64) -> Option<i64> {
        let value = percent.round_ties_even().clamp(0.0, 100.0);
        let raw = (value * 255.0 / 100.0).round_ties_even() as u32;
        self.command(&[&[0x14, 0x0A][..], &level_bytes(raw)].concat(), 0.8);
        for _ in 0..2 {
            if let Some(got) = self.power().filter(|p| (*p - value as i64).abs() <= 1) {
                return Some(got);
            }
            std::thread::sleep(Duration::from_millis(80));
        }
        self.fail("no RF-power acknowledgement from the radio");
        self.state.lock().unwrap().power
    }

    /// 0 off, 1 on, 2 tuning.
    pub fn tuner(&self) -> Option<u8> {
        let read = self.ask(0x1C, 0x01, 1, 0.6);
        let mut s = self.state.lock().unwrap();
        s.tuner = read.map(|b| b[0]).or(s.tuner);
        s.tuner
    }

    pub fn set_tuner(&self, on: bool, start: bool) -> Option<u8> {
        self.command(&[0x1C, 0x01, if !on { 0 } else { 1 + start as u8 }], 0.8);
        for _ in 0..3 {
            if let Some(got) = self.tuner().filter(|t| (*t != 0) == on) {
                return Some(got);
            }
            std::thread::sleep(Duration::from_millis(200));
        }
        self.fail("no tuner acknowledgement from the radio");
        self.state.lock().unwrap().tuner
    }

    /* ---- band scope: command 27 ---- */
    fn ensure_span(&self) {
        // The radio reports and takes half the span.
        let frames = self.request(&[0x27, 0x15, 0x00], 0.6, Until::Sub(0x27, 0x15));
        let span = frames.iter().find(|f| f.len() >= 10 && f[2..4] == [0x27, 0x15]).map(|f| edge(&f[5..]) * 2.0);
        if span.is_none_or(|s| s < 20_000.0) {
            self.command(&[&[0x27, 0x15, 0x00][..], &bcd(25_000)].concat(), 0.8);
        }
    }

    fn scope_command(&self, payload: &[u8], timeout: f64, what: &str) -> bool {
        match self.command(payload, timeout) {
            Some(true) => return true,
            Some(false) => self.fail(format!("radio rejected the scope {what}")),
            None => self.fail(format!("no scope-{} acknowledgement from the radio", what.trim_end_matches('s'))),
        }
        false
    }

    /// Shows exactly this window (fixed mode).
    pub fn set_scope_window(&self, lo: f64, hi: f64, number: i64) -> bool {
        let number = number.clamp(1, 4) as u8;
        let edges = [&[0x27, 0x1E, number][..], &bcd(lo as u64), &bcd(hi as u64)].concat();
        self.scope_command(&edges, 0.8, "edges")
            && self.scope_command(&[0x27, 0x16, 0x00, number], 0.6, "edge")
            && self.scope_command(&[0x27, 0x14, 0x01], 0.6, "mode")
    }

    /// The radio's frequency in the centre, with a usable span.
    pub fn clear_scope_window(&self) -> bool {
        let ok = self.scope_command(&[0x27, 0x14, 0x00], 0.6, "mode");
        self.ensure_span();
        ok
    }

    pub fn scope(&self, source: &str) -> Value {
        let s = self.state.lock().unwrap();
        let (lo, hi, span) = s.scope.window.map_or((None, None, None), |w| (Some(w.0), Some(w.1), Some(w.2)));
        json!({"available": s.scope.ok, "reason": s.scope.reason, "vfo": s.scope.vfo, "lo": lo, "hi": hi, "span_hz": span, "points": s.scope.levels,
            "updated": s.scope.at.map_or(0.0, |t| t.duration_since(self.born).as_secs_f64()), "source": source})
    }

    /// One part of a sweep: a header, then the levels in several parts.
    fn scope_part(&self, p: &[u8]) {
        if p.len() < 3 {
            return;
        }
        let (scope, part, parts) = (p[0], pair(p[1]), pair(p[2]));
        if part == 0 || parts == 0 || part > parts {
            return;
        }
        let mut s = self.state.lock().unwrap();
        if part == 1 {
            if p.len() < 15 {
                return;
            }
            let (a, b) = (edge(&p[4..]), edge(&p[9..]));
            // Centre mode gives the centre and half the span, the other modes the edges.
            let (lo, hi, span) = if p[3] == 0 { (a - b, a + b, b * 2.0) } else { (a, b, b - a) };
            s.sweeps.insert(scope, Sweep { lo, hi, span, out_of_range: p[14] == 1, levels: p[15..].to_vec(), divisions: parts, next: 2 });
        } else {
            match s.sweeps.get_mut(&scope) {
                Some(w) if w.next == part && w.divisions == parts => {
                    w.levels.extend(&p[3..]);
                    w.next = to_u8(part as i64 + 1);
                }
                _ => {
                    s.sweeps.remove(&scope); // a part was lost: wait for the next sweep
                    return;
                }
            }
        }
        if part != parts {
            return;
        }
        let Some(w) = s.sweeps.remove(&scope).filter(|w| !w.out_of_range && !w.levels.is_empty()) else { return };
        s.scope = Scope { ok: true, reason: "", vfo: s.vfo, window: Some((w.lo, w.hi, w.span)), levels: w.levels, at: Some(Instant::now()) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn numbers_survive_the_radio_format() {
        assert_eq!(bcd(14_074_000), [0x00, 0x40, 0x07, 0x14, 0x00]);
        assert_eq!(hertz(&bcd(28_350_125)), 28_350_125);
        assert_eq!(edge(&[0x00, 0x50, 0x02, 0x00, 0xF0]), -25_000.0);
        assert_eq!(level_bytes(255), [0x02, 0x55]);
        assert_eq!((level(&[0x01, 0x28]), level(&[0x0A, 0x00]), level(&[0x02, 0x56])), (Some(128), None, None));
    }
}
