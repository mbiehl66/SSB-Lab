//! Connections, with or without encryption, and the small part of HTTP that is needed.

use rustls::pki_types::pem::PemObject;
use rustls::pki_types::{CertificateDer, PrivateKeyDer};
use rustls::{ServerConfig, ServerConnection, StreamOwned};
use std::io::{Error, ErrorKind, Read, Result, Write};
use std::net::{IpAddr, TcpStream};
use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

pub enum Conn {
    Plain(TcpStream),
    Tls(Box<StreamOwned<ServerConnection, TcpStream>>),
}

impl Conn {
    /// Browsers start with `http` or `https` on the same port: the first byte tells which.
    pub fn accept(stream: TcpStream, tls: Option<&Arc<ServerConfig>>) -> Result<Conn> {
        stream.set_nodelay(true)?;
        stream.set_read_timeout(Some(Duration::from_secs(10)))?;
        stream.set_write_timeout(Some(Duration::from_secs(5)))?;
        let mut first = [0];
        match tls {
            Some(tls) if stream.peek(&mut first)? == 1 && first[0] == 0x16 => {
                let connection = ServerConnection::new(tls.clone()).map_err(Error::other)?;
                Ok(Conn::Tls(Box::new(StreamOwned::new(connection, stream))))
            }
            _ => Ok(Conn::Plain(stream)),
        }
    }
    /// Ends the connection so that the last answer arrives completely. Closing a
    /// connection with unread data would discard what is still on its way.
    pub fn finish(&mut self) {
        if let Conn::Tls(s) = self {
            s.conn.send_close_notify();
            let _ = s.flush();
        }
        let tcp = self.tcp();
        let _ = tcp.shutdown(std::net::Shutdown::Write);
        let _ = tcp.set_read_timeout(Some(Duration::from_secs(1)));
        let (mut rest, mut part) = (tcp, [0; 4096]);
        while matches!(rest.read(&mut part), Ok(n) if n > 0) {}
    }
    pub fn tcp(&self) -> &TcpStream {
        match self {
            Conn::Plain(s) => s,
            Conn::Tls(s) => s.get_ref(),
        }
    }
}

impl Read for Conn {
    fn read(&mut self, buffer: &mut [u8]) -> Result<usize> {
        match self {
            Conn::Plain(s) => s.read(buffer),
            Conn::Tls(s) => s.read(buffer),
        }
    }
}

impl Write for Conn {
    fn write(&mut self, data: &[u8]) -> Result<usize> {
        match self {
            Conn::Plain(s) => s.write(data),
            Conn::Tls(s) => s.write(data),
        }
    }
    fn flush(&mut self) -> Result<()> {
        match self {
            Conn::Plain(s) => s.flush(),
            Conn::Tls(s) => s.flush(),
        }
    }
}

/// The certificate of the application, so that a browser that trusts it needs no
/// second approval. It is made here if the application has not made it yet.
pub fn certificate(folder: &Path, address: Option<IpAddr>) -> std::result::Result<Arc<ServerConfig>, String> {
    let (cert, key) = (folder.join("tls-cert.pem"), folder.join("tls-key.pem"));
    if !(cert.is_file() && key.is_file()) {
        let mut names = vec!["localhost".to_string(), "127.0.0.1".into()];
        names.extend(address.map(|a| a.to_string()));
        let made = rcgen::generate_simple_self_signed(names).map_err(|e| e.to_string())?;
        crate::settings::write_private(&key, &made.signing_key.serialize_pem())?;
        std::fs::write(&cert, made.cert.pem()).map_err(|e| format!("{}: {e}", cert.display()))?;
    }
    let chain: std::result::Result<Vec<_>, _> =
        CertificateDer::pem_file_iter(&cert).map_err(|e| e.to_string())?.collect();
    let key = PrivateKeyDer::from_pem_file(&key).map_err(|e| e.to_string())?;
    // The other cryptography library needs CMake to build; this one is enough on a local network.
    #[allow(deprecated)]
    let provider = rustls::crypto::ring::default_provider();
    ServerConfig::builder_with_provider(Arc::new(provider))
        .with_safe_default_protocol_versions()
        .map_err(|e| e.to_string())?
        .with_no_client_auth()
        .with_single_cert(chain.map_err(|e| e.to_string())?, key)
        .map(Arc::new)
        .map_err(|e| e.to_string())
}

