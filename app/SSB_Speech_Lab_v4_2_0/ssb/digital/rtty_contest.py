# SPDX-License-Identifier: GPL-3.0-or-later
"""Contest RTTY with operator-selected MARK-preamble acquisition per burst.

A valid RTTY burst starts with a sustained MARK. Verify the carrier frequency
of that MARK *before* processing or displaying any Baudot characters. A quiet
gap invalidates acquisition and requires a new frequency check: a different
operator cannot inherit the previous station's pair lock.

MARK and SPACE are always derived from one manually selected centre and fixed
170-Hz shift. AFC and automatic strongest-station tracking remain disabled.

This is an experimental deterministic guard, not blind source separation.
Weak noisy receptions and truly co-channel 5-Hz overlaps require further tests.
The derived modem remains GPLv3-or-later (pydigi_vendor).
"""
from __future__ import annotations

from collections import deque

import numpy as np
from pydigi_vendor.rtty_streaming import StreamingRTTY

SAMPLE_RATE = 48000
SHIFT_HZ = 170.0
RTTY_CF1 = {'multi': 0.02, 'mask': 0.18, 'spectral': 0.28}
RTTY_CF_ORDER = ('multi', 'mask', 'spectral')
RTTY_BAND_HALF_WIDTH_HZ = 180.0

# The experimental TX produces 300 ms continuous MARK before Baudot framing.
# 220 ms frequency integration leaves ~80 ms for receiver startup.
PREAMBLE_SECONDS = 0.22
FRAME_SAMPLES = 480              # 10 ms presence/absence frames
QUIET_FRAMES = 12                # 120 ms must be quiet before new acquisition
MIN_BURST_RMS = 0.003            # Reject extremely quiet input (not calibrated DCD)
MIN_CARRIER_PROMINENCE_DB = 12.0 # Short-time narrowband peak / spectral floor
CARRIER_WINDOW_FRAMES = 4        # 40ms: tracks activity despite continuous noise
MAX_MARK_ERROR_HZ = 2.5         # 20-50 Hz offset rejection; 5 Hz is stress case
MIN_PEAK_TO_FLOOR_DB = 12.0


def rtty_band_edges(center_hz: float = 1000.0) -> tuple[float, float]:
    c = float(center_hz)
    if not np.isfinite(c) or c < 400 or c > 3000:
        raise ValueError('RTTY centre must be in the 400-3000 Hz audio band')
    return c - RTTY_BAND_HALF_WIDTH_HZ, c + RTTY_BAND_HALF_WIDTH_HZ


