"""Shared sounddevice capture for the browser worklet graph.

Capture runs in Python rather than in the browser, so microphone permissions,
stale device IDs and autoplay suspension are out of the picture.
"""
from __future__ import annotations

import queue
from threading import RLock

import numpy as np

from ssb.audio.recorder import Recorder


class AudioFeed:
    """One sounddevice capture, shared by every page that asks for live audio."""

    BLOCK = 1024

    def __init__(self):
        self.lock = RLock()
        self.stream = None
        self.device = None
        self.rate = 48000
        self.name = ''
        self.peak = 0.0
        self.rms = 0.0
        self.dropped = 0
        self.subscribers = {}
        self.next_id = 0

    @property
    def running(self):
        return self.stream is not None

    def state(self):
        with self.lock:
            return {'running': self.stream is not None, 'device': self.device,
                    'name': self.name, 'rate': self.rate,
                    'peak': round(self.peak, 4), 'rms': round(self.rms, 5),
                    'dropped': self.dropped, 'clients': len(self.subscribers)}

    def devices(self):
        return Recorder.devices(force=True)

    def _close_stream(self):
        stream, self.stream = self.stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def start(self, device=None, name=None):
        import sounddevice as sd
        devices = self.devices()
        ids = [d['id'] for d in devices]
        if not ids:
            raise RuntimeError('No audio input devices are available on this computer')
        device = None if device in (None, '') else int(device)
        # Device IDs change when USB devices are reconnected. Resolve a
        # remembered name first, then fall back to the old ID only if its name
        # still matches the radio.
        by_name = next((d['id'] for d in devices if name and d['name'] == name), None)
        if by_name in ids:
            device = by_name
        elif name:
            device = None
        if device not in ids:
            radio = next((d['id'] for d in devices if 'USB Audio CODEC' in d['name']), None)
            if radio in ids:
                device = radio
            else:
                try:
                    device = int(sd.default.device[0])
                except Exception:
                    device = ids[0]
                if device not in ids:
                    device = ids[0]
        with self.lock:
            if self.stream is not None and self.device == device:
                return self.state()
            self._close_stream()
        # Device I/O happens outside the lock: a slow or busy device must never
        # block /api/audio/status or the streaming readers.
        info = sd.query_devices(device, 'input')

        def callback(indata, frames, time_info, status):
            block = np.ascontiguousarray(indata[:, 0] if indata.ndim > 1 else indata,
                                         dtype=np.float32)
            level = float(np.max(np.abs(block))) if block.size else 0.0
            self.peak = max(self.peak * 0.9, level)
            self.rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
            payload = block.tobytes()
            with self.lock:
                queues = list(self.subscribers.values())
            for q in queues:
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    self.dropped += int(block.size)

        stream = sd.InputStream(device=device, channels=1, samplerate=48000,
                                blocksize=self.BLOCK, dtype='float32', callback=callback)
        stream.start()
        with self.lock:
            self.stream = stream
            self.device = int(device)
            self.name = str(info['name'])
            self.rate = 48000
            self.peak = 0.0
            self.rms = 0.0
            self.dropped = 0
        return self.state()

    def stop(self):
        with self.lock:
            self._close_stream()
        return self.state()

    def subscribe(self):
        q = queue.Queue(maxsize=48)          # ~1 s of 21 ms blocks
        with self.lock:
            self.next_id += 1
            self.subscribers[self.next_id] = q
            return self.next_id, q

    def unsubscribe(self, sid):
        with self.lock:
            self.subscribers.pop(sid, None)


AUDIO = AudioFeed()
