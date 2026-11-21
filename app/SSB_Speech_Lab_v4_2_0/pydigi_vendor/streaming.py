# SPDX-License-Identifier: GPL-3.0-or-later
"""Stateful 48 kHz -> 8 kHz BPSK31 adapter for SSB Lab's DigitalSession.

The PSK decoder is derived from ckoval7/pydigi (GPLv3-or-later).
As with fldigi-derived source, distributing this adaptation carries GPLv3+
obligations; see pydigi_vendor/LICENSE and __init__.py.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import firwin, lfilter

from .modems.psk_decoder import PSKDecoder


class StreamingPSK31:
    """A single decoder instance per uninterrupted audio source/session.

    The FIR decimator, its sample phase, the NCO, differential phase history,
    varicode shift register, symbol timing clock, and quality metric all
    persist across process() calls. Never instantiate a decoder per HTTP
    request / streamed audio chunk.
    """

    def __init__(self, tone_hz: float = 1000.0, sample_rate: int = 48000):
        if int(sample_rate) != 48000:
            raise ValueError("StreamingPSK31 expects the existing 48 kHz audio path")
        if not 200 <= float(tone_hz) <= 3500:
            raise ValueError("BPSK31 tone must be between 200 and 3500 Hz")
        self.wpm = 0.0  # DigitalSession's common CW callback compatibility
        self.sample_rate = int(sample_rate)
        self.tone_hz = float(tone_hz)
        self._taps = firwin(121, 3500.0, fs=self.sample_rate)
        self._zi = np.zeros(len(self._taps) - 1, dtype=np.float64)
        self._input_samples = 0
        self._out = []
        self._reported_chars = 0
        self._next_quality_note = 80

        # Keep pydigi's unstable PhaseAFC off. The previously observed
        # ~100-of-194 long-message truncation was independently isolated to
        # EnergyDCD, which contaminates its noise floor with wanted PSK symbols.
        # The phase-quality hysteresis gate now preserves 194- and 560-character
        # streaming payloads in clean synthetic tests, but longer on-air QSOs
        # and severe fading remain independently unverified.
        self.decoder = PSKDecoder(
            baud=31.25,
            sample_rate=8000,
            frequency=self.tone_hz,
            afc_enabled=False,
            squelch_enabled=True,
        )
        self.decoder.set_text_callback(self._on_character)

    def _on_character(self, char: str) -> None:
        self._out.append(char)

    def process(self, samples) -> str:
        x = np.asarray(samples, dtype=np.float64).reshape(-1)
        if not x.size:
            return ""
        # Streaming FIR state and decimator sample phase are continuous. Using
        # resample_poly() independently per chunk would restart its FIR at
        # every boundary and can damage the narrow PSK constellation.
        filtered, self._zi = lfilter(self._taps, [1.0], x, zi=self._zi)
        start = (-self._input_samples) % 6
        self._input_samples += len(x)
        self.decoder.process(filtered[start::6])
        result = "".join(self._out)
        self._out.clear()
        self._reported_chars += len(result)

        # This is a constellation quality indicator, NOT a calibrated
        # probability of correct characters. A warning is included in the
        # existing decoded-text window every ~80 chars so long QSOs are not
        # silently trusted; it never changes/flushes decoder state.
        if self._reported_chars >= self._next_quality_note:
            metric = float(np.clip(self.decoder.metric, 0.0, 100.0))
            self._next_quality_note += 80
            result += (f"\n[PSK31 caution: long on-air reception remains "
                       f"unverified; constellation metric {metric:.0f}/100 "
                       f"(not confidence)]\n")
        return result

    def diagnostics(self) -> dict:
        stats = self.decoder.get_stats()
        stats["afc_enabled"] = False
        stats["processed_input_samples"] = self._input_samples
        stats["long_message_verified"] = False
        stats["quality_metric_is_probability"] = False
        return stats
