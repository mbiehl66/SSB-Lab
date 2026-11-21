# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental QPSK blind carrier acquisition via 4-fold phase and FEC scores.

Works without a known preamble by using phase differences raised to 4th
power and Viterbi code constraints to disambiguate phase-rotation branches.
This is a proof-of-concept; no continuous tracking or production changes.

Steps:
 1. Buffer 112 QPSK symbols at nominal tone, capture ordinary symbol stream.
 2. Fourth-power differential phasors estimate offset modulo baud/4.
 3. Try frequency candidates separated by baud/4, and the nominal tone.
 4. Choose lowest mean incremental Viterbi survivor-path cost after
    traceback settling; never score against the true/reference message.
 5. Only accept if code-cost and carrier-activity pass a basic gate;
    otherwise fall back to original user-requested tone.

Avoid multiplying sample rates or filtering more aggressively to obtain a
'better' score. The purpose is to test phase/code-aware frequency choice.
"""
from __future__ import annotations

import numpy as np
from pydigi_vendor.streaming import StreamingPSK


class BlindQPSKAcquirer:
    def __init__(self, *, tone_hz=1000.0, speed=31,
                 reverse=False, max_offset=10.0,
                 min_fourth_coherence=0.30,
                 max_path_cost=0.45,
                 min_path_margin=0.02):
        if int(speed) not in (31,63):
            raise ValueError("Only QPSK31/63 are tested")
        self.tone_hz=float(tone_hz)
        self.speed=int(speed)
        self.reverse=bool(reverse)
        self.baud=31.25 if speed==31 else 62.5
        self.max_offset=float(max_offset)
        self.min_fourth_coherence=float(min_fourth_coherence)
        self.max_path_cost=float(max_path_cost)
        self.min_path_margin=float(min_path_margin)
        self.acquire_samples=int(round(48000*112/self.baud))
        self._pending=[]
        self._pending_size=0
        self.receiver=None
        self.frequency_candidates=[]
        self.fourth_coherence=0.0
        self.estimated_offset_hz=0.0
        self.acquired=False
        self.reason="not_started"

    def _new_receiver(self,freq):
        return StreamingPSK(tone_hz=freq,modulation="qpsk",
                            speed=self.speed,reverse=self.reverse)

    def _hypotheses(self,buffered):
        p=self._new_receiver(self.tone_hz)
        symbols=[]
        p.decoder._rx_symbol=lambda s: symbols.append(s)
        p.process(buffered[:self.acquire_samples])
        if len(symbols)<35:
            self.reason="too_few_symbols"
            return [0.0]
        s=np.asarray(symbols,dtype=complex)
        diff=np.conj(s[8:-1])*s[9:]
        mask=(abs(diff)>1e-11)
        if int(mask.sum())<30:
            self.reason="low_signal_amplitude"
            return [0.0]
        u=diff[mask]/np.abs(diff[mask])
        q4=np.mean(u**4)
        self.fourth_coherence=float(abs(q4))
        if self.fourth_coherence<self.min_fourth_coherence:
            self.reason="insufficient_qpsk_constellation_coherence"
            return [0.0]
        base=float(np.angle(q4)*self.baud/(8*np.pi))
        candidates=[base+k*self.baud/4 for k in range(-2,3)]
        candidates=[v for v in candidates if abs(v)<=self.max_offset]
        # Nominal is the explicit safe fallback, though not necessarily an
        # alias of the blind estimate.
        candidates.append(0.0)
        unique=[]
        for x in sorted(candidates,key=lambda x:(abs(x),x)):
            if not any(abs(x-y)<0.05 for y in unique):
                unique.append(x)
        self.reason="scoring_viterbi_frequency_hypotheses"
        return unique

    def _score_candidate(self,buffered,delta):
        r=self._new_receiver(self.tone_hz+delta)
        d=r.decoder
        instant=[]
        original=d._rx_symbol
        def capture(symbol):
            original(symbol)
            instant.append(float(d._viterbi_last))
        d._rx_symbol=capture
        output=r.process(buffered)
        # Restore ordinary callback before preserving live decoder state.
        d._rx_symbol=original
        tail=np.asarray(instant[16:],dtype=float)
        # The full symbol sequence includes transient acquisition; report
        # cost on last ~40 symbols only, after the trellis has started.
        if not len(tail):
            score=float("inf")
        else:
            score=float(np.mean(tail[-40:]))
        return r,output,score,float(d._transition_activity),bool(d.dcd_active)

    def _choose(self,buffered):
        hypotheses=self._hypotheses(buffered)
        results=[]
        for delta in hypotheses:
            r,output,score,activity,dcd=self._score_candidate(buffered,delta)
            results.append({"frequency_offset_hz":float(delta),
                            "cost":score,"activity":activity,
                            "dcd":dcd,"receiver":r,"output":output})
        ordered=sorted(results,key=lambda a:(a["cost"],abs(a["frequency_offset_hz"])))
        for x in ordered:
            self.frequency_candidates.append({
                k:x[k] for k in ("frequency_offset_hz","cost","activity","dcd")})
        best=ordered[0]
        runnerup=ordered[1] if len(ordered)>1 else None
        cost_gap=runnerup["cost"]-best["cost"] if runnerup else float("inf")
        accept=(self.reason=="scoring_viterbi_frequency_hypotheses" and
                best["cost"]<self.max_path_cost and
                best["activity"]>=0.25 and
                (runnerup is None or cost_gap>=self.min_path_margin))
        if accept:
            self.acquired=True
            self.reason="blind_qpsk_code_aware_frequency"
            selected=best
            self.estimated_offset_hz=best["frequency_offset_hz"]
        else:
            # If no trustworthy acquisition, use existing nominal-tuned
            # receiver; no tuning from noise nor candidate guesses.
            self.acquired=False
            self.reason="ambiguous_code_score_or_no_carrier"
            selected=next((x for x in results if x["frequency_offset_hz"]==0.0),None)
            if selected is None:
                selected=self._score_candidate(buffered,0.0)
                # Fallback calculation is normally unnecessary.
                r,output,score,activity,dcd=selected
                selected={"receiver":r,"output":output}
        # Do not allow diagnostic symbol-intercept callbacks to retain
        # additional list state after selection. The receiver maintains
        # all normal DSP state, but the callback can be replaced safely.
        self.receiver=selected["receiver"]
        return selected["output"]

    def process(self,samples):
        x=np.asarray(samples,dtype=np.float64).reshape(-1)
        if x.size==0:return ""
        if self.receiver is not None:
            return self.receiver.process(x)
        self._pending.append(x.copy())
        self._pending_size+=len(x)
        if self._pending_size<self.acquire_samples:
            return ""
        buffered=np.concatenate(self._pending)
        self._pending.clear()
        self._pending_size=0
        return self._choose(buffered)

    def finish(self):
        if self.receiver is not None or not self._pending:return ""
        buffer=np.concatenate(self._pending)
        self._pending.clear()
        self._pending_size=0
        self.reason="not_enough_audio_for_blind_acquisition"
        self.receiver=self._new_receiver(self.tone_hz)
        return self.receiver.process(buffer)

    def diagnostics(self):
        d=self.receiver.diagnostics() if self.receiver else {}
        return {**d,
                "blind_acquired":self.acquired,
                "acquired":self.acquired,
                "method":"experimental_fourth_power_viterbi_alias_selection",
                "estimated_offset_hz":self.estimated_offset_hz,
                "fourth_coherence":self.fourth_coherence,
                "reason":self.reason,
                "frequency_candidates":self.frequency_candidates,
                "acquisition_delay_s":self.acquire_samples/48000,
                "continuous_afc":False}
