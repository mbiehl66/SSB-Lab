# SPDX-License-Identifier: GPL-3.0-or-later
"""Streaming rate-1/2, K=5 QPSK31 / QPSK63 receiver.

Shared pydigi-derived PSK front end and Varicode layer (GPLv3+).
The five-bit phase table follows https://www.arrl.org/psk31-spec .
16-state Viterbi with 32-symbol traceback is stateful across blocks.
The QPSK constellation is sideband-sensitive (default USB sense).
"""
from __future__ import annotations

from collections import deque

import numpy as np

from .psk_decoder import PSKDecoder
from ..transmit import QPSK_PHASE_DEGREES

_QPSK_STEPS = np.exp(1j * np.deg2rad(np.asarray(QPSK_PHASE_DEGREES))).astype(np.complex128)


class QPSKDecoder(PSKDecoder):
    """Four-phase differential demodulator with continuous soft Viterbi.

    No AFC. User must tune to the QPSK audio carrier. reverse=True
    reverses the quadrature phase sense for opposite sideband.
    """

    TRACEBACK = 32

    def __init__(self, baud=31.25, sample_rate=8000, frequency=1000,
                 afc_enabled=False, squelch_enabled=True, reverse=False):
        if afc_enabled:
            raise NotImplementedError("QPSK AFC has not been validated")
        super().__init__(baud=baud, sample_rate=sample_rate, frequency=frequency,
                         afc_enabled=False, squelch_enabled=squelch_enabled)
        self.reverse = bool(reverse)
        self._reset_viterbi()

    def _reset_viterbi(self):
        self._metrics = np.full(16, np.inf, dtype=np.float64)
        self._metrics[0] = 0.0
        self._history = deque()
        self.bits_decoded = 0

    def reset(self):
        super().reset()
        self._reset_viterbi()

    def _rx_symbol(self, symbol: complex) -> None:
        self.symbols_received += 1
        product = np.conj(self.prevsymbol) * symbol
        self.prevsymbol = symbol
        amplitude = abs(product)
        if amplitude < 1e-12:
            return
        observation = product / amplitude
        if self.reverse:
            observation = np.conj(observation)
        phase = np.angle(observation)
        self.phase = phase
        # Cos(4*phase) has maxima at 0, +/-pi/2 and pi, unlike
        # BPSK's cos(2*phase). It is constellation concentration,
        # NOT an independently estimated SNR or character confidence.
        self.quality_real = self._decayavg(self.quality_real, np.cos(4*phase), 50)
        self.quality_imag = self._decayavg(self.quality_imag, np.sin(4*phase), 50)
        self.metric = 100.0 * (
            self.quality_real*self.quality_real +
            self.quality_imag*self.quality_imag)
        if self.squelch_enabled:
            threshold = self.dcd_close_metric if self.dcd_active else self.dcd_open_metric
            self.dcd_active = self.metric >= threshold
        else:
            self.dcd_active = True

        previous = self._metrics
        next_metrics = np.full(16, np.inf, dtype=np.float64)
        decisions = np.zeros(16, dtype=np.uint8)
        decisions_bit = np.zeros(16, dtype=np.uint8)
        # Soft-distance Viterbi: distance from observed differential
        # phasor to the expected one for each permissible transition.
        for state in range(16):
            base = previous[state]
            if not np.isfinite(base):
                continue
            for bit in (0, 1):
                window = ((state << 1) | bit) & 31
                next_state = window & 15
                expected = _QPSK_STEPS[window]
                cost = abs(observation - expected)**2
                value = base + cost
                if value < next_metrics[next_state]:
                    next_metrics[next_state] = value
                    decisions[next_state] = state
                    decisions_bit[next_state] = bit
        finite_min = float(np.min(next_metrics))
        if np.isfinite(finite_min):
            next_metrics -= finite_min
        self._metrics = next_metrics
        self._history.append((decisions, decisions_bit))
        if len(self._history) > self.TRACEBACK:
            state = int(np.argmin(self._metrics))
            recovered = 0
            for states, bits in reversed(self._history):
                recovered = int(bits[state])
                state = int(states[state])
            self._history.popleft()
            self.bits_decoded += 1
            self._rx_bit(bool(recovered))

    def get_stats(self) -> dict:
        values = super().get_stats()
        values.update({
            "modulation": "QPSK",
            "viterbi_traceback_symbols": self.TRACEBACK,
            "viterbi_bits_emitted": self.bits_decoded,
            "reverse_phase_sense": self.reverse,
            "afc_enabled": False,
            "metric_is_calibrated_snr": False,
        })
        return values
