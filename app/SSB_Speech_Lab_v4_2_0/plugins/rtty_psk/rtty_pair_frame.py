# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental preamble-free RTTY frequency-pair and Baudot-frame guard.

A 1-s sliding spectrum compares the *operator-selected* 170-Hz MARK/SPACE
pair against other pairs offset 25-65 Hz. Simultaneously decoded Baudot
framing must be present. The receiver does not search, retune, or use AFC.

The modem's narrower 30-Hz tone filters improve discrimination at ~50-Hz
carrier separation. Decoded characters are delayed by 0.5 s and released
only with positive contemporaneous frequency/frame evidence.

This guard does not prove unique transmitter identity: overlapping stations,
5-20-Hz offsets, mid-transmission station changes and very weak frames can
remain ambiguous. The selected-vs-competitor metric is a spectral proxy,
not calibrated RF SNR. This file uses pydigi-derived GPLv3+ code through
pydigi_vendor; see LICENSE in this folder.
"""
from __future__ import annotations

from collections import deque

import numpy as np
from scipy.signal import butter

from pydigi_vendor.rtty_streaming import StreamingRTTY

SAMPLE_RATE = 48000
TONE_SHIFT_HZ = 170.0
SPECTRUM_SECONDS = 1.0
CHECK_INTERVAL_SECONDS = 0.25
RELEASE_DELAY_SECONDS = 0.5
NARROW_FILTER_CUTOFF_HZ = 30.0
MIN_PAIR_MARGIN_DB = 3.0
MIN_PAIR_VS_NOISE_DB = 13.0


class PairFrameRTTY:
    """Stream-safe decoder: frequency-pair dominance + real Baudot framing.

    The initial 1 s lookback supplies enough spectral resolution to compare
    competing carriers. An offset <25 Hz is not assumed separable.
    """
    def __init__(self, tone_hz=1000.0, use_ita2=False,
                 cutoff_hz=NARROW_FILTER_CUTOFF_HZ,
                 margin_db=MIN_PAIR_MARGIN_DB,
                 frequency_exclusion_hz=25.0):
        self.tone_hz = float(tone_hz)
        if not (400 <= self.tone_hz <= 3000):
            raise ValueError("RTTY tone centre must be in 400-3000 Hz")
        self.mark_hz = self.tone_hz - TONE_SHIFT_HZ / 2
        self.space_hz = self.tone_hz + TONE_SHIFT_HZ / 2
        self.modem = StreamingRTTY(tone_hz=self.tone_hz, use_ita2=use_ita2)
        if cutoff_hz is not None:
            if not (15.0 <= float(cutoff_hz) <= 60.0):
                raise ValueError("RTTY narrow filter cutoff must be 15-60 Hz")
            # The underlying fixed RTTY modem uses the same two SOS sections
            # and keeps its phase/filter state across incoming audio chunks.
            self.modem.decoder._sos = butter(2, float(cutoff_hz),
                                              fs=8000, output="sos")
            self.modem.decoder.reset()
        self.tone_filter_hz = cutoff_hz
        self.margin_db = float(margin_db)
        self.frequency_exclusion_hz = float(frequency_exclusion_hz)
        self.history = np.empty(0, np.float32)
        self.history_n = int(SAMPLE_RATE * SPECTRUM_SECONDS)
        self.processed = 0
        self.pending = deque()
        self.last_check = 0
        self.accepted = False
        self.pair_margin_db = None
        self.pair_snr_proxy_db = None
        self.strongest_alternative_center_hz = None
        self.rejected_chars = 0
        self.accepted_chars = 0
        self.frames_seen = 0
        self.valid_checks = 0
        self.release_delay = int(SAMPLE_RATE * RELEASE_DELAY_SECONDS)

    def _evaluate(self):
        y = self.history.astype(np.float64)
        y -= np.mean(y)
        windowed = y * np.hanning(len(y))
        power = np.abs(np.fft.rfft(windowed)) ** 2
        hz = np.fft.rfftfreq(len(y), 1 / SAMPLE_RATE)

        def energy(frequency):
            return float(np.sum(power[np.abs(hz - frequency) <= 3])) + 1e-12

        def pair_score(offset):
            # Both nominal tones must be represented over this time span.
            # No assumption that MARK and SPACE occur simultaneously.
            return min(energy(self.mark_hz + offset),
                       energy(self.space_hz + offset))

        wanted = pair_score(0.0)
        offsets = np.r_[
            np.arange(-65, -self.frequency_exclusion_hz, 5.0),
            np.arange(self.frequency_exclusion_hz, 66, 5.0),
        ]
        competitor_offset, competitor = max(
            ((float(offset), pair_score(float(offset))) for offset in offsets),
            key=lambda item: item[1],
        )
        local = (((hz > self.mark_hz - 65) &
                  (hz < self.mark_hz + 65)) |
                 ((hz > self.space_hz - 65) &
                  (hz < self.space_hz + 65)))
        background = float(np.median(power[local])) + 1e-12
        self.pair_margin_db = float(10 * np.log10(wanted / competitor))
        self.pair_snr_proxy_db = float(10 * np.log10(wanted / background))
        self.strongest_alternative_center_hz = (
            competitor_offset + self.tone_hz
        )
        stat = self.modem.diagnostics()
        self.frames_seen = int(stat['frames_received'])
        # Valid framed characters at the user-selected centre are required.
        # A single accidental frame is insufficient for acquisition.
        self.accepted = bool(
            self.frames_seen >= 3 and
            self.pair_margin_db >= self.margin_db and
            self.pair_snr_proxy_db >= MIN_PAIR_VS_NOISE_DB
        )
        if self.accepted:
            self.valid_checks += 1

    def process(self, audio):
        x = np.asarray(audio, np.float32).reshape(-1)
        if not x.size:
            return ""
        decoded = self.modem.process(x)
        self.processed += len(x)
        if decoded:
            self.pending.append((self.processed, decoded))
        self.history = np.concatenate((self.history, x))[-self.history_n:]
        if (len(self.history) == self.history_n and
                self.processed - self.last_check >=
                int(SAMPLE_RATE * CHECK_INTERVAL_SECONDS)):
            self._evaluate()
            self.last_check = self.processed

        out = []
        while (self.pending and
               self.pending[0][0] <= self.processed - self.release_delay):
            _, chars = self.pending.popleft()
            if self.accepted:
                self.accepted_chars += len(chars)
                out.append(chars)
            else:
                self.rejected_chars += len(chars)
        return "".join(out)

    def diagnostics(self):
        return {
            **self.modem.diagnostics(),
            'center_hz': self.tone_hz,
            'mark_hz': self.mark_hz,
            'space_hz': self.space_hz,
            'shift_hz': TONE_SHIFT_HZ,
            'afc_enabled': False,
            'retune_from_signal': False,
            'pair_lock_status': 'selected_pair' if self.accepted
                                else 'pair_ambiguous_or_absent',
            'acquisition_confirmed': self.accepted,
            'pair_margin_db': self.pair_margin_db,
            'pair_snr_proxy_db': self.pair_snr_proxy_db,
            'strongest_alternative_center_hz':
                self.strongest_alternative_center_hz,
            'frames_seen': self.frames_seen,
            'valid_checks': self.valid_checks,
            'accepted_chars': self.accepted_chars,
            'rejected_chars': self.rejected_chars,
            'tone_filter_hz': self.tone_filter_hz,
            'decoder_kind': 'rtty-two-tone-frame-guard-experimental',
        }
