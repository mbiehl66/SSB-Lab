"""HTTP transport: one handler, no feature knowledge.

Packages register their URLs and static assets with the router; this module
only applies the same-origin rule, serves registered assets and maps
exceptions to HTTP responses.
"""
from __future__ import annotations

import json
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from ssb.support.router import ROUTER


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    # Reuse a single TCP connection for successive 20/30/40 ms packets instead
    # of creating 33-50 Python request threads/connections every second.
    protocol_version = 'HTTP/1.1'
    server_version = 'SSBSpeechLab/4.2.4'

    def setup(self):
        super().setup()
        # Avoid delayed-ACK/Nagle stalls on small neural frame responses.
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def log_message(self, fmt, *args):
        # The successful neural stream can produce 50 requests/second.
        # Keep the Terminal readable; preserve HTTP failures for diagnostics.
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

    def _check_origin(self):
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',
                                     f'http://localhost:{self.server.server_port}'):
            raise PermissionError('This local app rejects cross-site requests')

    # -- dispatch -----------------------------------------------------------
    def _dispatch(self, table):
        u = urlparse(self.path)
        try:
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
