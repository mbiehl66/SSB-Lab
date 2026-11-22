"""Digital-mode support for SSB Speech Lab.

Built-in CW, US-TTY RTTY and four PSK 31/63 (BPSK/QPSK) variants provide
both receive and transmit audio. QPSK uses experimental Viterbi decoding.
Other modes may use external decoders. Radio PTT uses flrig XML-RPC.
The TX button automatically routes audio to an unambiguous recognized
radio USB output when PTT is enabled. QSO logging uses RumLogNG UDP.
"""
from __future__ import annotations

import json
import os
import re
import queue
import socket
import subprocess
import threading
import time
import xmlrpc.client
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi, stft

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
DIGITAL_MODES = ('cw', 'cw_builtin', 'cw_multi', 'rtty', 'psk', 'olivia', 'js8call')
PSK_VARIANTS = ('psk31', 'psk63', 'qpsk31', 'qpsk63')
MODE_LABELS = {'cw': 'CW (fldigi)', 'cw_builtin': 'CW (built-in)', 'cw_multi': 'CW (multi, cw-dit)', 'rtty': 'RTTY',
               'psk': 'PSK · BPSK/QPSK · 31/63',
               'psk31': 'BPSK31', 'psk63': 'BPSK63',
               'qpsk31': 'QPSK31', 'qpsk63': 'QPSK63',
               'olivia': 'Olivia', 'js8call': 'JS8Call'}


def _psk_receiver(mode, tone_hz, reverse=False, filter_profile=None,
                  qpsk_streaming_tracking=False, qpsk_traceback_symbols=32,
                  qpsk_early_survivor_release=False):
    """Staged streaming PSK RX: default fixed BPSK FIR, optional QPSK tracker.

    BPSK Kaiser filter has no input lookahead/buffer. The QPSK 24-symbol
    streaming frequency tracker is EXPLICIT OPT-IN in this experiment;
    existing app UI keeps it off until live operational validation.
    AFC outlier integrator remains disabled in both receivers.
    """
    from pydigi_vendor.streaming import StreamingPSK
    is_qpsk = mode.startswith('qpsk')
    speed = 63 if mode.endswith('63') else 31
    if qpsk_streaming_tracking:
        if not is_qpsk:
            raise ValueError("Streaming frequency tracker is QPSK only")
        from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
        return StreamingQPSKTracker(tone_hz=tone_hz, speed=speed,
                                    reverse=bool(reverse),
                                    traceback_symbols=qpsk_traceback_symbols,
                                    early_survivor_release=qpsk_early_survivor_release)
    if not is_qpsk and (qpsk_traceback_symbols != 32 or
                        qpsk_early_survivor_release):
        raise ValueError("Traceback option applies to QPSK only")
    if filter_profile is None:
        filter_profile = 'baseline' if is_qpsk else 'kaiser055'
    return StreamingPSK(tone_hz=tone_hz,
                        modulation='qpsk' if is_qpsk else 'bpsk',
                        speed=speed,
                        reverse=bool(reverse),
                        filter_profile=filter_profile,
                        qpsk_traceback_symbols=qpsk_traceback_symbols,
                        qpsk_early_survivor_release=qpsk_early_survivor_release)

def preferred_tx_output(sd=None):
    """Resolve a radio USB *output* automatically, without a UI selector.

    Never send keyed radio audio through the Mac speakers or BlackHole.
    A single recognized radio output is accepted. If several devices look
    like radios, prefer the one paired with the current radio input or,
    failing that, a radio output explicitly set as the OS audio default.
    Ambiguous/missing outputs fail closed *before* PTT assertion.
    """
    if sd is None:
        import sounddevice as sd
    devices = sd.query_devices()
    radio_name = re.compile(r'IC[- ]?7300|USB Audio CODEC|USB PnP', re.I)
    candidates = [i for i, device in enumerate(devices)
                  if int(device.get('max_output_channels', 0)) >= 1
                  and radio_name.search(str(device.get('name', '')))]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        # Some drivers expose a shared input/output device at one ID,
        # others expose separate input and output IDs. Prioritize an
        # unambiguous shared radio device, otherwise the OS default.
        paired = [i for i in candidates
                  if int(devices[i].get('max_input_channels', 0)) >= 1]
        if len(paired) == 1:
            return paired[0]
        defaults = getattr(getattr(sd, 'default', None), 'device', None)
        if defaults is not None:
            try:
                default_output = int(defaults[1])
            except (IndexError, TypeError, ValueError):
                default_output = -1
            if default_output in candidates:
                return default_output
        raise RuntimeError(
            'Multiple radio USB audio outputs found; select the IC-7300 '
            'as the system default audio output or disconnect other USB audio radios')
    raise RuntimeError(
        'No IC-7300/USB Audio CODEC transmit output detected. '
        'Connect the radio USB audio interface before pressing TX')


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


