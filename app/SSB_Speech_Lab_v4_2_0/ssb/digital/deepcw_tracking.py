"""Tracking individual CW carriers and per-channel narrow-model decoding."""
from __future__ import annotations
import math
import numpy as np
from .deepcw_model import _narrow_tensor, _run, _hann
from .deepcw_ctc import PosteriorStitcher

# Multi-carrier timing, search and confirmation parameters.
DETECT_INTERVAL_MS = 250
PILEUP_WINDOW_SECONDS = 8
PILEUP_FILTER_WIDTH_HZ = 50
PILEUP_MATCH_HZ = 15
PILEUP_MAX_PEAKS = 5
PILEUP_LOCK_SNR_DB = 12
PILEUP_RELEASE_SNR_DB = 9
PILEUP_CONFIRM_MS = 400
PILEUP_HOLD_MS = 5000
SIDEBAND_MASK_HZ = 150
SIDEBAND_MASK_DB = 18
PROMINENCE_SEARCH_BINS = 10
MIN_PROMINENCE_DB = 6
MAX_CANDIDATE_DYNAMIC_RANGE_DB = 35
DECODE_INTERVAL_MS = 1000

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

class MultiCwTracker:
    def __init__(self, sessions, on_channel_open=None, on_channel_close=None,
                 on_channel_text=None, min_hz=100.0, max_hz=3000.0, input_rate=48000):
        self.narrow = sessions['narrow']
        self.narrow_meta = sessions['narrow_meta']
        self.on_channel_open = on_channel_open
        self.on_channel_close = on_channel_close
        self.on_channel_text = on_channel_text
        self.min_hz = float(min_hz)
        self.max_hz = float(max_hz)
        self.input_rate = int(input_rate)
        self.min_channel_samples = 2 * self.input_rate
        self.tracked = []
        self.channels = {}
        self.next_id = 1
        self.last_detect_ms = -math.inf

    def update(self, samples, now_ms, buffer_start, total_samples):
        if now_ms - self.last_detect_ms >= DETECT_INTERVAL_MS:
            self.last_detect_ms = now_ms
            raw = _detect_candidates(samples, self.input_rate, self.min_hz, self.max_hz)
            retained = [candidate for candidate in raw
                        if candidate['snr_db'] >= PILEUP_LOCK_SNR_DB
                        or (candidate['snr_db'] >= PILEUP_RELEASE_SNR_DB
                            and any(abs(track['frequency'] - candidate['frequency']) < PILEUP_MATCH_HZ
                                    for track in self.tracked))]
            self._update_tracked(retained, now_ms)
            self._sync_channels(now_ms, total_samples)
        for channel in list(self.channels.values()):
            self._decode_channel(channel, samples, now_ms, buffer_start, total_samples)

    def _update_tracked(self, raw, now_ms):
        matched = set()
        for candidate in raw:
            match = None
            for index, track in enumerate(self.tracked):
                if index in matched:
                    continue
                if abs(track['frequency'] - candidate['frequency']) < PILEUP_MATCH_HZ:
                    match = index
                    break
            if match is not None:
                matched.add(match)
                track = self.tracked[match]
                track['frequency'] = track['frequency'] * 0.3 + candidate['frequency'] * 0.7
                track['snr_db'] = candidate['snr_db']
                track['last_seen'] = now_ms
                continue
            self.tracked.append({'id': self.next_id,
                                 'frequency': candidate['frequency'],
                                 'snr_db': candidate['snr_db'],
                                 'first_seen': now_ms,
                                 'last_seen': now_ms})
            self.next_id += 1
        self.tracked = [track for track in self.tracked
                        if now_ms - track['last_seen'] < PILEUP_HOLD_MS]

    def _confirmed(self, now_ms):
        confirmed = [track for track in self.tracked
                     if now_ms - track['first_seen'] >= PILEUP_CONFIRM_MS]
        confirmed.sort(key=lambda track: track['snr_db'], reverse=True)
        picked = _select_separated(confirmed)
        return sorted(({'id': track['id'], 'frequency': int(round(track['frequency']))}
                       for track in picked), key=lambda track: track['frequency'])

    def _sync_channels(self, now_ms, total_samples):
        confirmed = self._confirmed(now_ms)
        live_ids = {track['id'] for track in confirmed}
        for channel_id, channel in list(self.channels.items()):
            if channel_id in live_ids:
                continue
            self._finish_channel(channel)
            del self.channels[channel_id]
        hop = self.narrow_meta['hop_length'] * int(self.narrow_meta.get('output_time_stride') or 1)
        for track in confirmed:
            live = next((candidate for candidate in self.tracked
                         if candidate['id'] == track['id']), None)
            if live is None:
                continue
            channel = self.channels.get(track['id'])
            if channel is None:
                anchor = max(0, math.ceil((total_samples - self.min_channel_samples) / hop))
                channel = {'id': track['id'], 'hz': int(round(live['frequency'])),
                           'frequency': live['frequency'], 'text': '',
                           'stitcher': PosteriorStitcher(self.narrow_meta, anchor),
                           'last_run_ms': -math.inf}
                self.channels[track['id']] = channel
                if self.on_channel_open:
                    self.on_channel_open(channel['hz'])
            else:
                channel['frequency'] = live['frequency']

    def _decode_channel(self, channel, samples, now_ms, buffer_start, total_samples):
        if total_samples < self.min_channel_samples:
            return
        if now_ms - channel['last_run_ms'] < DECODE_INTERVAL_MS:
            return
        channel['last_run_ms'] = now_ms
        start_frame = channel['stitcher'].window_start_frame(total_samples)
        start_sample = start_frame * channel['stitcher'].hop_length - buffer_start
        if start_sample < 0 or samples.size - start_sample < channel['stitcher'].hop_length * 2:
            return
        tensor = _narrow_tensor(samples[start_sample:], self.narrow_meta, channel['frequency'])
        logits = _run(self.narrow, self.narrow_meta, tensor)
        channel['stitcher'].add_window(start_frame, logits.reshape(-1), logits.shape[1], False)
        committed = channel['stitcher'].take(False)['committed']
        self._append(channel, committed)

    def _append(self, channel, committed):
        if not committed or not committed['text']:
            return
        text = committed['text']
        if committed['prepend_space'] and channel['text']:
            text = ' ' + text
        channel['text'] += text
        if self.on_channel_text:
            self.on_channel_text(channel['hz'], text)

    def finish(self):
        for channel in list(self.channels.values()):
            self._finish_channel(channel)
        self.channels.clear()

    def _finish_channel(self, channel):
        committed = channel['stitcher'].take(True)['committed']
        self._append(channel, committed)
        if self.on_channel_close:
            self.on_channel_close(channel['hz'])
