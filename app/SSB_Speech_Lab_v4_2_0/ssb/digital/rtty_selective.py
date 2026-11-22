# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental frequency-selective RTTY with competing MARK/SPACE notches.

The operator-selected 170-Hz tone pair remains fixed. A two-second initial
lookback finds a plausible second pair separated by 35-70 Hz. If that pair
is sufficiently strong, two IIR notch filters reject its carriers before
the preamble-free Baudot receiver's narrowed 22-Hz tone detectors.

The initial 2-second audio is buffered and replayed through the exact same
causal modem state. This causes intentional initial display latency. The
notch pair remains fixed for the session; later changing/drifting interfering
stations are not tracked by this pilot. Do not describe this as general
multiuser source separation or as validated below 35 Hz.

Derived modem and guard use pydigi GPLv3-or-later; see pydigi_vendor/LICENSE.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import iirnotch, sosfilt, tf2sos
from .rtty_pair_frame import PairFrameRTTY

SAMPLE_RATE = 48000
OBSERVATION_SECONDS = 2.0
MIN_NEIGHBOR_OFFSET_HZ = 35.0
MAX_NEIGHBOR_OFFSET_HZ = 70.0
NOTCH_WIDTH_HZ = 28.0
NEIGHBOR_TRIGGER_RELATIVE_DB = -12.0
MIN_COMPETITOR_FLOOR_MARGIN_DB = 16.5
NARROW_MARK_SPACE_HZ = 22.0


class SelectiveRttyStream:
    """Streaming frequency-selective pair receiver; never follows neighbor."""

    def __init__(self, tone_hz=1000.0, use_ita2=False,
                 observation_seconds=OBSERVATION_SECONDS):
        self.tone_hz = float(tone_hz)
        self.mark_hz = self.tone_hz - 85.0
        self.space_hz = self.tone_hz + 85.0
        self.decoder = PairFrameRTTY(tone_hz=self.tone_hz,
                                     use_ita2=use_ita2,
                                     cutoff_hz=NARROW_MARK_SPACE_HZ)
        self.observation_n = int(round(observation_seconds * SAMPLE_RATE))
        if self.observation_n < SAMPLE_RATE:
            raise ValueError('At least one second is required for RTTY pair discrimination')
        self._input_pending = []
        self._input_pending_n = 0
        self._ready = False
        self._sos = None
        self._zi = None
        self.neighbor_offset_hz = None
        self.neighbor_center_hz = None
        self.neighbor_relative_db = None
        self.neighbor_floor_margin_db = None
        self.notches_enabled = False
        self._replay_chunks = 0

    def _detect_competitor(self, audio):
        y = np.asarray(audio[:self.observation_n], dtype=np.float64)
        y -= y.mean()
        n = len(y)
        power = np.abs(np.fft.rfft(y * np.hanning(n))) ** 2
        hz = np.fft.rfftfreq(n, 1.0 / SAMPLE_RATE)

        def power_at(freq):
            return float(np.sum(power[np.abs(hz-freq) <= 3.0])) + 1e-18

        def pair(offset):
            return min(power_at(self.mark_hz + offset),
                       power_at(self.space_hz + offset))

        selected = pair(0.0)
        offsets = np.r_[
            np.arange(-MAX_NEIGHBOR_OFFSET_HZ,
                      -MIN_NEIGHBOR_OFFSET_HZ+0.01, .5),
            np.arange(MIN_NEIGHBOR_OFFSET_HZ,
                      MAX_NEIGHBOR_OFFSET_HZ+0.01, .5)
        ]
        offset = float(max(offsets, key=pair))
        other = pair(offset)
        self.neighbor_relative_db = float(10 * np.log10(other/selected))
        # Avoid choosing a random FFT fluctuation in broadband noise.
        local = (((hz > self.mark_hz-80) & (hz < self.mark_hz+80)) |
                 ((hz > self.space_hz-80) & (hz < self.space_hz+80)))
        floor = float(np.median(power[local])) + 1e-18
        self.neighbor_floor_margin_db = float(10 * np.log10(other/floor))
        if (self.neighbor_relative_db < NEIGHBOR_TRIGGER_RELATIVE_DB or
                self.neighbor_floor_margin_db < MIN_COMPETITOR_FLOOR_MARGIN_DB):
            return

        self.neighbor_offset_hz = offset
        self.neighbor_center_hz = self.tone_hz + offset
        self.notches_enabled = True
        sections = []
        for freq in (self.mark_hz+offset, self.space_hz+offset):
            b, a = iirnotch(freq, freq/NOTCH_WIDTH_HZ, fs=SAMPLE_RATE)
            sections.append(tf2sos(b, a))
        self._sos = np.concatenate(sections, axis=0)
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)

    def _feed(self, audio):
        y = np.asarray(audio, dtype=np.float32).reshape(-1)
        if self.notches_enabled:
            clean, self._zi = sosfilt(self._sos, y.astype(np.float64),
                                     zi=self._zi)
            y = clean.astype(np.float32)
        return self.decoder.process(y)

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not x.size:
            return ''
        if self._ready:
            return self._feed(x)

        self._input_pending.append(x.copy())
        self._input_pending_n += len(x)
        if self._input_pending_n < self.observation_n:
            return ''
        whole = np.concatenate(self._input_pending)
        self._input_pending.clear()
        self._input_pending_n = 0
        self._detect_competitor(whole)
        self._ready = True

        output = []
        for i in range(0, len(whole), 4096):
            text = self._feed(whole[i:i+4096])
            if text:
                output.append(text)
            self._replay_chunks += 1
        return ''.join(output)

    def diagnostics(self):
        return {
            **self.decoder.diagnostics(),
            'decoder_kind': 'rtty-selective-neighbor-notched-experimental',
            'center_hz': self.tone_hz,
            'mark_hz': self.mark_hz,
            'space_hz': self.space_hz,
            'shift_hz': 170.0,
            'afc_enabled': False,
            'retune_from_signal': False,
            'selective_ready': self._ready,
            'competing_pair_center_hz': self.neighbor_center_hz,
            'competing_pair_offset_hz': self.neighbor_offset_hz,
            'competing_pair_relative_db': self.neighbor_relative_db,
            'competing_pair_floor_margin_db': self.neighbor_floor_margin_db,
            'adjacent_notches_enabled': self.notches_enabled,
            'notch_width_hz': NOTCH_WIDTH_HZ,
            'tone_detector_cutoff_hz': NARROW_MARK_SPACE_HZ,
            'initial_buffer_s': self.observation_n/SAMPLE_RATE,
            'candidate_search_offsets_hz':
                [MIN_NEIGHBOR_OFFSET_HZ, MAX_NEIGHBOR_OFFSET_HZ],
        }
