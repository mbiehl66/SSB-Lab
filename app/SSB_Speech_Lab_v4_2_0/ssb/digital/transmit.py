"""CW transmission stream, PTT and watchdog management."""
from __future__ import annotations
import threading
import time
import numpy as np
from ssb.support.tools import ensure_tool
from .cw_encoder import cw_encode
from .modes import MODE_LABELS

class Transmitter:
    """CW transmit with flrig PTT and hard/idle watchdogs."""

    HARD_LIMIT_S = 120.0
    IDLE_LIMIT_S = 5.0

    def __init__(self, ptt):
        self.ptt = ptt
        self.lock = threading.Lock()
        self.active = False
        self.started = 0.0
        self.last_write = 0.0
        self.text = ''
        self.mode = 'cw'
        self.error = ''
        self._abort = threading.Event()
        self._thread = None
        self._stream = None

    def status(self):
        with self.lock:
            return {'active': self.active, 'mode': self.mode, 'text': self.text,
                    'elapsed': (time.monotonic() - self.started) if self.active else 0.0,
                    'hard_limit_s': self.HARD_LIMIT_S, 'idle_limit_s': self.IDLE_LIMIT_S,
                    'error': self.error}

    def send(self, text, mode='cw', wpm=20, tone_hz=700, device_id=None, use_ptt=True):
        import sounddevice as sd
        if use_ptt and not self.ptt.status().get('available'):
            ensure_tool('flrig', self.ptt.status)
        if mode != 'cw':
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} transmit is not implemented yet')
        audio = cw_encode(text, wpm=wpm, tone_hz=tone_hz, sample_rate=48000)
        if audio.size == 0:
            raise ValueError('Nothing to send')
        with self.lock:
            if self.active:
                raise RuntimeError('Transmit is already active')
            self.active = True
            self.started = time.monotonic()
            self.last_write = self.started
            self.text = text
            self.mode = mode
            self.error = ''
            self._abort.clear()

        def worker():
            try:
                if use_ptt and not self.ptt.key(True):
                    raise RuntimeError('PTT failed: ' + (self.ptt.last_error or 'flrig not reachable'))
                time.sleep(0.08)
                with sd.OutputStream(device=device_id, channels=1, samplerate=48000,
                                     dtype='float32', blocksize=1024) as stream:
                    self._stream = stream
                    pos = 0
                    block = 1024
                    while pos < audio.size:
                        if self._abort.is_set():
                            break
                        elapsed = time.monotonic() - self.started
                        if elapsed > self.HARD_LIMIT_S:
                            self.error = 'TX stopped: 120 s limit'
                            break
                        if time.monotonic() - self.last_write > self.IDLE_LIMIT_S:
                            self.error = 'TX stopped: no data for 5 s'
                            break
                        n = min(block, audio.size - pos)
                        chunk = audio[pos:pos + n]
                        if n < block:
                            chunk = np.pad(chunk, (0, block - n))
                        stream.write(chunk.reshape(-1, 1))
                        pos += n
                        self.last_write = time.monotonic()
            except Exception as e:
                self.error = str(e)
            finally:
                try:
                    if self._stream is not None:
                        self._stream.stop()
                except Exception:
                    pass
                if use_ptt:
                    self.ptt.key(False)
                with self.lock:
                    self.active = False
                    self._stream = None

        self._thread = threading.Thread(target=worker, daemon=True)
        self._thread.start()

    def stop(self):
        self._abort.set()
        self.ptt.key(False)
        with self.lock:
            self.active = False