class CWDecoder:
    """Streaming CW decoder.

    Envelope: 4th-order +/-40 Hz band-pass, rectify, 3 ms smoothing.
    Threshold: 20th/99th percentile over the last 10 s, 45 % mid-point.
    Timing: robust two-component mixture on log key-down durations gives the
    dit and dah lengths; the three key-up populations (intra-character,
    character, word) are learned separately instead of assuming 1:3:7.
    """

    def __init__(self, sample_rate=48000, tone_hz=700.0, wpm=15, bandwidth=50.0):
        self.sr = int(sample_rate)
        self.tone = float(tone_hz)
        self._sos = butter(4, [max(30, tone_hz - bandwidth), min(self.sr / 2 - 100, tone_hz + bandwidth)],
                           btype='bandpass', fs=self.sr, output='sos')
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)
        self._hist = []
        self._hist_at = 0
        self._floor = 1e-5
        self._peak = 1e-2
        self._on = False
        self._run = 0
        self._pend = 0
        self._marks = []
        self._spaces = []
        self._letters = []
        self._text = []
        self._unit = float(np.clip(1200.0 / max(5.0, float(wpm)), 20, 240))
        self._dot = float(self._unit)
        self._dash = float(3.0 * self._unit)
        self._gaps_intra = []
        self._gaps_letter = []
        self._gaps_word = []
        self._gap_letter_thr = float(2.0 * self._unit)
        self._gap_word_thr = float(4.5 * self._unit)
        self._hint_unit = None
        self._hint_until = 0.0
        self._sum = 0.0
        self._sumsq = 0.0
        self._cnt = 0

    def set_hint(self, wpm):
        try:
            w = float(wpm)
        except (TypeError, ValueError):
            return
        if w <= 0:
            self._hint_unit = None
            return
        self._hint_unit = float(np.clip(1200.0 / w, 20, 240))
        self._dot = 0.8 * self._dot + 0.2 * self._hint_unit
        self._dash = 0.8 * self._dash + 0.2 * 3.0 * self._hint_unit
        self._unit = self._dot if abs(self._dot - self._unit) < 0.6 * self._unit else self._hint_unit
        self._hint_until = time.monotonic() + 8.0

    @property
    def wpm(self):
        return float(np.clip(1200.0 / max(1e-6, self._dot), 5, 60))

    def _env1k(self, block):
        x = np.asarray(block, dtype=np.float64)
        if not x.size:
            return np.zeros(0)
        filt, self._zi = sosfilt(self._sos, x, zi=self._zi)
        e = np.abs(filt)
        k = max(1, int(0.003 * self.sr))
        e = np.convolve(e, np.ones(k) / k, mode='same')
        step = max(1, self.sr // 1000)
        m = (e.size // step) * step
        if not m:
            return np.zeros(0)
        return e[:m].reshape(-1, step).mean(axis=1)

    def _fit_marks(self):
        """Two-component mixture on log key-down durations -> dit, dah."""
        marks = [m for m in self._marks[-40:] if m >= 8]
        if self._dot >= 8:
            marks = [m for m in marks if m <= 6.0 * self._dot]
        if len(marks) < 16:
            return
        logs = np.log(np.asarray(marks, dtype=np.float64))
        a = float(np.percentile(logs, 25))
        b = float(np.percentile(logs, 75))
        for _ in range(10):
            da = np.abs(logs - a)
            db = np.abs(logs - b)
            sa = logs[da <= db]
            sb = logs[da > db]
            if not sa.size or not sb.size:
                return
            na, nb = float(np.mean(sa)), float(np.mean(sb))
            if abs(na - a) < 1e-4 and abs(nb - b) < 1e-4:
                a, b = na, nb
                break
            a, b = na, nb
        if b - a < 0.25:
            return
        dot = float(np.exp(a))
        dash = float(np.exp(b))
        if not (8 <= dot <= 250 and 1.6 <= dash / dot <= 5.5):
            return
        # Outlier rejection: fold very long marks into the dah cluster only.
        if self._hint_unit is not None and time.monotonic() < self._hint_until:
            dot = float(np.clip(dot, self._hint_unit * 0.85, self._hint_unit * 1.15))
            dash = float(np.clip(dash, self._hint_unit * 2.55, self._hint_unit * 3.45))
        if self._hint_unit is None:
            dot = float(np.clip(dot, 48.0, 120.0))
            dash = float(np.clip(dash, 3.0 * dot * 0.8, 3.0 * dot * 1.25))
        newdot = 0.8 * self._dot + 0.2 * dot
        newdot = float(np.clip(newdot, self._dot - 4.0, self._dot + 4.0))
        self._dot = newdot
        self._dash = 0.8 * self._dash + 0.2 * dash
        intra = [g for g in self._gaps_intra if 8 <= g <= 3.0 * dot]
        base = float(np.median(intra)) if len(intra) >= 3 else dot
        cand = float(np.clip(0.5 * self._dot + 0.5 * base, 20, 240))
        self._unit = cand
        self._gap_letter_thr = float(np.clip(2.0 * self._unit, 0.9 * self._gap_letter_thr + 0.1 * 2.0 * self._unit, 9.0 * self._unit))
        self._gap_word_thr = float(np.clip(4.5 * self._unit, 0.9 * self._gap_word_thr + 0.1 * 4.5 * self._unit, 12.0 * self._unit))

    def _classify(self, keep=False):
        if not self._letters:
            return ''
        code = ''.join(self._letters)
        ch = REVERSE.get(code)
        if not ch and keep and len(code) < 8:
            return ''
        self._letters = []
        if ch:
            self._text.append(ch)
        return ch or ''

    def _finalize_mark(self, dur):
        if dur < 12:
            return
        mean = self._sum / max(1, self._cnt)
        var = max(0.0, self._sumsq / max(1, self._cnt) - mean * mean)
        cv = (var ** 0.5) / mean if mean > 1e-9 else 9.0
        if cv > 0.45:
            return
        mid = float(np.sqrt(self._dot * self._dash))
        self._marks.append(dur)
        if len(self._marks) > 40:
            self._marks.pop(0)
        self._letters.append('.' if dur < mid else '-')
        if len(self._marks) % 8 == 0:
            self._fit_marks()
        if self._hint_unit is not None and time.monotonic() < self._hint_until:
            self._unit = float(np.clip(self._unit, self._hint_unit * 0.85, self._hint_unit * 1.15))

    def _learn_gap(self, g):
        if g < self._gap_letter_thr:
            self._gaps_intra.append(g)
            if len(self._gaps_intra) > 15:
                self._gaps_intra.pop(0)
        elif g < self._gap_word_thr:
            self._gaps_letter.append(g)
            if len(self._gaps_letter) > 15:
                self._gaps_letter.pop(0)
        else:
            self._gaps_word.append(g)
            if len(self._gaps_word) > 15:
                self._gaps_word.pop(0)
        if len(self._gaps_intra) >= 3 and len(self._gaps_letter) >= 3:
            a = float(np.median(self._gaps_intra))
            b = float(np.median(self._gaps_letter))
            if a < b:
                self._gap_letter_thr = float(np.clip(np.sqrt(a * b), 1.5 * self._unit, 6.0 * self._unit))
        if len(self._gaps_letter) >= 3 and len(self._gaps_word) >= 2:
            a = float(np.median(self._gaps_letter))
            b = float(np.median(self._gaps_word))
            if a < b:
                self._gap_word_thr = float(np.clip(np.sqrt(a * b), 3.0 * self._unit, 12.0 * self._unit))

    def process(self, block):
        out = []
        for v in self._env1k(block):
            self._hist.append(v)
            if len(self._hist) > 10000:
                self._hist.pop(0)
            self._hist_at += 1
            if self._hist_at >= 200 and len(self._hist) >= 1000:
                self._floor = float(np.percentile(self._hist, 20))
                self._peak = float(np.percentile(self._hist, 99))
                self._hist_at = 0
            if self._peak < 2e-3 or self._peak < 6.0 * self._floor:
                self._on = False
                self._run = 0
                self._pend = 0
                self._letters = []
                continue
            thr = self._floor + 0.45 * (self._peak - self._floor)
            want = v > thr * 1.25 if not self._on else v > thr * 0.65
            self._run += 1
            if want != self._on:
                self._pend += 1
                if self._pend < 5:
                    continue
                dur = self._run
                self._run = 0
                self._pend = 0
                if self._on:
                    self._finalize_mark(dur)
                else:
                    self._learn_gap(dur)
                    self._spaces.append(dur)
                    if len(self._spaces) > 40:
                        self._spaces.pop(0)
                    if dur >= self._gap_word_thr:
                        ch = self._classify()
                        if ch:
                            out.append(ch + ' ')
                    elif dur >= self._gap_letter_thr:
                        ch = self._classify(True)
                        if ch:
                            out.append(ch)
                    self._sum = self._sumsq = 0.0
                    self._cnt = 0
                self._on = want
            else:
                self._pend = 0
                if self._on:
                    self._sum += v
                    self._sumsq += v * v
                    self._cnt += 1
        if not self._on and self._letters and self._run > 7 * self._unit:
            ch = self._classify()
            if ch:
                out.append(ch + ' ')
        return ''.join(out)

    def pending_text(self):
        return ''.join(self._text)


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


def _scan_cw_notes(x, sr=48000, maxn=3):
    """Return up to maxn keyed tones, separated by at least 50 Hz."""
    x = np.asarray(x, dtype=np.float64)
    if x.size < sr:
        return []
    freqs, _, Z = stft(x, fs=sr, nperseg=2048, noverlap=1536,
                       boundary=None, padded=False)
    power = np.abs(Z) ** 2
    if power.size == 0:
        return []
    frames_per_s = sr / 512.0
    cands = []
    for tone in range(200, 3201, 10):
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
        cands.append({'tone_hz': tone, 'score': contrast * min(rate, 5),
                      'transitions_per_s': round(rate, 2), 'median_mark_ms': med,
                      'contrast': round(contrast, 1)})
    cands.sort(key=lambda c: c['score'], reverse=True)
    picked = []
    for c in cands:
        if all(abs(c['tone_hz'] - p['tone_hz']) >= 50 for p in picked):
            picked.append(c)
        if len(picked) >= maxn:
            break
    return picked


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
        rec = sd.rec(int(seconds * sr), samplerate=sr, channels=1, dtype='float32', device=device)
        sd.wait()
        x = rec[:, 0]
    return _scan_cw_note(np.asarray(x, dtype=np.float64)[: int(seconds * sr)], sr, lo, hi)


class PTT:
    """flrig / hamlib PTT over XML-RPC."""

    def __init__(self, host='127.0.0.1', port=12345, timeout=0.6):
        self.url = f'http://{host}:{int(port)}/RPC2'
        self.timeout = timeout
        self._proxy = None
        self.last_error = ''
        self._status_cache = None
        self._status_at = 0.0

    def _client(self):
        if self._proxy is None:
            self._proxy = xmlrpc.client.ServerProxy(self.url, allow_none=True)
        return self._proxy

    def status(self):
        now = time.monotonic()
        if self._status_cache is not None and now - self._status_at < 2.0:
            return self._status_cache
        try:
            info = self._client().rig.get_info()
            result = {'available': True, 'host': self.url, 'info': str(info)}
            try:
                result['vfo_hz'] = float(self._client().rig.get_vfo())
            except Exception:
                pass
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            result = {'available': False, 'host': self.url, 'error': str(e)}
        self._status_cache = result
        self._status_at = now
        return result

    def set_vfo(self, hz):
        try:
            self._client().rig.set_vfo(float(hz))
            self._status_cache = None
            return True
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return False

    def key(self, on):
        try:
            self._client().rig.set_ptt(1 if on else 0)
            return True
        except Exception as e:
            self._proxy = None
            self.last_error = str(e)
            return False


FLRIG = PTT()


APP_PATHS = {
    'fldigi': ['fldigi', '/Applications/Media/fldigi-4.2.13.app/Contents/MacOS/fldigi',
               '/Applications/Media/fldigi-4.2.06.app/Contents/MacOS/fldigi',
               '/Applications/fldigi.app/Contents/MacOS/fldigi'],
    'flrig': ['flrig', '/Applications/Media/flrig-2.0.12.app/Contents/MacOS/flrig',
              '/Applications/Media/flrig-2.0.05.app/Contents/MacOS/flrig',
              '/Applications/flrig.app/Contents/MacOS/flrig'],
    'multimon-ng': ['multimon-ng', '/opt/homebrew/bin/multimon-ng'],
    'wsjtx': ['wsjtx', '/Applications/Media/wsjtx.app/Contents/MacOS/wsjtx',
              '/Applications/Media/WSJT-X.app/Contents/MacOS/wsjtx',
              '/Applications/WSJT-X.app/Contents/MacOS/wsjtx'],
    'js8call': ['js8call', '/Applications/Media/JS8Call.app/Contents/MacOS/js8call',
                '/Applications/JS8Call.app/Contents/MacOS/js8call',
                '/Applications/JS8Call.app/Contents/MacOS/JS8Call'],
}


def find_tool(name):
    from shutil import which
    for cand in APP_PATHS.get(name, [name]):
        if '/' in cand:
            if Path(cand).is_file():
                return cand
        else:
            p = which(cand)
            if p:
                return p
    if name in ('fldigi', 'flrig'):
        import glob
        for p in sorted(glob.glob(f'/Applications/Media/{name}*.app/Contents/MacOS/{name}'), reverse=True):
            if Path(p).is_file():
                return p
    if name == 'wsjtx':
        import glob
        for p in sorted(glob.glob('/Applications/Media/[Ww][Ss][Jj][Tt]*.app/Contents/MacOS/wsjtx'), reverse=True):
            if Path(p).is_file():
                return p
    return None


def ensure_tool(name, status_fn, timeout=15.0):
    """Start a companion app if needed and wait for its XML-RPC to answer."""
    if status_fn().get('available'):
        return
    path = find_tool(name)
    if not path:
        raise RuntimeError(f'{name} is not installed (looked in /Applications/Media)')
    import subprocess as sp
    sp.Popen([path], stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if status_fn().get('available'):
            return
    raise RuntimeError(f'{name} was started but its XML-RPC did not answer; enable XML-RPC in {name} settings')


def tools():
    return {k.replace('-', '_'): find_tool(k) is not None for k in APP_PATHS}


def launch_tool(name):
    """Start a companion app (fldigi/flrig) that is installed but not running."""
    if name not in ('fldigi', 'flrig'):
        raise ValueError('Unknown tool')
    path = find_tool(name)
    if not path:
        raise RuntimeError(f'{name} is not installed')
    import subprocess as sp
    sp.Popen([path], stdout=sp.DEVNULL, stderr=sp.DEVNULL, start_new_session=True)
    return {'launched': True, 'tool': name, 'path': path}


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
    if mode == 'cw':
        return 'fldigi' if (t['fldigi'] and FLDIGI.status().get('available')) else 'not running (fldigi)'
    if mode == 'cw_builtin':
        return 'built-in CW'
    if mode == 'cw_multi':
        try:
            import cwdit as _cwdit
            return 'cw-dit' if _cwdit.available() else 'not installed (cw-dit)'
        except Exception:
            return 'not installed (cw-dit)'
    if mode == 'rtty':
        return 'built-in RTTY (framing fixed; validation candidate)'
    if mode == 'psk':
        return 'built-in BPSK/QPSK 31/63 (QPSK experimental; AFC off)'
    if mode in PSK_VARIANTS:
        return 'built-in ' + MODE_LABELS[mode] + ' (AFC off)'
    if mode == 'olivia':
        return 'fldigi' if t['fldigi'] else 'not installed (fldigi)'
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

    def start(self, device_id, mode='cw', tone_hz=700, wpm=15, reverse=False):
        import sounddevice as sd
        if device_id in (None, '', -1):
            device_id = preferred_input()
        with self.lock:
            if self._feed_thread is not None and not self._feed_thread.is_alive():
                self._feed_thread = None
            if self._poll_thread is not None and not self._poll_thread.is_alive():
                self._poll_thread = None
            if self.stream is not None or self._feed_thread is not None:
                raise RuntimeError('Digital decode is already running')
            self.mode = mode
            self.device = device_id
            self.error = ''
            self.entries = []
            self.seq = 0
            if mode == 'cw_multi':
                raise RuntimeError('CW (multi, cw-dit) is file-only; use CW (built-in) or fldigi for live audio')
            if mode in PSK_VARIANTS:
                self.decoder = _psk_receiver(mode, tone_hz, reverse=reverse)
            elif mode == 'rtty':
                from pydigi_vendor.rtty_streaming import StreamingRTTY
                self.decoder = StreamingRTTY(tone_hz=tone_hz)
            elif mode in ('cw', 'cw_builtin'):
                use_fldigi = mode == 'cw'
                if use_fldigi:
                    ensure_tool('fldigi', FLDIGI.status)
                    try:
                        ensure_tool('flrig', FLRIG.status, timeout=8.0)
                    except Exception:
                        pass
                if use_fldigi:
                    FLDIGI.set_mode('CW')
                    self._adapter = FLDIGI
                    self.decoder = None
                    self.stop_evt.clear()
                    self.status = 'running'

                    def poll_cw():
                        while not self.stop_evt.is_set():
                            text = FLDIGI.read()
                            if text:
                                with self.lock:
                                    self.seq += 1
                                    self.entries.append({'seq': self.seq, 'text': text})
                                    if len(self.entries) > 2000:
                                        del self.entries[:500]
                            self.stop_evt.wait(0.2)

                    self._poll_thread = threading.Thread(target=poll_cw, daemon=True)
                    self._poll_thread.start()
                    return
                self.decoder = CWDecoder(self.sample_rate, tone_hz, wpm)
            else:
                if mode == 'js8call':
                    raise RuntimeError('JS8Call integration is not implemented yet')
                if find_tool('fldigi') is None:
                    raise RuntimeError('fldigi is not installed')
                adapter = FldigiAdapter()
                st = adapter.status()
                if not st.get('available'):
                    raise RuntimeError('fldigi is installed but not running; start it and enable XML-RPC')
                adapter.set_mode({'rtty': 'RTTY', 'psk31': 'PSK31', 'psk63': 'PSK63', 'olivia': 'Olivia'}.get(mode, mode))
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
                return
            sd.check_input_settings(device=self.device, channels=1,
                                    samplerate=self.sample_rate, dtype='float32')
            self.stop_evt.clear()
            self.status = 'running'

            def cb(indata, frames, time_info, status):
                if self.stop_evt.is_set() or self.decoder is None:
                    return
                text = self.decoder.process(indata[:, 0])
                self.wpm = self.decoder.wpm
                if text:
                    with self.lock:
                        self.seq += 1
                        self.entries.append({'seq': self.seq, 'text': text})
                        if len(self.entries) > 2000:
                            del self.entries[:500]

            self.stream = sd.InputStream(device=self.device, channels=1,
                                         samplerate=self.sample_rate, dtype='float32',
                                         blocksize=2048, callback=cb)
            self.stream.start()

    def start_file(self, path, mode='cw_builtin', tone_hz=700.0, wpm=15.0, lo=None, hi=None, reverse=False):
        import soundfile as sf
        from scipy.signal import resample_poly
        if mode == 'cw_multi':
            import cwdit as _cwdit
            with self.lock:
                if self.stream is not None or self._poll_thread is not None:
                    raise RuntimeError('Digital decode is already running')
                self.mode = mode
                self.error = ''
                self.entries = []
                self.seq = 0
                self.device = str(path)
            streams = _cwdit.decode(path, wpm)

            def stream_label(st):
                m = re.findall(r'\bDE\s+([A-Z]{1,3}[0-9][A-Z]{1,3}[A-Z]?(?:/[A-Z0-9]{1,3})?)\b',
                               st['text'].upper())
                return f"[{m[-1]}]" if m else f"[{st['hz']} Hz]"

            text = '\n'.join(f"{stream_label(st)} {st['text']}" for st in streams) or '(no keyed CW stream found)'
            with self.lock:
                self.seq = 1
                self.entries.append({'seq': 1, 'text': text})
                self.status = 'stopped'
                if streams:
                    self.wpm = float(streams[0].get('wpm') or wpm)
            return
        if mode in (*PSK_VARIANTS, 'rtty'):
            if mode == 'rtty':
                from pydigi_vendor.rtty_streaming import StreamingRTTY as DecoderClass
                decoder_factory = lambda: DecoderClass(tone_hz=tone_hz)
            else:
                decoder_factory = lambda: _psk_receiver(mode, tone_hz, reverse=reverse)
            with self.lock:
                if self.stream is not None or self._poll_thread is not None or self._feed_thread is not None:
                    raise RuntimeError('Digital decode is already running')
                self.mode = mode
                self.device = str(path)
                self.error = ''
                self.entries = []
                self.seq = 0
                self.decoder = decoder_factory()
                self.stop_evt.clear()
                self.status = 'running'

            def psk_file_worker():
                try:
                    with sf.SoundFile(str(path)) as source:
                        rate = int(source.samplerate)
                        # Resample each file ONCE, while PSK state persists
                        # across all decoded chunks.
                        samples = source.read(dtype='float32', always_2d=True)[:, 0]
                    if rate != 48000:
                        samples = resample_poly(samples, 48000, rate).astype(np.float32)
                    decoder = self.decoder
                    for pos in range(0, len(samples), 48000):
                        if self.stop_evt.is_set():
                            break
                        text = decoder.process(samples[pos:pos + 48000])
                        if text:
                            with self.lock:
                                self.seq += 1
                                self.entries.append({'seq': self.seq, 'text': text})
                                if len(self.entries) > 2000:
                                    del self.entries[:500]
                except Exception as exc:
                    with self.lock:
                        self.error = str(exc)
                finally:
                    with self.lock:
                        self.status = 'stopped'

            self._poll_thread = threading.Thread(target=psk_file_worker, daemon=True)
            self._poll_thread.start()
            return
        if mode not in ('cw', 'cw_builtin'):
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} file decode is not implemented yet')
        if mode == 'cw':
            raise RuntimeError('fldigi cannot decode the app stream; choose CW (built-in)')
        with self.lock:
            if self._poll_thread is not None and not self._poll_thread.is_alive():
                self._poll_thread = None
            if self._feed_thread is not None and not self._feed_thread.is_alive():
                self._feed_thread = None
            if self.stream is not None or self._poll_thread is not None:
                raise RuntimeError('Digital decode is already running')
            self.mode = mode
            self.error = ''
            self.entries = []
            self.seq = 0
        x, fs = sf.read(str(path), dtype='float32', always_2d=True)
        x = x[:, 0]
        if fs != 48000:
            x = resample_poly(x, 48000, int(fs)).astype(np.float32)
        rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if x.size else 0.0
        if rms > 1e-7:
            x = np.clip(x * (0.1 / rms), -1.0, 1.0).astype(np.float32)
        self.device = str(path)
        self.stop_evt.clear()
        self.status = 'running'

        def worker():
            last_tone = float(tone_hz)
            seg = 48000 * 20
            step = 48000
            try:
                for i in range(0, x.size, seg):
                    if self.stop_evt.is_set():
                        break
                    part = x[i:i + seg]
                    note = _scan_cw_note(part, lo=lo, hi=hi) if part.size >= 48000 else None
                    sim = (min([last_tone, float(tone_hz)]) /
                           (max([last_tone, float(tone_hz)]) + 1e-9))
                    tone = last_tone
                    if note and (sim < 0.96 or note['median_mark_ms'] >= 20):
                        tone = float(note['tone_hz'])
                    last_tone = tone
                    dec = CWDecoder(48000, tone, wpm)
                    for k in range(0, part.size, step):
                        if self.stop_evt.is_set():
                            break
                        text = dec.process(part[k:k + step])
                        self.wpm = dec.wpm
                        if text:
                            with self.lock:
                                self.seq += 1
                                self.entries.append({'seq': self.seq, 'text': text})
                                if len(self.entries) > 2000:
                                    del self.entries[:500]
            except Exception as e:
                with self.lock:
                    self.error = str(e)
            finally:
                with self.lock:
                    if not self.stop_evt.is_set():
                        self.status = 'stopped'

        self._poll_thread = threading.Thread(target=worker, daemon=True)
        self._poll_thread.start()

    def start_stream(self, mode='cw_builtin', tone_hz=700.0, wpm=15.0, reverse=False):
        """Decode a stream fed with feed(); used for test files and captures."""
        with self.lock:
            if self.stream is not None or self._feed_thread is not None:
                raise RuntimeError('Digital decode is already running')
            if mode == 'cw_multi':
                import cwdit as _cwdit
                if not _cwdit.available():
                    raise RuntimeError('cw-dit is not installed')
                self.mode = mode
                self.device = 'stream'
                self.error = ''
                self.entries = []
                self.seq = 0
                self.status = 'running'
                self.stop_evt.clear()
                self._feed_q = queue.Queue(maxsize=128)
                self._multi_blocks = []
                self._multi_samples = 0
                self._multi_text = {}
                self._multi_started = set()
                self._multi_label = {}
                self._multi_last = 0.0

                def skim():
                    import tempfile
                    import soundfile as sf
                    while not self.stop_evt.is_set():
                        try:
                            block = self._feed_q.get(timeout=0.2)
                        except queue.Empty:
                            continue
                        self._multi_blocks.append(np.asarray(block, dtype=np.float32))
                        self._multi_samples += len(block)
                        while self._multi_samples > 48000 * 6 and self._multi_blocks:
                            drop = self._multi_blocks.pop(0)
                            self._multi_samples -= len(drop)
                        now = time.monotonic()
                        if now - self._multi_last < 2.0 or self._multi_samples < 48000 * 4.0:
                            continue
                        self._multi_last = now
                        audio = np.concatenate(self._multi_blocks)
                        fd, tmp = tempfile.mkstemp(suffix='.wav')
                        os.close(fd)
                        try:
                            sf.write(tmp, audio, 48000, subtype='PCM_16')
                            streams = _cwdit.decode(tmp, self.wpm or 15)
                        except Exception as e:
                            self.error = str(e)
                            continue
                        finally:
                            try:
                                os.unlink(tmp)
                            except OSError:
                                pass
                        for st in streams:
                            text = st['text'].strip()
                            if not text:
                                continue
                            hz = st['hz']
                            key = next((k for k in self._multi_text if abs(k - hz) <= 30), hz)
                            prev = self._multi_text.get(key, '')
                            new = text[len(prev):] if text.startswith(prev) else text
                            self._multi_text[key] = text
                            if not new.strip():
                                continue
                            m = re.findall(r'\bDE\s+([A-Z]{1,3}[0-9][A-Z]{1,3}[A-Z]?(?:/[A-Z0-9]{1,3})?)\b', text.upper())
                            label = m[-1] if m else f"{key} Hz"
                            if key not in self._multi_started or label != self._multi_label.get(key):
                                self._multi_started.add(key)
                                self._multi_label[key] = label
                                chunk = f"\n[{label}] {new.strip()}"
                            else:
                                chunk = new
                            with self.lock:
                                self.seq += 1
                                self.entries.append({'seq': self.seq, 'text': chunk})
                                if len(self.entries) > 2000:
                                    del self.entries[:500]
                self._feed_thread = threading.Thread(target=skim, daemon=True)
                self._feed_thread.start()
                return
            if mode in (*PSK_VARIANTS, 'rtty'):
                if mode == 'rtty':
                    from pydigi_vendor.rtty_streaming import StreamingRTTY as DecoderClass
                    decoder_factory = lambda: DecoderClass(tone_hz=tone_hz)
                else:
                    decoder_factory = lambda: _psk_receiver(mode, tone_hz, reverse=reverse)
                self.mode = mode
                self.device = 'stream'
                self.error = ''
                self.entries = []
                self.seq = 0
                self.status = 'running'
                self.stop_evt.clear()
                self._feed_q = queue.Queue(maxsize=128)
                # One NCO/bitclk/varicode instance per uninterrupted stream,
                # never one per HTTP audio chunk.
                self.decoder = decoder_factory()
                self._agc = 0.0

                def psk_worker():
                    try:
                        while not self.stop_evt.is_set():
                            try:
                                block = self._feed_q.get(timeout=0.2)
                            except queue.Empty:
                                continue
                            if self.stop_evt.is_set():
                                break
                            text = self.decoder.process(block)
                            if text:
                                with self.lock:
                                    self.seq += 1
                                    self.entries.append({'seq': self.seq, 'text': text})
                                    if len(self.entries) > 2000:
                                        del self.entries[:500]
                    except Exception as exc:
                        with self.lock:
                            self.error = str(exc)
                    finally:
                        with self.lock:
                            self.status = 'stopped'

                self._feed_thread = threading.Thread(target=psk_worker, daemon=True)
                self._feed_thread.start()
                return
            if mode not in ('cw', 'cw_builtin'):
                raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} stream decode is not implemented yet')
            if mode == 'cw':
                raise RuntimeError('fldigi cannot decode the app stream; choose CW (built-in)')
            self.mode = mode
            self.device = 'stream'
            self.error = ''
            self.entries = []
            self.seq = 0
            self.status = 'running'
            self.stop_evt.clear()
            self._feed_q = queue.Queue(maxsize=128)
            self._agc = 0.0
            decoders = {}
            texts = {}
            started = set()
            labels = {}
            buf = []
            buf_samples = 0
            last_scan = 0.0

            def label_for(hz):
                m = re.findall(r'\bDE\s+([A-Z]{1,3}[0-9][A-Z]{1,3}[A-Z]?(?:/[A-Z0-9]{1,3})?)\b',
                               texts.get(hz, '').upper())
                return m[-1] if m else f"{hz} Hz"

            def worker():
                nonlocal buf_samples, last_scan
                while not self.stop_evt.is_set():
                    try:
                        block = self._feed_q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if self.stop_evt.is_set():
                        break
                    block = np.asarray(block, dtype=np.float32)
                    buf.append(block)
                    buf_samples += len(block)
                    while buf_samples > 48000 * 6 and buf:
                        buf_samples -= len(buf.pop(0))
                    now = time.monotonic()
                    if (not decoders or now - last_scan > 2.5) and buf_samples >= 48000 * 4.0:
                        last_scan = now
                        audio = np.concatenate(buf)
                        import tempfile
                        import soundfile as sf
                        import cwdit as _cwdit
                        fd, tmp = tempfile.mkstemp(suffix='.wav')
                        os.close(fd)
                        try:
                            sf.write(tmp, audio, 48000, subtype='PCM_16')
                            found = _cwdit.decode(tmp, wpm)
                        except Exception:
                            found = []
                        finally:
                            try:
                                os.unlink(tmp)
                            except OSError:
                                pass
                        for st in found:
                            hz = st['hz']
                            if any(abs(hz - k) < 60 for k in decoders):
                                continue
                            bw = max(50.0, min(75.0, 1.5 * (float(wpm) / 1.2)))
                            dec = CWDecoder(48000, hz, wpm, bandwidth=bw)
                            dec.process(audio)
                            decoders[hz] = dec
                            texts[hz] = ''
                    for hz, dec in list(decoders.items()):
                        text = dec.process(block)
                        self.wpm = dec.wpm
                        if text:
                            texts[hz] = (texts.get(hz, '') + text)[-4000:]
                            label = label_for(hz)
                            if hz not in started or label != labels.get(hz):
                                started.add(hz)
                                labels[hz] = label
                                chunk = f"\n[{label}] {text}"
                            else:
                                chunk = text
                            with self.lock:
                                self.seq += 1
                                self.entries.append({'seq': self.seq, 'text': chunk})
                                if len(self.entries) > 2000:
                                    del self.entries[:500]
                with self.lock:
                    self.status = 'stopped'

            self._feed_thread = threading.Thread(target=worker, daemon=True)
            self._feed_thread.start()

    def feed(self, block):
        with self.lock:
            q = self._feed_q
        if q is None:
            raise RuntimeError('Digital stream feed is not running')
        x = np.asarray(block, dtype=np.float32)
        if self.mode != 'cw_multi':
            rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if x.size else 0.0
            if rms > 1e-7:
                self._agc = max(rms, getattr(self, '_agc', 0.0) * 0.999)
                gain = min(20.0, 0.1 / max(self._agc, 1e-7))
                x = np.clip(x * gain, -1.0, 1.0).astype(np.float32)
        try:
            q.put_nowait(x)
        except queue.Full:
            if self.mode in (*PSK_VARIANTS, 'rtty'):
                # Dropping any part of a continuous digital audio stream can
                # invalidate differential phase and symbol-clock alignment.
                # Do not hide this as a cleanly decoded contact.
                self.error = f'{self.mode.upper()} input queue overflow: audio dropped; restart decoder to resync'

    def stop(self):
        self.stop_evt.set()
        if self._poll_thread is not None:
            self._poll_thread.join(timeout=1.0)
            self._poll_thread = None
        if self._feed_thread is not None:
            self._feed_thread.join(timeout=1.0)
            self._feed_thread = None
            self._feed_q = None
        self._adapter = None
        with self.lock:
            if self.stream is not None:
                self.stop_evt.set()
                try:
                    self.stream.stop()
                    self.stream.close()
                finally:
                    self.stream = None
            self.status = 'stopped'

    def set_wpm(self, wpm):
        if isinstance(self.decoder, CWDecoder):
            self.decoder.set_hint(wpm)

    def text_since(self, since=0):
        with self.lock:
            return [e for e in self.entries if e['seq'] > int(since)]


class Transmitter:
    """CW, RTTY and all four PSK variants with automatic radio TX audio."""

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
        self._ptt_owned = False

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
        if mode == 'cw':
            audio = cw_encode(text, wpm=wpm, tone_hz=tone_hz, sample_rate=48000)
        elif mode in PSK_VARIANTS:
            from pydigi_vendor.transmit import psk_encode
            audio = psk_encode(
                text, modulation='qpsk' if mode.startswith('qpsk') else 'bpsk',
                speed=63 if mode.endswith('63') else 31, tone_hz=tone_hz,
                sample_rate=48000, max_seconds=self.HARD_LIMIT_S-1)
        elif mode == 'rtty':
            from pydigi_vendor.transmit import rtty_encode
            audio = rtty_encode(text, tone_hz=tone_hz, sample_rate=48000,
                                max_seconds=self.HARD_LIMIT_S-1)
        else:
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} transmit is not implemented')
        if use_ptt:
            # TX chooses the radio audio interface itself; never depend
            # on an extra UI selector. Ignore a legacy device request
            # when keying RF, to prevent silently routing to speakers.
            device_id = preferred_tx_output(sd)
        else:
            # No-RF audio preview: the current system default is useful.
            device_id = None if device_id in (None, '', -1) else int(device_id)
        # Validate the actual destination BEFORE asserting radio PTT.
        sd.check_output_settings(device=device_id, channels=1,
                                 samplerate=48000, dtype='float32')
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
            self._ptt_owned = False

        def worker():
            try:
                if use_ptt:
                    if not self.ptt.key(True):
                        raise RuntimeError('PTT failed: ' + (self.ptt.last_error or 'flrig not reachable'))
                    self._ptt_owned = True
                time.sleep(0.20)  # Let radio USB-D transmit path settle.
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
                if self._ptt_owned:
                    self.ptt.key(False)
                    self._ptt_owned = False
                with self.lock:
                    self.active = False
                    self._stream = None

        self._thread = threading.Thread(target=worker, daemon=True)
        self._thread.start()

    def stop(self):
        self._abort.set()
        if self._ptt_owned:
            self.ptt.key(False)
            self._ptt_owned = False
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
