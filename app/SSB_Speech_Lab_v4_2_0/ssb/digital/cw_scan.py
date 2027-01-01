"""CW tone search and radio audio-input selection."""
from __future__ import annotations
import queue
import time
import numpy as np
from scipy.signal import stft
from ssb.audio.pa_lifecycle import PA_LOCK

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
            with PA_LOCK:
                rec = sd.rec(int(seconds * sr), samplerate=sr, channels=1, dtype='float32', device=device)
            sd.wait()
            x = rec[:, 0]
    return _scan_cw_note(np.asarray(x, dtype=np.float64)[: int(seconds * sr)], sr, lo, hi)

def preferred_input():
    """The radio's USB audio input, matching the SSB live path."""
    import re
    import sounddevice as sd
    try:
        for i, d in enumerate(sd.query_devices()):
            if d['max_input_channels'] > 0 and re.search(r'USB\s+Audio\s+CODEC|IC-7300|USB PnP', d['name'], re.I):
                return i
    except Exception:
        pass
    return None
