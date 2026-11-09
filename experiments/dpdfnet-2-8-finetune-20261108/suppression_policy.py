"""Frozen, WER/WRR-aware experimental DPDFNet post-model suppression ceilings.

Research evidence: SSB-Lab experiments/dpdf-ceiling-tradeoff-20261106/FINAL_REPORT.md.
The +10 dB ceiling is extrapolated from +5 dB (NOT independently validated).
Ceilings are post-model STFT magnitude floors, NOT DPDFNet native controls and
NOT a license for more aggressive neural suppression during training.
SNRs in paired simulated data are known by construction (oracle); never treat
this as a functioning automatic SNR classifier on live radio.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import stft, istft, resample_poly

# Maximum allowed nominal post-model attenuation, dB. A cap15 is a 15dB
# attenuation ceiling (15dB lower bound on the STFT magnitude vs. input).
# -10 is a cautious extrapolation: no independent cap study exists there.
MAX_ATTENUATION_DB = {-10: 15., -5: 15., 0: 20., 5: 30., 10: 30.}
SNR_WEIGHTS = {-10: .05, -5: .35, 0: .35, 5: .20, 10: .05}
SNRS = tuple(sorted(MAX_ATTENUATION_DB))
assert abs(sum(SNR_WEIGHTS.values()) - 1) < 1e-10


def ceiling_db(snr_db):
    """Map test SNR to the frozen, conservative upper bound, without interpolation.

    This is for a *known-SNR research benchmark*; deployment needs a validated
    SNR/noise estimate and independent listening/WRR calibration.
    """
    snr = float(snr_db)
    if snr <= -5:
        return 15.
    if snr <= 0:
        return 20.
    return 30.  # 5 and 10 dB: +10 cap remains provisional.


def suppression_floor(raw, enhanced, cap_db, sample_rate=8000):
    """Replicate the prior 16-kHz, 512-point/128-hop STFT magnitude floor.

    Only enhanced phase is used; this is not time-domain dry mixing. It may
    nevertheless alter speech, so compare with the uncapped counterpart.
    """
    cap = float(cap_db)
    if not np.isfinite(cap) or cap <= 0:
        raise ValueError('cap_db must be positive finite dB')
    raw = np.asarray(raw, np.float32).reshape(-1)
    enhanced = np.asarray(enhanced, np.float32).reshape(-1)
    if raw.shape != enhanced.shape or not (np.isfinite(raw).all() and np.isfinite(enhanced).all()):
        raise ValueError('Non-finite or length-mismatched audio')
    if sample_rate != 8000:
        raise ValueError('Expected 8-kHz input/output audio')
    # Match the 16-kHz analysis previously validated, including 32ms windows.
    x = resample_poly(raw, 2, 1).astype(np.float32)
    y = resample_poly(enhanced, 2, 1).astype(np.float32)
    fs = 16000
    _, _, X = stft(x, fs=fs, nperseg=512, noverlap=512-128, boundary='zeros')
    _, _, Y = stft(y, fs=fs, nperseg=512, noverlap=512-128, boundary='zeros')
    Z = np.maximum(np.abs(Y), np.abs(X)*10**(-cap/20)) * np.exp(1j*np.angle(Y))
    _, output = istft(Z, fs=fs, nperseg=512, noverlap=512-128, boundary=True)
    output = output[:len(x)]
    if len(output) < len(x):
        output = np.pad(output, (0, len(x)-len(output)))
    out = resample_poly(output, 1, 2).astype(np.float32)
    if len(out) < len(raw):
        out = np.pad(out, (0, len(raw)-len(out)))
    out = out[:len(raw)]
    if not np.isfinite(out).all():
        raise ValueError('Non-finite STFT floor output')
    return out


def weighted_wrr(by_snr):
    """Primary checkpoint selection target: prespecified SNR-weighted WRR %.

    WRR = 100*(N-S-D)/N; insertions MUST additionally be reported via WER.
    """
    if set(by_snr) != set(SNR_WEIGHTS):
        raise ValueError(f'Expected buckets {sorted(SNR_WEIGHTS)}, got {sorted(by_snr)}')
    return sum(float(by_snr[s]) * SNR_WEIGHTS[s] for s in SNR_WEIGHTS)