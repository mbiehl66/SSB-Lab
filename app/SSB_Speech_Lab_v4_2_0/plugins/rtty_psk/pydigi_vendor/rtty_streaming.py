# SPDX-License-Identifier: GPL-3.0-or-later
"""Stateful 48kHz to 8kHz adapter for corrected pydigi-derived RTTY.

GPLv3-or-later obligations carry over from ckoval7/pydigi; see ../LICENSE.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import firwin, lfilter

from .modems.rtty_decoder_fixed import RTTYDecoder


class StreamingRTTY:
    """One RTTY receiver per active DigitalSession, not per audio packet."""

    def __init__(self, tone_hz: float = 1000.0, sample_rate: int = 48000,
                 use_ita2: bool = False):
        if int(sample_rate) != 48000:
            raise ValueError("StreamingRTTY requires the app's 48 kHz audio path")
        if not (200 <= tone_hz <= 3500):
            raise ValueError("RTTY tone centre must be between 200 and 3500 Hz")
        self.tone_hz = float(tone_hz)
        # Most North American amateur RTTY uses US-TTY punctuation
        # (e.g. the W6IWI beacon apostrophe is Baudot code 11).
        # Expose the ITA-2 alternative without silently rewriting text.
        self.use_ita2 = bool(use_ita2)
        self.sample_rate = int(sample_rate)
        self.wpm = 0.0
        self._taps = firwin(121, 3500.0, fs=sample_rate)
        self._zi = np.zeros(len(self._taps)-1, dtype=np.float64)
        self._input_samples = 0
        self._text = []
        self.decoder = RTTYDecoder(
            baud=45.45, shift=-170, bits=5, stop_bits=1.5,
            sample_rate=8000, frequency=self.tone_hz,
            use_ita2=use_ita2, use_afc=False, use_dcd=False,
            text_callback=self._text.append,
        )

    def process(self, audio) -> str:
        x = np.asarray(audio, dtype=np.float64).reshape(-1)
        if not x.size:
            return ""
        filt, self._zi = lfilter(self._taps, [1.0], x, zi=self._zi)
        first = (-self._input_samples) % 6
        self._input_samples += x.size
        self.decoder.process(filt[first::6])
        result = "".join(self._text)
        self._text.clear()
        return result

    def diagnostics(self) -> dict:
        stat = self.decoder.get_statistics()
        stat.update({
            "processed_input_samples": self._input_samples,
            "tone_hz": self.tone_hz,
            "mark_hz": self.tone_hz-85.0,
            "space_hz": self.tone_hz+85.0,
            "calibrated_snr_available": False,
        })
        return stat
