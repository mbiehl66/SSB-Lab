//! The web page and the sound connection for browsers on the network.

use crate::engine::Engine;
use serde_json::{json, Value};
use std::io::{ErrorKind, Read, Write};
use std::net::{IpAddr, TcpListener, TcpStream, UdpSocket};
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tungstenite::protocol::{Role, WebSocketConfig};
use tungstenite::{Message, WebSocket};

const PAGE: &str = include_str!("page.html");
const MAX_CONNECTIONS: usize = 32;

/// The application's access key, so that both use the same one.
pub fn access_key() -> Result<String, String> {
    let folder = std::env::var_os("SSB_LAB_DATA_DIR").map(PathBuf::from).or_else(|| {
        let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })?;
        Some(PathBuf::from(home).join("Music").join("SSB Speech Lab"))
    });
    let folder = folder.ok_or("no home folder for the access key")?;
    let file = folder.join("access-key.txt");
    if let Ok(key) = std::fs::read_to_string(&file) {
        if !key.trim().is_empty() {
            return Ok(key.trim().to_string());
        }
    }
    let mut random = [0u8; 12];
    getrandom::fill(&mut random).map_err(|e| e.to_string())?;
    let key: String = random.iter().map(|b| format!("{b:02x}")).collect();
    let error = |e: std::io::Error| format!("{}: {e}", file.display());
    std::fs::create_dir_all(&folder).map_err(error)?;
    let mut options = std::fs::OpenOptions::new();
    options.write(true).create(true).truncate(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    options.open(&file).and_then(|mut f| writeln!(f, "{key}")).map_err(error)?;
    Ok(key)
}

/// This computer's address on the local network. Nothing is sent.
pub fn lan_address() -> Option<IpAddr> {
    let probe = UdpSocket::bind("0.0.0.0:0").ok()?;
    probe.connect("8.8.8.8:80").ok()?;
    Some(probe.local_addr().ok()?.ip()).filter(|ip| !ip.is_loopback() && !ip.is_unspecified())
}

pub fn serve(listener: TcpListener, engine: Arc<Engine>, key: String) {
    let open = Arc::new(AtomicUsize::new(0));
    let key: Arc<str> = key.into();
    for stream in listener.incoming().flatten() {
        if open.fetch_add(1, Ordering::SeqCst) >= MAX_CONNECTIONS {
            open.fetch_sub(1, Ordering::SeqCst);
            continue;
        }
        let (engine, key, open) = (engine.clone(), key.clone(), open.clone());
        std::thread::spawn(move || {
            // A browser that closes its connection is not a fault.
            let _ = answer(stream, &engine, &key);
            open.fetch_sub(1, Ordering::SeqCst);
        });
    }
}

struct Request {
    path: String,
    query: String,
    headers: Vec<(String, String)>,
}

impl Request {
    fn read(stream: &mut TcpStream) -> std::io::Result<Request> {
        let bad = || std::io::Error::from(ErrorKind::InvalidData);
        let deadline = Instant::now() + Duration::from_secs(5);
        let mut head = Vec::new();
        let mut part = [0; 2048];
        while !head.windows(4).any(|w| w == b"\r\n\r\n") {
            let n = stream.read(&mut part)?;
            if n == 0 || head.len() > 16384 || Instant::now() > deadline {
                return Err(bad());
            }
            head.extend_from_slice(&part[..n]);
        }
        let head = String::from_utf8_lossy(&head);
        let mut lines = head.split("\r\n");
        let mut first = lines.next().unwrap_or("").split(' ');
        if first.next() != Some("GET") {
            return Err(bad());
        }
        let target = first.next().ok_or_else(bad)?;
        let (path, query) = target.split_once('?').unwrap_or((target, ""));
        let headers = lines
            .take_while(|l| !l.is_empty())
            .filter_map(|l| l.split_once(':'))
            .map(|(name, value)| (name.to_ascii_lowercase(), value.trim().to_string()))
            .collect();
        Ok(Request { path: path.into(), query: query.into(), headers })
    }

    fn header(&self, name: &str) -> &str {
        self.headers.iter().find(|h| h.0 == name).map_or("", |h| &h.1)
    }

