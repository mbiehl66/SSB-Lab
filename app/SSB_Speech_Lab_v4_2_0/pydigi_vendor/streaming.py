# SPDX-License-Identifier: GPL-3.0-or-later
"""Stateful 48k→8k PSK streaming adapter: BPSK/QPSK at 31.25/62.5 baud.

Derived PSK front end / Varicode from ckoval7/pydigi, GPLv3+.
The Viterbi decoder is an experimental implementation of the ARRL PSK31
QPSK rate-1/2 K=5 specification. All filter, clock and FEC state persists
across live audio chunks. AFC remains disabled.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import firwin, lfilter

from .modems.psk_decoder import PSKDecoder
from .modems.qpsk_decoder import QPSKDecoder


class StreamingPSK:
    """One persistent receiver per uninterrupted 48 kHz audio session."""

    def __init__(self, tone_hz: float = 1000.0, sample_rate: int = 48000,
                 modulation: str = "bpsk", speed: int = 31, reverse: bool = False,
                 filter_profile: str = "baseline",
                 qpsk_traceback_symbols: int = 32,
                 qpsk_early_survivor_release: bool = False,
                 qpsk_early_min_symbols: int = 12):
        if int(sample_rate) != 48000:
            raise ValueError("StreamingPSK expects the existing 48 kHz audio path")
        if not 200 <= float(tone_hz) <= 3500:
            raise ValueError("PSK tone must be between 200 and 3500 Hz")
        modulation = str(modulation).lower()
        if modulation not in ("bpsk", "qpsk"):
            raise ValueError("Modulation must be BPSK or QPSK")
        if int(speed) not in (31, 63):
            raise ValueError("PSK speed must be 31 or 63")
        # This choice is made once at receiver creation. It does NOT buffer
        # audio or reset FIR/symbol/Varicode state while streaming.
        if filter_profile not in ("baseline", "kaiser055"):
            raise ValueError("Invalid PSK filter profile")
        if filter_profile == "kaiser055" and modulation != "bpsk":
            raise ValueError("Kaiser 0.55 FIR currently validated for BPSK only")
        if modulation != "qpsk" and (qpsk_traceback_symbols != 32 or
                qpsk_early_survivor_release or qpsk_early_min_symbols != 12):
            raise ValueError("Viterbi traceback option is QPSK only")
        self.filter_profile = filter_profile
        self.wpm = 0.0
        self.sample_rate = int(sample_rate)
        self.tone_hz = float(tone_hz)
        self.modulation = modulation
        self.speed = int(speed)
        self._taps = firwin(121, 3500.0, fs=self.sample_rate)
        self._zi = np.zeros(len(self._taps) - 1, dtype=np.float64)
        self._input_samples = 0
        self._out = []
        self._reported_chars = 0
        self._next_quality_note = 80

        decoder_class = PSKDecoder if modulation == "bpsk" else QPSKDecoder
        kw = {"baud": 31.25 if self.speed == 31 else 62.5,
              "sample_rate": 8000, "frequency": self.tone_hz,
              "afc_enabled": False, "squelch_enabled": True}
        if modulation == "qpsk":
            kw["reverse"] = bool(reverse)
            kw["traceback_symbols"] = qpsk_traceback_symbols
            kw["early_survivor_release"] = bool(qpsk_early_survivor_release)
            kw["min_release_symbols"] = qpsk_early_min_symbols
        self.decoder = decoder_class(**kw)
        if self.filter_profile == "kaiser055":
            d = self.decoder
            internal_fs = d.sample_rate / d.decimate1
            sps = int(round(internal_fs / d.baud))
            if sps != 16:
                raise RuntimeError("Unexpected PSK samples per symbol")
            # 65 taps at 500 Hz (BPSK31) or 1000 Hz (BPSK63):
            # FIR group delay = 32/500=64ms or 32/1000=32ms.
            # FIR is applied to each new sample using existing stateful
            # d.fir2_buffer; no look-ahead, classifier, or audio accumulation.
            coeffs = firwin(4*sps + 1, 0.55*d.baud, fs=internal_fs,
                            window=("kaiser", 6.0))
            d.fir2_coeffs = np.asarray(coeffs, dtype=np.float64)
            d.fir2_buffer = np.zeros(len(coeffs), dtype=np.complex128)
        self.decoder.set_text_callback(self._on_character)

    def _on_character(self, char: str) -> None:
        self._out.append(char)

    def process(self, samples) -> str:
        x = np.asarray(samples, dtype=np.float64).reshape(-1)
        if not x.size:
            return ""
        filtered, self._zi = lfilter(self._taps, [1.0], x, zi=self._zi)
        # Preserve filter history and exact 48-to-8k phase per chunk.
        start = (-self._input_samples) % 6
        self._input_samples += len(x)
        self.decoder.process(filtered[start::6])
        result = "".join(self._out)
        self._out.clear()
        self._reported_chars += len(result)
        if self._reported_chars >= self._next_quality_note:
            metric = float(np.clip(self.decoder.metric, 0.0, 100.0))
            self._next_quality_note += 80
            label = self.modulation.upper() + str(self.speed)
            result += (f"\n[{label} caution: long on-air reception remains "
                       f"unverified; constellation metric {metric:.0f}/100 "
                       f"(not confidence)]\n")
        return result

    def diagnostics(self) -> dict:
        stats = self.decoder.get_stats()
        stats["afc_enabled"] = False
        stats["filter_profile"] = self.filter_profile
        stats["filter_delay_ms"] = (round(1000.0 *
            (len(self.decoder.fir2_coeffs)-1) / 2 /
            (self.decoder.sample_rate / self.decoder.decimate1), 3))
        stats["processed_input_samples"] = self._input_samples
        stats["long_message_verified"] = False
        stats["quality_metric_is_probability"] = False
        stats["modulation"] = self.modulation
        stats["speed"] = self.speed
        return stats


class StreamingPSK31(StreamingPSK):
    """Backward-compatible BPSK31 constructor for existing tests/API."""

    def __init__(self, tone_hz: float = 1000.0, sample_rate: int = 48000):
        super().__init__(tone_hz=tone_hz, sample_rate=sample_rate,
                         modulation="bpsk", speed=31)
