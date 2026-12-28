"""CW/PSK/RTTY audio TX: fail-closed output routing, PTT and watchdogs."""
from __future__ import annotations
import threading
import time
import numpy as np
from ssb.support.tools import ensure_tool
from ssb.audio.pa_lifecycle import PA_LOCK
from ssb.audio.tx_spectrum import observe_tx
from .cw_encoder import cw_encode
from .psk import PSK_VARIANTS
from .tx_output import preferred_tx_output
from .modes import MODE_LABELS

class Transmitter:
    """Native CW, RTTY and PSK transmit with radio-only keyed audio."""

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
        if mode in ('cw_deepcw','cw_deepcw_multi'):
            mode = 'cw'
        elif mode in ('rtty_pair','rtty_selective','rtty_locked'):
            mode = 'rtty'
        if mode == 'cw':
            audio = cw_encode(text, wpm=wpm, tone_hz=tone_hz, sample_rate=48000)
        elif mode in PSK_VARIANTS:
            from pydigi_vendor.transmit import psk_encode
            audio = psk_encode(text, modulation='qpsk' if mode.startswith('qpsk') else 'bpsk',
                               speed=63 if mode.endswith('63') else 31,
                               tone_hz=tone_hz, sample_rate=48000)
        elif mode == 'rtty':
            from pydigi_vendor.transmit import rtty_encode
            audio = rtty_encode(text, tone_hz=tone_hz, sample_rate=48000)
        else:
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} transmit is not implemented')
        if audio.size == 0:
            raise ValueError('Nothing to send')
        if audio.size > 48000 * 120:
            raise ValueError('Transmission exceeds 120 second limit')
        # Validate the physical audio destination BEFORE any PTT assertion.
        # A caller-supplied device_id is ignored for keyed transmissions.
        device = preferred_tx_output(sd) if use_ptt else device_id
        sd.check_output_settings(device=device, channels=1, samplerate=48000,
                                 dtype='float32')
        if use_ptt and not self.ptt.status().get('available'):
            ensure_tool('flrig', self.ptt.status)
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
                # Open the audio device first: never key an unavailable output.
                with PA_LOCK:
                    # A rescan may have renumbered the devices since the check.
                    target = preferred_tx_output(sd) if use_ptt else device
                    output = sd.OutputStream(device=target, channels=1, samplerate=48000,
                                             dtype='float32', blocksize=1024)
                with output as stream:
                    self._stream = stream
                    if self._abort.is_set():
                        return
                    if use_ptt and not self.ptt.key(True):
                        raise RuntimeError('PTT failed: ' + (self.ptt.last_error or 'radio not reachable'))
                    if use_ptt:
                        time.sleep(0.08)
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
                        observe_tx(chunk, mode.upper() + (' TX' if use_ptt else ' preview'))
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
