"""Shared sounddevice capture for the browser worklet graph.

Capture runs in Python rather than in the browser, so microphone permissions,
stale device IDs and autoplay suspension are out of the picture.
"""
from __future__ import annotations

import queue
from threading import Lock, RLock

import numpy as np

from ssb.audio.recorder import Recorder


class AudioFeed:
    """One sounddevice capture, shared by every page that asks for live audio."""

    BLOCK = 1024

    def __init__(self):
        self.lock = RLock()
        self.start_lock = Lock()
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
                    'dropped': self.dropped, 'clients': len(self.subscribers),
                    'capture_latency_ms': round(float(self.stream.latency)*1000, 1)
                        if self.stream is not None else None,
                    'max_subscriber_queue_ms': round(1000*6*self.BLOCK/self.rate, 1)}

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
        with self.start_lock:
            devices = self.devices()
            if not devices:
                raise RuntimeError('No audio input devices are available on this computer')
            resolved = self._resolve_device(sd, devices, device, name)
            with self.lock:
                if self.stream is not None and self.device == resolved:
                    return self.state()
                self._close_stream()
            try:
                return self._open_stream(sd, resolved)
            except Exception as exc:
                text = str(exc)
                if not any(code in text for code in ('-9986', '-10851')):
                    raise
                # PortAudio enumerates devices once per process. After a USB
                # re-enumeration its cached ids can point at a dead endpoint
                # while a fresh process opens the same device fine. Rebuild the
                # cache and resolve the requested name again, but never while
                # the recorder or voice PTT owns a PortAudio stream.
                if self._other_streams_active():
                    raise
                try:
                    sd._terminate()
                    sd._initialize()
                except Exception:
                    raise exc
                devices = self.devices()
                if not devices:
                    raise
                resolved = self._resolve_device(sd, devices, device, name)
                with self.lock:
                    self._close_stream()
                return self._open_stream(sd, resolved)

    def _resolve_device(self, sd, devices, device, name):
        ids = [d['id'] for d in devices]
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
        return device

    def _open_stream(self, sd, device):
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
                # Never retain old speech when this subscriber falls behind.
                self._enqueue_fresh(q, payload, int(block.size))

        stream = None
        try:
            stream = sd.InputStream(device=device, channels=1, samplerate=48000,
                                    blocksize=self.BLOCK, dtype='float32',
                                    latency='low', callback=callback)
            stream.start()
        except Exception:
            if stream is not None:
                try:
                    stream.stop()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception:
                    pass
            raise
        with self.lock:
            self.stream = stream
            self.device = int(device)
            self.name = str(info['name'])
            self.rate = 48000
            self.peak = 0.0
            self.rms = 0.0
            self.dropped = 0
        return self.state()

    def _enqueue_fresh(self, q, payload, samples):
        """Never accumulate obsolete audio or block the capture callback."""
        try:
            q.put_nowait(payload)
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            else:
                self.dropped += samples
            try:
                q.put_nowait(payload)
            except queue.Full:
                self.dropped += samples

    @staticmethod
    def _other_streams_active():
        try:
            from ssb.audio.sources import RECORDER
            if RECORDER.status().get('active'):
                return True
        except Exception:
            pass
        try:
            from ssb.audio.voice import VOICE
            status = VOICE.status()
            if status.get('ptt') or status.get('vox'):
                return True
        except Exception:
            pass
        return False

    def reset(self):
        """Drop the capture and rebuild PortAudio's device map.

        Called by Rescan so stale device ids and a device held by a failed
        stream are released. The previous input is restarted when it was
        running and no recorder or voice stream owns PortAudio.
        """
        import sounddevice as sd
        with self.start_lock:
            device, name = self.device, self.name
            was_running = self.stream is not None
            with self.lock:
                self._close_stream()
            if not self._other_streams_active():
                try:
                    sd._terminate()
                    sd._initialize()
                except Exception:
                    pass
            Recorder._devices_cache = {'at': 0.0, 'list': None}
        if was_running and device is not None:
            self.start(device, name or None)
        return self.state()

    def stop(self):
        with self.lock:
            self._close_stream()
        return self.state()

    def subscribe(self):
        q = queue.Queue(maxsize=6)           # <=128 ms of pending live PCM
        with self.lock:
            self.next_id += 1
            self.subscribers[self.next_id] = q
            return self.next_id, q

    def unsubscribe(self, sid):
        with self.lock:
            self.subscribers.pop(sid, None)


AUDIO = AudioFeed()
