"""Digital-mode support for SSB Speech Lab.

CW decode is the bundled DeepCW CNN+CTC engine (single and multi-channel);
RTTY uses an internal, operator-locked contest tone pair; PSK/Olivia/JS8 are delegated to external decoders when installed. The
module reports availability rather than pretending to decode. PTT uses flrig's
XML-RPC interface (hamlib underneath), and QSOs are logged to RumLogNG over its
UDP logging port.
"""
from __future__ import annotations

import json
import os
import re
import queue
import socket
import threading
import time
import xmlrpc.client
from pathlib import Path

from ssb.radio.flrig import FLRIG
from ssb.radio.ic7300 import civ
from ssb.support.tools import ensure_tool, find_tool, tools

from .deepcw import DeepCwDecoder, available as deepcw_available
from .rtty_contest import ContestRttyStream, RTTY_CF1, RTTY_CF_ORDER, rtty_band_edges
from .rtty_pair_frame import PairFrameRTTY
from .rtty_selective import SelectiveRttyStream

import numpy as np
from scipy.signal import stft

MORSE = {
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.',
    'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..',
    'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
    'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
    'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---',
    '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...',
    '8': '---..', '9': '----.', '/': '-..-.', '?': '..--..', '.': '.-.-.-',
    ',': '--..--', '=': '-...-', '+': '.-.-.', '-': '-....-', ':': '---...',
    "'": '.----.', '!': '-.-.--', '@': '.--.-.', '(': '-.--.', ')': '-.--.-',
    '&': '.-...', ';': '-.-.-.', '_': '..--.-', '"': '.-..-.', '$': '...-..-',
}
REVERSE = {v: k for k, v in MORSE.items()}
DIGITAL_MODES = ('cw', 'cw_deepcw', 'cw_deepcw_multi', 'rtty', 'rtty_pair', 'rtty_selective', 'rtty_fldigi', 'psk31', 'psk63', 'olivia', 'js8call')
MODE_LABELS = {'cw': 'CW (fldigi)',
               'cw_deepcw': 'CW (DeepCW single - built in)',
               'cw_deepcw_multi': 'CW (DeepCW multi - built in)',
               'rtty': 'RTTY (built-in, legacy preamble lock)',
               'rtty_pair': 'RTTY (experimental pair + Baudot frames)',
               'rtty_selective': 'RTTY (experimental selective mark/space)',
               'rtty_fldigi': 'RTTY (fldigi alternative)',
               'psk31': 'PSK31', 'psk63': 'PSK63',
               'olivia': 'Olivia', 'js8call': 'JS8Call'}
DEEPCW_MODES = ('cw_deepcw', 'cw_deepcw_multi')
# Modes decoded by fldigi itself; the app only reads its RX buffer.
FLDIGI_MODES = ('cw', 'rtty_fldigi', 'psk31', 'psk63', 'olivia')
FLDIGI_MODE_NAMES = {'cw': 'CW', 'rtty_fldigi': 'RTTY', 'psk31': 'PSK31', 'psk63': 'PSK63', 'olivia': 'Olivia'}


def _ramp(n, sr, ms=5):
    k = max(1, int(sr * ms / 1000))
    r = np.linspace(0.0, 1.0, k, dtype=np.float32)
    w = np.ones(n, dtype=np.float32)
    if n > 2 * k:
        w[:k] = r
        w[-k:] = r[::-1]
    return w


