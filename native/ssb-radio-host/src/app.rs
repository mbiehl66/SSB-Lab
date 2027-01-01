//! The installed application. It still reads the sound card and runs DPDF, the
//! digital modes and the transmit audio; this program controls the radio, filters
//! the sound and passes everything else on.

use crate::net::{Buffered, Conn, Head};
use crate::settings;
use serde_json::{json, Value};
use std::io::{ErrorKind, Read, Result, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{sync_channel, RecvTimeoutError};
use std::sync::Mutex;
use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
pub struct App {
    port: u16,
}

pub fn port() -> u16 {
    std::env::var("SSB_LAB_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(50029)
}

fn python(folder: &Path) -> Option<PathBuf> {
    let python = folder.join(if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" });
    (folder.join("app.py").is_file() && python.is_file()).then_some(python)
}

/// Where the Manager installs the application.
fn installed() -> Option<PathBuf> {
    let home = settings::home()?;
    let inside = "SSB Speech Lab.app/Contents/Resources/Receiver";
    let places = if cfg!(target_os = "macos") {
        vec![Path::new("/Applications").join(inside), Path::new("/Applications/Media").join(inside), home.join("Applications").join(inside)]
    } else if cfg!(windows) {
        let local = std::env::var_os("LOCALAPPDATA").map_or(home.join("AppData/Local"), PathBuf::from);
        vec![local.join("SSB Speech Lab/receiver")]
    } else {
        vec![home.join(".local/share/ssb-speech-lab/receiver")]
    };
    places.into_iter().find(|p| python(p).is_some())
}

const LAUNCHER: &str = include_str!("launcher.py");

/// The application that this program uses.
pub struct Started {
    pub app: App,
    pub folder: Option<PathBuf>,
    /// Whether this program controls the radio, not the application.
    pub radio_here: bool,
    child: Mutex<Option<Child>>,
}

/// Whether this program already runs and shows the interface on this port.
pub fn program_runs(port: u16) -> bool {
    App { port }.read("/native/info").is_some_and(|v| v["version"].is_string())
}

/// Starts the application without its own page. None if there is none on this
/// computer. With `its_radio`, the application controls the radio, and one that
/// is already running is used as it is.
pub fn start(folder: Option<PathBuf>, its_radio: bool, port_here: u16) -> std::result::Result<Option<Started>, String> {
    let app = App { port: port() };
    let running = app.version();
    if let Some(f) = &folder {
        python(f).ok_or(format!("No installed SSB Speech Lab in {}", f.display()))?;
    }
    let its_folder = running.as_ref().and_then(|v| Some(PathBuf::from(v["app_directory"].as_str()?)));
    let folder = folder.or(its_folder.clone().filter(|f| python(f).is_some())).or_else(installed);
    if running.is_some() {
        if its_radio || folder.is_none() {
            println!("Using the SSB Speech Lab application that is already running. It also controls the radio.");
            return Ok(Some(Started { app, folder: its_folder, radio_here: false, child: Mutex::new(None) }));
        }
        app.quit()?;
    }
    let Some(folder) = folder else { return Ok(None) };
    let python = python(&folder).ok_or("The application has no Python")?;
    let log = settings::folder()?.join("radio-host-application.log");
    let file = std::fs::File::create(&log).map_err(|e| format!("{}: {e}", log.display()))?;
    println!("Starting the SSB Speech Lab application. This can take a minute.");
    let mut command = Command::new(python);
    if its_radio {
        command.arg("app.py");
    } else {
        command.args(["-c", LAUNCHER, &port_here.to_string()]);
    }
    let mut child = command
        .current_dir(&folder)
        // This program shows the page and serves the network.
        .envs([("SSB_LAB_NO_BROWSER", "1"), ("SSB_LAB_LAN", "0"), ("PYTHONUNBUFFERED", "1")])
        // Its end tells the application that this program has ended.
        .stdin(Stdio::piped())
        .stderr(file.try_clone().map_err(|e| e.to_string())?)
        .stdout(file)
        .spawn()
        .map_err(|e| format!("The application could not start: {e}"))?;
    let started = Instant::now();
    while app.version().is_none() {
        std::thread::sleep(Duration::from_millis(300));
        let ended = child.try_wait().ok().flatten().is_some();
        if ended || started.elapsed() > Duration::from_secs(180) {
            let _ = child.kill();
            return Err(format!("The application did not start. Its messages are in {}. If it is an old version, update it.", log.display()));
        }
    }
    Ok(Some(Started { app, folder: Some(folder), radio_here: !its_radio, child: Mutex::new(Some(child)) }))
}

impl Started {
    /// Whether the application that was started here has ended.
    pub fn ended(&self) -> bool {
        self.child.lock().unwrap().as_mut().is_some_and(|c| !matches!(c.try_wait(), Ok(None)))
    }

    /// Ends it and waits until it has released its devices.
    pub fn end(&self) {
        let Some(mut child) = self.child.lock().unwrap().take() else { return };
        drop(child.stdin.take());
        let started = Instant::now();
        while matches!(child.try_wait(), Ok(None)) {
            if started.elapsed() > Duration::from_secs(12) {
                let _ = child.kill();
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}

impl App {
    #[cfg(test)]
    pub fn at(port: u16) -> App {
        App { port }
    }

    /// Ends an application that runs without this program, so that it releases
    /// the radio. Not while it records or transmits.
    fn quit(&self) -> std::result::Result<(), String> {
        let is = |path: &str, field: &str| self.read(path).is_some_and(|v| v.pointer(field) == Some(&json!(true)));
        if is("/api/status", "/recording/active") || is("/api/voice/status", "/ptt") || is("/api/digital/rx-status", "/tx/active") {
            return Err("SSB Speech Lab is recording or transmitting. Stop that, then start this program again.".into());
        }
        println!("SSB Speech Lab is already running. It is closed now and started again by this program.");
        let _ = self.post("/api/quit", &json!({}));
        let started = Instant::now();
        while self.connect().is_ok() {
            if started.elapsed() > Duration::from_secs(20) {
                return Err("The running SSB Speech Lab does not close. Quit it in its page, then start this program again.".into());
            }
            std::thread::sleep(Duration::from_millis(200));
        }
        // The serial port and the sound card are released just after that.
        std::thread::sleep(Duration::from_secs(1));
        Ok(())
    }

    fn version(&self) -> Option<Value> {
        self.read("/api/version").filter(|v| v["app_directory"].is_string())
    }

    fn read(&self, path: &str) -> Option<Value> {
        self.exchange(&self.get(path)).ok()
    }

    pub fn post(&self, path: &str, body: &Value) -> Result<Value> {
        let body = body.to_string();
        self.exchange(&format!("POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}", self.port, body.len()))
    }

    fn exchange(&self, request: &str) -> Result<Value> {
        let mut c = self.connect()?;
        c.stream.set_read_timeout(Some(Duration::from_secs(10)))?;
        c.stream.write_all(request.as_bytes())?;
        let length = c.head()?.ok_or(ErrorKind::UnexpectedEof)?.length()?;
        Ok(serde_json::from_slice(&c.body(length, 1 << 20)?)?)
    }

    fn get(&self, target: &str) -> String {
        format!("GET {target} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nX-Radio-Host: 1\r\n\r\n", self.port)
    }

    pub fn connect(&self) -> Result<Buffered<TcpStream>> {
        let stream = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], self.port)), Duration::from_secs(3))?;
        stream.set_nodelay(true)?;
        // Loading a DPDF model can take long.
        stream.set_read_timeout(Some(Duration::from_secs(180)))?;
        stream.set_write_timeout(Some(Duration::from_secs(30)))?;
        Ok(Buffered::new(stream))
    }

    /// Opens a page or a stream and returns its headers.
    pub fn open_stream(&self, target: &str) -> Result<(Head, Buffered<TcpStream>)> {
        let mut c = self.connect()?;
        c.stream.write_all(self.get(target).as_bytes())?;
        let head = c.head()?.ok_or(ErrorKind::UnexpectedEof)?;
        Ok((head, c))
    }

    /// The application only accepts its own page. This program has already
    /// checked who asks, so the request appears as that of the local page.
    fn as_local(&self, head: &Head) -> Head {
        let mut head = head.clone();
        for name in ["connection", "cookie", "referer", "keep-alive"] {
            head.remove(name);
        }
        head.set("Host", format!("127.0.0.1:{}", self.port));
        if !head.get("origin").is_empty() {
            head.set("Origin", format!("http://127.0.0.1:{}", self.port));
        }
        head
    }

    /// Passes a request on, with its body if that was read already. Returns whether the browser's connection can be used again.
    pub fn forward(&self, head: &Head, browser: &mut Buffered<Conn>, link: &mut Option<Buffered<TcpStream>>, body: Option<Vec<u8>>) -> Result<bool> {
        let request = self.as_local(head).bytes();
        let length = head.length()?;
        let mut app = match link.take() {
            Some(app) => app,
            None => self.connect()?,
        };
        app.stream.write_all(&request)?;
        if let Some(body) = body {
            app.stream.write_all(&body)?;
        } else if length > 0 {
            browser.copy(Some(length), &mut app.stream)?;
        }
        let mut answer = app.head()?.ok_or(ErrorKind::UnexpectedEof)?;
        let ending = answer.get("connection").eq_ignore_ascii_case("close") || answer.get("content-length").is_empty();
        for name in ["connection", "set-cookie", "keep-alive"] {
            answer.remove(name);
        }
        answer.set("Connection", if ending { "close" } else { "keep-alive" });
        browser.stream.write_all(&answer.bytes())?;
        if ending {
            // The audio streams: pass everything on, in whatever framing it has.
            app.copy(None, &mut browser.stream)?;
            browser.stream.finish();
            return Ok(false);
        }
        app.copy(Some(answer.length()?), &mut browser.stream)?;
        *link = Some(app);
        Ok(true)
    }

    /// Passes a WebSocket on: the packets of DPDF.
    pub fn tunnel(&self, head: &Head, mut browser: Buffered<Conn>) -> Result<()> {
        let mut app = self.connect()?;
        let mut request = self.as_local(head);
        request.set("Connection", "Upgrade");
        app.stream.write_all(&request.bytes())?;
        app.stream.write_all(&std::mem::take(&mut browser.held))?;
        let mut to_app = app.stream.try_clone()?;
        let (send, receive) = sync_channel::<Vec<u8>>(64);
        app.stream.set_read_timeout(None)?;
        std::thread::spawn(move || {
            let mut part = vec![0; 65536];
            while let Ok(n) = app.stream.read(&mut part) {
                if n == 0 || send.send(part[..n].to_vec()).is_err() {
                    return;
                }
            }
        });
        let result = (|| loop {
            match receive.recv_timeout(Duration::from_millis(2)) {
                Ok(data) => {
                    browser.stream.write_all(&data)?;
                    browser.stream.flush()?;
                }
                Err(RecvTimeoutError::Timeout) => {}
                Err(RecvTimeoutError::Disconnected) => return Ok(()),
            }
            browser.stream.tcp().set_nonblocking(true)?;
            let read = browser.fill();
            browser.stream.tcp().set_nonblocking(false)?;
            match read {
                Ok(0) => return Ok(()),
                Ok(_) => {
                    to_app.write_all(&browser.held)?;
                    browser.held.clear();
                }
                Err(e) if e.kind() == ErrorKind::WouldBlock => {}
                Err(e) => return Err(e),
            }
        })();
        let _ = to_app.shutdown(std::net::Shutdown::Both);
        result
    }
}
