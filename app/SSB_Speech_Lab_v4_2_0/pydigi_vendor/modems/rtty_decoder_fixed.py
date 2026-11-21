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
        soft_bit_window: float = 0.0,
        edge_timing_gain: float = 0.0,
        bit_evidence_source: str = "smoothed",
        adaptive_decision_threshold: float = 0.0,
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
        if noise_equalization_tau_s <= 0:
            raise ValueError("Equalization time constant must be positive")
        if not 0 < discriminator_smoothing_ms <= 0.45*1000/self.baud:
            raise ValueError("Smoothing must be positive and shorter than half a bit")
        self.noise_equalization_tau_s = float(noise_equalization_tau_s)
        self.discriminator_smoothing_ms = float(discriminator_smoothing_ms)
        # Opt-in integration-and-dump of mark/space evidence across the
        # central part of each symbol. Compute with a continuous causal
        # moving-average filter, then delay the bit decision by half the
        # integration window to keep the window centred on the nominal
        # bit midpoint. This does not delay or alter start-edge detection.
        if not 0 <= soft_bit_window <= 0.80:
            raise ValueError("soft_bit_window must be in 0..0.80 bit intervals")
        if not 0 <= edge_timing_gain <= 0.35:
            raise ValueError("edge_timing_gain must be in 0..0.35")
        if bit_evidence_source not in ("smoothed", "raw"):
            raise ValueError("bit_evidence_source must be smoothed or raw")
        if not 0 <= adaptive_decision_threshold <= 1:
            raise ValueError("adaptive_decision_threshold must be in 0..1")
        self.soft_bit_window = float(soft_bit_window)
        self.edge_timing_gain = float(edge_timing_gain)
        self.bit_evidence_source = str(bit_evidence_source)
        self.adaptive_decision_threshold = float(adaptive_decision_threshold)
        self._integrate_n = max(1,round(self.samples_per_bit*self.soft_bit_window))
        self._integrate_taps = np.full(self._integrate_n, 1/self._integrate_n)
        self._integrate_delay = (self._integrate_n-1)/2.0
        self._centre_delay_n = round(self._integrate_delay)
        self._centre_delay_taps = np.r_[np.zeros(self._centre_delay_n), 1.0]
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
        self._threshold = 0.05
        self._mark_gate = 0.20
        self.reset()

    def reset(self) -> None:
        self._mark_zi = np.zeros((len(self._sos), 2), dtype=np.complex128)
        self._space_zi = np.zeros_like(self._mark_zi)
        # Both envelopes use identical causal time constants; their ratio
        # compensates slow unequal mark/space fading and receiver tilt.
        self._avg_mark_zi = np.zeros(1, dtype=np.float64)
        self._avg_space_zi = np.zeros(1, dtype=np.float64)
        self._smooth_zi = np.zeros(len(self._smooth_taps)-1, dtype=np.float64)
        self._integrate_zi = np.zeros(len(self._integrate_taps)-1, dtype=np.float64)
        self._centre_delay_zi = np.zeros(len(self._centre_delay_taps)-1, dtype=np.float64)
        self._last_timing_edge = -2*self.samples_per_bit
        self._timing_adjustments = 0
        self._timing_shift_sum = 0.0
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
        # For experimental raw evidence, only the start-edge detector
        # uses the 7-ms discriminator smoothing. The bit integrator sees
        # bounded but unsmoothed normalized mark/space energy contrast,
        # preventing two cascaded boxcar filters from blurring transitions.
        source = raw_contrast if self.bit_evidence_source == "raw" else contrast
        integrated, self._integrate_zi = lfilter(
            self._integrate_taps, [1.0], source, zi=self._integrate_zi)
        # Align the original centre-sample evidence with the delayed
        # integrated symbol before confidence-based selection. Without
        # this FIFO, the fallback would erroneously use the next bit.
        centered, self._centre_delay_zi = lfilter(
            self._centre_delay_taps, [1.0], contrast, zi=self._centre_delay_zi)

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
                        self._bit_index = 0
                        self._bits = []
                        self._next_sample = time + 0.5*self.samples_per_bit
                        self.start_edges += 1
                    self._mark_run = 0
                elif value < -self._threshold or not signal_present:
                    self._mark_run = 0
            elif self._state == "FRAME":
                if self.edge_timing_gain and self._bit_index >= 1:
                    # Data transition timing correction relative to the
                    # predicted bit boundaries, not relative to bit centres.
                    # Limited gain/refractory period suppress noise-driven
                    # jitter. The decoder already relocks on each START.
                    if ((value >= 0) != (self._last_score >= 0)
                        and time-self._last_timing_edge > 0.6*self.samples_per_bit):
                        boundary = (self._next_sample - 0.5*self.samples_per_bit
                                    if time < self._next_sample
                                    else self._next_sample + 0.5*self.samples_per_bit)
                        error = time-boundary
                        if abs(error) <= 0.27*self.samples_per_bit:
                            correction = self.edge_timing_gain*error
                            self._next_sample += correction
                            self._last_timing_edge = time
                            self._timing_adjustments += 1
                            self._timing_shift_sum += correction
                if time < self._next_sample + self._integrate_delay:
                    self._last_score = float(value)
                    continue
                evidence = float(integrated[j])
                # Do not overrule a strongly decisive centre sample.
                # Apply integrate-and-dump only to uncertain bit samples;
                # this fallback is separately ablated in the benchmarks.
                if (self.adaptive_decision_threshold > 0
                        and abs(centered[j]) >= self.adaptive_decision_threshold):
                    evidence = float(centered[j])
                bit = int(evidence >= 0)
                self._contrast_sum += abs(evidence)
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
            "equalization_tau_s": self.noise_equalization_tau_s,
            "discriminator_smoothing_ms": self.discriminator_smoothing_ms,
            "mark_gate": self._mark_gate,
            "contrast_is_character_confidence": False,
            "soft_bit_window": self.soft_bit_window,
            "soft_bit_samples": self._integrate_n,
            "bit_evidence_source": self.bit_evidence_source,
            "adaptive_decision_threshold": self.adaptive_decision_threshold,
            "edge_timing_gain": self.edge_timing_gain,
            "timing_adjustments": self._timing_adjustments,
            "timing_shift_samples_sum": self._timing_shift_sum,
            "dcd_active": self.dcd_active,
            "snr_db": self.snr_db,
            "freq_offset": self.freq_offset,
            "afc_enabled": False,
            "mode": "ITA-2" if self.use_ita2 else "US-TTY",
        }