def cw_encode(text, wpm=20, tone_hz=700, sample_rate=16000):
    """Text -> keyed sine. Timing is 1.2 s / wpm per dot."""
    unit = 1.2 / max(5.0, float(wpm))
    sr = int(sample_rate)
    parts = []
    gap = lambda sec: np.zeros(max(1, int(round(sec * sr))), dtype=np.float32)
    t = np.arange(int(round(unit * sr)), dtype=np.float32) / sr
    dot = (np.sin(2 * np.pi * tone_hz * t) * 0.6).astype(np.float32) * _ramp(len(t), sr)
    dash_t = np.arange(int(round(3 * unit * sr)), dtype=np.float32) / sr
    dash = (np.sin(2 * np.pi * tone_hz * dash_t) * 0.6).astype(np.float32) * _ramp(len(dash_t), sr)
    for i, word in enumerate(str(text).upper().split(' ')):
        if i:
            parts.append(gap(7 * unit))
        for j, ch in enumerate(word):
            code = MORSE.get(ch)
            if not code:
                continue
            if j:
                parts.append(gap(3 * unit))
            for k, sym in enumerate(code):
                if k:
                    parts.append(gap(unit))
                parts.append(dash if sym == '-' else dot)
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate([gap(0.10)] + parts + [gap(7 * unit)])





def _scan_cw_note(x, sr=48000, lo=None, hi=None):
    """Best keyed-note tone in a 48 kHz float array, or None.

    Uses one STFT pass: per-tone band energy over time, then the same
    contrast/keying rules the streaming scanner applies.
    """
    x = np.asarray(x, dtype=np.float64)
    if x.size < sr:
        return None
    hint_lo, hint_hi = lo, hi
    if lo is None or hi is None or hi - lo < 100:
        hint_lo = hint_hi = None
    freqs, _, Z = stft(x, fs=sr, nperseg=2048, noverlap=1536,
                       boundary=None, padded=False)
    power = np.abs(Z) ** 2
    if power.size == 0:
        return None
    frames_per_s = sr / 512.0
    best = None
    narrow = hint_lo is not None and hint_lo <= hint_hi and hint_hi - hint_lo <= 400
    for tone in range(hint_lo if narrow else 200, hint_hi + 1 if narrow else 3201, 10):
        bins = (freqs >= tone - 40) & (freqs <= tone + 40)
        if not bins.any():
            continue
        env = power[bins].sum(axis=0)
        floor = float(np.percentile(env, 20))
        peak = float(np.percentile(env, 99))
        if peak < 3 * floor or peak < 1e-12:
            continue
        thr = floor + 0.45 * (peak - floor)
        on = env > thr
        tr = int(np.sum(on[1:] != on[:-1]))
        rate = tr / (env.size / frames_per_s)
        if not (1.2 <= rate <= 22.0):
            continue
        runs = []
        cur = on[0]
        n = 0
        for v in on:
            if v == cur:
                n += 1
            else:
                runs.append((bool(cur), n))
                cur = v
                n = 1
        runs.append((bool(cur), n))
        marks = [n for st, n in runs if st]
        if len(marks) < 10:
            continue
        med = float(np.median(marks)) * 1000.0 / frames_per_s
        if not (20 <= med <= 350):
            continue
        contrast = peak / max(floor, 1e-12)
        score = contrast * min(rate, 5)
        if hint_lo is not None and hint_lo <= tone <= hint_hi:
            score *= 2.0
        if best is None or score > best['score']:
            best = {'tone_hz': tone, 'score': float(score),
                    'transitions_per_s': round(rate, 2),
                    'median_mark_ms': med, 'contrast': round(contrast, 1)}
    if best is None and narrow:
        return _scan_cw_note(x, sr, None, None)
    return best





def find_cw_note(device=None, seconds=3.0, file_path=None, lo=None, hi=None):
    """Scan 200-3200 Hz for a narrowband keyed note. Returns a dict or None."""
    import sounddevice as sd
    sr = 48000
    if file_path:
        import soundfile as sf
        from scipy.signal import resample_poly
        x, fs = sf.read(str(file_path), dtype='float32')
        if x.ndim > 1:
            x = x[:, 0]
        if fs != sr:
            x = resample_poly(x, sr, fs).astype(np.float32)
        x = x[: int(seconds * sr)]
    else:
        # Prefer the already-running receiver capture. Opening a second
        # InputStream on the same USB device can fail or produce an overflow
        # when the live monitor owns it.
        from ssb.audio.feed import AUDIO
        if AUDIO.running:
            sid, q = AUDIO.subscribe()
            chunks = []
            total = 0
            deadline = time.monotonic() + seconds + 1.5
            try:
                while total < int(seconds * sr) and time.monotonic() < deadline:
                    try:
                        chunk = q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    chunks.append(np.frombuffer(chunk, dtype=np.float32).copy())
                    total += len(chunks[-1])
            finally:
                AUDIO.unsubscribe(sid)
            x = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        else:
            if device in (None, '', -1):
                device = preferred_input()
            rec = sd.rec(int(seconds * sr), samplerate=sr, channels=1, dtype='float32', device=device)
            sd.wait()
            x = rec[:, 0]
    return _scan_cw_note(np.asarray(x, dtype=np.float64)[: int(seconds * sr)], sr, lo, hi)


