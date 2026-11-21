# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental preamble-based QPSK frequency acquisition.

Not a production modem, and NOT continuous AFC. Designed to test whether
known 0-bit phase-reversal preambles can correct +/-3..8Hz audio-tone error
before the existing QPSK Viterbi decoder sees any symbols.

Acquire once over first 48 symbols (1.536s QPSK31, .768s QPSK63). This
requires capture at the *beginning* of a transmission with a conventional
phase-reversal preamble, including the current SSB Lab transmitter. It will
NOT work reliably for capture mid-QSO or for transmitters with a different
preamble, and it will not follow drift after acquisition. A confidence gate
returns to unchanged requested tuning if acquisition is uncertain.

No changes to vendored PSK decoder, DCD, AFC, TX audio or other modes.
"""
from __future__ import annotations

import numpy as np

from pydigi_vendor.streaming import StreamingPSK


class PreambleAcquiringQPSK:
    def __init__(self, *, tone_hz=1000.0, speed=31, reverse=False,
                 min_coherence=0.80, max_offset_hz=9.0,
                 filter_modifier=None):
        if speed not in (31,63):
            raise ValueError("Only QPSK31 and QPSK63 supported")
        self.nominal_tone=float(tone_hz)
        self.speed=int(speed)
        self.reverse=bool(reverse)
        self.baud=31.25 if speed==31 else 62.5
        self.min_coherence=float(min_coherence)
        self.max_offset_hz=float(max_offset_hz)
        self.filter_modifier=filter_modifier
        self.acquire_samples=round(48000*48/self.baud)
        self._pending=[]
        self._pending_size=0
        self.receiver=None
        self.estimated_offset_hz=0.0
        self.coherence=0.0
        self.acquired=False
        self.reason="not_started"
        self.preamble_symbols=0

    def _new_receiver(self, frequency):
        receiver=StreamingPSK(tone_hz=frequency,modulation="qpsk",
                              speed=self.speed,reverse=self.reverse)
        if self.filter_modifier is not None:
            self.filter_modifier(receiver)
        return receiver

    def _estimate(self, buffered):
        probe=self._new_receiver(self.nominal_tone)
        symbols=[]
        # We only need exact sampling instances for the phase-reversal
        # preamble, not Viterbi decoding during the preliminary probe.
        probe.decoder._rx_symbol=lambda symbol: symbols.append(symbol)
        probe.process(buffered[:self.acquire_samples])
        self.preamble_symbols=len(symbols)
        if len(symbols)<20:
            self.reason="insufficient_symbol_evidence"
            return 0.0
        s=np.asarray(symbols,dtype=np.complex128)
        # Ignore initialization, pulse-shaping/filter delay and the
        # startup transient. Under a genuine 'zero' QPSK preamble the
        # differential phasor is -exp(j 2pi f_error / baud).
        diff=np.conj(s[6:-1])*s[7:]
        mask=np.abs(diff)>1e-11
        diff=diff[mask]
        if len(diff)<20:
            self.reason="insufficient_phase_energy"
            return 0.0
        unit=(-diff)/np.abs(diff)
        mean=np.mean(unit)
        self.coherence=float(abs(mean))
        offset=float(np.angle(mean)*self.baud/(2*np.pi))
        if self.coherence < self.min_coherence:
            self.reason="noncoherent_preamble"
            return 0.0
        if abs(offset)>self.max_offset_hz:
            self.reason="offset_outside_acquisition_range"
            return 0.0
        self.acquired=True
        self.reason="coherent_phase_reversal_preamble"
        return offset

    def process(self,samples):
        x=np.asarray(samples,dtype=np.float64).reshape(-1)
        if not x.size:
            return ""
        if self.receiver is not None:
            return self.receiver.process(x)
        self._pending.append(x.copy())
        self._pending_size+=len(x)
        if self._pending_size<self.acquire_samples:
            return ""
        buffered=np.concatenate(self._pending)
        self._pending.clear()
        self._pending_size=0
        offset=self._estimate(buffered)
        self.estimated_offset_hz=float(offset)
        self.receiver=self._new_receiver(self.nominal_tone+offset)
        return self.receiver.process(buffered)

    def finish(self):
        """Finalize a short signal shorter than acquisition interval."""
        if self.receiver is not None or not self._pending:
            return ""
        buffered=np.concatenate(self._pending)
        self._pending.clear()
        self._pending_size=0
        # No preamble evidence: unchanged nominal receiver.
        self.reason="insufficient_input"
        self.receiver=self._new_receiver(self.nominal_tone)
        return self.receiver.process(buffered)

    def diagnostics(self):
        diag=self.receiver.diagnostics() if self.receiver else {}
        return {**diag,
                "method":"experimental_qpsk_phase_reversal_preamble",
                "acquired":self.acquired,
                "acquisition_reason":self.reason,
                "coherence":self.coherence,
                "estimated_offset_hz":self.estimated_offset_hz,
                "preamble_symbols":self.preamble_symbols,
                "acquisition_delay_s":self.acquire_samples/48000,
                "continuous_afc":False}
