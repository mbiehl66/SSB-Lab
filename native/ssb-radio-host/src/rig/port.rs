//! The serial port of the radio: 115200 baud, 8 data bits, no flow control.

use std::io::{Error, ErrorKind, Result};
use std::time::Duration;

#[cfg(unix)]
pub struct Port {
    fd: std::os::fd::OwnedFd,
    silent: u32,
}

#[cfg(unix)]
impl Port {
    pub fn open(path: &str) -> Result<Port> {
        use std::os::fd::{AsRawFd, FromRawFd, OwnedFd};
        let name = std::ffi::CString::new(path).map_err(Error::other)?;
        // SAFETY: plain system calls on a descriptor that is owned here.
        unsafe {
            let fd = libc::open(name.as_ptr(), libc::O_RDWR | libc::O_NOCTTY | libc::O_NONBLOCK | libc::O_CLOEXEC);
            if fd < 0 {
                return Err(Error::last_os_error());
            }
            let fd = OwnedFd::from_raw_fd(fd);
            if fd.as_raw_fd() >= libc::FD_SETSIZE as i32 {
                return Err(Error::other("too many open files"));
            }
            let mut t: libc::termios = std::mem::zeroed();
            if libc::tcgetattr(fd.as_raw_fd(), &mut t) != 0 {
                return Err(Error::last_os_error());
            }
            t.c_iflag = 0;
            t.c_oflag = 0;
            t.c_cflag = libc::CS8 | libc::CREAD | libc::CLOCAL;
            t.c_lflag = 0;
            libc::cfsetispeed(&mut t, libc::B115200);
            libc::cfsetospeed(&mut t, libc::B115200);
            t.c_cc[libc::VMIN] = 0;
            t.c_cc[libc::VTIME] = 0;
            if libc::tcsetattr(fd.as_raw_fd(), libc::TCSANOW, &t) != 0 {
                return Err(Error::last_os_error());
            }
            libc::tcflush(fd.as_raw_fd(), libc::TCIOFLUSH);
            Ok(Port { fd, silent: 0 })
        }
    }

    /// What arrives within `wait`; empty if nothing does. An error means that the
    /// port has gone.
    pub fn read(&mut self, wait: Duration) -> Result<Vec<u8>> {
        use std::os::fd::AsRawFd;
        let fd = self.fd.as_raw_fd();
        let mut part = [0u8; 8192];
        // SAFETY: the descriptor is open and below FD_SETSIZE; the buffer outlives the call.
        // `select`, because `poll` does not support serial ports on macOS.
        let n = unsafe {
            let mut set: libc::fd_set = std::mem::zeroed();
            libc::FD_SET(fd, &mut set);
            let mut time = libc::timeval { tv_sec: wait.as_secs() as _, tv_usec: wait.subsec_micros() as _ };
            match libc::select(fd + 1, &mut set, std::ptr::null_mut(), std::ptr::null_mut(), &mut time) {
                0 => return Ok(Vec::new()),
                n if n < 0 => -1,
                _ => libc::read(fd, part.as_mut_ptr().cast(), part.len()),
            }
        };
        if n < 0 {
            let e = Error::last_os_error();
            return if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::Interrupted) { Ok(Vec::new()) } else { Err(e) };
        }
        // An unplugged adapter is "ready" all the time and gives nothing.
        self.silent = if n == 0 { self.silent + 1 } else { 0 };
        if self.silent > 20 {
            return Err(ErrorKind::BrokenPipe.into());
        }
        if n == 0 {
            std::thread::sleep(Duration::from_millis(2));
        }
        Ok(part[..n as usize].to_vec())
    }

    pub fn write(&mut self, mut data: &[u8]) -> Result<()> {
        use std::os::fd::AsRawFd;
        for _ in 0..250 {
            // SAFETY: the descriptor is open and the data outlives the call.
            let n = unsafe { libc::write(self.fd.as_raw_fd(), data.as_ptr().cast(), data.len()) };
            if n < 0 {
                let e = Error::last_os_error();
                if !matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::Interrupted) {
                    return Err(e);
                }
            } else {
                data = &data[n as usize..];
            }
            if data.is_empty() {
                return Ok(());
            }
            std::thread::sleep(Duration::from_millis(2));
        }
        Err(ErrorKind::TimedOut.into())
    }
}

#[cfg(windows)]
pub struct Port(Box<dyn serialport::SerialPort>);

#[cfg(windows)]
impl Port {
    pub fn open(path: &str) -> Result<Port> {
        let mut port = serialport::new(path, 115_200).dtr_on_open(false).timeout(Duration::from_millis(50)).open()?;
        // These lines can key the transmitter, depending on the radio's settings.
        port.write_request_to_send(false)?;
        Ok(Port(port))
    }

    pub fn read(&mut self, wait: Duration) -> Result<Vec<u8>> {
        self.0.set_timeout(wait.clamp(Duration::from_millis(1), Duration::from_millis(50)))?;
        let waiting = (self.0.bytes_to_read()? as usize).clamp(1, 8192);
        let mut part = vec![0; waiting];
        match std::io::Read::read(&mut self.0, &mut part) {
            Ok(n) => {
                part.truncate(n);
                Ok(part)
            }
            Err(e) if matches!(e.kind(), ErrorKind::TimedOut | ErrorKind::WouldBlock | ErrorKind::Interrupted) => Ok(Vec::new()),
            Err(e) => Err(e),
        }
    }

    pub fn write(&mut self, data: &[u8]) -> Result<()> {
        self.0.set_timeout(Duration::from_millis(500))?;
        std::io::Write::write_all(&mut self.0, data)
    }
}

/// Where an IC-7300 can be, in the order in which the ports are tried.
pub fn candidates() -> Vec<String> {
    if let Ok(chosen) = std::env::var("SSB_LAB_CIV_PORT") {
        if !chosen.is_empty() {
            return vec![chosen];
        }
    }
    let list = |folder: &str, fits: &dyn Fn(&str) -> bool| -> Vec<String> {
        let names = std::fs::read_dir(folder).into_iter().flatten().flatten();
        let mut names: Vec<String> = names.filter_map(|f| f.file_name().into_string().ok()).filter(|n| fits(n)).collect();
        names.sort();
        names.into_iter().map(|n| format!("{folder}/{n}")).collect()
    };
    if cfg!(target_os = "macos") {
        let mut ports = list("/dev", &|n| n.starts_with("cu.usbserial-"));
        ports.extend(list("/dev", &|n| n.starts_with("tty.usbserial-")));
        ports
    } else if cfg!(target_os = "linux") {
        // The radio's own name is part of these. Other ports are not tried.
        list("/dev/serial/by-id", &|n| n.contains("IC-7300"))
    } else {
        // Windows shows no names, so the port has to be named (above).
        Vec::new()
    }
}
