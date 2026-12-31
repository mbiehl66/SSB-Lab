//! The web page and the sound connection for browsers on the network.

use crate::app::App;
use crate::engine::Engine;
use crate::net::{Buffered, Conn, Head};
use crate::rig::Rig;
use crate::session::Pages;
use crate::settings;
use crate::share::{Decision, Share};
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
/// Goes before the page's scripts: the settings that all browsers share.
const PAGE_SETTINGS: &str = include_str!("page_settings.js");
/// The DPDF stage of the page. Replaces that of an application from before the
/// correction of the doubled voice, see `neural_worklet`.
const NEURAL_WORKLET: &str = include_str!("../../../app/SSB_Speech_Lab_v4_2_0/worklets/neural_worklet.js");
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
    App { app: App, pages: Pages, address: String, end: Box<dyn Fn() + Send + Sync> },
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

    /// The page that sent it, as its addition tells.
    fn page(&self) -> &str {
        Some(self.head.get("x-ssb-page")).filter(|p| !p.is_empty()).unwrap_or(self.value("page"))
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
            Site::App { app, pages, address, end } => match request.path.as_str() {
                "/" => return interface(&mut browser.stream, app, &cookie),
                "/neural_worklet.js" => return neural_worklet(&mut browser.stream, app),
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
                    let _listening = pages.share.listen(request.value("id"));
                    return open.feed(source, &mut browser.stream);
                }
                "/native/info" => {
                    let info = json!({"version": env!("CARGO_PKG_VERSION"), "address": address, "input": settings::chosen_input(), "radio": pages.share.rig.is_some()});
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
                "/native/settings" if request.is_post() => {
                    let body = browser.body(request.head.length()?, 1 << 20)?;
                    let changes: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
                    match settings::save_of_page(&changes) {
                        Ok(()) => {
                            pages.tell_others(request.page(), &json!({"settings": changes}));
                            json_reply(&mut browser.stream, "200 OK", &json!({"saved": true}), true)?;
                        }
                        Err(e) => json_reply(&mut browser.stream, "400 Bad Request", &json!({"error": e}), true)?,
                    }
                }
                // The application's transmitters key the radio through these.
                "/native/rig/key" | "/native/rig/set" | "/native/rig/status" if local && request.is_post() => {
                    let body = browser.body(request.head.length()?, 4096)?;
                    let body: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
                    let Some(rig) = &pages.share.rig else {
                        return json_answer(&mut browser.stream, "404 Not Found", &json!({"error": "The application controls the radio"}));
                    };
                    let answer = match request.path.as_str() {
                        "/native/rig/key" => Ok(json!({"ok": rig.key(body["on"] == true), "port": rig.port()})),
                        "/native/rig/set" => rig.post("/api/rig/set", &body).unwrap_or(Ok(Value::Null)),
                        _ => Ok(rig.status()),
                    };
                    result_answer(&mut browser.stream, answer)?;
                }
                path if pages.share.rig.is_some() && Rig::serves(path) => {
                    let rig = pages.share.rig.as_ref().unwrap();
                    let answer = if request.is_post() {
                        let body = browser.body(request.head.length()?, 1 << 16)?;
                        rig.post(path, &serde_json::from_slice(&body).unwrap_or(Value::Null))
                    } else {
                        rig.get(path)
                    };
                    let Some(answer) = answer else {
                        return json_answer(&mut browser.stream, "404 Not Found", &json!({"error": "Unknown address"}));
                    };
                    if let (true, Ok(v)) = (request.is_post(), &answer) {
                        let news = match path {
                            "/api/rig/set" => json!({"hz": v["hz"]}),
                            "/api/rig/mode" => json!({"mode": v["mode"], "hz": rig.vfo()}),
                            "/api/radio/owner" => json!({"owner": v["owner"]}),
                            _ => Value::Null,
                        };
                        if !news.is_null() {
                            pages.tell_others(request.page(), &json!({"radio": news}));
                        }
                    }
                    result_answer(&mut browser.stream, answer)?;
                }
                _ if request.is_websocket() => return app.tunnel(&request.head, browser),
                path => {
                    let quit = path == "/api/quit" && request.is_post();
                    let mut body = None;
                    if request.is_post() && Share::concerns(path) {
                        let data = browser.body(request.head.length()?, 8 << 20)?;
                        // Sound is not JSON, and its content does not matter here.
                        let m = serde_json::from_slice(&data).unwrap_or(Value::Null);
                        let wanted = !request.head.get("x-ssb-wanted").is_empty();
                        match pages.share.decide(request.page(), path, &m, wanted, |p| pages.place(p)) {
                            Decision::Pass => {}
                            Decision::PassAndTell(lost) => {
                                let place = pages.place(request.page()).unwrap_or("another computer".into());
                                pages.tell(&lost, json!({"decoder": place}));
                            }
                            Decision::Answer(status, v) => {
                                json_reply(&mut browser.stream, status, &v, true)?;
                                continue;
                            }
                        }
                        body = Some(data);
                    }
                    let _listening = (path == "/api/audio/stream").then(|| pages.share.listen(request.page()));
                    // An application that has ended also ended the kept connection.
                    let reachable = link.is_some() || app.connect().map(|c| link = Some(c)).is_ok();
                    if !reachable {
                        return json_answer(&mut browser.stream, "502 Bad Gateway", &json!({"error": "The SSB Speech Lab application on the radio computer has ended"}));
                    }
                    let again = app.forward(&request.head, &mut browser, &mut link, body)?;
                    if quit {
                        println!("Stopped from the page.");
                        end();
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
/// Older applications measured the delay of DPDF from the sound, which failed on
/// weak signals and added the voice a second time. Newer ones keep their own file.
fn neural_worklet(browser: &mut Conn, app: &App) -> std::io::Result<()> {
    let (head, mut source) = app.open_stream("/neural_worklet.js")?;
    let own = source.body(head.length()?, 16 << 20)?;
    let own = String::from_utf8_lossy(&own);
    let text = if own.contains("alignmentTick") { NEURAL_WORKLET } else { &own };
    answer(browser, "200 OK", "text/javascript", "", text, false)
}

fn interface(browser: &mut Conn, app: &App, cookie: &str) -> std::io::Result<()> {
    let text = app.open_stream("/").and_then(|(head, mut source)| {
        let length = head.length()?;
        source.body(length, 64 << 20)
    });
    let Ok(text) = text else {
        return page(browser, "502 Bad Gateway", "", "The SSB Speech Lab application on the radio computer has ended. Start the program there again.");
    };
    let text = String::from_utf8_lossy(&text);
    match (text.find("<script"), text.rfind("</script>")) {
        (Some(start), Some(end)) if start < end => {
            // "<" could end the script or start a comment.
            let known = settings::of_page().to_string().replace('<', "\\u003c").replace('\u{2028}', "\\u2028").replace('\u{2029}', "\\u2029");
            let first = PAGE_SETTINGS.replace("{/*known*/}", &known);
            // The addition is in the same script as the page's own last part, so that nothing runs between the two.
            page(browser, "200 OK", cookie, &format!("{}<script>{first}</script>{}\n;{ADDITION}\n{}", &text[..start], &text[start..end], &text[end..]))
        }
        _ => page(browser, "502 Bad Gateway", "", "The application sent an unknown page."),
    }
}

fn upgrade(browser: &mut Conn, request: &Request) -> std::io::Result<()> {
    let accept = tungstenite::handshake::derive_accept_key(request.head.get("sec-websocket-key").as_bytes());
    write!(browser, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n")?;
    browser.flush()
}

/// `again`: the browser can use the connection for its next request.
fn answer(browser: &mut Conn, status: &str, kind: &str, extra: &str, body: &str, again: bool) -> std::io::Result<()> {
    let connection = if again { "keep-alive" } else { "close" };
    let head = format!("HTTP/1.1 {status}\r\nContent-Type: {kind}; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nReferrer-Policy: same-origin\r\nConnection: {connection}\r\n{extra}\r\n", body.len());
    browser.write_all((head + body).as_bytes())?;
    browser.flush()?;
    if !again {
        browser.finish();
    }
    Ok(())
}

fn page(browser: &mut Conn, status: &str, extra: &str, body: &str) -> std::io::Result<()> {
    answer(browser, status, "text/html", extra, body, false)
}

fn json_answer(browser: &mut Conn, status: &str, body: &Value) -> std::io::Result<()> {
    json_reply(browser, status, body, false)
}

fn json_reply(browser: &mut Conn, status: &str, body: &Value, again: bool) -> std::io::Result<()> {
    answer(browser, status, "application/json", "", &body.to_string(), again)
}

/// In the form of the application.
fn result_answer(browser: &mut Conn, result: Result<Value, String>) -> std::io::Result<()> {
    match result {
        Ok(v) => json_reply(browser, "200 OK", &v, true),
        Err(e) => json_reply(browser, "400 Bad Request", &json!({"error": e}), true),
    }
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