/// The first line and the headers of a request or an answer.
#[derive(Clone)]
pub struct Head {
    pub first: String,
    pub headers: Vec<(String, String)>,
}

impl Head {
    pub fn get(&self, name: &str) -> &str {
        self.headers.iter().find(|h| h.0.eq_ignore_ascii_case(name)).map_or("", |h| &h.1)
    }
    pub fn remove(&mut self, name: &str) {
        self.headers.retain(|h| !h.0.eq_ignore_ascii_case(name));
    }
    pub fn set(&mut self, name: &str, value: impl ToString) {
        self.remove(name);
        self.headers.push((name.into(), value.to_string()));
    }
    pub fn length(&self) -> Result<u64> {
        match self.get("content-length") {
            "" => Ok(0),
            v => v.parse().map_err(|_| ErrorKind::InvalidData.into()),
        }
    }
    pub fn bytes(&self) -> Vec<u8> {
        let mut text = format!("{}\r\n", self.first);
        for (name, value) in &self.headers {
            text += &format!("{name}: {value}\r\n");
        }
        text += "\r\n";
        text.into_bytes()
    }
}

/// A connection whose data is read in parts.
pub struct Buffered<S> {
    pub stream: S,
    pub held: Vec<u8>,
}

impl<S: Read> Buffered<S> {
    pub fn new(stream: S) -> Self {
        Buffered { stream, held: Vec::new() }
    }

    /// Adds what has arrived; zero at the end of the connection.
    pub fn fill(&mut self) -> Result<usize> {
        let mut part = [0; 16384];
        loop {
            match self.stream.read(&mut part) {
                Err(e) if e.kind() == ErrorKind::Interrupted => continue,
                // Browsers may close an encrypted connection without announcing it.
                Err(e) if e.kind() == ErrorKind::UnexpectedEof => return Ok(0),
                Err(e) => return Err(e),
                Ok(n) => {
                    self.held.extend_from_slice(&part[..n]);
                    return Ok(n);
                }
            }
        }
    }

    /// None when the other side closed the connection.
    pub fn head(&mut self) -> Result<Option<Head>> {
        let end = loop {
            if let Some(end) = self.held.windows(4).position(|w| w == b"\r\n\r\n") {
                break end;
            }
            if self.held.len() > 32768 {
                return Err(ErrorKind::InvalidData.into());
            }
            if self.fill()? == 0 {
                return Ok(None);
            }
        };
        let text = String::from_utf8_lossy(&self.held[..end]).into_owned();
        self.held.drain(..end + 4);
        let mut lines = text.split("\r\n");
        let first = lines.next().unwrap_or("").to_string();
        let headers = lines.filter_map(|l| l.split_once(':')).map(|(n, v)| (n.trim().into(), v.trim().into()));
        Ok(Some(Head { first, headers: headers.collect() }))
    }

    /// Passes on `length` bytes, or everything until the end.
    pub fn copy(&mut self, length: Option<u64>, to: &mut impl Write) -> Result<()> {
        let mut left = length;
        loop {
            let n = left.map_or(self.held.len(), |left| left.min(self.held.len() as u64) as usize);
            if n > 0 {
                to.write_all(&self.held[..n])?;
                to.flush()?;
                self.held.drain(..n);
                left = left.map(|l| l - n as u64);
            }
            if left == Some(0) {
                return Ok(());
            }
            if self.fill()? == 0 {
                return if left.is_none() { Ok(()) } else { Err(ErrorKind::UnexpectedEof.into()) };
            }
        }
    }

    pub fn body(&mut self, length: u64, limit: u64) -> Result<Vec<u8>> {
        if length > limit {
            return Err(ErrorKind::InvalidData.into());
        }
        let mut body = Vec::new();
        self.copy(Some(length), &mut body)?;
        Ok(body)
    }
}
