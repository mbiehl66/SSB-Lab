# SPDX-License-Identifier: GPL-3.0-or-later
# Derived from ckoval7/pydigi (pydigi/core/afc.py), upstream commit 99646af82ab2ddb7b274bc731ace64ec792bc883.
# Copyright: original pydigi contributors; redistributed under GPLv3-or-later.
# Adapted for SSB Lab on 2026-11-20. The GPLv3+ obligations apply to this port
# and to distributions incorporating it, as with previously vendored fldigi code.
"""
Automatic Frequency Control (AFC)

This module provides frequency tracking and correction for digital receivers.
AFC compensates for frequency offset between transmitter and receiver due to:
    - Radio oscillator drift (temperature, aging)
    - Doppler shift (moving stations)
    - Operator tuning error

Reference:
    - fldigi: Search for 'afcmetric', 'freqerr', 'set_freq()' in mode implementations
    - Gardner, "Phaselock Techniques" 3rd ed.
    - Lyons, "Understanding Digital Signal Processing"
"""

import numpy as np
from typing import Optional, Tuple


class PhaseAFC:
    """
    AFC for phase-based modulations (PSK, QPSK, 8PSK).

    Tracks frequency offset by measuring phase drift over time.
    Since frequency is the derivative of phase:
        freq_error = phase_drift / (2π × time)

    The AFC integrates phase error measurements to estimate
    the frequency offset, then adjusts the receiver NCO.

    Algorithm:
        1. Measure phase error from demodulator
        2. Low-pass filter to get phase drift rate
        3. Convert phase drift to frequency offset
        4. Update NCO to compensate

    Example:
        >>> afc = PhaseAFC(alpha=0.01, max_offset=100.0)
        >>> nco = NCO(frequency=1000.0, sample_rate=8000)
        >>>
        >>> for sample in samples:
        >>>     # Mix down to baseband
        >>>     baseband = sample * nco.mix_down()
        >>>
        >>>     # Demodulate and get phase error
        >>>     phase_error = demodulate(baseband)
        >>>
        >>>     # Update AFC
        >>>     freq_offset = afc.update(phase_error)
        >>>     nco.set_frequency(1000.0 + freq_offset)
    """

    def __init__(
        self,
        alpha: float = 0.01,
        max_offset: float = 100.0,
        damping: float = 1.0
    ):
        """
        Initialize phase-based AFC.

        Args:
            alpha: Tracking rate (0-1)
                  Lower = slower tracking, more stable
                  Higher = faster tracking, less stable
                  Typical values: 0.001 to 0.1
            max_offset: Maximum frequency offset (Hz)
                       Clamps correction to prevent runaway
            damping: Damping factor for 2nd-order loop
                    1.0 = critically damped (default)
                    < 1.0 = underdamped (faster, may oscillate)
                    > 1.0 = overdamped (slower, very stable)
        """
        self.alpha = alpha
        self.max_offset = max_offset
        self.damping = damping

        # State variables
        self.freq_offset = 0.0  # Current frequency offset estimate (Hz)
        self.phase_accum = 0.0  # Accumulated phase for 2nd-order loop

        # For bandwidth calculation
        self.omega_n = alpha  # Natural frequency
        self.zeta = damping   # Damping factor

    def update(self, phase_error: float, symbol_rate: Optional[float] = None) -> float:
        """
        Update frequency offset estimate from phase error.

        Args:
            phase_error: Phase error in radians
                        Positive = signal phase leading
                        Negative = signal phase lagging
            symbol_rate: Optional symbol rate (Hz) for scaling
                        If provided, converts phase error per symbol
                        to frequency error

        Returns:
            Current frequency offset estimate (Hz)

        Note:
            For PSK demodulators, phase_error typically comes from:
                phase_error = angle(received_symbol * conj(expected_symbol))
        """
        # Simple first-order loop
        # Frequency is derivative of phase, so integrate phase error
        # fldigi psk::phaseafc() rejects symbol decisions outside +/-pi/2
        # BEFORE modifying the frequency estimator. Upstream pydigi omitted
        # this essential gate. Guard this class even though the PSK31 path
        # deliberately keeps AFC disabled pending further drift validation.
        if not np.isfinite(phase_error) or abs(phase_error) > np.pi / 2:
            return self.freq_offset
        self.freq_offset += self.alpha * phase_error

        # Clamp to max offset
        self.freq_offset = np.clip(
            self.freq_offset,
            -self.max_offset,
            self.max_offset
        )

        return self.freq_offset

    def update_2nd_order(
        self,
        phase_error: float,
        loop_gain: float = 1.0
    ) -> float:
        """
        Update using 2nd-order loop for better tracking.

        A 2nd-order loop has both proportional and integral paths,
        providing better steady-state tracking of constant frequency offsets.

        Args:
            phase_error: Phase error in radians
            loop_gain: Overall loop gain multiplier

        Returns:
            Current frequency offset estimate (Hz)
        """
        # Proportional + Integral loop filter
        # Gains from natural frequency and damping
        K_p = 2 * self.zeta * self.omega_n * loop_gain
        K_i = (self.omega_n ** 2) * loop_gain

        # Proportional path (immediate correction)
        freq_correction = K_p * phase_error

        # Integral path (accumulated correction)
        self.phase_accum += K_i * phase_error
        self.phase_accum = np.clip(self.phase_accum, -self.max_offset, self.max_offset)

        # Total frequency offset
        self.freq_offset = freq_correction + self.phase_accum
        self.freq_offset = np.clip(self.freq_offset, -self.max_offset, self.max_offset)

        return self.freq_offset

    def reset(self):
        """Reset AFC state."""
        self.freq_offset = 0.0
        self.phase_accum = 0.0

    def get_offset(self) -> float:
        """Get current frequency offset estimate."""
        return self.freq_offset

