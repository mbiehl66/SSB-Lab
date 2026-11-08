"""Experimental causal frequency/SNR-dependent RNNoise gain floor.

Verified with custom 8-kHz 32-band spectral features in the 2026-11-08
SSB Lab independent eight-speaker study. Does not use clean targets,
test SNR labels or QSB flags. Returns per-time/per-FFT-bin gain floors.

Not a standalone Xiph RNNoise model and not an authorized production preset.
See ADAPTIVE_FLOOR_CONFIRMATION_8CLIPS.md.

This module's functions and constants reproduce the adaptive_floor and
floor_profile implementations in the packaged evaluate_adaptive.py.
"""
import numpy as np

SR = 8000
SPEC = 129
FLOOR_BASE = 0.10
FLOOR_LOW_MAX = 0.48
FLOOR_HIGH_MAX = 0.28
FLOOR_CROSSOVER_START = 1300.
FLOOR_CROSSOVER_END = 1500.
POSTERIOR_MID_DB = 3.0
POSTERIOR_SCALE_DB = 2.5
FLOOR_RISE = 0.18
FLOOR_FALL = 0.025
NOISE_HISTORY_FRAMES = 300


def floor_profile(frequencies):
    low = np.clip(
        (FLOOR_CROSSOVER_END - frequencies) /
        (FLOOR_CROSSOVER_END - FLOOR_CROSSOVER_START), 0, 1
    )
    return FLOOR_HIGH_MAX + (FLOOR_LOW_MAX - FLOOR_HIGH_MAX) * low


def adaptive_floor(mp, band, sr=SR):
    """Return causal 32-band-power-derived floor, shape [frames, 129].

    mp is non-oracle mixture power [frames,32]; band is the exact 32x129
    triangular filterbank used by the 8-kHz training frontend. A 10-ms hop
    is assumed. Track past 300 frames, update quantile every 20 frames.
    """
    mp = np.asarray(mp)
    band = np.asarray(band)
    assert mp.ndim == 2 and mp.shape[1] == 32
    assert band.shape == (32, SPEC)
    nframes = mp.shape[0]
    if not nframes:
        return np.empty((0, SPEC), np.float32)

    noise = np.maximum(mp[0].astype(np.float64), 1e-7)
    posterior = np.zeros_like(mp, dtype=np.float64)
    history = []
    for t in range(nframes):
        history.append(mp[t].astype(np.float64))
        if len(history) > NOISE_HISTORY_FRAMES:
            history.pop(0)
        if t < 30 or t % 20 == 0:
            if len(history) >= 30:
                q = np.quantile(np.asarray(history), .45, axis=0)
                if t < 200:
                    noise = np.maximum(q, 1e-7)
                else:
                    delta = q - noise
                    noise = np.maximum(noise + np.where(delta < 0, .14, .015)*delta, 1e-7)
        ratio = np.maximum(mp[t], 1e-9) / np.maximum(noise, 1e-7)
        posterior[t] = 10 * np.log10(np.maximum(ratio, 1e-7))

    freqs = np.fft.rfftfreq(256, 1 / sr)
    cap = floor_profile(freqs)
    db = (posterior @ band) / np.maximum(band.sum(0), 1e-8)
    gate = 1 / (1 + np.exp(-np.clip((db-POSTERIOR_MID_DB) /
                                  POSTERIOR_SCALE_DB, -30, 30)))
    desired = (FLOOR_BASE + (cap[None,:]-FLOOR_BASE)*gate).astype(np.float32)
    smoothed = np.empty_like(desired)
    running = desired[0].copy()
    for t in range(nframes):
        rate = np.where(desired[t] >= running, FLOOR_RISE, FLOOR_FALL)
        running = running + rate * (desired[t] - running)
        smoothed[t] = running
    return smoothed


def apply_floor(predicted, adaptive):
    """Frame-aligned 129-bin gain masks; suppressor gain is never reduced."""
    predicted = np.asarray(predicted)
    adaptive = np.asarray(adaptive)
    assert predicted.shape == adaptive.shape
    return np.maximum(adaptive, np.minimum(1., predicted))
