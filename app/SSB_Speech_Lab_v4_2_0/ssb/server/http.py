"""HTTP transport: one handler, no feature knowledge.

Packages register their URLs and static assets with the router; this module
only applies the access rules (loopback, LAN key, origin), serves registered
assets and maps exceptions to HTTP responses.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import ssl
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ssb import config
from ssb.server import lan
from ssb.support.router import ROUTER


_LOGGING = True


def set_logging(enabled):
    global _LOGGING
    _LOGGING = bool(enabled)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    tls_context = None

    def handle_error(self, request, client_address):
        # Browsers drop open connections when a page closes; that is not a fault.
        if not _LOGGING or isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)

    def get_request(self):
        """Accept TLS or plain HTTP on one port.

        A browser given a bare IP starts with ``http://``. Closing that
        connection makes the page look unreachable for a long time, so detect
        a TLS record (first byte 0x16) and wrap only those connections.
        """
        sock, addr = self.socket.accept()
        if self.tls_context is None:
            return sock, addr
        sock.settimeout(5.0)
        try:
            first = sock.recv(1, socket.MSG_PEEK)
            if first == b'\x16':
                sock = self.tls_context.wrap_socket(sock, server_side=True)
            sock.settimeout(None)
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise
        return sock, addr


class Handler(BaseHTTPRequestHandler):
    # Reuse a single TCP connection for successive 20/30/40 ms packets instead
    # of creating 33-50 Python request threads/connections every second.
    protocol_version = 'HTTP/1.1'
    server_version = 'SSBSpeechLab/' + config.APP_VERSION

    def setup(self):
        super().setup()
        # Avoid delayed-ACK/Nagle stalls on small neural frame responses.
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def log_message(self, fmt, *args):
        # The successful neural stream can produce 50 requests/second.
        # Keep the Terminal readable; preserve HTTP failures for diagnostics.
        if not _LOGGING:
            return
        if (self.path.startswith('/api/neural/frame') or self.path.startswith('/api/vad/frame')) and len(args) > 1 and str(args[1]) == '200':
            return
        sys.stderr.write('[SSB] ' + fmt % args + '\n')

    # -- response helpers ---------------------------------------------------
    def _respond_json(self, data, status=200):
        body = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, data: bytes, content_type: str):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _send_audio(self, p):
        """Range-capable WAV serving for the recording and processed tracks."""
        length = p.stat().st_size
        rng = self.headers.get('Range')
        start, end = 0, length - 1
        if rng:
            if not rng.startswith('bytes=') or ',' in rng:
                self.send_error(416); return
            spec = rng[6:]
            a, b = spec.split('-', 1)
            if not a:
                n = int(b); start = max(0, length - n)
            else:
                start = int(a)
                if b: end = min(length - 1, int(b))
            if start >= length or end < start:
                self.send_error(416); return
        size = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header('Content-Type', 'audio/wav')
        self.send_header('Accept-Ranges', 'bytes')
        if rng: self.send_header('Content-Range', f'bytes {start}-{end}/{length}')
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        with p.open('rb') as f:
            f.seek(start)
            while size:
                buf = f.read(min(size, 64 * 1024))
                if not buf: break
                try:
                    self.wfile.write(buf)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    # Browsers abort range transfers when the listener changes tracks.
                    return
                size -= len(buf)

    # -- request helpers ----------------------------------------------------
    def _read_json(self):
        size = int(self.headers.get('Content-Length', '0'))
        if size > 1_000_000 or size < 0:
            raise ValueError('Invalid request size')
        raw = self.rfile.read(size) if size else b''
        if not raw:
            return {}
        return json.loads(raw.decode('utf-8'))

    def _read_body(self):
        size = int(self.headers.get('Content-Length', '0'))
        if size < 0 or size > 8_000_000:
            raise ValueError('Invalid request size')
        return self.rfile.read(size)

    def _request_host(self):
        host = (self.headers.get('Host') or '').strip()
        if host.startswith('['):
            host = host[1:host.find(']')] if ']' in host else host
        else:
            host = host.rsplit(':', 1)[0]
        return host.lower()

    def _peer_is_loopback(self):
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def _is_local(self):
        # The client chooses the Host header, so it cannot prove locality: a LAN
        # device could send "Host: localhost". Require a loopback connection too.
        # Keep the Host check; it stops DNS-rebinding pages in the local browser.
        return self._peer_is_loopback() and self._request_host() in ('127.0.0.1', 'localhost', '::1', '')

    def _key_ok(self, u):
        key = lan.access_key()
        if not key:
            return True
        if parse_qs(u.query).get('key', [''])[0] == key:
            return True
        for part in (self.headers.get('Cookie') or '').split(';'):
            name, _, value = part.strip().partition('=')
            if name == 'ssbkey' and value == key:
                return True
        return False

    def _allow_api(self, u):
        if self._is_local() or self._key_ok(u):
            return
        raise PermissionError('Remote access requires the key link printed by the app')

    def _send_key_page(self):
        body = ('<!doctype html><meta charset="utf-8"><title>SSB Speech Lab</title>'
                '<body style="font:16px system-ui;background:#101a27;color:#dfeaf2;padding:40px">'
                '<h1>SSB Speech Lab</h1><p>Open the link printed in the app window, including its '
                '<code>?key=</code> part, to use this instance from another device.</p>').encode('utf-8')
        self.send_response(403)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _send_html_with_cookie(self, data: bytes):
        cookie = f'ssbkey={lan.access_key()}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000'
        if isinstance(self.connection, ssl.SSLSocket):
            cookie += '; Secure'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(data)

    def _check_origin(self):
        origin = self.headers.get('Origin')
        if not origin:
            return
        o = urlparse(origin)
        if o.netloc and o.netloc == (self.headers.get('Host') or '') and o.scheme in ('http', 'https'):
            return
        raise PermissionError('This app rejects cross-site requests')

    # -- dispatch -----------------------------------------------------------
    def _dispatch(self, table):
        u = urlparse(self.path)
        try:
            if u.path.startswith('/api/'):
                self._allow_api(u)
            handler = table.get(u.path)
            if handler is not None:
                handler(self, u)
                return
            if table is ROUTER.gets:
                asset = ROUTER.assets.get(u.path)
                if asset is not None:
                    path, content_type = asset
                    return self._send_text(path.read_bytes(), content_type)
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Client stopped audio playback before response headers/body completed.
            return
        except PermissionError as e:
            self._respond_json({'error': str(e)}, 403)
        except Exception as e:
            self._respond_json({'error': str(e)}, 400)

    def do_GET(self):
        self._dispatch(ROUTER.gets)

    def do_POST(self):
        try:
            self._check_origin()
        except PermissionError as e:
            return self._respond_json({'error': str(e)}, 403)
        self._dispatch(ROUTER.posts)
