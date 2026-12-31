"""Processed-audio broadcast from the local browser to remote listeners."""
from __future__ import annotations

import threading
from collections import deque
from urllib.parse import parse_qs

from ssb import config
from ssb.interface.bridge import BRIDGE
from ssb.support.router import ROUTER


class MonitorStream:
    WINDOW_S = 15.0

    def __init__(self):
        self.cond = threading.Condition()
        self.rate = 48000
        self.total = 0
        self.ring = deque()
        self.listeners = 0

    def feed(self, pcm: bytes, rate: int):
        with self.cond:
            rate = int(rate or 0)
            if rate and rate != self.rate:
                self.rate = rate
                self.ring.clear()
                self.total = 0
            self.ring.append((self.total, pcm))
            self.total += len(pcm) // 2
            limit = int(self.rate * self.WINDOW_S)
            while self.ring and self.ring[0][0] + len(self.ring[0][1]) // 2 < self.total - limit:
                self.ring.popleft()
            self.cond.notify_all()

    def read(self, pos: int, timeout: float = 1.0):
        with self.cond:
            if self.total <= pos:
                self.cond.wait(timeout)
            if self.total <= pos:
                return pos, b''
            oldest = self.ring[0][0] if self.ring else self.total
            if pos < oldest:
                pos = max(oldest, self.total - self.rate // 2)
            parts = []
            for start, data in self.ring:
                end = start + len(data) // 2
                if end <= pos:
                    continue
                skip = max(0, pos - start) * 2
                parts.append(data[skip:])
                pos = end
            return pos, b''.join(parts)

    def status(self):
        with self.cond:
            return {'rate': self.rate, 'samples': self.total, 'listeners': self.listeners,
                    'seconds': round(self.total / self.rate, 2) if self.rate else 0.0}


MONITOR = MonitorStream()


@ROUTER.get('/api/monitor/status')
def monitor_status(self, u):
    return self._respond_json({'lan': config.LAN_ENABLED, 'tls': config.TLS_ENABLED, **MONITOR.status()})


@ROUTER.get('/api/monitor/stream')
def monitor_stream(self, u):
    """Chunked (connection-close) int16 PCM stream of the local monitor mix."""
    if not config.LAN_ENABLED:
        raise PermissionError('Network audio needs the app started with SSB_LAB_LAN=1')
    try:
        pos = max(0, int(parse_qs(u.query).get('from', ['0'])[0]))
    except ValueError:
        pos = 0
    with MONITOR.cond:
        MONITOR.listeners += 1
        if pos <= 0 or pos < MONITOR.total - MONITOR.rate * 10:
            pos = MONITOR.total
        rate = MONITOR.rate
    BRIDGE.wake()  # the host page sends audio only while someone listens
    try:
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Sample-Rate', str(rate))
        self.send_header('X-Stream-Position', str(pos))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        while True:
            pos, data = MONITOR.read(pos)
            if data:
                self.wfile.write(data)
                self.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
        return
    finally:
        with MONITOR.cond:
            MONITOR.listeners -= 1
            MONITOR.cond.notify_all()


@ROUTER.post('/api/monitor/feed')
def monitor_feed(self, u):
    if not self._is_local():
        raise PermissionError('Only the local browser can publish monitor audio')
    rate = int(parse_qs(u.query).get('rate', ['48000'])[0] or 48000)
    raw = self._read_body()
    if len(raw) % 2:
        raise ValueError('PCM feed must be 16-bit little-endian samples')
    MONITOR.feed(raw, rate)
    return self._respond_json({'fed': len(raw) // 2})
