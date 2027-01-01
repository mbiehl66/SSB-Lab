"""Raw WAV recorder subscribed to the single live USB audio input."""
from __future__ import annotations
from pathlib import Path
from threading import Lock, Thread, Event
from queue import Empty
import time
import numpy as np
import soundfile as sf
from ssb.audio.pa_lifecycle import query_devices


class Recorder:
    _devices_cache = {'at': 0.0, 'list': None}

    def __init__(self):
        self._lock = Lock()
        self._thread = self._queue = self._sid = None
        self._owned = False
        self._running = Event()
        self._filename = self._started = self._sample_rate = None
        self._peak = 0.0
        self._status = ''

    @staticmethod
    def devices(force=False):
        now = time.monotonic()
        cache = Recorder._devices_cache
        if not force and cache['list'] is not None and now-cache['at'] < 20:
            return cache['list']
        result = [{'id': i, 'name': str(d['name']), 'inputs': d['max_input_channels'],
                   'rate': int(round(d['default_samplerate']))}
                  for i, d in enumerate(query_devices()) if d['max_input_channels'] > 0]
        Recorder._devices_cache = {'at': now, 'list': result}
        return result

    def start(self, device_id: int, dest: Path):
        from ssb.audio.feed import AUDIO
        with self._lock:
            if self._sid is not None or (self._thread and self._thread.is_alive()):
                raise RuntimeError('Recording is already active or being finalized')
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Open the WAV before starting capture so a write error cannot leave
            # an abandoned subscription or an unfinished WAV without a writer.
            f = sf.SoundFile(str(dest), mode='w', samplerate=48000, channels=1, subtype='PCM_16')
            try:
                self._sid, self._queue, self._owned = AUDIO.start_recording(device_id)
            except BaseException:
                f.close()
                raise
            self._filename, self._started, self._sample_rate = dest, time.monotonic(), 48000
            self._peak = 0.0
            self._status = ''
            self._running.set()
            self._thread = Thread(target=self._writer, args=(f, self._queue), daemon=True)
            try:
                self._thread.start()
            except BaseException:
                self._running.clear()
                f.close()
                AUDIO.finish_recording(self._sid, self._owned)
                self._sid = None
                raise
            return str(dest)

    def _writer(self, f, q):
        try:
            with f:
                while not q.ended or not q.empty():
                    try: payload = q.get(timeout=.1)
                    except Empty:
                        from ssb.audio.feed import AUDIO
                        if not AUDIO.running:
                            self._status = 'USB audio stream stalled; recording is incomplete'
                            break
                        continue
                    x = np.frombuffer(payload, dtype=np.float32)
                    self._peak = max(self._peak, float(np.max(np.abs(x))) if x.size else 0)
                    f.write(x)
        except Exception as e:
            self._status = 'Recording write error: '+str(e)
        finally:
            self._running.clear()

    def stop(self):
        from ssb.audio.feed import AUDIO
        with self._lock:
            if self._sid is None:
                raise RuntimeError('Not recording')
            # Unsubscribe first: no more samples, then finalize the WAV. Native
            # USB close, if required at all, happens only AFTER writer exit.
            AUDIO.unsubscribe(self._sid)
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                raise RuntimeError('Recording writer has not finalized; retry Stop')
            result = {'file': str(self._filename), 'status': self._status,
                      'dropped_frames': self._queue.dropped_frames}
            sid, owned = self._sid, self._owned
            self._sid = None
            AUDIO.finish_recording(sid, owned)
            return result

    def status(self):
        active = self._sid is not None
        return {'active': active, 'elapsed': round(time.monotonic()-self._started,1) if active and self._started else 0,
                'peak': round(self._peak,3), 'clipping': self._peak>=.98,
                'dropped_frames': self._queue.dropped_frames if self._queue is not None else 0,
                'warning': self._status, 'rate': self._sample_rate}
