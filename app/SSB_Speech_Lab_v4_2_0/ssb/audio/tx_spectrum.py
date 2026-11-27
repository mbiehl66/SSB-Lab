"""Read-only diagnostic tap of PCM actually handed to app-owned TX streams."""
from collections import deque
import time
import numpy as np

# Each producer publishes independent immutable copies. No FFT, I/O or
# waiting on a consumer in the PortAudio callback. Keep only recent blocks.
_frames = deque(maxlen=16)
RATE = 48000
NFFT = 4800
MAX_HZ = 3500

def observe_tx(samples, source):
    try:
        x = np.array(samples, dtype=np.float32, copy=True).reshape(-1)
        if x.size:
            _frames.append((time.monotonic(), source, x))
    except Exception:
        # A diagnostic must never interfere with transmitting or unkeying.
        pass

def tx_spectrum(now=None):
    now = time.monotonic() if now is None else now
    # deque.copy gives a bounded snapshot without locking the audio callback.
    frames = [(ts, source, x) for ts, source, x in _frames.copy()
              if 0 <= now-ts <= .22]
    if not frames:
        return {'source': None, 'points': None, 'bin_hz': 10}
    source = frames[-1][1]
    # Peak across recent short windows so CW dits remain visible between polls.
    spectra = []
    for _, kind, x in frames:
        if kind != source or x.size < 8 or not np.isfinite(x).all():
            continue
        w = np.blackman(x.size)
        # Match Web Audio's Blackman-windowed FFT magnitude normalization.
        mag = np.abs(np.fft.rfft(x*w, n=NFFT)) / x.size
        spectra.append(20*np.log10(np.maximum(mag[:MAX_HZ//10+1], 1e-6)))
    if not spectra:
        return {'source': None, 'points': None, 'bin_hz': 10}
    return {'source': source, 'points': np.round(np.max(spectra,axis=0),1).tolist(),
            'bin_hz': 10}
