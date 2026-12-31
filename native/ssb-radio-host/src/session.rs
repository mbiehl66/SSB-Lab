//! One open page of the application: its filters run here, and its sound and
//! display signals go to the browser.

use crate::dsp::graph::{Graph, Reply, STEP};
use crate::net::{Buffered, Conn};
use crate::share::Share;
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::io::{ErrorKind, Write};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{sync_channel, SyncSender};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};
use tungstenite::protocol::{Role, WebSocketConfig};
use tungstenite::{Message, WebSocket};

/// A page that falls further behind loses the oldest sound (0.34 s).
const BACKLOG: usize = 16;
/// A page that transmits reports every 2 s. After this time its transmission ends.
const SILENCE: Duration = Duration::from_secs(6);

enum Work {
    Operation(Value),
    Sound(Box<[f32; STEP]>),
}

#[derive(Default)]
struct Outgoing {
    /// The flag marks sound, which may be dropped.
    queue: Mutex<VecDeque<(bool, Message)>>,
    filled: Condvar,
}

impl Outgoing {
    fn push(&self, sound: bool, message: Message) {
        let mut queue = self.queue.lock().unwrap();
        if sound && queue.iter().filter(|m| m.0).count() >= BACKLOG {
            if let Some(oldest) = queue.iter().position(|m| m.0) {
                queue.remove(oldest);
            }
        }
        // Replies are small and few. If this many wait, the browser is gone.
        if queue.len() < 4096 {
            queue.push_back((sound, message));
        }
        self.filled.notify_one();
    }
    fn json(&self, value: Value) {
        self.push(false, Message::text(value.to_string()));
    }
    fn take(&self, wait: Duration) -> VecDeque<(bool, Message)> {
        let queue = self.queue.lock().unwrap();
        let (mut queue, _) = self.filled.wait_timeout_while(queue, wait, |q| q.is_empty()).unwrap();
        std::mem::take(&mut *queue)
    }
}

pub struct Session {
    id: String,
    /// Where the page is open, as shown on the other pages.
    place: String,
    work: SyncSender<Work>,
    outgoing: Arc<Outgoing>,
    /// Counts the page's inputs. Only the newest one delivers sound.
    input: AtomicU64,
}

/// All open pages.
pub struct Pages {
    open: Mutex<Vec<Arc<Session>>>,
    pub share: Share,
}

impl Pages {
    pub fn new(share: Share) -> Self {
        Pages { open: Mutex::default(), share }
    }

    pub fn find(&self, id: &str) -> Option<Arc<Session>> {
        self.open.lock().unwrap().iter().find(|s| s.id == id).cloned()
    }

    /// The computer of an open page.
    pub fn place(&self, id: &str) -> Option<String> {
        self.find(id).map(|s| s.place.clone())
    }

    pub fn tell(&self, id: &str, news: Value) {
        if let Some(page) = self.find(id) {
            page.outgoing.json(news);
        }
    }

    /// Tells all other pages what one page changed.
    pub fn tell_others(&self, id: &str, news: &Value) {
        for page in self.open.lock().unwrap().iter().filter(|s| s.id != id) {
            page.outgoing.json(news.clone());
        }
    }

