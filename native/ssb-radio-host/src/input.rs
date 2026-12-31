//! The radio's sound: a USB audio input, or a WAV file for tests.

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{FromSample, SampleFormat, SizedSample};
use std::sync::mpsc::{sync_channel, Receiver, RecvTimeoutError, SyncSender, TrySendError};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

pub const RATE: u32 = 48000;
const STALLED: Duration = Duration::from_secs(2);

#[derive(Clone)]
pub enum Source {
    /// An input by name, or the system's standard input.
    Device(Option<String>),
    File(Vec<f32>, String),
}

/// What the browsers show about the input.
#[derive(Clone, Default)]
pub struct Status {
    pub name: String,
    /// Empty while sound arrives.
    pub problem: String,
}

pub fn device_names() -> Result<Vec<String>, String> {
    let devices = cpal::default_host().input_devices().map_err(|e| e.to_string())?;
    Ok(devices.filter_map(|d| d.name().ok()).collect())
}

pub fn read_file(path: &str) -> Result<Source, String> {
    let error = |e: hound::Error| format!("{path}: {e}");
    let mut reader = hound::WavReader::open(path).map_err(error)?;
    let spec = reader.spec();
    if spec.sample_rate != RATE {
        return Err(format!("{path}: the file must have 48000 samples per second, not {}", spec.sample_rate));
    }
    let all: Result<Vec<f32>, _> = match spec.sample_format {
        hound::SampleFormat::Float => reader.samples::<f32>().collect(),
        hound::SampleFormat::Int => {
            let scale = 1.0 / (1u64 << (spec.bits_per_sample - 1)) as f32;
            reader.samples::<i32>().map(|v| v.map(|v| v as f32 * scale)).collect()
        }
    };
    let samples: Vec<f32> = all.map_err(error)?.into_iter().step_by(spec.channels as usize).collect();
    if samples.is_empty() {
        return Err(format!("{path}: the file has no sound"));
    }
    Ok(Source::File(samples, path.to_string()))
}

/// Delivers the sound until the program ends. A lost input is opened again.
pub fn start(source: Source, status: Arc<Mutex<Status>>) -> Receiver<Vec<f32>> {
    // About 0.7 s in blocks of 1024. A full queue means that the filters do not keep up.
    let (send, receive) = sync_channel(64);
    std::thread::spawn(move || match source {
        Source::File(samples, name) => play_file(&samples, name, &send, &status),
        Source::Device(wanted) => loop {
            let problem = match record(wanted.as_deref(), &send, &status) {
                Ok(()) => return,
                Err(e) => e,
            };
            let mut s = status.lock().unwrap();
            if s.problem != problem {
                eprintln!("Audio input: {problem}. Trying again every 2 seconds.");
            }
            s.problem = problem;
            drop(s);
            std::thread::sleep(Duration::from_secs(2));
        },
    });
    receive
}

fn play_file(samples: &[f32], name: String, send: &SyncSender<Vec<f32>>, status: &Mutex<Status>) {
    status.lock().unwrap().name = name;
    let started = Instant::now();
    let mut sent = 0u64;
    let mut endless = samples.iter().copied().cycle();
    loop {
        let block: Vec<f32> = endless.by_ref().take(480).collect();
        sent += 480;
        if send.send(block).is_err() {
            return;
        }
        let due = started + Duration::from_secs_f64(sent as f64 / RATE as f64);
        std::thread::sleep(due.saturating_duration_since(Instant::now()));
    }
}

fn record(wanted: Option<&str>, send: &SyncSender<Vec<f32>>, status: &Mutex<Status>) -> Result<(), String> {
    let host = cpal::default_host();
    let device = match wanted {
        // macOS reports some names with a space at the end. A named input is
        // never replaced with another one.
        Some(name) => host
            .input_devices()
            .map_err(|e| e.to_string())?
            .find(|d| d.name().is_ok_and(|n| n.trim() == name.trim()))
            .ok_or(format!("\"{name}\" is not connected"))?,
        None => host.default_input_device().ok_or("this computer has no audio input")?,
    };
    status.lock().unwrap().name = device.name().unwrap_or_default().trim().to_string();
    let rate = cpal::SampleRate(RATE);
    let preference = |f| match f {
        SampleFormat::F32 => 0,
        SampleFormat::I32 => 1,
        SampleFormat::I16 => 2,
        _ => 9,
    };
    let config = device
        .supported_input_configs()
        .map_err(|e| e.to_string())?
        .filter(|c| c.min_sample_rate() <= rate && c.max_sample_rate() >= rate && preference(c.sample_format()) < 9)
        .min_by_key(|c| (c.channels(), preference(c.sample_format())))
        .ok_or("this input does not offer 48000 samples per second")?
        .with_sample_rate(rate);
    let (fail, failed) = sync_channel::<String>(1);
    let (alive, heard) = sync_channel::<()>(1);
    let stream = match config.sample_format() {
        SampleFormat::F32 => open::<f32>(&device, &config.into(), send, alive, fail),
        SampleFormat::I32 => open::<i32>(&device, &config.into(), send, alive, fail),
        _ => open::<i16>(&device, &config.into(), send, alive, fail),
    }?;
    stream.play().map_err(|e| e.to_string())?;
    loop {
        match heard.recv_timeout(STALLED) {
            Ok(()) => status.lock().unwrap().problem.clear(),
            Err(RecvTimeoutError::Timeout) => return Err("no sound arrives from the input".into()),
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        }
        if let Ok(e) = failed.try_recv() {
            return Err(e);
        }
        std::thread::sleep(Duration::from_millis(200));
    }
}

/// Opens the input. Only its first channel is used, as in the application.
fn open<T>(
    device: &cpal::Device,
    config: &cpal::StreamConfig,
    send: &SyncSender<Vec<f32>>,
    alive: SyncSender<()>,
    fail: SyncSender<String>,
) -> Result<cpal::Stream, String>
where
    T: SizedSample,
    f32: FromSample<T>,
{
    let channels = config.channels as usize;
    let send = send.clone();
    let deliver = move |data: &[T], _: &cpal::InputCallbackInfo| {
        let block: Vec<f32> = data.iter().step_by(channels).map(|v| f32::from_sample_(*v)).collect();
        // Never wait inside the sound system's callback.
        if !matches!(send.try_send(block), Err(TrySendError::Disconnected(_))) {
            let _ = alive.try_send(());
        }
    };
    // Small blocks keep the delay short; not every system accepts a fixed size.
    let mut small = config.clone();
    small.buffer_size = cpal::BufferSize::Fixed(480);
    let on_error = move |e: cpal::StreamError| {
        let _ = fail.try_send(e.to_string());
    };
    device
        .build_input_stream(&small, deliver.clone(), on_error.clone(), None)
        .or_else(|_| device.build_input_stream(config, deliver, on_error, None))
        .map_err(|e| e.to_string())
}
