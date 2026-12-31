//! Filters the sound and hands it to every listening browser.

use crate::dsp::chain::{Chain, Settings};
use crate::dsp::{Block, BLOCK, FS};
use crate::input::Status;
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

/// Samples per network packet (10.7 ms).
const PACKET: usize = 4 * BLOCK;
/// A listener that falls further behind loses the oldest sound (0.34 s).
const BACKLOG: usize = 32;

/// Packets waiting for one browser.
#[derive(Default)]
pub struct Listener {
    queue: Mutex<VecDeque<Arc<Vec<u8>>>>,
    filled: Condvar,
}

impl Listener {
    fn push(&self, packet: Arc<Vec<u8>>) {
        let mut queue = self.queue.lock().unwrap();
        if queue.len() == BACKLOG {
            queue.pop_front();
        }
        queue.push_back(packet);
        self.filled.notify_one();
    }
    pub fn take(&self, wait: Duration) -> Vec<Arc<Vec<u8>>> {
        let queue = self.queue.lock().unwrap();
        let (mut queue, _) = self.filled.wait_timeout_while(queue, wait, |q| q.is_empty()).unwrap();
        queue.drain(..).collect()
    }
}

#[derive(Default)]
struct Meters {
    input_db: f64,
    output_db: f64,
    attenuation_db: f64,
    impulses: u32,
    load: f64,
    delay_ms: f64,
}

#[derive(Default)]
pub struct Engine {
    settings: Mutex<Settings>,
    listeners: Mutex<Vec<Arc<Listener>>>,
    meters: Mutex<Meters>,
    pub input: Arc<Mutex<Status>>,
}

impl Engine {
    pub fn listen(&self) -> Arc<Listener> {
        let listener = Arc::new(Listener::default());
        self.listeners.lock().unwrap().push(listener.clone());
        listener
    }
    pub fn leave(&self, listener: &Arc<Listener>) {
        self.listeners.lock().unwrap().retain(|l| !Arc::ptr_eq(l, listener));
    }
    pub fn update(&self, m: &Value) {
        self.settings.lock().unwrap().update(m);
    }
    /// Changes the audio input now and at the next start.
    pub fn choose_input(&self, name: &str) {
        let mut input = self.input.lock().unwrap();
        if !name.is_empty() && !input.available.iter().any(|n| n.trim() == name.trim()) {
            return;
        }
        input.wanted = Some(name.trim().into());
        input.problem = "Changing the input".into();
        if let Err(e) = crate::settings::choose_input(name) {
            eprintln!("{e}");
        }
    }
    pub fn state(&self) -> Value {
        let input = self.input.lock().unwrap().clone();
        let m = self.meters.lock().unwrap();
        let round = |v: f64| (v * 10.0).round() / 10.0;
        json!({"type": "state", "version": env!("CARGO_PKG_VERSION"), "settings": self.settings.lock().unwrap().json(),
               "input": input.name, "problem": input.problem, "inputs": input.available, "listeners": self.listeners.lock().unwrap().len(),
               "inputDb": round(m.input_db), "outputDb": round(m.output_db), "attenuationDb": round(m.attenuation_db),
               "impulses": m.impulses, "loadPercent": round(m.load * 100.0), "filterDelayMs": round(m.delay_ms)})
    }

    /// Runs until the input ends.
    pub fn run(&self, sound: Receiver<Vec<f32>>) {
        let mut chain = Chain::default();
        let mut active = self.settings.lock().unwrap().clone();
        send(&mut chain, &active);
        // Contest and Casual use different frame lengths: change them while the sound is faded out.
        let (mut change_in, mut faded) = (0, false);
        let mut held: Vec<f32> = Vec::new();
        let mut packet: Vec<u8> = Vec::new();
        let mut number = 0u32;
        while let Ok(sound) = sound.recv() {
            // One invalid sample would stay in the filters.
            held.extend(sound.into_iter().map(|v| if v.is_finite() { v } else { 0.0 }));
            let mut used = 0;
            for chunk in held.chunks_exact(BLOCK) {
                let started = Instant::now();
                let wanted = self.settings.lock().unwrap().clone();
                if change_in > 0 {
                    change_in -= 1;
                } else if wanted.contest != active.contest && !faded {
                    fade(&mut chain, 0, 28);
                    faded = true;
                    change_in = 17; // 45 ms
                } else if wanted != active || faded {
                    if wanted != active {
                        active = wanted;
                        send(&mut chain, &active);
                    }
                    if faded {
                        fade(&mut chain, 1, 65);
                        faded = false;
                    }
                }
                let mut block: Block = [0.0; BLOCK];
                block.copy_from_slice(chunk);
                used += BLOCK;
                chain.process(&mut block);
                if packet.is_empty() {
                    packet.extend(number.to_le_bytes());
                    number = number.wrapping_add(1);
                }
                for v in block {
                    let v = v.clamp(-1.0, 1.0);
                    let pcm = if v < 0.0 { v * 32768.0 } else { v * 32767.0 } as i16;
                    packet.extend(pcm.to_le_bytes());
                }
                if packet.len() == 4 + 2 * PACKET {
                    let full = Arc::new(std::mem::take(&mut packet));
                    self.listeners.lock().unwrap().iter().for_each(|l| l.push(full.clone()));
                }
                let mut m = self.meters.lock().unwrap();
                (m.input_db, m.output_db) = chain.output.levels_db();
                m.attenuation_db = chain.cf.attenuation_db;
                m.impulses = chain.front.impulses();
                m.delay_ms = chain.latency_samples(&active) as f64 / FS * 1000.0;
                let share = started.elapsed().as_secs_f64() / (BLOCK as f64 / FS);
                m.load += 0.01 * (share - m.load);
            }
            held.drain(..used);
        }
    }
}

fn send(chain: &mut Chain, settings: &Settings) {
    for (target, m) in settings.messages() {
        if let Err(e) = chain.message(target, &m) {
            eprintln!("{e}");
        }
    }
}

fn fade(chain: &mut Chain, target: i32, ms: i32) {
    let _ = chain.message("output", &json!({"type": "fade", "target": target, "ms": ms}));
}