    /// The browser on this computer needs no key. The browser chooses the Host
    /// header, so the connection must come from this computer too; the check of
    /// the header stops foreign pages that point their own name to this computer.
    fn is_local(&self, peer: IpAddr) -> bool {
        let host = self.header("host");
        let name = if host.starts_with('[') { host.split(']').next().unwrap_or("") } else { host.split(':').next().unwrap_or("") };
        peer.is_loopback() && ["localhost", "127.0.0.1", "[::1"].contains(&name.to_ascii_lowercase().as_str())
    }

    fn has_key(&self, key: &str) -> bool {
        self.query.split('&').any(|p| p.strip_prefix("key=") == Some(key))
            || self.header("cookie").split(';').any(|c| c.trim().strip_prefix("ssbkey=") == Some(key))
    }

    /// A page of another website must not open the connection.
    fn is_same_site(&self) -> bool {
        let origin = self.header("origin");
        let host = origin.strip_prefix("http://").or(origin.strip_prefix("https://"));
        origin.is_empty() || host == Some(self.header("host"))
    }
}

fn answer(mut stream: TcpStream, engine: &Engine, key: &str) -> std::io::Result<()> {
    stream.set_nodelay(true)?;
    stream.set_read_timeout(Some(Duration::from_secs(5)))?;
    stream.set_write_timeout(Some(Duration::from_secs(5)))?;
    let peer = stream.peer_addr()?.ip();
    let request = Request::read(&mut stream)?;
    let local = request.is_local(peer);
    if !local && !request.has_key(key) {
        let text = "<!doctype html><meta charset=\"utf-8\"><title>SSB Speech Lab</title><p>Open the link shown by the program on the radio computer, including its <code>?key=</code> part.</p>";
        return page(&mut stream, "403 Forbidden", "", text);
    }
    match request.path.as_str() {
        "/" => {
            // The key travels unencrypted; see README.md.
            let cookie = if local { String::new() } else { format!("Set-Cookie: ssbkey={key}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000\r\n") };
            page(&mut stream, "200 OK", &cookie, PAGE)
        }
        "/sound" if !request.is_same_site() => page(&mut stream, "403 Forbidden", "", "Other websites are not allowed"),
        "/sound" if !request.header("sec-websocket-key").is_empty() => {
            let accept = tungstenite::handshake::derive_accept_key(request.header("sec-websocket-key").as_bytes());
            write!(stream, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n")?;
            let listener = engine.listen();
            let result = sound(stream, engine, &listener);
            engine.leave(&listener);
            result
        }
        _ => page(&mut stream, "404 Not Found", "", "Not found"),
    }
}

fn page(stream: &mut TcpStream, status: &str, extra: &str, body: &str) -> std::io::Result<()> {
    write!(stream, "HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n{extra}\r\n{body}", body.len())
}

/// Sends sound and state, and receives control changes, until the browser leaves.
fn sound(stream: TcpStream, engine: &Engine, listener: &crate::engine::Listener) -> std::io::Result<()> {
    let config = WebSocketConfig::default().max_message_size(Some(4096)).max_frame_size(Some(4096));
    let mut socket = WebSocket::from_raw_socket(stream, Role::Server, Some(config));
    let failed = |e: tungstenite::Error| std::io::Error::other(e.to_string());
    let mut reported: Option<Instant> = None;
    loop {
        for packet in listener.take(Duration::from_millis(10)) {
            socket.write(Message::binary(packet.to_vec())).map_err(failed)?;
        }
        if reported.is_none_or(|t| t.elapsed() > Duration::from_millis(250)) {
            reported = Some(Instant::now());
            socket.write(Message::text(engine.state().to_string())).map_err(failed)?;
        }
        socket.flush().map_err(failed)?;
        // Read what has arrived without waiting.
        socket.get_ref().set_nonblocking(true)?;
        let mut answers = Vec::new();
        let ended = loop {
            match socket.read() {
                Ok(Message::Text(text)) => {
                    let m: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
                    match m["type"].as_str() {
                        Some("set") => {
                            engine.update(&m);
                            reported = None; // confirm at once
                        }
                        Some("ping") => answers.push(json!({"type": "pong", "t": m["t"]}).to_string()),
                        _ => {}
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
        socket.get_ref().set_nonblocking(false)?;
        for a in answers {
            socket.write(Message::text(a)).map_err(failed)?;
        }
    }
}
