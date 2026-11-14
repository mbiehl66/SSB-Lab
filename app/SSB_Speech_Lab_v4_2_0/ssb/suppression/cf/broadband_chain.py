"""Experimental, independent/reorderable offline speech enhancement stages.

Spectral: conservative Wiener-like spectral subtraction.
Mask: estimated soft time-frequency speech-presence mask (NOT an ideal mask).
Multi: regularized two-frame Wiener estimator with non-overlapping past STFT
       frame; uses estimated complex inter-frame covariance.

These are prototypes intended for controlled intelligibility comparisons; no
claims of SNR improvement on real HF speech are made.
"""
from __future__ import annotations
import numpy as np
from scipy import signal, ndimage

STAGE_IDS = ('spectral', 'mask', 'multi')
EPS = 1e-11


def validate_chain(order, enabled, strength):
    if (not isinstance(order, list) or len(order) != len(STAGE_IDS)
            or set(order) != set(STAGE_IDS) or any(type(v) is not str for v in order)):
        raise ValueError('chain_order must be a permutation of spectral, mask, multi')
    if not isinstance(enabled, dict) or not isinstance(strength, dict):
        raise ValueError('chain_enabled and chain_strength must be objects')
    for key in STAGE_IDS:
        if type(enabled.get(key)) is not bool:
            raise ValueError(f'chain_enabled.{key} must be boolean')
        val = strength.get(key)
        if type(val) not in (int, float) or not np.isfinite(val) or not 0 <= val <= 1:
            raise ValueError(f'chain_strength.{key} must be between 0 and 1')
    return list(order), dict(enabled), {k: float(strength[k]) for k in STAGE_IDS}


def _noise_estimate(p, n, smooth, initialized):
    """Past-only adaptive noise PSD (does not exploit oracle clean speech)."""
    if not initialized:
        n[:] = p
        smooth[:] = p
    else:
        smooth[:] = .85 * smooth + .15 * p
        ratio = smooth / np.maximum(n, EPS)
        speed = np.where(ratio < 1, .035,
                         np.where(ratio < 1.6, .014, np.where(ratio < 2.5, .003, .0003)))
        n[:] = np.maximum(EPS, n + speed * (smooth - n))
    return n, smooth


def run_chain(x: np.ndarray, sr: int, order, enabled, strength, *, return_stages=False):
    order, enabled, strength = validate_chain(order, enabled, strength)
    x = np.asarray(x, np.float32)
    if not any(enabled[k] and strength[k] > 0 for k in order):
        return (x.copy(), {}) if return_stages else x.copy()
    # Fixed, short analysis window independent of the narrow-notch FFT length.
    N = 1024
    H = 256
    _, _, z = signal.stft(x, fs=sr, window='hann', nperseg=N,
                          noverlap=N-H, boundary='zeros', padded=True)
    S = np.asarray(z.T.copy(), dtype=np.complex128)
    nframes, bins = S.shape
    # Noise windows at least one FFT apart have no shared white-noise samples.
    lag = N // H
    per_stage = {}
    for stage in order:
        if not enabled[stage] or strength[stage] <= 0:
            continue
        intensity = strength[stage]
        noise = np.zeros(bins, np.float64)
        smooth = np.zeros(bins, np.float64)
        p0 = np.zeros(bins, np.float64)
        p1 = np.zeros(bins, np.float64)
        cov = np.zeros(bins, np.complex128)
        history = np.zeros((lag, bins), np.complex128)
        smgain = np.ones(bins, np.float64)
        output = np.empty_like(S)
        for t in range(nframes):
            cur = S[t]
            power = np.abs(cur)**2 + EPS
            _noise_estimate(power, noise, smooth, t > 0)
            if stage == 'spectral':
                over = 5.0 * intensity**1.5
                floor = 10**(-30*intensity/20)
                raw = np.sqrt(np.maximum(0.0, 1 - over*noise/np.maximum(smooth, EPS)))
                g = np.maximum(floor, raw)
                smgain = .75*smgain + .25*g
                output[t] = cur * smgain
            elif stage == 'mask':
                # Empirical speech-presence proxy from per-bin excess energy.
                # This is an ESTIMATED soft mask, not clean-reference ideal masking.
                energy = ndimage.uniform_filter1d(power, size=5, mode='nearest')
                snr_db = 10*np.log10(np.maximum(energy,EPS)/np.maximum(noise,EPS))
                p_speech = 1/(1 + np.exp(-np.clip((snr_db-2)/2.2, -30, 30)))
                floor = 10**(-25*intensity/20)
                g = 1-intensity*(1-np.maximum(floor, p_speech))
                smgain = .55*smgain + .45*g
                output[t] = cur * smgain
            else:
                old = history[t % lag].copy()
                if t == 0:
                    p0[:] = power
                    p1[:] = power
                else:
                    a = .025
                    p0[:] = (1-a)*p0 + a*power
                    p1[:] = (1-a)*p1 + a*(np.abs(old)**2+EPS)
                    if t >= lag:
                        cov[:] = (1-a)*cov + a*(cur*np.conjugate(old))
                history[t % lag] = cur
                if t < lag:
                    output[t] = cur
                else:
                    # E[St Yt*] = P0-N; E[St Ypast*] = C for uncorrelated
                    # time frames of stationary additive white noise.
                    # Regularization makes inverse stable on low-power bins.
                    det = np.maximum(p0*p1 - np.abs(cov)**2, 0)
                    det = det + .08*np.maximum(p0*p1, EPS)
                    a0 = ((p0-noise)*p1-np.abs(cov)**2)/det
                    b = (noise*cov)/det
                    a0 = np.clip(a0,0,1)
                    b = b*np.minimum(1, .75/(np.abs(b)+EPS))
                    full = a0*cur + b*old
                    output[t] = (1-intensity)*cur + intensity*full
        S = output
        per_stage[stage] = S.copy() if return_stages else None
    _, result = signal.istft(S.T, fs=sr, window='hann', nperseg=N,
                             noverlap=N-H, input_onesided=True, boundary=True)
    result = np.pad(result[:len(x)], (0,max(0,len(x)-len(result)))).astype(np.float32)
    return (result, per_stage) if return_stages else result
