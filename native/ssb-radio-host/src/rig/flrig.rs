//! flrig, for radios that neither CI-V nor Hamlib serves here, as in the
//! application's `ssb/radio/flrig.py`.

use super::hamlib::on_path;
use super::hundredths;
use crate::settings;
use serde_json::{json, Value};
use std::io::{Error, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const PORT: u16 = 12345;

#[derive(Default)]
pub struct Flrig {
    status: Mutex<Option<(Instant, Value)>>,
    pub starting: AtomicBool,
    pub start_error: Mutex<String>,
}

fn escape(text: &str) -> String {
    text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// The first value of an XML-RPC answer as text.
fn value(answer: &str) -> Option<String> {
    let inner = answer.split_once("<value>")?.1;
    // `<value><int>5</int></value>` or `<value>text</value>`
    let inner = match inner.strip_prefix('<') {
        Some(tagged) if !tagged.starts_with('/') => tagged.split_once('>')?.1,
        _ => inner,
    };
    let text = inner.split('<').next()?;
    Some(text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
}

impl Flrig {
    fn call(&self, method: &str, parameter: Option<(&str, String)>) -> Result<String, String> {
        let talk = || -> std::io::Result<String> {
            let given = parameter.as_ref().map(|(kind, v)| format!("<param><value><{kind}>{}</{kind}></value></param>", escape(v)));
            let body = format!("<?xml version=\"1.0\"?><methodCall><methodName>{method}</methodName><params>{}</params></methodCall>", given.unwrap_or_default());
            let mut s = TcpStream::connect_timeout(&SocketAddr::from(([127, 0, 0, 1], PORT)), Duration::from_millis(600))?;
            s.set_read_timeout(Some(Duration::from_secs(3)))?;
            write!(s, "POST /RPC2 HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nUser-Agent: ssb-radio-host\r\nContent-Type: text/xml\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len())?;
            let (mut data, mut part) = (Vec::new(), [0; 4096]);
            // flrig may keep the connection open after the answer.
            while !String::from_utf8_lossy(&data).contains("</methodResponse>") {
                match s.read(&mut part)? {
                    0 => return Err(Error::other("flrig gave no answer")),
                    n => data.extend_from_slice(&part[..n]),
                }
                if data.len() > 1 << 20 {
                    return Err(Error::other("flrig gave an unknown answer"));
                }
            }
            Ok(String::from_utf8_lossy(&data).into_owned())
        };
        talk().map_err(|e| e.to_string()).and_then(|a| {
            if a.contains("<fault>") {
                let text = a.split_once("faultString").and_then(|r| value(r.1));
                return Err(text.unwrap_or("flrig reported a fault".into()));
            }
            Ok(value(&a).unwrap_or_default())
        })
    }

    fn number(&self, method: &str) -> Option<f64> {
        self.call(method, None).ok()?.trim().parse().ok()
    }

    pub fn status(&self) -> Value {
        let mut kept = self.status.lock().unwrap();
        if let Some((at, v)) = &*kept {
            if at.elapsed() < Duration::from_secs(2) {
                return v.clone();
            }
        }
        let host = format!("http://127.0.0.1:{PORT}/RPC2");
        let v = match self.call("rig.get_info", None) {
            Ok(info) => {
                let mut v = json!({"available": true, "host": host, "info": info});
                if let Some(hz) = self.number("rig.get_vfo") {
                    v["vfo_hz"] = json!(hz);
                }
                v
            }
            Err(e) => json!({"available": false, "host": host, "error": e}),
        };
        *kept = Some((Instant::now(), v.clone()));
        v
    }

    pub fn available(&self) -> bool {
        self.status()["available"] == true
    }

    pub fn set_vfo(&self, hz: f64) -> Result<(), String> {
        self.call("rig.set_vfo", Some(("double", hz.to_string())))?;
        *self.status.lock().unwrap() = None;
        Ok(())
    }
    pub fn mode(&self) -> Result<String, String> {
        self.call("rig.get_mode", None)
    }
    pub fn set_mode(&self, mode: &str) -> Result<(), String> {
        self.call("rig.set_mode", Some(("string", mode.into()))).map(drop)
    }
    pub fn set_ptt(&self, on: bool) -> Result<(), String> {
        self.call("rig.set_ptt", Some(("int", (on as u8).to_string()))).map(drop)
    }
    pub fn s_units(&self) -> Result<String, String> {
        self.call("rig.get_Sunits", None)
    }
    pub fn power(&self) -> Option<i64> {
        self.number("rig.get_power").map(|v| v.round_ties_even() as i64)
    }
    pub fn set_power(&self, percent: f64) -> Option<i64> {
        self.call("rig.set_power", Some(("double", percent.to_string()))).ok()?;
        self.power()
    }
    pub fn tuner(&self) -> Option<i64> {
        self.number("rig.get_tuner").map(|v| v as i64)
    }
    pub fn set_tuner(&self, on: bool) -> Option<i64> {
        self.call("rig.set_tuner", Some(("int", (on as u8).to_string()))).ok()?;
        self.tuner()
    }
    pub fn swr(&self) -> Option<f64> {
        self.number("rig.get_swr").map(hundredths)
    }

    /// Asks flrig to end and waits until it has released the serial port.
    pub fn quit(&self) -> bool {
        if !running() {
            return true;
        }
        let _ = self.call("rig.shutdown", None);
        let started = Instant::now();
        while started.elapsed() < Duration::from_secs(6) {
            if !running() {
                return true;
            }
            std::thread::sleep(Duration::from_millis(250));
        }
        let _ = Command::new("/usr/bin/pkill").args(["-x", "flrig"]).status();
        std::thread::sleep(Duration::from_millis(500));
        !running()
    }

    /// Starts flrig in the background if it is installed and not running.
    pub fn ensure(self: &Arc<Self>) {
        if self.available() || self.starting.swap(true, Ordering::SeqCst) {
            return;
        }
        let me = self.clone();
        std::thread::spawn(move || {
            let result = me.launch();
            if let Err(e) = &result {
                println!("[flrig] {e}");
            }
            *me.start_error.lock().unwrap() = result.err().unwrap_or_default();
            me.starting.store(false, Ordering::SeqCst);
        });
    }

    fn launch(&self) -> Result<(), String> {
        let mut wait = 12;
        let was_running = running();
        if !was_running {
            let program = installed().ok_or("flrig is not installed (looked in Applications and Applications/Media)")?;
            let mut command = Command::new(program);
            #[cfg(unix)]
            std::os::unix::process::CommandExt::process_group(&mut command, 0);
            let mut child = command.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().map_err(|e| e.to_string())?;
            // Collects it when it ends, so that running() does not see it any more.
            std::thread::spawn(move || child.wait());
            wait = 15;
        }
        let started = Instant::now();
        while started.elapsed() < Duration::from_secs(wait) {
            std::thread::sleep(Duration::from_millis(500));
            if self.available() {
                return Ok(());
            }
        }
        if was_running { Ok(()) } else { Err("flrig was started but its XML-RPC did not answer; enable XML-RPC in flrig settings".into()) }
    }
}

/// Whether there is a flrig that has not ended.
pub fn running() -> bool {
    if cfg!(windows) {
        return false;
    }
    let text = |c: &mut Command| c.stdin(Stdio::null()).output().map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    let ids: Vec<String> = text(Command::new("/usr/bin/pgrep").args(["-x", "flrig"])).split_whitespace().map(String::from).collect();
    !ids.is_empty() && text(Command::new("/bin/ps").args(["-o", "stat=", "-p", &ids.join(",")])).lines().any(|l| !l.trim().starts_with('Z'))
}

/// On the search path, or the newest one in the first Applications folder that has it.
fn installed() -> Option<PathBuf> {
    on_path("flrig").or_else(|| {
        let folders = [Some("/Applications/Media".into()), Some("/Applications".into()), settings::home().map(|h| h.join("Applications"))];
        folders.into_iter().flatten().find_map(|folder: PathBuf| {
            let files = std::fs::read_dir(folder).ok()?.flatten().map(|f| f.path());
            let name = |p: &PathBuf| p.file_name().unwrap_or_default().to_string_lossy().into_owned();
            let mut found: Vec<PathBuf> = files.filter(|p| name(p).starts_with("flrig") && name(p).ends_with(".app")).collect();
            found.sort_by_key(|p| name(p).split(|c: char| !c.is_ascii_digit()).filter_map(|n| n.parse::<u32>().ok()).collect::<Vec<_>>());
            found.into_iter().rev().map(|p| p.join("Contents/MacOS/flrig")).find(|p| p.is_file())
        })
    })
}

#[cfg(test)]
mod tests {
    use super::value;

    #[test]
    fn values_of_answers() {
        let answer = |v: &str| format!("<methodResponse><params><param>{v}</param></params></methodResponse>");
        assert_eq!(value(&answer("<value><i4>50</i4></value>")).as_deref(), Some("50"));
        assert_eq!(value(&answer("<value>S9 &amp; more</value>")).as_deref(), Some("S9 & more"));
        assert_eq!(value(&answer("<value></value>")).as_deref(), Some(""));
    }
}