class MarkPreambleGuard:
    """Frequency measurement during a 220-ms sustained MARK burst onset.

    Never searches for a different station and never modifies the receiver
    centre. A distant strongest peak is a reason to reject this new burst.
    """
    def __init__(self, center_hz: float):
        rtty_band_edges(center_hz)
        self.center_hz = float(center_hz)
        self.mark_hz = self.center_hz - SHIFT_HZ / 2.0
        self.space_hz = self.center_hz + SHIFT_HZ / 2.0
        self.last_mark_hz: float | None = None
        self.peak_to_floor_db: float | None = None
        self.center_error_hz: float | None = None
        self.observations = 0
        self.accepted = False

    @staticmethod
    def _spectrum(x):
        # Zero-padding interpolates the Hann spectrum; it does not create
        # extra statistical information or a false promise of resolution.
        x = np.asarray(x, dtype=np.float64)
        x = x - float(x.mean())
        nfft = 1 << (max(len(x)*4, 1024) - 1).bit_length()
        power = np.abs(np.fft.rfft(x*np.hanning(len(x)), nfft))**2
        hz = np.fft.rfftfreq(nfft, 1.0/SAMPLE_RATE)
        return hz, power

    def verify(self, samples) -> bool:
        y = np.asarray(samples, dtype=np.float32).reshape(-1)
        self.observations += 1
        if y.size < int(PREAMBLE_SECONDS*SAMPLE_RATE):
            self.accepted = False
            return False
        # The last ~200 ms exclude possible startup audio-worklet delay,
        # remaining within the TX's 300-ms MARK preamble.
        n = int(0.20*SAMPLE_RATE)
        hz, power = self._spectrum(y[-n:])
        search = (hz >= self.mark_hz-60) & (hz <= self.mark_hz+60)
        idx = np.flatnonzero(search)
        peak_idx = int(idx[np.argmax(power[idx])])
        peak_hz = float(hz[peak_idx])
        self.last_mark_hz = peak_hz
        self.center_error_hz = peak_hz-self.mark_hz
        # Median of local non-carrier bins estimates a spectral noise floor,
        # not an RF SNR. Exclude expected/carrier peaks and main lobes.
        bg_region = search & (np.abs(hz - peak_hz) >= 14)
        floor = float(np.median(power[bg_region])) + 1e-18
        self.peak_to_floor_db = float(
            10*np.log10((float(power[peak_idx])+1e-18)/floor)
        )
        self.accepted = bool(
            abs(self.center_error_hz) <= MAX_MARK_ERROR_HZ and
            self.peak_to_floor_db >= MIN_PEAK_TO_FLOOR_DB
        )
        return self.accepted

    def diagnostics(self):
        return {
            'center_hz': self.center_hz, 'mark_hz': self.mark_hz,
            'space_hz': self.space_hz, 'shift_hz': SHIFT_HZ,
            'afc_enabled': False, 'retune_from_signal': False,
            'observed_mark_hz': self.last_mark_hz,
            'observed_space_hz': None,
            'observed_center_hz':
                None if self.last_mark_hz is None else self.last_mark_hz+85.0,
            'observed_shift_hz': None,
            'pair_evidence_db': self.peak_to_floor_db,
            'competitor_margin_db': None,
            'strongest_competitor_offset_hz': self.center_error_hz,
            'pair_valid': self.accepted, 'ready': self.observations>0,
            'observations': self.observations,
        }


