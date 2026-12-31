//! Radios without CI-V (Elecraft KX2, KX3) through Hamlib's `rigctld`, as in the
//! application's `ssb/radio/hamlib.py`. The program and the radio profiles are
//! those of the installed application.

use super::hundredths;
use crate::settings;
use serde_json::{json, Value};
use std::io::{ErrorKind, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

const PORT: u16 = 4532;

pub struct Hamlib {
    /// The application's folder.
    folder: Option<PathBuf>,
    process: Mutex<Option<Child>>,
    error: Mutex<String>,
    version: Mutex<Option<String>>,
}

/// A program on the search path of the system.
pub fn on_path(name: &str) -> Option<PathBuf> {
    let name = if cfg!(windows) { format!("{name}.exe") } else { name.into() };
    std::env::split_paths(&std::env::var_os("PATH")?).map(|p| p.join(&name)).find(|p| p.is_file())
}

impl Hamlib {
    pub fn new(folder: Option<PathBuf>) -> Self {
        Hamlib { folder, process: Mutex::new(None), error: Mutex::default(), version: Mutex::default() }
    }

    fn program(&self, name: &str) -> Option<PathBuf> {
        let system = if cfg!(target_os = "macos") { "darwin" } else { std::env::consts::OS };
        let machine = match std::env::consts::ARCH {
            "aarch64" if cfg!(target_os = "macos") => "arm64",
            m => m,
        };
        let file = if cfg!(windows) { format!("{name}.exe") } else { name.into() };
        let own = self.folder.as_ref().map(|f| f.join("hamlib/bin"));
        let own = own.and_then(|f| [f.join(format!("{system}-{machine}")).join(&file), f.join(&file)].into_iter().find(|p| p.is_file()));
        own.or_else(|| on_path(name))
    }

    fn version(&self) -> String {
        let mut known = self.version.lock().unwrap();
        known
            .get_or_insert_with(|| {
                let Some(program) = self.program("rigctl").or_else(|| self.program("rigctld")) else { return String::new() };
                let out = Command::new(program).arg("-V").stdin(Stdio::null()).output();
                out.ok().and_then(|o| String::from_utf8_lossy(&o.stdout).lines().next().map(String::from)).unwrap_or_default()
            })
            .clone()
    }

    fn profiles(&self) -> Vec<Value> {
        let Some(folder) = &self.folder else { return Vec::new() };
        let files = std::fs::read_dir(folder.join("hamlib/profiles")).into_iter().flatten().flatten().map(|f| f.path());
        let mut files: Vec<PathBuf> = files.filter(|p| p.extension().is_some_and(|e| e == "json")).collect();
        files.sort();
        let read = |p: &PathBuf| {
            let name = p.file_stem().unwrap_or_default().to_string_lossy().into_owned();
            let text = std::fs::read_to_string(p).map_err(|e| e.to_string());
            match text.and_then(|t| serde_json::from_str::<Value>(&t).map_err(|e| e.to_string())) {
                Ok(mut v) if v.is_object() => {
                    if v["profile"].is_null() {
                        v["profile"] = json!(name);
                    }
                    v
                }
                Ok(_) => json!({"profile": name, "error": "not a profile"}),
                Err(e) => json!({"profile": name, "error": e}),
            }
        };
        files.iter().map(read).collect()
    }

    fn profile(&self, name: &str) -> Result<Value, String> {
        self.profiles().into_iter().find(|p| p["profile"] == name).ok_or(format!("Unknown Hamlib profile: {name}"))
    }

    pub fn select(&self, name: &str) -> Result<Value, String> {
        self.profile(name)?;
        settings::save(json!({"hamlib_profile": name}));
        Ok(json!({"selected": name}))
    }

    pub fn selected(&self) -> String {
        settings::get("hamlib_profile").as_str().unwrap_or("").into()
    }

    pub fn error(&self) -> String {
        self.error.lock().unwrap().clone()
    }

    fn fail<T>(&self, text: String) -> Result<T, String> {
        *self.error.lock().unwrap() = text.clone();
        Err(text)
    }

    pub fn running(&self) -> bool {
        TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], PORT)), Duration::from_millis(350)).is_ok()
    }

    pub fn status(&self) -> Value {
        let name = self.selected();
        let profile = if name.is_empty() { None } else { self.profile(&name).map_err(|e| self.fail::<()>(e)).ok() };
        let owned = self.process.lock().unwrap().as_mut().is_some_and(|p| matches!(p.try_wait(), Ok(None)));
        let profiles: Vec<Value> = self.profiles().iter().map(|p| p["profile"].clone()).collect();
        json!({"installed": self.program("rigctld").is_some(), "version": self.version(), "host": "127.0.0.1", "port": PORT, "selected": name,
            "profile": profile, "running": self.running(), "owned": owned, "error": self.error(), "profiles": profiles})
    }

    pub fn start(&self, name: Option<&str>, device: Option<&str>) -> Result<Value, String> {
        let name = name.map_or_else(|| self.selected(), String::from);
        if name.is_empty() {
            return Err("Select a Hamlib profile first".into());
        }
        let profile = self.profile(&name)?;
        let program = self.program("rigctld").ok_or("rigctld is not installed (PATH or hamlib/bin)")?;
        let saved = settings::get("hamlib_device");
        let device = [device, saved.as_str(), profile["device"].as_str()].into_iter().flatten().find(|d| !d.is_empty());
        let Some(device) = device.map(String::from) else {
            return Err(format!("Set the serial device for {}", profile["name"].as_str().unwrap_or(&name)));
        };
        let mut process = self.process.lock().unwrap();
        if self.running() {
            match self.ask("f", 1) {
                Ok(a) if !a.is_empty() => {}
                Ok(_) => return self.fail(format!("rigctld is listening but {device} did not answer")),
                Err(e) => return self.fail(format!("rigctld is listening but cannot reach {device}: {e}")),
            }
        } else {
            let log = settings::folder()?.join("rigctld.log");
            let log = std::fs::File::create(&log).map_err(|e| format!("{}: {e}", log.display()))?;
            let number = |field: &str, usual: i64| profile[field].as_i64().unwrap_or(usual).to_string();
            let mut command = Command::new(program);
            command.args(["-m", &number("model", 0), "-r", &device, "-s", &number("baud", 38400), "-t", &PORT.to_string(), "-T", "127.0.0.1"]);
            if profile["civ_address"].is_i64() {
                command.args(["-c", &number("civ_address", 0)]);
            }
            // Ctrl+C must reach only this program, which first ends a transmission.
            #[cfg(unix)]
            std::os::unix::process::CommandExt::process_group(&mut command, 0);
            command.stdin(Stdio::null()).stderr(log.try_clone().map_err(|e| e.to_string())?).stdout(log);
            *process = Some(command.spawn().map_err(|e| format!("rigctld could not start: {e}"))?);
            let started = Instant::now();
            while !self.running() {
                let ended = process.as_mut().is_none_or(|p| !matches!(p.try_wait(), Ok(None)));
                if ended || started.elapsed() > Duration::from_secs(5) {
                    end(&mut process);
                    return self.fail(format!("rigctld did not listen on 127.0.0.1:{PORT}"));
                }
                std::thread::sleep(Duration::from_millis(100));
            }
            // It can listen without having reached the radio.
            let answer = self.ask("f", 1);
            if !matches!(&answer, Ok(a) if !a.is_empty()) {
                end(&mut process);
                return self.fail(match answer {
                    Ok(_) => format!("rigctld is running but {device} did not answer"),
                    Err(e) => format!("rigctld cannot reach {device}: {e}"),
                });
            }
        }
        drop(process);
        self.error.lock().unwrap().clear();
        settings::save(json!({"hamlib_profile": name, "hamlib_device": device}));
        Ok(self.status())
    }

    pub fn stop(&self) {
        end(&mut self.process.lock().unwrap());
    }

    /// Sends one command and returns its answer of `lines` lines.
    fn ask(&self, command: &str, lines: usize) -> Result<String, String> {
        let talk = || -> std::io::Result<String> {
            let mut s = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], PORT)), Duration::from_secs(1))?;
            s.write_all(format!("{command}\n").as_bytes())?;
            s.set_read_timeout(Some(Duration::from_millis(450)))?;
            let (mut data, mut part) = (Vec::new(), [0; 4096]);
            loop {
                match s.read(&mut part) {
                    Ok(0) => break,
                    Ok(n) => data.extend_from_slice(&part[..n]),
                    Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::TimedOut) => break,
                    Err(e) => return Err(e),
                }
                let ends = data.iter().filter(|b| **b == b'\n').count();
                if ends >= lines || (ends > 0 && data.starts_with(b"RPRT")) {
                    break;
                }
            }
            Ok(String::from_utf8_lossy(&data).trim().to_string())
        };
        match talk() {
            Err(e) => self.fail(format!("rigctld connection failed: {e}")),
            Ok(t) if t.starts_with("RPRT") && t.split_whitespace().last() != Some("0") => self.fail(format!("rigctld rejected '{command}': {t}")),
            Ok(t) => {
                self.error.lock().unwrap().clear();
                Ok(t)
            }
        }
    }

    fn number(&self, command: &str) -> Result<f64, String> {
        let text = self.ask(command, 1)?;
        let first = text.lines().next().unwrap_or("").trim();
        first.parse().map_err(|_| format!("rigctld answered '{first}' to '{command}'"))
    }

    pub fn vfo(&self) -> Result<f64, String> {
        self.number("f")
    }
    pub fn set_vfo(&self, hz: f64) -> Result<(), String> {
        self.ask(&format!("F {}", hz as i64), 1).map(drop)
    }
    pub fn mode(&self) -> Result<Value, String> {
        let text = self.ask("m", 2)?;
        let mut lines = text.lines();
        let mode = lines.next().unwrap_or("").trim().to_lowercase();
        Ok(json!({"mode": mode, "passband": lines.next().and_then(|l| l.trim().parse::<i64>().ok()).unwrap_or(0)}))
    }
    pub fn set_mode(&self, mode: &str) -> Result<(), String> {
        // The mode comes from the page and must not carry a second command.
        if !mode.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-') {
            return Err(format!("unknown mode: {mode}"));
        }
        self.ask(&format!("M {} 0", mode.to_uppercase()), 1).map(drop)
    }
    pub fn set_ptt(&self, on: bool) -> Result<(), String> {
        self.ask(&format!("T {}", on as u8), 1).map(drop)
    }
    /// Decibels above S9.
    pub fn strength(&self) -> Result<f64, String> {
        self.number("l STRENGTH")
    }
    pub fn power(&self) -> Result<i64, String> {
        Ok((self.number("l RFPOWER")? * 100.0).round_ties_even() as i64)
    }
    pub fn set_power(&self, percent: f64) -> Result<i64, String> {
        self.ask(&format!("L RFPOWER {:.4}", percent.clamp(0.0, 100.0) / 100.0), 1)?;
        self.power()
    }
    pub fn tuner(&self) -> Result<u8, String> {
        Ok((self.ask("u TUNER", 1)?.lines().next() == Some("1")) as u8)
    }
    pub fn set_tuner(&self, on: bool) -> Result<u8, String> {
        self.ask(&format!("U TUNER {}", on as u8), 1)?;
        self.tuner()
    }
    pub fn swr(&self) -> Result<f64, String> {
        self.number("l SWR").map(hundredths)
    }
}

fn end(process: &mut Option<Child>) {
    let Some(mut p) = process.take() else { return };
    // SAFETY: a signal to a child process that has not been waited for.
    #[cfg(unix)]
    unsafe {
        if matches!(p.try_wait(), Ok(None)) {
            libc::kill(p.id() as i32, libc::SIGTERM);
        }
    }
    let started = Instant::now();
    while cfg!(unix) && started.elapsed() < Duration::from_secs(4) && matches!(p.try_wait(), Ok(None)) {
        std::thread::sleep(Duration::from_millis(50));
    }
    let _ = p.kill();
    let _ = p.wait();
}
