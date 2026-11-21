# SPDX-License-Identifier: GPL-3.0-or-later
"""RTTY FSK / Baudot decoder corrected from ckoval7/pydigi.

Upstream: pydigi/modems/rtty_decoder.py, commit
99646af82ab2ddb7b274bc731ace64ec792bc883, GPLv3-or-later.
SSB Lab modification: 2026-11-20. GPLv3+ obligations carry over.

Upstream uses non-overlapping symbol-length Goertzel windows, ignores its
instantiated SymbolSlicer, and fails to track 1.5-stop-bit framing. This
replacement detects each mark-to-space START edge; samples start, five data
bits and stop at their midpoints; and waits for the next valid start edge.
Fractional samples-per-bit prevent 45.45-baud timing truncation.
AFC is intentionally not implemented; do not claim tracking or calibrated
SNR/DCD performance from this decoder.
"""
from __future__ import annotations

from typing import Optional, Callable

import numpy as np
from scipy.signal import butter, sosfilt

from ..varicode.baudot import (
    BAUDOT_LETTERS, ITA2_FIGURES, USTTY_FIGURES,
    BAUDOT_LTRS, BAUDOT_FIGS, LETTERS, FIGURES,
)


class RTTYDecoder:
    """Stateful streaming ITA-2/US-TTY 5-bit FSK decoder.

    Following upstream's convention, mark=center+shift/2 and
    space=center-shift/2. Set frequency=1000, shift=-170 for SSB Lab's
    915-Hz mark and 1085-Hz space. Each instance belongs to exactly
    one uninterrupted audio stream. Do not reset between chunks.
    """

    def __init__(
        self,
        baud: float = 45.45,
        shift: float = -170.0,
        bits: int = 5,
        stop_bits: float = 1.5,
        sample_rate: float = 8000.0,
        frequency: float = 1000.0,
        use_ita2: bool = True,
        use_afc: bool = False,
        use_dcd: bool = False,
        text_callback: Optional[Callable[[str], None]] = None,
    ):
        if bits != 5:
            raise ValueError("Only 5-bit Baudot RTTY is supported")
        if not (1.0 <= stop_bits <= 2.0):
            raise ValueError("Expected 1.0 to 2.0 RTTY stop bits")
        if not (20 <= baud <= 150):
            raise ValueError("Unsupported RTTY baud rate")
        if use_afc:
            raise NotImplementedError("RTTY AFC requires independent validation")
        self.baud = float(baud)
        self.shift = float(shift)
        self.bits = int(bits)
        self.stop_bits = float(stop_bits)
        self.sample_rate = float(sample_rate)
        self.frequency = float(frequency)
        self.mark_freq = self.frequency + self.shift / 2.0
        self.space_freq = self.frequency - self.shift / 2.0
        if not 0 < min(self.mark_freq, self.space_freq) or max(self.mark_freq, self.space_freq) >= self.sample_rate/2:
            raise ValueError("Mark/space outside audio Nyquist")
        self.use_ita2 = bool(use_ita2)
        self.use_afc = False
        self.use_dcd = bool(use_dcd)
        self.text_callback = text_callback
        self.samples_per_bit = self.sample_rate / self.baud
        self.stop_samples = self.samples_per_bit * self.stop_bits
        # At 45.45 baud / 170-Hz shift, the wanted tone has approx. 75-Hz
        # baseband bandwidth; a 2-pole filter rejects the other FSK tone.
        lowpass_hz = min(75.0, max(27.0, self.baud*1.65), abs(self.shift)*0.42)
        self._sos = butter(2, lowpass_hz, fs=self.sample_rate, output="sos")
        self._threshold = 0.05
        self._mark_gate = 0.40
        self.reset()

    def reset(self) -> None:
        self._mark_zi = np.zeros((len(self._sos), 2), dtype=np.complex128)
        self._space_zi = np.zeros_like(self._mark_zi)
        self._sample_index = 0
        self._last_score = 0.0
        self._state = "IDLE"
        self._mark_run = 0
        self._bit_index = 0
        self._next_sample = 0.0
        self._bits = []
        self.baudot_mode = LETTERS
        self.decoded_codes = []
        self.total_chars = 0
        self.errors = 0
        self.frames_received = 0
        self.start_edges = 0
        self.dcd_active = False
        self.snr_db = None  # Not a calibrated SNR estimator.
        self.freq_offset = 0.0  # No AFC.
        self._contrast_sum = 0.0
        self._contrast_samples = 0

    def _emit_code(self, code: int) -> None:
        self.decoded_codes.append(code)
        self.frames_received += 1
        if code == BAUDOT_LTRS:
            self.baudot_mode = LETTERS
            return
        if code == BAUDOT_FIGS:
            self.baudot_mode = FIGURES
            return
        if self.baudot_mode == LETTERS:
            char = BAUDOT_LETTERS[code & 31]
        elif self.use_ita2:
            char = ITA2_FIGURES[code & 31]
        else:
            char = USTTY_FIGURES[code & 31]
        if char and char != chr(0):
            self.total_chars += 1
            if self.text_callback:
                self.text_callback(char)

    def process(self, samples: np.ndarray) -> None:
        x = np.asarray(samples, dtype=np.float64).reshape(-1)
        if not x.size:
            return
        # Vectorized dual complex heterodyne / continuous low-pass filters:
        # NCO phase, IIR histories and framing state remain chunk-invariant.
        t = self._sample_index + np.arange(x.size, dtype=np.float64)
        m, self._mark_zi = sosfilt(
            self._sos, x*np.exp(-2j*np.pi*self.mark_freq*t/self.sample_rate),
            zi=self._mark_zi)
        s, self._space_zi = sosfilt(
            self._sos, x*np.exp(-2j*np.pi*self.space_freq*t/self.sample_rate),
            zi=self._space_zi)
        pm, ps = np.abs(m)**2, np.abs(s)**2
        total = pm + ps
        contrast = (pm-ps)/(total+1e-10)

        for j, value in enumerate(contrast):
            time = self._sample_index + j
            # Absolute threshold rejects silence only. It is NOT a CFAR DCD
            # and must not be mistaken for a 5-dB on-air SNR guarantee.
            signal_present = total[j] > (1e-9 if self.use_dcd else 1e-12)
            if self._state == "IDLE":
                if signal_present and value > self._mark_gate:
                    self._mark_run += 1
                elif (signal_present and value < -self._threshold
                      and self._last_score >= -self._threshold):
                    if self._mark_run >= 0.36*self.samples_per_bit:
                        self._state = "FRAME"
                        self._bit_index = 0
                        self._bits = []
                        self._next_sample = time + 0.5*self.samples_per_bit
                        self.start_edges += 1
                    self._mark_run = 0
                elif value < -self._threshold or not signal_present:
                    self._mark_run = 0
            elif time >= self._next_sample:
                bit = int(value >= 0)
                self._contrast_sum += float(abs(value))
                self._contrast_samples += 1
                if self._bit_index == 0:
                    if bit != 0:
                        self.errors += 1
                        self._state = "IDLE"
                        self._mark_run = 0
                elif 1 <= self._bit_index <= self.bits:
                    self._bits.append(bit)
                elif self._bit_index == self.bits+1:
                    if bit == 1:
                        code = sum(bitval << i for i, bitval in enumerate(self._bits))
                        self._emit_code(code)
                    else:
                        self.errors += 1
                    self._state = "IDLE"
                    self._mark_run = 0
                self._bit_index += 1
                self._next_sample += self.samples_per_bit
            self._last_score = float(value)

        self._sample_index += len(x)
        self.dcd_active = bool(np.any(total > 1e-9))

    def demodulate(self, samples: np.ndarray) -> str:
        chars = []
        old = self.text_callback
        self.text_callback = chars.append
        try:
            self.process(samples)
        finally:
            self.text_callback = old
        return "".join(chars)

    def get_statistics(self) -> dict:
        return {
            "total_chars": self.total_chars,
            "frames_received": self.frames_received,
            "errors": self.errors,
            "framing_error_rate": self.errors/max(1, self.frames_received+self.errors),
            "detector_contrast": self._contrast_sum/max(1, self._contrast_samples),
            "contrast_is_character_confidence": False,
            "dcd_active": self.dcd_active,
            "snr_db": self.snr_db,
            "freq_offset": self.freq_offset,
            "afc_enabled": False,
            "mode": "ITA-2" if self.use_ita2 else "US-TTY",
        }