class ContestRttyStream:
    """Burst-aware decoder that cannot inherit lock across an idle interval.

    SEARCH -> VERIFY (buffer first 220 ms) -> ACCEPT or REJECT.
    A 120-ms quiet interval resets both guard and modem for the next caller.
    All modulation samples preceding verification are replayed on ACCEPT so
    the initial Baudot characters are not lost.
    """
    def __init__(self, tone_hz=1000.0, use_ita2=False, guard_enabled=True):
        self.tone_hz = float(tone_hz)
        self.mark_hz = self.tone_hz-85.0
        self.space_hz = self.tone_hz+85.0
        self.use_ita2 = bool(use_ita2)
        self.guard_enabled = bool(guard_enabled)
        self.guard = MarkPreambleGuard(self.tone_hz)
        self.modem = self._new_modem()
        self._remainder = np.empty(0, dtype=np.float32)
        self._candidate = []
        self._candidate_n = 0
        self._state = 'SEARCH'
        self._quiet_frames = 0
        self._max_quiet = QUIET_FRAMES
        self._recent_frames = deque(maxlen=CARRIER_WINDOW_FRAMES)
        self.carrier_prominence_db = None
        self._burst_count = 0
        self.accepted_bursts = 0
        self.rejected_bursts = 0
        self.suppressed_characters = 0

    def _new_modem(self):
        return StreamingRTTY(tone_hz=self.tone_hz, use_ita2=self.use_ita2)

    def _reset_for_new_burst(self):
        self._state = 'SEARCH'
        self._candidate = []
        self._candidate_n = 0
        self._quiet_frames = 0
        self.modem = self._new_modem()

    def _carrier_present(self, frame) -> bool:
        """Detect a keyed line against the receiver noise spectrum.

        With nonzero Gaussian HF noise there is no actual zero-energy gap.
        Requiring a narrow spectral peak at either tone location permits
        the next transmission to acquire independently even if noise carries
        on continuously. A stronger offset station also counts as activity,
        but must pass the separate precisely tuned MARK preamble check.
        """
        self._recent_frames.append(frame.copy())
        if len(self._recent_frames) < CARRIER_WINDOW_FRAMES:
            return False
        y = np.concatenate(self._recent_frames).astype(np.float64)
        rms = float(np.sqrt(np.mean(y*y)))
        if rms < MIN_BURST_RMS:
            self.carrier_prominence_db = None
            return False
        y -= y.mean()
        power = np.abs(np.fft.rfft(
            y * np.hanning(y.size), n=4096))**2
        hz = np.fft.rfftfreq(4096, 1.0/SAMPLE_RATE)
        # Mark/space separation is fixed, but a competing 20-50 Hz-offset
        # pair must still be treated as an active transmission (REJECT state).
        nearby = (
            ((hz >= self.mark_hz-60) & (hz <= self.mark_hz+60)) |
            ((hz >= self.space_hz-60) & (hz <= self.space_hz+60))
        )
        reference = (hz >= self.mark_hz-75) & (hz <= self.space_hz+75)
        floor = float(np.median(power[reference]))+1e-15
        peak = float(np.max(power[nearby]))+1e-15
        self.carrier_prominence_db = float(10*np.log10(peak/floor))
        return self.carrier_prominence_db >= MIN_CARRIER_PROMINENCE_DB

    def _frame(self, frame) -> str:
        # This activity test works with continuous background noise; the
        # previous absolute-RMS-only detector could never see an HF gap.
        present = self._carrier_present(frame)

        if not present:
            self._quiet_frames += 1
            if self._quiet_frames >= self._max_quiet:
                if self._state != 'SEARCH':
                    self._reset_for_new_burst()
                return ''
            if self._state == 'ACCEPT':
                return self.modem.process(frame)
            return ''

        self._quiet_frames = 0
        if self._state == 'SEARCH':
            self._burst_count += 1
            self._state = 'VERIFY'
            # Include the short onset history so verification happens during
            # the ~300-ms TX preamble, and replay the entire signal to the
            # decoder after a successful operator-anchored verification.
            self._candidate = [a.copy() for a in self._recent_frames]
            self._candidate_n = sum(len(a) for a in self._candidate)
            if self._candidate_n >= int(PREAMBLE_SECONDS*SAMPLE_RATE):
                raise AssertionError('Preamble verification window too short')
            return ''
        if self._state == 'VERIFY':
            self._candidate.append(frame.copy())
            self._candidate_n += len(frame)
            if self._candidate_n < int(PREAMBLE_SECONDS*SAMPLE_RATE):
                return ''
            all_audio = np.concatenate(self._candidate)
            self._candidate = []
            self._candidate_n = 0
            if self.guard.verify(all_audio) or not self.guard_enabled:
                self._state = 'ACCEPT'
                self.accepted_bursts += 1
                self.modem = self._new_modem()
                return self.modem.process(all_audio)
            self._state = 'REJECT'
            self.rejected_bursts += 1
            return ''

        if self._state == 'ACCEPT':
            return self.modem.process(frame)
        return ''

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not x.size:
            return ''
        data = np.concatenate((self._remainder, x))
        count = len(data)//FRAME_SAMPLES
        text = []
        for i in range(count):
            result = self._frame(
                data[i*FRAME_SAMPLES:(i+1)*FRAME_SAMPLES])
            if result:
                text.append(result)
        self._remainder = data[count*FRAME_SAMPLES:].copy()
        return ''.join(text)

    def diagnostics(self):
        status = {
            'SEARCH': 'acquiring',
            'VERIFY': 'verifying_mark_preamble',
            'ACCEPT': 'selected_pair',
            'REJECT': 'adjacent_ambiguous',
        }[self._state]
        return {
            **self.modem.diagnostics(), **self.guard.diagnostics(),
            'pair_lock_status': status,
            'guard_enabled': self.guard_enabled,
            'acquisition_confirmed': self._state == 'ACCEPT',
            'burst_state': self._state,
            'burst_count': self._burst_count,
            'accepted_bursts': self.accepted_bursts,
            'rejected_bursts': self.rejected_bursts,
            'suppressed_characters': self.suppressed_characters,
            'decoder_kind': 'contest-rtty-preamble-locked',
            'preamble_seconds': PREAMBLE_SECONDS,
            'carrier_prominence_db': self.carrier_prominence_db,
            'carrier_threshold_db': MIN_CARRIER_PROMINENCE_DB,
            'max_mark_error_hz': MAX_MARK_ERROR_HZ,
        }
