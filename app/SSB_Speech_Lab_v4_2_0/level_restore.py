"""Post-DSP level restoration referenced to the ORIGINAL noisy audio.

RMS uses noise + speech (as requested), not a speech-only/VAD estimate.
Offline gain is constant throughout the file; do not normalize frames
independently because that creates pumping. Safeguard against clipping.
"""
from __future__ import annotations
import numpy as np


def restore_rms(processed, noisy_reference, output_gain=1.0, peak_limit=.96, max_boost_db=24.0):
    y = np.asarray(processed, dtype=np.float64)
    src = np.asarray(noisy_reference, dtype=np.float64)
    if y.shape != src.shape:
        raise ValueError('Processed and reference signals must have identical shapes')
    rms_src = float(np.sqrt(np.mean(src ** 2))) if len(src) else 0.0
    rms_y = float(np.sqrt(np.mean(y ** 2))) if len(y) else 0.0
    desired = (rms_src / max(rms_y, 1e-10)) * output_gain if rms_src else output_gain
    desired = min(desired, 10**(max_boost_db/20))
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    safe_gain = min(desired, peak_limit/max(peak,1e-12))
    out = np.asarray(y*safe_gain, np.float32)
    rms_out = float(np.sqrt(np.mean(out.astype(np.float64)**2))) if len(out) else 0.0
    return out, {
        'input_rms_dbfs': 20*np.log10(max(rms_src,1e-10)),
        'processed_rms_before_dbfs': 20*np.log10(max(rms_y,1e-10)),
        'output_rms_dbfs': 20*np.log10(max(rms_out,1e-10)),
        'applied_gain_db': 20*np.log10(max(safe_gain,1e-10)),
        'target_met': bool(rms_out >= rms_src * (1-1e-5)) if output_gain == 1 else bool(rms_out >= rms_src*output_gain*(1-1e-5)),
        'limited_by_peak_or_boost': bool(safe_gain < desired - 1e-7),
        'reference': 'RMS of original noisy waveform; includes speech and noise',
    }
