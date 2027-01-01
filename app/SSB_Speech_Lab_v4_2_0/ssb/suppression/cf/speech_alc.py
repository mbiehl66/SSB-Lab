"""Conservative level-dependent ALC for OFFLINE neural SSB enhancement.

This is a speech-level *controller*, not source separation or speech detection.
It cannot recover weak syllables suppressed by the neural model. Operates in
10-ms windows; lower desired gain for louder windows responds more quickly
than upward changes. Hold/return behaviour avoids rapid noise pumping during
pauses. The silence gate is an amplitude-only safeguard, not a trained VAD.
"""
from __future__ import annotations
import math
import numpy as np


def speech_alc(
    audio: np.ndarray,
    fs: int,
    strength: float = 50.0,
    target_dbfs: float = -26.0,
    max_boost_db: float = 9.0,
    max_cut_db: float = 15.0,
    quiet_gate_dbfs: float = -53.0,
    attack_ms: float = 45.0,
    release_ms: float = 450.0,
    quiet_hold_ms: float = 300.0,
) -> tuple[np.ndarray, dict]:
    """Return gain-controlled audio, diagnostics.

    strength: 0..100 sets proportion of the requested dB compensation.
    No changes whatsoever at 0, including no clipping protection.
    Noise-only stretches below quiet_gate_dbfs do not induce gain increases;
    instead the gain is held briefly, then drifts toward unity.
    """
    if fs <= 0 or not (0 <= strength <= 100):
        raise ValueError('Invalid sample rate or ALC strength')
    if not (-45.0 <= target_dbfs <= -12.0):
        raise ValueError('ALC target must be between -45 and -12 dBFS')
    if not (0.0 <= max_boost_db <= 24.0 and 0.0 <= max_cut_db <= 24.0):
        raise ValueError('ALC maximum boost/cut outside 0..24 dB range')
    if not (-80 <= quiet_gate_dbfs <= -20):
        raise ValueError('Invalid quiet gate level')
    if not (5 <= attack_ms <= 1000 and 10 <= release_ms <= 5000):
        raise ValueError('Invalid ALC attack/release')
    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    if strength == 0 or len(x) == 0:
        return x.copy(), {'alc_enabled': False, 'mean_gain_db': 0.0,
                          'min_gain_db': 0.0, 'max_gain_db': 0.0, 'limited_samples': 0}
    if not np.all(np.isfinite(x)):
        raise ValueError('Audio contains non-finite samples')

    hop = max(1, int(round(fs * 0.010)))
    count = (len(x) + hop - 1) // hop
    padded = np.pad(x.astype(np.float64), (0, count*hop - len(x)))
    frames = padded.reshape(count, hop)
    rms = np.sqrt(np.mean(frames*frames, axis=1) + 1e-14)
    level = 20*np.log10(np.maximum(rms, 1e-9))

    # Frame-level slow envelope smooths impulsive instantaneous excursions.
    smooth_level = float(level[0])
    level_alpha = 1 - math.exp(-10.0/30.0)
    gain_db = 0.0
    gains_db = np.zeros(count, dtype=np.float64)
    quiet_frames = 0
    hold_frames = int(round(quiet_hold_ms/10.0))
    fall_alpha = 1 - math.exp(-10.0/attack_ms)
    rise_alpha = 1 - math.exp(-10.0/release_ms)
    relax_alpha = 1 - math.exp(-10.0/1400.0)
    active_frames = 0
    for i in range(count):
        smooth_level += (float(level[i]) - smooth_level) * level_alpha
        if smooth_level >= quiet_gate_dbfs:
            active_frames += 1
            quiet_frames = 0
            desired = np.clip(target_dbfs - smooth_level, -max_cut_db, max_boost_db)
            desired *= strength / 100.0
            alpha = fall_alpha if desired < gain_db else rise_alpha
            gain_db += alpha * (desired - gain_db)
        else:
            quiet_frames += 1
            if quiet_frames > hold_frames:
                gain_db += relax_alpha * (0 - gain_db)
        gains_db[i] = gain_db

    # Interpolate between 10-ms gain decisions to avoid gain discontinuities.
    t = np.arange(len(x), dtype=np.float64)
    centers = np.minimum((np.arange(count) + .5)*hop, max(len(x)-1,0))
    gain_full = np.interp(t, centers, gains_db, left=gains_db[0], right=gains_db[-1])
    gain = 10.0**(gain_full/20)
    y = x.astype(np.float64)*gain
    # Peak ceiling catches sample excursions after gain. It is deliberately
    # infrequent for normal input: it is a safety device, not a compressor.
    limited = int(np.count_nonzero(np.abs(y) > .97))
    if limited:
        y = np.clip(y, -.97, .97)
    return y.astype(np.float32), {
        'alc_enabled': True,
        'mean_gain_db': round(float(np.mean(gains_db)), 2),
        'min_gain_db': round(float(np.min(gains_db)), 2),
        'max_gain_db': round(float(np.max(gains_db)), 2),
        'active_pct': round(float(100*active_frames/max(count,1)), 1),
        'limited_samples': limited,
    }
