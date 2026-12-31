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
    /// An input by name. An empty name means: find the radio.
    Device(String),
    File(Vec<f32>, String),
}

/// What the browsers show about the input.
#[derive(Clone, Default)]
pub struct Status {
    pub name: String,
    /// Empty while sound arrives.
    pub problem: String,
    /// The inputs to choose from.
    pub available: Vec<String>,
    /// Chosen on a page, not opened yet.
    pub wanted: Option<String>,
}

/// The name that the sound card inside most radios has. Other inputs, such as
/// the computer's microphone, are used only if somebody chose them.
fn is_radio(name: &str) -> bool {
    let name = name.to_ascii_lowercase();
    let words: Vec<&str> = name.split(|c: char| !c.is_ascii_alphanumeric()).filter(|w| !w.is_empty()).collect();
    words.windows(3).any(|w| w == ["usb", "audio", "codec"])
}

/// The input to open: the chosen one, or the only one that looks like a radio.
fn select(wanted: &str, available: &[String]) -> Result<String, String> {
    if !wanted.is_empty() {
        // macOS reports some names with a space at the end. A chosen input is
        // never replaced with another one.
        let found = available.iter().find(|n| n.trim() == wanted.trim());
        return found.cloned().ok_or(format!("\"{wanted}\" is not connected"));
    }
    let mut radios: Vec<&String> = available.iter().filter(|n| is_radio(n)).collect();
    radios.dedup();
    match radios[..] {
        [one] => Ok(one.clone()),
        [] => Err("The radio's sound input was not found. Connect the radio, or choose the input".into()),
        _ => Err("There is more than one radio input. Choose one".into()),
    }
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
        Source::Device(mut wanted) => loop {
            if let Some(name) = status.lock().unwrap().wanted.take() {
                wanted = name;
            }
            let problem = match record(&wanted, &send, &status) {
                Ok(End::Closed) => return,
                Ok(End::Chosen) => continue,
                Err(e) => e,
            };
            let mut s = status.lock().unwrap();
            if s.problem != problem {
                eprintln!("Audio input: {problem}. Trying again every 2 seconds.");
            }
            s.problem = problem;
            drop(s);
            let again = Instant::now() + Duration::from_secs(2);
            while Instant::now() < again && status.lock().unwrap().wanted.is_none() {
                std::thread::sleep(Duration::from_millis(100));
            }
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

enum End {
    Closed,
    /// Another input was chosen on a page.
    Chosen,
}

fn record(wanted: &str, send: &SyncSender<Vec<f32>>, status: &Mutex<Status>) -> Result<End, String> {
    let available = device_names()?;
    let name = select(wanted, &available);
    {
        let mut s = status.lock().unwrap();
        s.available = available;
        s.name = name.clone().unwrap_or(wanted.into()).trim().into();
    }
    let name = name?;
    let mut devices = cpal::default_host().input_devices().map_err(|e| e.to_string())?;
    let device = devices.find(|d| d.name().is_ok_and(|n| n == name)).ok_or(format!("\"{name}\" is not connected"))?;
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
            Err(RecvTimeoutError::Disconnected) => return Ok(End::Closed),
        }
        if status.lock().unwrap().wanted.is_some() {
            return Ok(End::Chosen);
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

#[cfg(test)]
mod tests {
    use super::select;

    #[test]
    fn the_microphone_is_never_selected_by_itself() {
        let names = |n: &[&str]| n.iter().map(|n| n.to_string()).collect::<Vec<_>>();
        let microphone = "MacBook Pro Microphone";
        assert!(select("", &names(&[microphone])).is_err());
        assert!(select("", &[]).is_err());
        assert_eq!(select("", &names(&[microphone, "USB Audio CODEC "])).unwrap(), "USB Audio CODEC ");
        assert_eq!(select("", &names(&["Microphone (2- USB AUDIO  CODEC)"])).unwrap(), "Microphone (2- USB AUDIO  CODEC)");
        assert!(select("", &names(&["USB Audio CODEC", "USB Audio CODEC (2)"])).is_err());
        // A chosen input is not replaced, and may be any input.
        assert!(select("USB Audio CODEC", &names(&[microphone])).is_err());
        assert_eq!(select(microphone, &names(&[microphone, "USB Audio CODEC"])).unwrap(), microphone);
    }
}
