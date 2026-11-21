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
from scipy.signal import butter, sosfilt, lfilter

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
        noise_equalization_tau_s: float = 24.0,
        discriminator_smoothing_ms: float = 7.0,
        use_afc: bool = False,
        use_dcd: bool = False,
        text_callback: Optional[Callable[[str], None]] = None,
        experimental_frame_gate: bool = False,
        min_frame_contrast: float = 0.35,
        min_tone_to_guard_db: float = 2.0,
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
        self.experimental_frame_gate = bool(experimental_frame_gate)
        self.min_frame_contrast = float(min_frame_contrast)
        self.min_tone_to_guard_db = float(min_tone_to_guard_db)
        if not 0 <= self.min_frame_contrast <= 1:
            raise ValueError("min_frame_contrast must be 0..1")
        if not -15 <= self.min_tone_to_guard_db <= 30:
            raise ValueError("min_tone_to_guard_db must be -15..30 dB")
        self.text_callback = text_callback
        self.samples_per_bit = self.sample_rate / self.baud
        self.stop_samples = self.samples_per_bit * self.stop_bits
        if noise_equalization_tau_s <= 0:
            raise ValueError("Equalization time constant must be positive")
        if not 0 < discriminator_smoothing_ms <= 0.45*1000/self.baud:
            raise ValueError("Smoothing must be positive and shorter than half a bit")
        self.noise_equalization_tau_s = float(noise_equalization_tau_s)
        self.discriminator_smoothing_ms = float(discriminator_smoothing_ms)
        # Two-pole baseband low-pass: cutoff about 60 Hz at 45.45 baud
        # (120 Hz two-sided width). Unlike the wider original, this rejects
        # noise/interferers while retaining enough bandwidth for mark/space
        # transitions. Retune proportionally if the baud rate changes.
        lowpass_hz = min(abs(self.shift)*0.40,
                         max(25.0, self.baud*60.0/45.45))
        self._sos = butter(2, lowpass_hz, fs=self.sample_rate, output="sos")
        self._norm_alpha = -np.expm1(-1.0/(self.sample_rate*self.noise_equalization_tau_s))
        window_n = max(1, round(self.sample_rate*self.discriminator_smoothing_ms/1000.0))
        self._smooth_taps = np.full(window_n, 1.0/window_n)
        # An optional independent measure of frequency-specific tone
        # occupancy uses the same baseband filters centered OUTSIDE the
        # 170-Hz mark/space pair. Unlike the app's two-second wideband
        # meter, it follows the selected RTTY channel within a frame.
        # It is a tone-to-adjacent-energy ratio, NOT calibrated SNR.
        outer = abs(self.shift)
        self._guard_lo = min(self.mark_freq, self.space_freq) - outer
        self._guard_hi = max(self.mark_freq, self.space_freq) + outer
        self._has_guards = 0 < self._guard_lo and self._guard_hi < self.sample_rate/2
        if self.experimental_frame_gate and not self._has_guards:
            raise ValueError("RTTY frame confidence requires valid guard frequencies")
        self._threshold = 0.05
        self._mark_gate = 0.20
        self.reset()

    def reset(self) -> None:
        self._mark_zi = np.zeros((len(self._sos), 2), dtype=np.complex128)
        self._space_zi = np.zeros_like(self._mark_zi)
        self._guard_lo_zi = np.zeros_like(self._mark_zi)
        self._guard_hi_zi = np.zeros_like(self._mark_zi)
        self.frames_rejected_by_confidence = 0
        self._frame_contrasts = []
        self._frame_guard_db = []
        self._frame_start_time = None
        self._last_candidate_start = None
        self._pending_codes = []
        self._sequence_locked = False
        self._sequence_lock_frames = 4
        self._last_frame_contrast = None
        self._last_tone_to_guard_db = None
        # Both envelopes use identical causal time constants; their ratio
        # compensates slow unequal mark/space fading and receiver tilt.
        self._avg_mark_zi = np.zeros(1, dtype=np.float64)
        self._avg_space_zi = np.zeros(1, dtype=np.float64)
        self._smooth_zi = np.zeros(len(self._smooth_taps)-1, dtype=np.float64)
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
        guard_db = None
        if self.experimental_frame_gate:
            lower, self._guard_lo_zi = sosfilt(
                self._sos, x*np.exp(-2j*np.pi*self._guard_lo*t/self.sample_rate),
                zi=self._guard_lo_zi)
            upper, self._guard_hi_zi = sosfilt(
                self._sos, x*np.exp(-2j*np.pi*self._guard_hi*t/self.sample_rate),
                zi=self._guard_hi_zi)
            guards = np.abs(lower)**2 + np.abs(upper)**2
            guard_db = 10*np.log10((total+1e-12)/(guards+1e-12))
        alpha = self._norm_alpha
        avg_mark, self._avg_mark_zi = lfilter(
            [alpha], [1.0, alpha-1.0], pm, zi=self._avg_mark_zi)
        avg_space, self._avg_space_zi = lfilter(
            [alpha], [1.0, alpha-1.0], ps, zi=self._avg_space_zi)
        # Limit equalization to +/-4 dB so a faded/missing tone cannot
        # cause runaway gain. 1e-8 regularizes low-power startup.
        equalizer = np.clip((avg_mark+1e-8)/(avg_space+1e-8), 0.4, 2.5)
        raw_contrast = (pm-equalizer*ps)/(pm+equalizer*ps+1e-10)
        contrast, self._smooth_zi = lfilter(
            self._smooth_taps, [1.0], raw_contrast, zi=self._smooth_zi)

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
                    if self._mark_run >= 0.20*self.samples_per_bit:
                        self._state = "FRAME"
                        self._frame_start_time = time
                        self._bit_index = 0
                        self._bits = []
                        self._frame_contrasts = []
                        self._frame_guard_db = []
                        self._next_sample = time + 0.5*self.samples_per_bit
                        self.start_edges += 1
                    self._mark_run = 0
                elif value < -self._threshold or not signal_present:
                    self._mark_run = 0
            elif time >= self._next_sample:
                bit = int(value >= 0)
                self._contrast_sum += float(abs(value))
                self._contrast_samples += 1
                if self.experimental_frame_gate:
                    self._frame_contrasts.append(float(abs(value)))
                    self._frame_guard_db.append(float(guard_db[j]))
                if self._bit_index == 0:
                    if bit != 0:
                        self.errors += 1
                        self._state = "IDLE"
                        self._mark_run = 0
                elif 1 <= self._bit_index <= self.bits:
                    self._bits.append(bit)
                elif self._bit_index == self.bits+1:
                    if bit == 1:
                        # Acceptance is evaluated at the complete frame
                        # rather than muting individual weak data bits.
                        # This explicitly distinguishes tentative sampling
                        # from output text; a good frame is not rejected
                        # merely because one sample was uncertain.
                        accepted = True
                        if self.experimental_frame_gate:
                            self._last_frame_contrast = float(
                                np.mean(self._frame_contrasts))
                            self._last_tone_to_guard_db = float(
                                np.median(self._frame_guard_db))
                            accepted = (
                                self._last_frame_contrast >= self.min_frame_contrast
                                and self._last_tone_to_guard_db >= self.min_tone_to_guard_db)
                        if accepted:
                            code = sum(bitval << i for i, bitval in enumerate(self._bits))
                            if self.experimental_frame_gate:
                                # Baudot has no FEC. Require a short sequence
                                # of correctly timed 1-start/5-data/1.5-stop
                                # frames before unmuting; buffer early chars
                                # so acquisition need not delete them.
                                interval = (
                                    (self._frame_start_time-self._last_candidate_start)
                                    / self.samples_per_bit
                                    if self._last_candidate_start is not None
                                    else None)
                                continuous = (
                                    interval is not None and 6.95 <= interval <= 9.25)
                                if not continuous:
                                    self._pending_codes = []
                                    self._sequence_locked = False
                                self._pending_codes.append(code)
                                self._last_candidate_start = self._frame_start_time
                                if self._sequence_locked:
                                    self._emit_code(code)
                                    self._pending_codes.clear()
                                elif len(self._pending_codes) >= self._sequence_lock_frames:
                                    self._sequence_locked = True
                                    for pending in self._pending_codes:
                                        self._emit_code(pending)
                                    self._pending_codes.clear()
                            else:
                                self._emit_code(code)
                        else:
                            self.frames_rejected_by_confidence += 1
                            self._pending_codes.clear()
                            self._sequence_locked = False
                            self._last_candidate_start = None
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
            "equalization_tau_s": self.noise_equalization_tau_s,
            "discriminator_smoothing_ms": self.discriminator_smoothing_ms,
            "mark_gate": self._mark_gate,
            "contrast_is_character_confidence": False,
            "dcd_active": self.dcd_active,
            "experimental_frame_gate": self.experimental_frame_gate,
            "min_frame_contrast": self.min_frame_contrast,
            "min_tone_to_guard_db": self.min_tone_to_guard_db,
            "last_frame_contrast": self._last_frame_contrast,
            "last_tone_to_guard_db": self._last_tone_to_guard_db,
            "frames_rejected_by_confidence": self.frames_rejected_by_confidence,
            "sequence_locked": self._sequence_locked,
            "sequence_lock_frames": self._sequence_lock_frames,
            "pending_unconfirmed_frames": len(self._pending_codes),
            "tone_to_guard_is_calibrated_snr": False,
            "snr_db": self.snr_db,
            "freq_offset": self.freq_offset,
            "afc_enabled": False,
            "mode": "ITA-2" if self.use_ita2 else "US-TTY",
        }