    /// Serves a page until it closes.
    pub fn serve(&self, browser: Buffered<Conn>, id: &str, place: String) -> std::io::Result<()> {
        let outgoing = Arc::new(Outgoing::default());
        let (work, waiting) = sync_channel::<Work>(256);
        let replies = outgoing.clone();
        std::thread::spawn(move || {
            let mut graph = Graph::default();
            let mut generation = 0;
            for work in waiting {
                match work {
                    Work::Operation(m) if m["op"] == "reset" => {
                        graph = Graph::default();
                        generation = m["generation"].as_u64().unwrap_or(0) as u32;
                    }
                    Work::Operation(m) => graph.operation(&m).into_iter().for_each(|r| reply(&replies, r)),
                    Work::Sound(sound) => {
                        let started = Instant::now();
                        let mut told = Vec::new();
                        let channels = graph.render(&sound, &mut told);
                        told.into_iter().for_each(|r| reply(&replies, r));
                        if !channels.is_empty() {
                            let ms = started.elapsed().as_secs_f32() * 1000.0;
                            replies.push(true, Message::binary(encode(&channels, generation, ms)));
                        }
                    }
                }
            }
        });
        let page = Arc::new(Session { id: id.into(), place, work, outgoing, input: AtomicU64::new(0) });
        {
            // A page that lost its connection comes back under the same name.
            let mut open = self.open.lock().unwrap();
            open.retain(|s| s.id != id);
            open.push(page.clone());
        }
        let result = self.talk(browser, &page);
        page.input.fetch_add(1, Ordering::SeqCst);
        self.open.lock().unwrap().retain(|s| !Arc::ptr_eq(s, &page));
        // Unless it has already connected again.
        if self.find(id).is_none() {
            self.share.left(id);
        }
        result
    }

    fn talk(&self, browser: Buffered<Conn>, page: &Arc<Session>) -> std::io::Result<()> {
        let config = WebSocketConfig::default().max_message_size(Some(65536)).max_frame_size(Some(65536));
        let mut socket = WebSocket::from_partially_read(browser.stream, browser.held, Role::Server, Some(config));
        let failed = |e: tungstenite::Error| std::io::Error::other(e.to_string());
        let mut heard = Instant::now();
        loop {
            // A lost Wi-Fi does not end the connection by itself.
            if heard.elapsed() > SILENCE && self.share.transmits(&page.id) {
                return Err(ErrorKind::TimedOut.into());
            }
            for (_, message) in page.outgoing.take(Duration::from_millis(8)) {
                socket.write(message).map_err(failed)?;
            }
            socket.flush().map_err(failed)?;
            // Read what has arrived without waiting.
            socket.get_ref().tcp().set_nonblocking(true)?;
            let ended = loop {
                match socket.read() {
                    Ok(Message::Text(text)) => {
                        heard = Instant::now();
                        let m: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
                        match m["op"].as_str() {
                            Some("ping") => page.outgoing.json(json!({"pong": true})),
                            _ => {
                                if m["op"] == "reset" {
                                    page.input.fetch_add(1, Ordering::SeqCst);
                                }
                                let _ = page.work.send(Work::Operation(m));
                            }
                        }
                    }
                    Ok(_) => {}
                    Err(tungstenite::Error::Io(e)) if e.kind() == ErrorKind::WouldBlock => break None,
                    Err(e) => break Some(e),
                }
            };
            if let Some(e) = ended {
                return Err(failed(e));
            }
            socket.get_ref().tcp().set_nonblocking(false)?;
        }
    }
}

impl Session {
    /// Feeds the radio's sound to the page's filters. `source` is the
    /// application's stream; `browser` keeps a request open meanwhile, whose end
    /// tells the page that the input stopped.
    pub fn feed(&self, mut source: Buffered<std::net::TcpStream>, browser: &mut Conn) -> std::io::Result<()> {
        let mine = self.input.fetch_add(1, Ordering::SeqCst) + 1;
        source.stream.set_read_timeout(Some(Duration::from_millis(500)))?;
        let (mut sound, mut told) = (Vec::new(), Instant::now());
        while self.input.load(Ordering::SeqCst) == mine {
            if told.elapsed() > Duration::from_secs(1) {
                told = Instant::now();
                browser.write_all(b" ")?; // fails when the page has gone
                browser.flush()?;
            }
            match unchunk(&mut source.held, &mut sound) {
                Ok(true) => return Ok(()),
                Ok(false) => {}
                Err(()) => return Err(ErrorKind::InvalidData.into()),
            }
            let steps = sound.chunks_exact(4 * STEP);
            let used = sound.len() - steps.remainder().len();
            for bytes in steps {
                let mut step = Box::new([0.0; STEP]);
                for (v, b) in step.iter_mut().zip(bytes.chunks_exact(4)) {
                    let x = f32::from_le_bytes(b.try_into().unwrap());
                    // One invalid sample would stay in the filters.
                    *v = if x.is_finite() { x } else { 0.0 };
                }
                let _ = self.work.try_send(Work::Sound(step));
            }
            sound.drain(..used);
            match source.fill() {
                Ok(0) => return Ok(()),
                Ok(_) => {}
                Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::TimedOut) => {}
                Err(e) => return Err(e),
            }
        }
        Ok(())
    }
}

