//! The web page and the sound connection for browsers on the network.

use crate::app::App;
use crate::engine::Engine;
use crate::net::{Buffered, Conn, Head};
use crate::session::Pages;
use crate::settings;
use rustls::ServerConfig;
use serde_json::{json, Value};
use std::io::{ErrorKind, Write};
use std::net::{IpAddr, TcpListener, UdpSocket};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tungstenite::protocol::{Role, WebSocketConfig};
use tungstenite::{Message, WebSocket};

const PAGE: &str = include_str!("page.html");
/// Added to the application's page.
const ADDITION: &str = include_str!("page_addition.js");
const COOKIE: &str = "ssbhost=";
const MAX_CONNECTIONS: usize = 100;

/// This computer's address on the local network. Nothing is sent.
pub fn lan_address() -> Option<IpAddr> {
    let probe = UdpSocket::bind("0.0.0.0:0").ok()?;
    probe.connect("8.8.8.8:80").ok()?;
    Some(probe.local_addr().ok()?.ip()).filter(|ip| !ip.is_loopback() && !ip.is_unspecified())
}

/// What is served: the application's interface, or the simple test page.
pub enum Site {
    App { app: App, pages: Pages, address: String },
    Simple(Arc<Engine>),
}

pub fn serve(listener: TcpListener, site: Site, key: String, tls: Option<Arc<ServerConfig>>) {
    let open = Arc::new(AtomicUsize::new(0));
    let shared = Arc::new((site, key, tls));
    for stream in listener.incoming().flatten() {
        if open.fetch_add(1, Ordering::SeqCst) >= MAX_CONNECTIONS {
            open.fetch_sub(1, Ordering::SeqCst);
            continue;
        }
        let (shared, open) = (shared.clone(), open.clone());
        std::thread::spawn(move || {
            let (site, key, tls) = &*shared;
            // A browser that closes its connection is not a fault.
            let _ = Conn::accept(stream, tls.as_ref()).and_then(|c| converse(c, site, key));
            open.fetch_sub(1, Ordering::SeqCst);
        });
    }
}

struct Request {
    head: Head,
    path: String,
    query: String,
}

impl Request {
    fn new(head: Head) -> Option<Request> {
        let mut first = head.first.split(' ');
        let target = first.nth(1)?;
        let (path, query) = target.split_once('?').unwrap_or((target, ""));
        let (path, query) = (path.to_string(), query.to_string());
        Some(Request { head, path, query })
    }

    fn is_post(&self) -> bool {
        self.head.first.starts_with("POST ")
    }

    fn is_websocket(&self) -> bool {
        !self.head.get("sec-websocket-key").is_empty()
    }

    fn value(&self, name: &str) -> &str {
        self.query.split('&').filter_map(|p| p.split_once('=')).find(|p| p.0 == name).map_or("", |p| p.1)
    }

    /// The browser on this computer needs no key. The browser chooses the Host
    /// header, so the connection must come from this computer too; the check of
    /// the header stops foreign pages that point their own name to this computer.
    fn is_local(&self, peer: IpAddr) -> bool {
        let host = self.head.get("host");
        let name = if host.starts_with('[') { host.split(']').next() } else { host.split(':').next() };
        peer.is_loopback() && ["localhost", "127.0.0.1", "[::1"].contains(&name.unwrap_or("").to_ascii_lowercase().as_str())
    }

    fn has_key(&self, key: &str) -> bool {
        self.value("key") == key || self.head.get("cookie").split(';').any(|c| c.trim().strip_prefix(COOKIE) == Some(key))
    }

    /// Another website must not use the receiver through this browser.
    fn is_same_site(&self) -> bool {
        let origin = self.head.get("origin");
        let host = origin.strip_prefix("http://").or(origin.strip_prefix("https://"));
        // Browsers always name the origin of a WebSocket and of a POST from another site.
        origin.is_empty() || host == Some(self.head.get("host"))
    }
}

