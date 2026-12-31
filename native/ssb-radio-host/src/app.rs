//! The installed application. It still controls the radio, reads the sound card
//! and runs DPDF and the digital modes; this program filters the sound and
//! passes everything else on.

use crate::net::{Buffered, Conn, Head};
use crate::settings;
use serde_json::Value;
use std::io::{ErrorKind, Read, Result, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc::{sync_channel, RecvTimeoutError};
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

impl App {
    /// Uses the running application, or starts the installed one without its
    /// own page. None if there is no application on this computer.
    pub fn open(folder: Option<PathBuf>) -> std::result::Result<Option<App>, String> {
        let app = App { port: port() };
        if app.version().is_some() {
            println!("Using the SSB Speech Lab application that is already running.");
            return Ok(Some(app));
        }
        let (folder, python) = match folder {
            Some(f) => {
                let python = python(&f).ok_or(format!("No installed SSB Speech Lab in {}", f.display()))?;
                (f, python)
            }
            None => match installed() {
                Some(f) => (f.clone(), python(&f).unwrap()),
                None => return Ok(None),
            },
        };
        let log = settings::folder()?.join("radio-host-application.log");
        let file = std::fs::File::create(&log).map_err(|e| format!("{}: {e}", log.display()))?;
        println!("Starting the SSB Speech Lab application. This can take a minute.");
        let mut child = Command::new(python)
            .arg("app.py")
            .current_dir(&folder)
            // This program shows the page and serves the network.
            .envs([("SSB_LAB_NO_BROWSER", "1"), ("SSB_LAB_LAN", "0"), ("PYTHONUNBUFFERED", "1")])
            .stdin(Stdio::null())
            .stderr(file.try_clone().map_err(|e| e.to_string())?)
            .stdout(file)
            .spawn()
            .map_err(|e| format!("The application could not start: {e}"))?;
        let started = Instant::now();
        loop {
            std::thread::sleep(Duration::from_millis(300));
            if app.version().is_some() {
                break;
            }
            let ended = child.try_wait().ok().flatten().is_some();
            if ended || started.elapsed() > Duration::from_secs(180) {
                let _ = child.kill();
                return Err(format!("The application did not start. Its messages are in {}", log.display()));
            }
        }
        std::thread::spawn(move || {
            let _ = child.wait();
            println!("The SSB Speech Lab application has ended. Start this program again to use the radio.");
        });
        Ok(Some(app))
    }

    fn version(&self) -> Option<Value> {
        let mut c = self.connect().ok()?;
        c.stream.set_read_timeout(Some(Duration::from_secs(10))).ok()?;
        c.stream.write_all(self.get("/api/version").as_bytes()).ok()?;
        let length = c.head().ok()??.length().ok()?;
        let version: Value = serde_json::from_slice(&c.body(length, 1 << 20).ok()?).ok()?;
        version["app_directory"].is_string().then_some(version)
    }

    fn get(&self, target: &str) -> String {
        format!("GET {target} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\n\r\n", self.port)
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

    /// Passes a request on. Returns whether the browser's connection can be used again.
    pub fn forward(&self, head: &Head, browser: &mut Buffered<Conn>, link: &mut Option<Buffered<TcpStream>>) -> Result<bool> {
        let request = self.as_local(head).bytes();
        let length = head.length()?;
        let mut app = match link.take() {
            Some(app) => app,
            None => self.connect()?,
        };
        app.stream.write_all(&request)?;
        if length > 0 {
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