/// Moves complete HTTP chunks from `held` to `sound`. True at the end of the stream.
fn unchunk(held: &mut Vec<u8>, sound: &mut Vec<u8>) -> Result<bool, ()> {
    loop {
        let Some(line) = held.windows(2).position(|w| w == b"\r\n") else { return Ok(false) };
        let text = std::str::from_utf8(&held[..line]).map_err(|_| ())?;
        let size = usize::from_str_radix(text.split(';').next().unwrap_or("").trim(), 16).map_err(|_| ())?;
        if size == 0 {
            return Ok(true);
        }
        if size > 1 << 20 {
            return Err(());
        }
        let end = line + 2 + size;
        if held.len() < end + 2 {
            return Ok(false);
        }
        sound.extend_from_slice(&held[line + 2..end]);
        held.drain(..end + 2);
    }
}

fn reply(outgoing: &Outgoing, r: Reply) {
    match r {
        Reply::Json(v) => outgoing.json(v),
        Reply::Spectrum(id, db) => {
            // Hundredths of a decibel.
            let mut bytes = vec![2, 0, 0, 0];
            bytes.extend((id as u32).to_le_bytes());
            db.iter().for_each(|v| bytes.extend(((v * 100.0).round() as i16).to_le_bytes()));
            outgoing.push(false, Message::binary(bytes));
        }
    }
}

/// 16 bits per sample, scaled to the loudest sample of each channel. A channel
/// that equals an earlier one is sent only once, which more than halves the traffic.
///
/// Byte 0: 1; byte 1: channels; 4: generation; 8: filter time in ms; then for
/// each channel the number of the channel it repeats (or itself) and its scale.
fn encode(channels: &[Vec<f32>], generation: u32, ms: f32) -> Vec<u8> {
    let mut bytes = vec![1, channels.len() as u8, 0, 0];
    bytes.extend(generation.to_le_bytes());
    bytes.extend(ms.to_le_bytes());
    let mut data = Vec::new();
    for (i, channel) in channels.iter().enumerate() {
        let same = channels[..i].iter().position(|c| c == channel).unwrap_or(i);
        let peak = channel.iter().fold(0.0f32, |p, v| p.max(v.abs()));
        let scale = peak / 32767.0;
        bytes.extend((same as u32).to_le_bytes());
        bytes.extend(scale.to_le_bytes());
        if same == i {
            let factor = if scale > 0.0 { 1.0 / scale } else { 0.0 };
            channel.iter().for_each(|v| data.extend(((v * factor).round() as i16).to_le_bytes()));
        }
    }
    bytes.extend(data);
    bytes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repeated_channels_are_sent_once() {
        let (a, b) = (vec![0.5f32; STEP], vec![-0.25f32; STEP]);
        let bytes = encode(&[a.clone(), b, a], 7, 1.5);
        assert_eq!(bytes.len(), 12 + 3 * 8 + 2 * 2 * STEP);
        assert_eq!((bytes[1], bytes[4], bytes[12 + 16]), (3, 7, 0));
        assert_eq!(i16::from_le_bytes([bytes[36], bytes[37]]), 32767);
    }

    #[test]
    fn chunks_may_arrive_in_parts() {
        let (mut held, mut sound) = (b"4\r\nabcd\r\n3\r\nef".to_vec(), Vec::new());
        assert_eq!(unchunk(&mut held, &mut sound), Ok(false));
        assert_eq!(sound, b"abcd");
        held.extend(b"g\r\n0\r\n\r\n");
        assert_eq!(unchunk(&mut held, &mut sound), Ok(true));
        assert_eq!(sound, b"abcdefg");
    }
}
