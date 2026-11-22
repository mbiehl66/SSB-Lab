# SPDX-License-Identifier: GPL-3.0-or-later
"""Contest RTTY: operator-anchored 170-Hz pair lock and adjacent-pair guard.

The centre is selected by the operator and is *never* updated from the
strongest signal. Both mark and space are always centre +/- 85 Hz; no AFC.
A 1-s spectral evidence window tests whether the selected pair is present
and reasonably dominant. This is a conservative squelch, NOT a source
separator: stations offset by only a few hertz can be unresolvable.

Uses the separately licensed, staged GPLv3+ pydigi modem; see
pydigi_vendor/LICENSE. In CI this receives 48-kHz continuous samples.
"""
from __future__ import annotations

import numpy as np
from pydigi_vendor.rtty_streaming import StreamingRTTY

SAMPLE_RATE = 48000
SHIFT_HZ = 170.0
RTTY_CF1 = {'multi': 0.02, 'mask': 0.18, 'spectral': 0.28}
RTTY_CF_ORDER = ('multi', 'mask', 'spectral')
RTTY_BAND_HALF_WIDTH_HZ = 180.0


def rtty_band_edges(center_hz: float = 1000.0) -> tuple[float, float]:
    c = float(center_hz)
    if not np.isfinite(c) or c < 400 or c > 3000:
        raise ValueError('RTTY centre must be in the 400-3000 Hz audio band')
    return c - RTTY_BAND_HALF_WIDTH_HZ, c + RTTY_BAND_HALF_WIDTH_HZ


class SelectedPairGuard:
    """Streaming evidence detector that never searches to retune the receiver.

    Candidate offsets are only used to detect a *competing* pair. The selected
    mark/space centre remains immutable, even when a competitor is stronger.
    The energy ratio is empirical, not a calibrated SNR or proof of identity.
    """
    def __init__(self, center_hz: float, sample_rate: int = SAMPLE_RATE,
                 window_seconds: float = 1.0, hop_seconds: float = 0.25,
                 guard_db: float = 4.0, max_competitor_db: float = 0.75):
        rtty_band_edges(center_hz)
        if int(sample_rate) != SAMPLE_RATE:
            raise ValueError('48 kHz streaming input is required')
        self.center_hz = float(center_hz)
        self.mark_hz = self.center_hz - SHIFT_HZ / 2.0
        self.space_hz = self.center_hz + SHIFT_HZ / 2.0
        self.n = int(round(sample_rate * window_seconds))
        self.hop = int(round(sample_rate * hop_seconds))
        if self.n < sample_rate // 2 or self.hop <= 0:
            raise ValueError('Insufficient pair-frequency resolution')
        self.sample_rate = sample_rate
        self.guard_db = float(guard_db)
        self.max_competitor_db = float(max_competitor_db)
        self._history = np.empty(0, dtype=np.float32)
        self._since_update = 0
        self.ready = False
        self.pair_valid = False
        self.status = 'acquiring'
        self.pair_evidence_db = None
        self.competitor_margin_db = None
        self.strongest_competitor_offset_hz = None
        self.observations = 0
        self.observed_mark_hz = None
        self.observed_space_hz = None
        self.observed_center_hz = None
        self.observed_shift_hz = None

    def feed(self, block) -> bool:
        x = np.asarray(block, dtype=np.float32).reshape(-1)
        if not x.size:
            return self.pair_valid
        self._history = np.concatenate((self._history, x))[-self.n:]
        self._since_update += x.size
        if self._history.size < self.n:
            return self.pair_valid
        if self.ready and self._since_update < self.hop:
            return self.pair_valid
        self._since_update = 0
        self.ready = True
        self.observations += 1
        y = self._history.astype(np.float64)
        y -= np.mean(y)
        spectrum = np.abs(np.fft.rfft(y*np.hanning(y.size)))**2
        hz = np.fft.rfftfreq(y.size, 1.0/self.sample_rate)

        def bin_power(freq, radius=3.0):
            select=(hz>=freq-radius)&(hz<=freq+radius)
            return float(np.sum(spectrum[select]))+1e-18

        def carrier_peak(nominal):
            # RTTY keying means each carrier is intermittent. A 1-s window
            # permits frequency discrimination below 5 Hz without claiming
            # the simultaneous presence of two tones in each symbol.
            near=(hz>=nominal-55)&(hz<=nominal+55)
            candidate=np.flatnonzero(near)
            at=int(candidate[np.argmax(spectrum[candidate])])
            return float(hz[at]),float(spectrum[at])+1e-18

        fmark,pmark=carrier_peak(self.mark_hz)
        fspace,pspace=carrier_peak(self.space_hz)
        self.observed_mark_hz=fmark
        self.observed_space_hz=fspace
        self.observed_center_hz=(fmark+fspace)/2.0
        self.observed_shift_hz=fspace-fmark
        # Pair is structurally valid only if the two observed peaks are
        # separated by about 170 Hz. Never combine one peak from station A
        # with a displaced peak from station B and call it one tone pair.
        shift_error=abs(self.observed_shift_hz-SHIFT_HZ)
        center_error=self.observed_center_hz-self.center_hz
        local=((hz>=self.mark_hz-65)&(hz<=self.mark_hz+65))|(
               (hz>=self.space_hz-65)&(hz<=self.space_hz+65))
        excluded=(np.abs(hz-fmark)<8)|(np.abs(hz-fspace)<8)
        noise=float(np.median(spectrum[local&~excluded]))+1e-18
        self.pair_evidence_db=float(10*np.log10(min(pmark,pspace)/noise))
        target=min(bin_power(self.mark_hz),bin_power(self.space_hz))
        competitor=min(bin_power(fmark),bin_power(fspace))
        self.competitor_margin_db=float(10*np.log10(target/max(competitor,1e-18)))
        self.strongest_competitor_offset_hz=float(center_error)
        strong=self.pair_evidence_db>=self.guard_db
        valid_shift=shift_error<=2.0
        if not strong or not valid_shift:
            self.pair_valid=False
            self.status='pair_not_detected'
        elif abs(center_error)>1.5:
            self.pair_valid=False
            self.status='adjacent_ambiguous'
        else:
            self.pair_valid=True
            self.status='selected_pair'
        return self.pair_valid

    def diagnostics(self):
        return {
            'center_hz': self.center_hz,
            'mark_hz': self.mark_hz,
            'space_hz': self.space_hz,
            'shift_hz': SHIFT_HZ,
            'observed_mark_hz': self.observed_mark_hz,
            'observed_space_hz': self.observed_space_hz,
            'observed_center_hz': self.observed_center_hz,
            'observed_shift_hz': self.observed_shift_hz,
            'afc_enabled': False,
            'retune_from_signal': False,
            'pair_lock_status': self.status,
            'pair_evidence_db': self.pair_evidence_db,
            'competitor_margin_db': self.competitor_margin_db,
            'strongest_competitor_offset_hz': self.strongest_competitor_offset_hz,
            'ready': self.ready,
            'pair_valid': self.pair_valid,
            'observations': self.observations,
        }


