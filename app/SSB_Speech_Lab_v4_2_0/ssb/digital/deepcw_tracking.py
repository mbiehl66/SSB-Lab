"""Tracking individual CW carriers and per-channel narrow-model decoding."""
from __future__ import annotations
import math
from .deepcw_constants import (DETECT_INTERVAL_MS, PILEUP_LOCK_SNR_DB,
    PILEUP_RELEASE_SNR_DB, PILEUP_MATCH_HZ, PILEUP_HOLD_MS,
    PILEUP_CONFIRM_MS, DECODE_INTERVAL_MS)
from .deepcw_detect import _detect_candidates, _select_separated
from .deepcw_model import _narrow_tensor, _run
from .deepcw_ctc import PosteriorStitcher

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