JS8CALL_DMG = 'https://github.com/JS8Call-improved/JS8Call-improved/releases/download/v3.0.3/JS8Call_3.0.3.dmg'


def install_js8call(timeout=900):
    """Download and install JS8Call into /Applications (or ~/Applications)."""
    import tempfile
    import urllib.request
    import shutil
    import subprocess as sp
    if find_tool('js8call'):
        return {'installed': True, 'path': find_tool('js8call')}
    tmp = Path(tempfile.mkdtemp(prefix='js8call-'))
    dmg = tmp / 'JS8Call.dmg'
    urllib.request.urlretrieve(JS8CALL_DMG, dmg)
    mount = tmp / 'mnt'
    mount.mkdir()
    attach = sp.run(['hdiutil', 'attach', str(dmg), '-nobrowse', '-readonly', '-mountpoint', str(mount)],
                    input='y\n', text=True, stdout=sp.PIPE, stderr=sp.PIPE, timeout=120)
    if attach.returncode != 0:
        raise RuntimeError('Cannot mount the JS8Call image: ' + attach.stderr.strip()[:200])
    try:
        apps = list(mount.glob('*.app'))
        if not apps:
            raise RuntimeError('No .app found in the JS8Call image')
        media = Path('/Applications/Media')
        if media.is_dir() and os.access(media, os.W_OK):
            dest_root = media
        else:
            dest_root = Path('/Applications')
            if not os.access(dest_root, os.W_OK):
                dest_root = Path.home() / 'Applications'
                dest_root.mkdir(exist_ok=True)
        dest = dest_root / apps[0].name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(apps[0], dest)
        sp.run(['xattr', '-dr', 'com.apple.quarantine', str(dest)],
               check=False, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    finally:
        sp.run(['hdiutil', 'detach', str(mount), '-force'],
               check=False, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)
    path = find_tool('js8call')
    return {'installed': bool(path), 'path': path or str(dest)}


def preferred_input():
    """The radio's USB audio input, matching the SSB live path."""
    import re
    import sounddevice as sd
    try:
        for i, d in enumerate(sd.query_devices()):
            if d['max_input_channels'] > 0 and re.search(r'USB Audio CODEC|IC-7300|USB PnP', d['name'], re.I):
                return i
    except Exception:
        pass
    return None


def decoder_for(mode):
    t = tools()
    if mode == 'rtty_selective':
        return 'RTTY preamble-free two-tone selective demodulation (experimental)'
    if mode == 'rtty_pair':
        return 'RTTY preamble-free pair and Baudot frame guard (experimental)'
    if mode == 'rtty':
        return 'RTTY built-in locked pair (experimental)'
    if mode in FLDIGI_MODES:
        return 'fldigi' if t['fldigi'] else 'not installed (fldigi)'
    if mode in DEEPCW_MODES:
        if not deepcw_available():
            return 'not available (DeepCW)'
        return 'DeepCW multi' if mode == 'cw_deepcw_multi' else 'DeepCW single'
    if mode == 'js8call':
        return 'JS8Call' if t['js8call'] else 'not installed (JS8Call)'
    return 'unknown'



class FldigiAdapter:
    """Read decoded text from a running fldigi over its XML-RPC interface."""

    def __init__(self, host='127.0.0.1', port=7362):
        self.url = f'http://{host}:{int(port)}/RPC2'
        self.last_error = ''
        self._seen = 0

    def _client(self):
        return xmlrpc.client.ServerProxy(self.url, allow_none=True)

    def status(self):
        try:
            v = self._client().fldigi.version()
            mode = ''
            try:
                mode = str(self._client().modem.get_name())
            except Exception:
                pass
            return {'available': True, 'version': str(v), 'mode': mode, 'url': self.url}
        except Exception as e:
            self.last_error = str(e)
            return {'available': False, 'error': str(e), 'url': self.url}

    def set_mode(self, name):
        # The operator selects the mode in fldigi. Issuing set_by_name has
        # crashed recent fldigi builds, so never drive it from here.
        return

    def read(self):
        try:
            n = int(self._client().text.get_rx_length())
            if n <= 0:
                return ''
            if n < self._seen:
                self._seen = 0
            take = n - self._seen
            if take <= 0:
                return ''
            raw = self._client().text.get_rx(self._seen, take)
            self._seen = n
            if isinstance(raw, xmlrpc.client.Binary):
                raw = raw.data
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8', 'replace')
            return str(raw or '')
        except Exception as e:
            self.last_error = str(e)
            return ''


FLDIGI = FldigiAdapter()


class DigitalSession:
    """Live capture -> decoder -> text buffer. CW is decoded in-process."""

    def __init__(self):
        self.lock = threading.Lock()
        self.stream = None
        self.thread = None
        self.stop_evt = threading.Event()
        self.mode = 'cw'
        self.device = None
        self.sample_rate = 48000
        self.decoder = None
        self.entries = []
        self.seq = 0
        self.status = 'stopped'
        self.error = ''
        self.wpm = 0.0
        self._poll_thread = None
        self._feed_thread = None
        self._feed_q = None
        self._adapter = None
        self._multi_text = {}
        self._multi_started = set()
        self._multi_any = False

    def _append_text(self, text):
        if not text:
            return
        with self.lock:
            self.seq += 1
            self.entries.append({'seq': self.seq, 'text': text})
            if len(self.entries) > 2000:
                del self.entries[:500]

    def _deepcw_channel_text(self, hz, text):
        if not text.strip():
            return
        self._multi_any = True
        key = next((k for k in self._multi_text if abs(k - hz) <= 30), hz)
        self._multi_text[key] = (self._multi_text.get(key, '') + text)[-4000:]
        if key not in self._multi_started:
            self._multi_started.add(key)
            chunk = f"\n[{key} Hz] {text.strip()}"
        else:
            chunk = text
        self._append_text(chunk)

    def _deepcw_decoder(self, mode, tone_hz, wpm, lo=None, hi=None):
        multi = mode == 'cw_deepcw_multi'
        return DeepCwDecoder(
            mode='multi' if multi else 'single',
            tone_hz=tone_hz, wpm=wpm, input_rate=self.sample_rate,
            lo_hz=lo if lo else 100.0, hi_hz=hi if hi else 3000.0,
            auto_tone=not multi,
            on_text=None if multi else self._append_text,
            on_channel_text=self._deepcw_channel_text if multi else None,
            on_status=lambda message: setattr(self, 'error', message),
        )

    def _reset_deepcw_state(self, mode):
        self.mode = mode
        self.error = ''
        self.entries = []
        self.seq = 0
        self._multi_text = {}
        self._multi_started = set()
        self._multi_any = False

    def _deepcw_queue_worker(self, decoder):
        try:
            while not self.stop_evt.is_set():
                try:
                    block = self._feed_q.get(timeout=0.1)
                except queue.Empty:
                    continue
                decoder.feed(block, time.monotonic() * 1000)
            decoder.finish()
        except Exception as error:
            self.error = str(error)
        finally:
            with self.lock:
                if not self.stop_evt.is_set():
                    self.status = 'stopped'

    def _start_deepcw_live(self, device_id, mode, tone_hz, wpm, lo=None, hi=None):
        import sounddevice as sd
        self._reset_deepcw_state(mode)
        self.device = device_id
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        sd.check_input_settings(device=self.device, channels=1,
                                samplerate=self.sample_rate, dtype='float32')
        self.stop_evt.clear()
        self.status = 'running'
        self._feed_q = queue.Queue(maxsize=256)

        def callback(indata, frames, time_info, status):
            if self.stop_evt.is_set():
                return
            try:
                self._feed_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        self._poll_thread = threading.Thread(target=self._deepcw_queue_worker,
                                             args=(self.decoder,), daemon=True)
        self._poll_thread.start()
        self.stream = sd.InputStream(device=self.device, channels=1,
                                     samplerate=self.sample_rate, dtype='float32',
                                     blocksize=2048, callback=callback)
        self.stream.start()

    def _start_deepcw_file(self, path, mode, tone_hz, wpm, lo=None, hi=None):
        import soundfile as sf
        from scipy.signal import resample_poly
        self._reset_deepcw_state(mode)
        self.device = str(path)
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        x, fs = sf.read(str(path), dtype='float32', always_2d=True)
        x = x[:, 0]
        if fs != self.sample_rate:
            x = resample_poly(x, self.sample_rate, int(fs)).astype(np.float32)
        rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if x.size else 0.0
        if rms > 1e-7:
            x = np.clip(x * (0.1 / rms), -1.0, 1.0).astype(np.float32)
        self.stop_evt.clear()
        self.status = 'running'

        def worker():
            try:
                step = self.sample_rate // 10
                for index in range(0, x.size, step):
                    if self.stop_evt.is_set():
                        break
                    self.decoder.feed(x[index:index + step],
                                      index / self.sample_rate * 1000)
                if not self.stop_evt.is_set():
                    self.decoder.finish()
                    if mode == 'cw_deepcw_multi' and not self._multi_any:
                        self._append_text('\n(no keyed CW stream found)')
            except Exception as error:
                self.error = str(error)
            finally:
                with self.lock:
                    if not self.stop_evt.is_set():
                        self.status = 'stopped'

        self._poll_thread = threading.Thread(target=worker, daemon=True)
        self._poll_thread.start()

    def _start_deepcw_stream(self, mode, tone_hz, wpm, lo=None, hi=None):
        self._reset_deepcw_state(mode)
        self.device = 'stream'
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        self.stop_evt.clear()
        self.status = 'running'
        self._feed_q = queue.Queue(maxsize=512)
        self._feed_thread = threading.Thread(target=self._deepcw_queue_worker,
                                              args=(self.decoder,), daemon=True)
        self._feed_thread.start()

    def _reset_rtty_state(self, tone_hz, device='stream', mode='rtty'):
        self.mode = mode
        self.device = device
        self.error = ''
        self.entries = []
        self.seq = 0
        self.decoder = (SelectiveRttyStream(tone_hz=float(tone_hz))
                        if mode == 'rtty_selective' else
                        PairFrameRTTY(tone_hz=float(tone_hz))
                        if mode == 'rtty_pair' else
                        ContestRttyStream(tone_hz=float(tone_hz),
                                          guard_enabled=True))
        self.wpm = 0.0
        self.stop_evt.clear()
        self.status = 'running'

    def _rtty_queue_worker(self, decoder):
        try:
            while not self.stop_evt.is_set():
                try:
                    block = self._feed_q.get(timeout=0.10)
                except queue.Empty:
                    continue
                self._append_text(decoder.process(block))
        except Exception as error:
            self.error = str(error)
        finally:
            with self.lock:
                if not self.stop_evt.is_set():
                    self.status = 'stopped'

    def _start_rtty_stream(self, tone_hz, mode='rtty'):
        self._reset_rtty_state(tone_hz, 'stream', mode)
        self._feed_q = queue.Queue(maxsize=512)
        self._feed_thread = threading.Thread(target=self._rtty_queue_worker,
                                              args=(self.decoder,), daemon=True)
        self._feed_thread.start()

    def _start_rtty_live(self, device_id, tone_hz, mode='rtty'):
        import sounddevice as sd
        self._reset_rtty_state(tone_hz, device_id, mode)
        sd.check_input_settings(device=device_id, channels=1,
                                samplerate=self.sample_rate, dtype='float32')
        self._feed_q = queue.Queue(maxsize=256)
        def callback(indata, frames, time_info, status):
            if self.stop_evt.is_set():
                return
            try:
                self._feed_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass
        self._feed_thread = threading.Thread(target=self._rtty_queue_worker,
                                              args=(self.decoder,), daemon=True)
        self._feed_thread.start()
        self.stream = sd.InputStream(device=device_id, channels=1,
                                     samplerate=self.sample_rate, dtype='float32',
                                     blocksize=2048, callback=callback)
        self.stream.start()

    def _start_rtty_file(self, path, tone_hz, mode='rtty'):
        import soundfile as sf
        from scipy.signal import resample_poly
        self._reset_rtty_state(tone_hz, str(path), mode)
        audio, rate = sf.read(str(path), dtype='float32', always_2d=True)
        x = audio[:, 0]
        if rate != self.sample_rate:
            from math import gcd
            g = gcd(int(rate), self.sample_rate)
            x = resample_poly(x, self.sample_rate//g, int(rate)//g).astype(np.float32)
        def worker():
            try:
                for index in range(0, len(x), 4096):
                    if self.stop_evt.is_set():
                        break
                    self._append_text(self.decoder.process(x[index:index+4096]))
            except Exception as error:
                self.error = str(error)
            finally:
                with self.lock:
                    if not self.stop_evt.is_set():
                        self.status = 'stopped'
        self._poll_thread = threading.Thread(target=worker, daemon=True)
        self._poll_thread.start()

    def _attach_fldigi(self, mode):
        """Delegate decoding to fldigi, starting it (and flrig) when needed. Lock held."""
        if find_tool('fldigi') is None:
            raise RuntimeError('fldigi is not installed (looked in /Applications/Media)')
        ensure_tool('fldigi', FLDIGI.status)
        try:
            # flrig must not take the serial port while CI-V drives the radio.
            if not civ.STARTED.is_set():
                ensure_tool('flrig', FLRIG.status, timeout=8.0)
        except Exception:
            pass
        adapter = FldigiAdapter()
        if not adapter.status().get('available'):
            raise RuntimeError('fldigi is running but its XML-RPC did not answer; enable XML-RPC in fldigi settings')
        adapter.set_mode(FLDIGI_MODE_NAMES.get(mode, mode))
        self._adapter = adapter
        self.decoder = None
        self.stop_evt.clear()
        self.status = 'running'

        def poll():
            while not self.stop_evt.is_set():
                text = adapter.read()
                if text:
                    with self.lock:
                        self.seq += 1
                        self.entries.append({'seq': self.seq, 'text': text})
                        if len(self.entries) > 2000:
                            del self.entries[:500]
                self.stop_evt.wait(0.2)

        self._poll_thread = threading.Thread(target=poll, daemon=True)
        self._poll_thread.start()

    def start(self, device_id, mode='cw_deepcw', tone_hz=700, wpm=15, lo=None, hi=None):
        if device_id in (None, '', -1):
            device_id = preferred_input()
        with self.lock:
            if self._feed_thread is not None and not self._feed_thread.is_alive():
                self._feed_thread = None
            if self._poll_thread is not None and not self._poll_thread.is_alive():
                self._poll_thread = None
            if self.stream is not None or self._feed_thread is not None or self._poll_thread is not None:
                raise RuntimeError('Digital decode is already running')
            if mode in DEEPCW_MODES:
                self._start_deepcw_live(device_id, mode, tone_hz, wpm, lo, hi)
                return
            if mode in ('rtty','rtty_pair','rtty_selective'):
                self._start_rtty_live(device_id, tone_hz, mode)
                return
            self.mode = mode
            self.device = device_id
            self.error = ''
            self.entries = []
            self.seq = 0
            if mode in FLDIGI_MODES:
                self._attach_fldigi(mode)
                return
            if mode == 'js8call':
                raise RuntimeError('JS8Call integration is not implemented yet')
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} live decode is not implemented yet')

    def start_file(self, path, mode='cw_deepcw', tone_hz=700.0, wpm=15.0, lo=None, hi=None):
        if mode in DEEPCW_MODES:
            with self.lock:
                if self.stream is not None or self._poll_thread is not None:
                    raise RuntimeError('Digital decode is already running')
            self._start_deepcw_file(path, mode, tone_hz, wpm, lo, hi)
            return
        if mode in ('rtty','rtty_pair','rtty_selective'):
            self._start_rtty_file(path, tone_hz, mode)
            return
        if mode in FLDIGI_MODES:
            raise RuntimeError('fldigi cannot decode the app stream; choose a DeepCW mode')
        raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} file decode is not implemented yet')

    def start_stream(self, mode='cw_deepcw', tone_hz=700.0, wpm=15.0, lo=None, hi=None):
        """Decode a stream fed with feed(); used for live captures and tests."""
        with self.lock:
            if self.stream is not None or self._feed_thread is not None or self._poll_thread is not None:
                raise RuntimeError('Digital decode is already running')
        if mode in DEEPCW_MODES:
            self._start_deepcw_stream(mode, tone_hz, wpm, lo, hi)
            return
        if mode in ('rtty','rtty_pair','rtty_selective'):
            self._start_rtty_stream(tone_hz, mode)
            return
        if mode in FLDIGI_MODES:
            # fldigi decodes from the radio's own audio device; an app stream
            # cannot be handed to it, so read its RX buffer instead.
            self.mode = mode
            self.device = 'stream'
            self.error = ''
            self.entries = []
            self.seq = 0
            self._attach_fldigi(mode)
            return
        raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} stream decode is not implemented yet')

    def feed(self, block):
        with self.lock:
            q = self._feed_q
        if q is None:
            raise RuntimeError('Digital stream feed is not running')
        x = np.asarray(block, dtype=np.float32)
        try:
            q.put_nowait(x)
        except queue.Full:
            pass

    def stop(self):
        self.stop_evt.set()
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        if self._poll_thread is not None:
            self._poll_thread.join(timeout=3.0)
            self._poll_thread = None
        if self._feed_thread is not None:
            self._feed_thread.join(timeout=3.0)
            self._feed_thread = None
            self._feed_q = None
        self._adapter = None
        with self.lock:
            self.status = 'stopped'

    def set_wpm(self, wpm):
        with self.lock:
            if self.decoder is not None:
                self.decoder.wpm = float(wpm or 0.0)

    def text_since(self, since=0):
        with self.lock:
            return [e for e in self.entries if e['seq'] > int(since)]

    def channels(self):
        with self.lock:
            return [{'hz': int(hz), 'text': self._multi_text[hz]}
                    for hz in sorted(self._multi_text)]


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


def log_rumlog(call, freq_mhz, mode, host='127.0.0.1', port=2237,
               rst_sent='599', rst_rcvd='599', my_call='', my_grid=''):
    """Send a WSJT-X/N1MM-compatible QSO datagram to RumLogNG."""
    now = time.gmtime()
    pkt = {
        'type': 'QSO Logged',
        'call': str(call).strip().upper(),
        'freq': float(freq_mhz),
        'mode': str(mode).upper(),
        'rst_sent': str(rst_sent),
        'rst_rcvd': str(rst_rcvd),
        'date': time.strftime('%Y%m%d', now),
        'time': time.strftime('%H%M%S', now),
        'my_call': str(my_call),
        'my_gridsquare': str(my_grid),
    }
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(json.dumps(pkt).encode(), (host, int(port)))
    finally:
        s.close()
    return pkt
