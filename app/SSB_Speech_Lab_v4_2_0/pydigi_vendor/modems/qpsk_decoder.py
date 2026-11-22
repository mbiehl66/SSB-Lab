# SPDX-License-Identifier: GPL-3.0-or-later
"""Streaming rate-1/2, K=5 QPSK31 / QPSK63 receiver.

Shared pydigi-derived PSK front end and Varicode layer (GPLv3+).
The five-bit phase table follows https://www.arrl.org/psk31-spec .
16-state Viterbi with configurable (default 32-symbol) traceback is stateful across blocks.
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
                 afc_enabled=False, squelch_enabled=True, reverse=False,
                 traceback_symbols=32,
                 early_survivor_release=False, min_release_symbols=12):
        if afc_enabled:
            raise NotImplementedError("QPSK AFC has not been validated")
        super().__init__(baud=baud, sample_rate=sample_rate, frequency=frequency,
                         afc_enabled=False, squelch_enabled=squelch_enabled)
        if (isinstance(traceback_symbols, bool) or
                not isinstance(traceback_symbols, int) or
                not 8 <= traceback_symbols <= 64):
            raise ValueError("QPSK Viterbi traceback must be an integer from 8 to 64 symbols")
        # Trellis traceback is *algorithmic latency*, not an audio buffer:
        # 32 symbols = 1024ms (31.25 baud) / 512ms (62.5 baud).
        # A shorter depth releases bits earlier but might degrade FEC.
        if (isinstance(min_release_symbols, bool) or
                not isinstance(min_release_symbols, int) or
                not 8 <= min_release_symbols <= traceback_symbols):
            raise ValueError("Min survivor release symbols must be integer in 8..traceback")
        self.TRACEBACK = traceback_symbols
        self.early_survivor_release = bool(early_survivor_release)
        self.min_release_symbols = min_release_symbols
        self.reverse = bool(reverse)
        self._reset_viterbi()

    def _reset_viterbi(self):
        self._metrics = np.full(16, np.inf, dtype=np.float64)
        self._metrics[0] = 0.0
        self._history = deque()
        # The per-step normalization in the Viterbi trellis yields an
        # instantaneous best-survivor path cost. Low sustained cost is
        # evidence of a valid rate-1/2 K=5 QPSK sequence, unlike plain
        # fourth-power phase coherence (which also rises on CW carriers).
        # Initialize conservatively to keep DCD closed during acquisition.
        self._viterbi_error = 1.0
        self._viterbi_last = 1.0
        self.dcd_open_cost = 0.30
        self.dcd_close_cost = 0.43
        # A Viterbi-compatible *unmodulated* carrier has near-zero
        # survivor cost but must not activate QPSK DCD. Track the
        # observed differential phase transitions independently.
        self._transition_activity = 0.0
        self.bits_decoded = 0
        self.early_release_count = 0
        # Bounded recent telemetry only; never accumulate history across a QSO.
        self.emitted_depths = deque(maxlen=256)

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
        self._transition_activity = (
            19.0 * self._transition_activity + abs(observation - (1+0j))
        ) / 20.0
        # Cos(4*phase) has maxima at 0, +/-pi/2 and pi, unlike
        # BPSK's cos(2*phase). It is constellation concentration,
        # NOT an independently estimated SNR or character confidence.
        self.quality_real = self._decayavg(self.quality_real, np.cos(4*phase), 50)
        self.quality_imag = self._decayavg(self.quality_imag, np.sin(4*phase), 50)
        self.metric = 100.0 * (
            self.quality_real*self.quality_real +
            self.quality_imag*self.quality_imag)
        # Keep the fourth-order constellation metric for diagnostics.
        # Carrier squelch is decided *after* the Viterbi update instead:
        # phase coherence alone rejected weak but successfully corrected
        # QPSK, while being overly responsive to narrowband carriers.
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
            self._viterbi_last = finite_min
            # Approximately 40 QPSK symbols of evidence. At 31/63 baud,
            # this is a 1.28/0.64-second exponentially weighted horizon.
            # Lower is a more consistent convolutional-code phase path.
            self._viterbi_error = (
                39.0 * self._viterbi_error + finite_min) / 40.0
            next_metrics -= finite_min
        if self.squelch_enabled:
            # Hysteresis prevents character loss during brief fades.
            # This is not an SNR estimator or a probability of correctness.
            threshold = (
                self.dcd_close_cost if self.dcd_active else self.dcd_open_cost)
            self.dcd_active = (
                np.isfinite(finite_min)
                and self._viterbi_error <= threshold
                and self._transition_activity >= 0.25)
        else:
            self.dcd_active = True
        self._metrics = next_metrics
        self._history.append((decisions, decisions_bit))
        # Mathematically safe early output: if ALL finite current survivor
        # paths share the same oldest decoded bit, no future Viterbi survivor
        # can reverse it. No estimated noise level or fixed 16-symbol
        # truncation is required; in ambiguous audio continue to the
        # original full TRACEBACK maximum. No AUDIO buffering or replay.
        if (self.early_survivor_release and
                len(self._history) >= self.min_release_symbols):
            bit = self._agreed_oldest_bit()
            if bit is not None:
                depth=len(self._history)
                self._history.popleft()
                self.early_release_count += 1
                self.emitted_depths.append(depth)
                self.bits_decoded += 1
                self._rx_bit(bool(bit))
                return
        if len(self._history) > self.TRACEBACK:
            state = int(np.argmin(self._metrics))
            recovered = 0
            for states, bits in reversed(self._history):
                recovered = int(bits[state])
                state = int(states[state])
            self.emitted_depths.append(len(self._history))
            self._history.popleft()
            self.bits_decoded += 1
            self._rx_bit(bool(recovered))

    def _agreed_oldest_bit(self):
        """Return an irreversible oldest trellis bit, or None if ambiguous.

        A surviving future path descends from one of today's finite
        16-state survivors. If they ALL agree on the oldest bit, future
        observations cannot change that bit. This is stronger than a
        cost-margin/probability heuristic.
        """
        agreed = None
        for current in np.flatnonzero(np.isfinite(self._metrics)):
            state = int(current)
            oldest = 0
            for parents, bits in reversed(self._history):
                oldest = int(bits[state])
                state = int(parents[state])
            if agreed is None:
                agreed = oldest
            elif oldest != agreed:
                return None
        return agreed

    def get_stats(self) -> dict:
        values = super().get_stats()
        values.update({
            "modulation": "QPSK",
            "viterbi_traceback_symbols": self.TRACEBACK,
            "viterbi_traceback_delay_ms": round(1000.0*self.TRACEBACK/self.baud,3),
            "viterbi_early_release_enabled": self.early_survivor_release,
            "viterbi_early_release_min_symbols": self.min_release_symbols,
            "viterbi_early_released_bits": self.early_release_count,
            "viterbi_median_recent_release_symbols": (
                float(np.median(self.emitted_depths)) if self.emitted_depths else None),
            "viterbi_max_recent_release_symbols": (
                max(self.emitted_depths) if self.emitted_depths else None),
            "viterbi_bits_emitted": self.bits_decoded,
            "dcd_method": "qpsk_viterbi_survivor_path_cost",
            "viterbi_path_cost": float(self._viterbi_error),
            "phase_transition_activity": float(self._transition_activity),
            "dcd_open_path_cost": self.dcd_open_cost,
            "dcd_close_path_cost": self.dcd_close_cost,
            "viterbi_path_cost_is_calibrated_snr": False,
            "reverse_phase_sense": self.reverse,
            "afc_enabled": False,
            "metric_is_calibrated_snr": False,
        })
        return values
