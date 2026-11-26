"""Native streaming PSK and RTTY receiver lifecycle.

The session owns audio threads/queues. This module owns modem construction,
stateful sample processing and output conversion, independent of HTTP and UI.
"""
from __future__ import annotations

from .psk import PSK_VARIANTS, psk_receiver
from .rtty import rtty_receiver

NATIVE_RX_MODES = (*PSK_VARIANTS, 'rtty', 'rtty_pair', 'rtty_selective', 'rtty_locked')


def estimate_native_tone(audio, mode, approximate_hz, sample_rate=48000):
    """Acquire ONE signal within an approximate RX click, without modem AFC.

    Welch-averaged RF/AF spectral evidence is used once, *before* decoder
    initialization. This does not feed the unsafe upstream PSK PhaseAFC.
    For RTTY use the two 170-Hz-separated tones; for PSK use integrated
    energy across the data bandwidth (not an unreliable tallest FFT bin).
    If the evidence is weak, retain the operator's approximate frequency.
    """
    import numpy as np
    from scipy.signal import welch

    approximate = float(np.clip(approximate_hz, 200, 2900))
    x = np.asarray(audio, dtype=np.float64).reshape(-1)
    if len(x) < int(sample_rate*0.45) or not np.isfinite(x).all():
        return approximate, 0.0, False
    freqs, powers = welch(x, fs=sample_rate, nperseg=min(16384,len(x)),
                          noverlap=min(8192,len(x)//2), detrend='constant')
    powers = np.maximum(powers, 1e-24)
    spacing = float(freqs[1]-freqs[0])
    radius = 170 if mode == 'rtty' else 110
    lo = max(200, int(approximate-radius))
    hi = min(2900, int(approximate+radius))
    if hi <= lo:
        return approximate, 0.0, False
    candidates = np.arange(lo, hi+1, 1.0)
    # Estimate noise from the neighbourhood, excluding DC; a robust floor
    # prevents amplitude variations between files from changing thresholds.
    vicinity = powers[(freqs>=max(150,lo-190)) & (freqs<=min(3400,hi+190))]
    floor = max(float(np.percentile(vicinity, 35)), 1e-23) if vicinity.size else 1e-23

    if mode == 'rtty':
        # Median-power neighbourhoods of MARK and SPACE. Only a genuine
        # alternating pair can lock; a lone idle MARK does not mis-tune RX.
        def tone_power(centres):
            offsets = np.arange(-7, 8, 3.0)
            return sum(np.interp(centres+offset, freqs, powers) for offset in offsets)
        mark = tone_power(candidates-85)
        space = tone_power(candidates+85)
        score = np.minimum(mark, space)
        background = floor*5
        quality = 10*np.log10(np.maximum(score, 1e-23)/background)
        proximity = np.exp(-0.5*((candidates-approximate)/125.0)**2)
    else:
        baud = 62.5 if str(mode).endswith('63') else 31.25
        # Integrate the full PSK main lobe, not its varying phase-keyed peaks.
        offsets = np.linspace(-0.55*baud, 0.55*baud, 11)
        score = sum(np.interp(candidates+offset, freqs, powers) for offset in offsets)
        background = floor*len(offsets)
        quality = 10*np.log10(np.maximum(score,1e-23)/background)
        proximity = np.exp(-0.5*((candidates-approximate)/85.0)**2)
    weighted = score*proximity
    best = int(np.argmax(weighted))
    confidence = float(quality[best])
    if confidence < (6.5 if mode == 'rtty' else 7.0):
        return approximate, confidence, False
    return float(candidates[best]), confidence, True


class AutoTunedNativeReceiver:
    """One-time spectral acquisition, then uninterrupted native modem state.

    An initial 1.25 s of samples is replayed once into the decoder after
    locking. Subsequent chunks pass unchanged; no resynchronization, sample
    drop, NCO jump or permanent PSK AFC integrator is involved.
    """

    def __init__(self, mode, tone_hz, reverse=False, qpsk_tracking=False):
        import numpy as np
        self.mode = mode
        self.approximate_hz = float(tone_hz)
        self.tone_hz = float(tone_hz)
        self.reverse = reverse
        self.qpsk_tracking = qpsk_tracking
        self.sample_rate = 48000
        self.wpm = 0.0
        self.tune_state = 'acquiring'
        self.quality_db = 0.0
        self._buffer = []
        self._samples = 0
        self._receiver = None

    def _lock(self):
        import numpy as np
        if self._receiver is not None:
            return ''
        samples = np.concatenate(self._buffer) if self._buffer else np.empty(0,dtype=np.float32)
        hz, confidence, found = estimate_native_tone(samples,self.mode,self.approximate_hz)
        self.tone_hz = hz
        self.quality_db = confidence
        self.tune_state = 'locked' if found else 'approximate'
        self._receiver = build_receiver(self.mode,hz,self.reverse,
                                        self.qpsk_tracking,auto_tune=False)
        self.decoder = getattr(self._receiver,'decoder',None)
        self._buffer.clear()
        return self._receiver.process(samples) if samples.size else ''

    def process(self, samples):
        import numpy as np
        if self._receiver is not None:
            return self._receiver.process(samples)
        x = np.asarray(samples,dtype=np.float32).reshape(-1)
        if x.size:
            self._buffer.append(x.copy())
            self._samples += x.size
        if self._samples >= int(1.25*self.sample_rate):
            return self._lock()
        return ''

    def finish(self):
        """Flush short recordings rather than losing the initial buffer."""
        return self._lock() if self._receiver is None else ''

    def diagnostics(self):
        return {'tone_hz':self.tone_hz,'requested_hz':self.approximate_hz,
                'state':self.tune_state,'quality_db':round(self.quality_db,1),
                'afc_enabled':False}


def build_receiver(mode, tone_hz=1000.0, reverse=False, qpsk_tracking=False,
                   auto_tune=False):
    if mode not in NATIVE_RX_MODES:
        raise ValueError('Unsupported native receive mode: ' + str(mode))
    if not mode.startswith('qpsk') and qpsk_tracking:
        raise ValueError('QPSK tracking requires QPSK')
    if mode.startswith('rtty') and mode != 'rtty' and auto_tune:
        raise ValueError('Locked RTTY variants require manual receiver centre')
    if auto_tune:
        return AutoTunedNativeReceiver(mode,tone_hz,reverse,qpsk_tracking)
    if mode in PSK_VARIANTS:
        return psk_receiver(mode, tone_hz, reverse, qpsk_tracking=qpsk_tracking)
    if mode == 'rtty_pair':
        from .rtty_pair_frame import PairFrameRTTY
        return PairFrameRTTY(tone_hz=tone_hz)
    if mode == 'rtty_selective':
        from .rtty_selective import SelectiveRttyStream
        return SelectiveRttyStream(tone_hz=tone_hz)
    if mode == 'rtty_locked':
        from .rtty_contest import ContestRttyStream
        return ContestRttyStream(tone_hz=tone_hz)
    return rtty_receiver(tone_hz)


def decode_block(receiver, block):
    """One decoder instance must handle every block of a continuous stream."""
    return receiver.process(block)
