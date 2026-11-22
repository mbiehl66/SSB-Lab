"""DeepCW multi-carrier candidate detection and frequency separation."""
from __future__ import annotations
import math
import numpy as np
from .deepcw_constants import (PILEUP_MAX_PEAKS, PILEUP_FILTER_WIDTH_HZ,
    PILEUP_WINDOW_SECONDS, SIDEBAND_MASK_HZ, SIDEBAND_MASK_DB,
    PILEUP_RELEASE_SNR_DB, PROMINENCE_SEARCH_BINS, MIN_PROMINENCE_DB,
    MAX_CANDIDATE_DYNAMIC_RANGE_DB)
from .deepcw_model import _hann

def _percentile(values, fraction):
    if values.size == 0:
        return 0.0
    index = int(min(values.size - 1, max(0, math.floor(fraction * (values.size - 1)))))
    return float(values[index])


def _select_separated(candidates, max_candidates=PILEUP_MAX_PEAKS,
                      min_separation_hz=PILEUP_FILTER_WIDTH_HZ):
    selected = []
    for candidate in candidates:
        if len(selected) >= max_candidates:
            break
        if all(abs(current['frequency'] - candidate['frequency']) >= min_separation_hz
               for current in selected):
            selected.append(candidate)
    return selected


def _detect_candidates(samples, rate, min_hz=100.0, max_hz=3000.0):
    from scipy.ndimage import maximum_filter1d
    rate = int(rate)
    window_samples = min(samples.size, PILEUP_WINDOW_SECONDS * rate)
    if window_samples < 1024:
        return []
    samples = np.asarray(samples[-window_samples:], dtype=np.float32)
    fft_size = 4096 if rate >= 48000 else 1024
    hop = max(1, rate // 50)
    bin_hz = rate / fft_size
    min_bin = max(1, math.ceil(min_hz / bin_hz))
    max_bin = min(fft_size // 2 - 1, math.floor(max_hz / bin_hz))
    frames = 1 + (samples.size - fft_size) // hop
    if frames <= 0 or max_bin < min_bin:
        return []
    view = np.lib.stride_tricks.sliding_window_view(samples, fft_size)[::hop][:frames]
    spectrum = np.fft.rfft(view * _hann(fft_size), axis=1)
    powers = (np.abs(spectrum[:, min_bin:max_bin + 1]) ** 2).astype(np.float64)

    noise_power = float(np.median(powers))
    if not noise_power > 0:
        return []
    sorted_columns = np.sort(powers, axis=0)
    index = int(math.floor(0.9 * (frames - 1)))
    on_power = sorted_columns[index]
    snr = 10 * np.log10(np.maximum(on_power, 1e-12) / max(noise_power, 1e-12))

    mask_bins = math.ceil(SIDEBAND_MASK_HZ / bin_hz)
    local = maximum_filter1d(snr, size=2 * mask_bins + 1, mode='nearest')
    snr = np.where(local > snr + SIDEBAND_MASK_DB, 0.0, snr)

    bins = snr.size
    candidates = []
    for index in range(1, bins - 1):
        if snr[index] < PILEUP_RELEASE_SNR_DB:
            continue
        if snr[index] < snr[index - 1] or snr[index] < snr[index + 1]:
            continue
        left_floor = float(np.min(snr[max(0, index - PROMINENCE_SEARCH_BINS):index + 1]))
        right_floor = float(np.min(snr[index:min(bins, index + PROMINENCE_SEARCH_BINS + 1)]))
        if snr[index] - max(left_floor, right_floor) < MIN_PROMINENCE_DB:
            continue
        candidates.append({'frequency': (min_bin + index) * bin_hz,
                           'snr_db': float(snr[index])})
    if not candidates:
        return []
    strongest = max(candidate['snr_db'] for candidate in candidates)
    in_range = [candidate for candidate in candidates
                if candidate['snr_db'] >= strongest - MAX_CANDIDATE_DYNAMIC_RANGE_DB]
    in_range.sort(key=lambda candidate: candidate['snr_db'], reverse=True)
    return _select_separated(in_range)