/// Answers the requests of one connection.
fn converse(conn: Conn, site: &Site, key: &str) -> std::io::Result<()> {
    let peer = conn.tcp().peer_addr()?.ip();
    let mut browser = Buffered::new(conn);
    let mut link = None;
    loop {
        browser.stream.tcp().set_read_timeout(Some(Duration::from_secs(60)))?;
        let Some(head) = browser.head()? else { return Ok(()) };
        browser.stream.tcp().set_read_timeout(Some(Duration::from_secs(10)))?;
        let Some(request) = Request::new(head) else { return Ok(()) };
        let refuse = |b: &mut Buffered<Conn>, text| page(&mut b.stream, "403 Forbidden", "", text);
        let local = request.is_local(peer);
        if !local && !request.has_key(key) {
            return refuse(&mut browser, "<!doctype html><meta charset=\"utf-8\"><title>SSB Speech Lab</title><p>Open the link shown by the program on the radio computer, including its <code>?key=</code> part.</p>");
        }
        if (request.is_post() || request.is_websocket() || request.path.starts_with("/native/")) && !request.is_same_site() {
            return refuse(&mut browser, "Other websites are not allowed");
        }
        // The key has its own cookie, because the application marks its cookie as
        // "only encrypted" and both are on the same computer.
        let cookie = if local { String::new() } else { format!("Set-Cookie: {COOKIE}{key}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000\r\n") };
        match site {
            Site::Simple(engine) => {
                return match request.path.as_str() {
                    "/" => page(&mut browser.stream, "200 OK", &cookie, PAGE),
                    "/sound" if request.is_websocket() => {
                        upgrade(&mut browser.stream, &request)?;
                        let listener = engine.listen();
                        let result = sound(browser.stream, engine, &listener);
                        engine.leave(&listener);
                        result
                    }
                    _ => page(&mut browser.stream, "404 Not Found", "", "Not found"),
                }
            }
            Site::App { app, pages, address } => match request.path.as_str() {
                "/" => return interface(&mut browser.stream, app, &cookie),
                "/native/session" if request.is_websocket() => {
                    upgrade(&mut browser.stream, &request)?;
                    let place = if peer.is_loopback() { "the radio computer".into() } else { peer.to_string() };
                    return pages.serve(browser, request.value("id"), place);
                }
                "/native/input" => {
                    let Some(open) = pages.find(request.value("id")) else {
                        return json_answer(&mut browser.stream, "404 Not Found", &json!({"error": "This page is not connected"}));
                    };
                    let (head, source) = app.open_stream("/api/audio/stream")?;
                    if !head.first.contains(" 200 ") {
                        return json_answer(&mut browser.stream, "503 Service Unavailable", &json!({"error": "The audio input is not running"}));
                    }
                    write!(browser.stream, "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n")?;
                    browser.stream.flush()?;
                    return open.feed(source, &mut browser.stream);
                }
                "/native/info" => {
                    let info = json!({"version": env!("CARGO_PKG_VERSION"), "address": address, "input": settings::chosen_input()});
                    return json_answer(&mut browser.stream, "200 OK", &info);
                }
                "/native/choose-input" if request.is_post() => {
                    let body = browser.body(request.head.length()?, 4096)?;
                    let m: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
                    return match settings::choose_input(m["name"].as_str().unwrap_or("")) {
                        Ok(()) => json_answer(&mut browser.stream, "200 OK", &json!({"saved": true})),
                        Err(e) => json_answer(&mut browser.stream, "500 Internal Server Error", &json!({"error": e})),
                    };
                }
                _ if request.is_websocket() => return app.tunnel(&request.head, browser),
                path => {
                    let quit = path == "/api/quit" && request.is_post();
                    let reachable = link.is_some() || app.connect().map(|c| link = Some(c)).is_ok();
                    if !reachable {
                        return json_answer(&mut browser.stream, "502 Bad Gateway", &json!({"error": "The SSB Speech Lab application on the radio computer has ended"}));
                    }
                    let again = app.forward(&request.head, &mut browser, &mut link)?;
                    if quit {
                        println!("Stopped from the page.");
                        std::thread::sleep(Duration::from_millis(500));
                        std::process::exit(0);
                    }
                    if !again {
                        return Ok(());
                    }
                }
            },
        }
    }
}

/// The application's own page. An addition at its end connects it to the filters here.
fn interface(browser: &mut Conn, app: &App, cookie: &str) -> std::io::Result<()> {
    let text = app.open_stream("/").and_then(|(head, mut source)| {
        let length = head.length()?;
        source.body(length, 64 << 20)
    });
    let Ok(text) = text else {
        return page(browser, "502 Bad Gateway", "", "The SSB Speech Lab application on the radio computer has ended. Start the program there again.");
    };
    let text = String::from_utf8_lossy(&text);
    match text.rfind("</script>") {
        // In the same script, so that nothing of the page runs between the two.
        Some(end) => page(browser, "200 OK", cookie, &format!("{}\n;{ADDITION}\n{}", &text[..end], &text[end..])),
        None => page(browser, "502 Bad Gateway", "", "The application sent an unknown page."),
    }
}

fn upgrade(browser: &mut Conn, request: &Request) -> std::io::Result<()> {
    let accept = tungstenite::handshake::derive_accept_key(request.head.get("sec-websocket-key").as_bytes());
    write!(browser, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n")?;
    browser.flush()
}

fn answer(browser: &mut Conn, status: &str, kind: &str, extra: &str, body: &str) -> std::io::Result<()> {
    let head = format!("HTTP/1.1 {status}\r\nContent-Type: {kind}; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nReferrer-Policy: same-origin\r\nConnection: close\r\n{extra}\r\n", body.len());
    browser.write_all((head + body).as_bytes())?;
    browser.flush()?;
    browser.finish();
    Ok(())
}

fn page(browser: &mut Conn, status: &str, extra: &str, body: &str) -> std::io::Result<()> {
    answer(browser, status, "text/html", extra, body)
}

fn json_answer(browser: &mut Conn, status: &str, body: &Value) -> std::io::Result<()> {
    answer(browser, status, "application/json", "", &body.to_string())
}

/// Sends sound and state, and receives control changes, until the browser leaves.
fn sound(stream: Conn, engine: &Engine, listener: &crate::engine::Listener) -> std::io::Result<()> {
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
        socket.get_ref().tcp().set_nonblocking(true)?;
        let mut answers = Vec::new();
        let ended = loop {
            match socket.read() {
                Ok(Message::Text(text)) => {
                    let m: Value = serde_json::from_str(&text).unwrap_or(Value::Null);
                    match m["type"].as_str() {
                        Some("input") => engine.choose_input(m["name"].as_str().unwrap_or("")),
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
        socket.get_ref().tcp().set_nonblocking(false)?;
        for a in answers {
            socket.write(Message::text(a)).map_err(failed)?;
        }
    }
}