class ContestRttyStream:
    """Stateful RTTY receiver with an immutable, operator-selected tone pair.

    Uses the existing corrected framed RTTY modem, but buffers decoded
    characters until the selected pair is confirmed. The guard may suppress
    a real weak signal rather than mistakenly emitting another station.
    """
    def __init__(self, tone_hz=1000.0, use_ita2=False, guard_enabled=True):
        self.tone_hz = float(tone_hz)
        self.mark_hz = self.tone_hz - 85.0
        self.space_hz = self.tone_hz + 85.0
        self.guard_enabled = bool(guard_enabled)
        self.guard = SelectedPairGuard(self.tone_hz)
        self.modem = StreamingRTTY(tone_hz=self.tone_hz,
                                   use_ita2=use_ita2)
        self._pending = ''
        self._locked = False
        self._good_observations = 0
        self._bad_observations = 0
        self._previous_observation = 0
        self.suppressed_characters = 0

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not x.size:
            return ''
        result = self.modem.process(x)
        valid = self.guard.feed(x)
        if not self.guard_enabled:
            return result
        if self.guard.observations != self._previous_observation:
            self._previous_observation = self.guard.observations
            if valid:
                self._good_observations += 1
                self._bad_observations = 0
            else:
                self._bad_observations += 1
                self._good_observations = 0
        if not self._locked:
            # Do not discard the first Baudot characters merely because the
            # first 1-second FFT contains mostly the 300-ms MARK preamble.
            # Require two positive 250-ms-spaced windows before releasing
            # this bounded acquisition buffer to the UI.
            self._pending = (self._pending + result)[-256:]
            if self._good_observations < 2:
                return ''
            self._locked = True
            text = self._pending
            self._pending = ''
            return text
        if self.guard.status == 'adjacent_ambiguous' and self._bad_observations >= 2:
            # Suppress only when a coherent *different* pair is identified.
            # Missing pair evidence during MARK idle is not a station switch:
            # muting on absence of two peaks caused clean Baudot deletions.
            self.suppressed_characters += len(result)
            return ''
        return result

    def diagnostics(self):
        return {
            **self.modem.diagnostics(), **self.guard.diagnostics(),
            'guard_enabled': self.guard_enabled,
            'acquisition_confirmed': self._locked,
            'good_observations': self._good_observations,
            'bad_observations': self._bad_observations,
            'suppressed_characters': self.suppressed_characters,
            'decoder_kind': 'contest-rtty-fixed-pair',
        }
