# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental QPSK31/63 continuous symbol-rate carrier acquisition/tracking.

No audio buffering, known preamble, TX text, calibrated SNR, or activation
delay. Audio is streamed to the same PSK/Viterbi decoder immediately.

At every 24 received symbols, score independent K=5, 16-state Viterbi
survivor *metrics* for a grid of possible residual carrier frequencies,
using DIFFERENTIAL QPSK symbol observations already produced by the modem.
Only adjust the existing NCO frequency when the decoded-code path score,
improvement over the unchanged frequency and 4th-power phase coherence
all support it. The NCO phase accumulator is not reset, so signal phase
remains continuous; existing FIR, symbol-clock and QPSK decoder state
are never recreated.

This is different from the offline 112-symbol blind-acquisition algorithm:
- no 3.58/1.79s lookahead/buffer
- 24-symbol decision windows (~768ms QPSK31, ~384ms QPSK63)
- ongoing ±1.5Hz steps after acquisition for slow drift
- if not confident, do not retune; retry on future symbol windows.

All thresholds are exploratory and not validated on the air. A transient
incorrect retune can still corrupt text, so this is NOT production code.
"""
from __future__ import annotations

import numpy as np

from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import QPSK_PHASE_DEGREES

_EXPECTED=np.exp(1j*np.deg2rad(np.array(QPSK_PHASE_DEGREES,dtype=float)))


class StreamingQPSKTracker(StreamingPSK):
    """48kHz audio in; plain decoded text out, no buffering or fake AFC."""

    def __init__(self, *, tone_hz=1000.0, speed=31, reverse=False,
                 acquire_symbols=24, min_coherence=0.65,
                 max_path_cost=0.30, min_score_gain=0.18,
                 traceback_symbols=32,
                 early_survivor_release=False,
                 early_min_symbols=12):
        super().__init__(tone_hz=tone_hz,modulation="qpsk",speed=speed,
                         reverse=reverse,filter_profile="baseline",
                         qpsk_traceback_symbols=traceback_symbols,
                         qpsk_early_survivor_release=early_survivor_release,
                         qpsk_early_min_symbols=early_min_symbols)
        if int(acquire_symbols)<12:
            raise ValueError("At least 12 symbols needed to score QPSK hypotheses")
        self.baud=31.25 if int(speed)==31 else 62.5
        self.reverse=bool(reverse)
        self.reverse_sense=-1.0 if reverse else 1.0
        self.initial_tone_hz=float(tone_hz)
        self.acquire_symbols=int(acquire_symbols)
        self.min_coherence=float(min_coherence)
        self.max_path_cost=float(max_path_cost)
        self.min_score_gain=float(min_score_gain)
        self._locked=False
        self._last_symbol=None
        self._symbol_count=0
        self._evaluated=0
        self._updates=[]
        self._last_window=None
        self._coherence=0.0
        self._state="seeking"
        self._tracking_vote=0
        self._tracking_direction=0
        self._late_alias_votes=0
        self._late_alias_candidate=None
        self._reset_window()
        dec=self.decoder
        self._original_rx_symbol=dec._rx_symbol
        dec._rx_symbol=self._rx_symbol_observe

    def _reset_window(self):
        # Once locked, correction is local to NCO; no long-term AFC integral.
        self._offset_grid=np.arange(-1.5,1.51,0.5) if self._locked else (
            np.arange(-10.0,10.01,1.0))
        self._rotators=np.exp(-2j*np.pi*self.reverse_sense*self._offset_grid/self.baud)
        self._metric=np.full((len(self._offset_grid),16),np.inf,dtype=np.float64)
        self._metric[:,0]=0.0
        self._sum=np.zeros(len(self._offset_grid),dtype=np.float64)
        self._window_count=0
        self._count_scored=0
        self._q4=0.0+0.0j
        self._phase_activity=0.0

    def _soft_code_cost(self, unit: complex):
        # Vectorize the alternative-frequency dimension: only 16*2
        # trellis transitions per candidate per symbol, not 21 full modems.
        z=unit*self._rotators
        new=np.full_like(self._metric,np.inf)
        for dest in range(16):
            bit=dest&1
            s0=dest//2
            s1=s0+8
            p0=_EXPECTED[(s0<<1)|bit]
            p1=_EXPECTED[(s1<<1)|bit]
            c0=self._metric[:,s0]+np.abs(z-p0)**2
            c1=self._metric[:,s1]+np.abs(z-p1)**2
            new[:,dest]=np.minimum(c0,c1)
        minimum=np.min(new,axis=1)
        self._metric=new-minimum[:,None]
        self._window_count+=1
        # Initial 6 symbols let unknown trellis state converge.
        if self._window_count>6:
            self._sum+=minimum
            self._count_scored+=1
            # Differential constellation is pi/2-spaced; u**4 cancels
            # coded phase but tracks stable carrier residual.
            self._q4+=unit**4
            self._phase_activity+=abs(unit-1.0)

    def _evaluate_window(self):
        if self._count_scored<6:return
        means=self._sum/self._count_scored
        nominal=int(np.argmin(np.abs(self._offset_grid)))
        best=int(np.argmin(means))
        best_cost=float(means[best])
        nom_cost=float(means[nominal])
        chosen=float(self._offset_grid[best])
        self._coherence=float(abs(self._q4)/self._count_scored)
        activity=float(self._phase_activity/self._count_scored)
        gain=nom_cost-best_cost
        confident=(self._coherence>=self.min_coherence and
                   best_cost<=self.max_path_cost and
                   activity>=0.22 and gain>=self.min_score_gain and
                   abs(chosen)>=0.45)
        # Require a *real* benefit to changing current NCO frequency.
        # Once tracking is active, allow smaller but still gated updates;
        # restrict each step to at most 1.5Hz.
        if self._locked:
            # Tracking in weak/QSB audio can otherwise chase stochastic
            # symbols and move the NCO away from the actual carrier.
            # Require a >=1Hz residual, clear code metric advantage, and
            # two CONSECUTIVE windows pointing in the same direction.
            proposed=(self._coherence>=self.min_coherence and
                      best_cost<=self.max_path_cost and
                      activity>=0.22 and gain>=0.12 and
                      abs(chosen)>=1.0)
            sign=1 if chosen>0 else -1
            if proposed:
                if self._tracking_direction==sign:
                    self._tracking_vote+=1
                else:
                    self._tracking_vote=1
                    self._tracking_direction=sign
            else:
                self._tracking_vote=0
                self._tracking_direction=0
            confident=proposed and self._tracking_vote>=2
        # A late large alias can be a spurious Viterbi path under
        # fading: in heldout 0dB AWGN + 12dB QSB, one-window +/-10 Hz
        # retunes occurred only after 120/144 symbols and corrupted text.
        # Require consecutive independent 24-symbol windows to agree
        # within 1 Hz for large adjustments after the first 72 symbols.
        if not self._locked:
            late_alias=(self._symbol_count>3*self.acquire_symbols and
                        abs(chosen)>=8.0)
            if confident and late_alias:
                if (self._late_alias_candidate is not None and
                    abs(chosen-self._late_alias_candidate)<=1.0):
                    self._late_alias_votes+=1
                else:
                    self._late_alias_votes=1
                    self._late_alias_candidate=chosen
                confident=self._late_alias_votes>=2
            elif not late_alias:
                self._late_alias_votes=0
                self._late_alias_candidate=None
            else:
                self._late_alias_votes=0
                self._late_alias_candidate=None
        before=float(self.decoder.frequency)
        if confident:
            after=float(np.clip(before+chosen,self.initial_tone_hz-10,
                                self.initial_tone_hz+10))
            if abs(after-before)>=0.4:
                # NCO setter preserves phase. Decoder FIR, timing, phase,
                # Varicode, Viterbi and DCD state remain continuous.
                self.decoder.set_frequency(after)
                self._updates.append({"at_symbol":self._symbol_count,
                     "at_s":round(self._symbol_count/self.baud,4),
                     "from_hz":round(before,3),"to_hz":round(after,3),
                     "step_hz":round(after-before,3),
                     "path_cost":round(best_cost,4),
                     "gain_against_nominal":round(gain,4),
                     "coherence":round(self._coherence,4)})
                self._locked=True
                self._tracking_vote=0
                self._tracking_direction=0
                self._late_alias_votes=0
                self._late_alias_candidate=None
                self._state="tracking"
        else:
            self._state="holding" if self._locked else "seeking"
        self._last_window={
            "best_candidate_hz":chosen,"code_cost":best_cost,
            "unchanged_cost":nom_cost,"relative_gain":gain,
            "fourth_power_coherence":self._coherence,
            "phase_activity":activity,"update_accepted":bool(confident),
            "late_alias_votes":self._late_alias_votes}
        self._evaluated+=1
        self._reset_window()

    def _rx_symbol_observe(self,symbol):
        dec=self.decoder
        # Before the existing Viterbi receiver consumes this symbol,
        # its previous complex symbol is available. This is exactly
        # the existing demodulator's differential observation.
        before=dec.prevsymbol
        u=np.conj(before)*symbol
        amp=float(abs(u))
        # Let the original decoder produce text without interruption.
        self._original_rx_symbol(symbol)
        self._symbol_count+=1
        if amp>1e-11:
            u=u/amp
            if self.reverse: u=np.conj(u)
            self._soft_code_cost(complex(u))
        if self._window_count>=self.acquire_symbols:
            self._evaluate_window()

    def diagnostics(self):
        d=super().diagnostics()
        d.update({
            "tracker":"experimental_symbol_rate_parallel_trellis",
            "tracker_active":self._locked,
            "tracker_state":self._state,
            "tracker_no_audio_buffer":True,
            "acquisition_window_symbols":self.acquire_symbols,
            "acquisition_window_s":round(self.acquire_symbols/self.baud,4),
            "total_symbols_scored":self._symbol_count,
            "carrier_corrections":list(self._updates),
            "carrier_correction_count":len(self._updates),
            "carrier_tone_now_hz":float(self.decoder.frequency),
            "carrier_fourth_coherence":self._coherence,
            "last_code_comparison":self._last_window,
            "afc_enabled":False,
            "no_unsafe_phase_afc_integrator":True})
        return d
