# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental burst-safe adaptive BPSK/QPSK 31/63 audio receiver.

The policy NEVER uses transmitted text, measured CER, or a known SNR label
at inference time. It inspects only received audio at the chosen tone.
It is deliberately not an in-service modem replacement or an online AFC.

BPSK: choose the existing FIR or a Kaiser 0.55-baud FIR at burst start.
QPSK: choose the existing nominal receiver or the experimental
       112-symbol blind carrier acquirer at burst start.
The receiver is LOCKED for the burst: switching a differential PSK symbol
clock/Varicode/Viterbi stream halfway through a character loses state.
Use begin_new_burst() only after a VERIFIED inter-transmission gap.
Hysteresis is applied between bursts; the gap must be supplied by a
separate verified DCD, never inferred from generic wideband audio RMS.

SNR-like proxy and fading features are UNCALIBRATED: their thresholds
are conservative candidate hypotheses pending multi-seed heldout testing.
Audio carrier and interference remain fixed at the requested tone; no
automatic nearby-signal retuning or unsafe phase-AFC feedback.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.signal import butter, firwin, hilbert, sosfilt, welch

from pydigi_vendor.streaming import StreamingPSK
from experimental_qpsk_blind_acquisition import BlindQPSKAcquirer

SR=48000
_ALLOWED=("bpsk","qpsk")


def analyze_audio(samples, *, tone_hz, speed):
    """Measure local spectral/fading *proxies*, using only receiver samples.

    Wideband noise floor uses robust PSD median outside the intended mode.
    This proxy is not calibrated SNR; colored noise, multi-tone interference,
    sideband images, AGC and audio filtering all bias it.
    """
    x=np.asarray(samples,dtype=np.float64).reshape(-1)
    if len(x)<SR:
        return dict(valid=False,reason="less_than_one_second")
    baud=31.25 if int(speed)==31 else 62.5
    f,p=welch(x,fs=SR,nperseg=8192,noverlap=4096,
              detrend="constant",scaling="density")
    floor_mask=(f>=200)&(f<=3500)&(np.abs(f-tone_hz)>max(135,2.5*baud))
    base=float(np.median(p[floor_mask])) if np.any(floor_mask) else 1e-20
    base=max(base,1e-20)
    in_mask=np.abs(f-tone_hz)<=max(22,0.72*baud)
    df=float(f[1]-f[0])
    inside=float(np.sum(p[in_mask])*df)
    expected_noise=base*int(in_mask.sum())*df
    signal_est=max(inside-expected_noise,1e-18)
    snr_proxy=10*math.log10(signal_est/max(expected_noise,1e-18))
    # Off-channel power in baud-specific positive/negative guards.
    # Avoid the BPSK idle/reversal line at exactly +/- baud/2.
    guard_lo=max(25.0,0.80*baud)
    guard_hi=max(85.0,1.90*baud)
    fminus=(f>=tone_hz-guard_hi)&(f<=tone_hz-guard_lo)
    fplus=(f>=tone_hz+guard_lo)&(f<=tone_hz+guard_hi)
    minus=float(np.sum(p[fminus])*df)
    plus=float(np.sum(p[fplus])*df)
    opposite=max(minus,plus)/max(min(minus,plus),1e-18)
    adjacent_to_wanted=max(minus,plus)/max(inside,1e-18)
    # Shorttime envelope within the nominal wanted spectral footprint.
    # A 2-pole SOS bandpass + analytic envelope allows QSB to be detected
    # even if the wanted signal does not contain a strong spectral line.
    lo=max(100.0,tone_hz-max(24,0.72*baud))
    hi=min(SR/2-100.0,tone_hz+max(24,0.72*baud))
    sos=butter(3,[lo,hi],btype="bandpass",fs=SR,output="sos")
    y=sosfilt(sos,x)
    env=np.abs(hilbert(y))
    step=SR//4
    energies=np.array([np.sqrt(np.mean(v*v)) for v in
                       (env[i:i+step] for i in range(0,len(env)-step+1,step))])
    if len(energies)>=5:
        q10,q90=np.percentile(energies,[10,90])
        fade_db=float(20*math.log10(max(q90,1e-12)/max(q10,1e-12)))
    else:
        fade_db=float("inf")
    # Asymmetry and guard energy jointly reject ordinary symmetrical
    # BPSK preamble sidelobes as an adjacent station.
    narrow_adjacent=(opposite>=2.8 and adjacent_to_wanted>=0.27)
    return dict(valid=True,reason="ok",
                carrier_snr_proxy_db=round(float(np.clip(snr_proxy,-60,80)),3),
                qsb_envelope_spread_db=round(fade_db,3),
                outer_side_asymmetry_db=round(10*math.log10(opposite),3),
                outer_to_inband_db=round(10*math.log10(max(adjacent_to_wanted,1e-12)),3),
                nearby_interferer_evidence=bool(narrow_adjacent),
                calibrated_snr=False,
                snr_reference="inband PSD excess versus wideband median, NOT audio-band SNR or Eb/N0",
                spectrum_window_s=round(len(x)/SR,3))


def configure_kaiser055(receiver):
    """Replicate the already-tested experimental FIR, before any samples."""
    dec=receiver.decoder
    internal_rate=dec.sample_rate/dec.decimate1
    sps=int(round(internal_rate/dec.baud))
    if sps!=16:raise ValueError("Unexpected DSP decimation / symbol spacing")
    coeff=firwin(4*sps+1,0.55*dec.baud,fs=internal_rate,window=("kaiser",6.0))
    dec.fir2_coeffs=np.asarray(coeff,dtype=float)
    dec.fir2_buffer=np.zeros(len(coeff),dtype=complex)


class AdaptivePSK:
    """One codec per burst, conservative fixed policy from observable features.

    The first 3.6 seconds are buffered to avoid losing early symbols.
    The final modem processes ALL buffered samples in original sample order,
    then streams without resetting. Transmission end is not inferred.
    """

    def __init__(self, *, tone_hz=1000.0, modulation="bpsk", speed=31,
                 reverse=False, policy="adaptive"):
        self.tone_hz=float(tone_hz)
        self.modulation=str(modulation).lower()
        self.speed=int(speed)
        self.reverse=bool(reverse)
        if self.modulation not in _ALLOWED or self.speed not in (31,63):
            raise ValueError("Only BPSK/QPSK 31 and 63 supported")
        if policy not in ("adaptive","nominal","selective","blind"):
            raise ValueError("Invalid receiver policy")
        if policy=="selective" and self.modulation!="bpsk":
            raise ValueError("Selective FIR applies to BPSK only")
        if policy=="blind" and self.modulation!="qpsk":
            raise ValueError("Blind acquisition applies to QPSK only")
        self.policy=policy
        # At least 112 symbols of QPSK31 for blind acquisition, plus margin.
        self.probe_samples=int(SR*3.65)
        self._last_selected="nominal"
        self._burst=0
        self._set_burst()

    def _set_burst(self):
        self._burst+=1
        self._pending=[]
        self._size=0
        self.receiver=None
        self.selected=None
        self.features=None
        self.reason="collecting_audio"
        self._total_samples=0

    def begin_new_burst(self):
        """Explicit, verified gap only: call after old burst was fully drained.

        Returns no text. The caller must have already consumed output of the
        prior receiver. Never call because SNR briefly deteriorates or audio
        fades: those can happen mid-character.
        """
        self._set_burst()

    def _select(self, features):
        if self.policy!="adaptive":
            return self.policy,"forced_by_test_policy"
        if not features["valid"]:
            return "nominal","insufficient_audio"
        snr=features["carrier_snr_proxy_db"]
        fade=features["qsb_envelope_spread_db"]
        near=features["nearby_interferer_evidence"]
        prev=self._last_selected
        if self.modulation=="bpsk":
            # Do not confuse severity of QSB with severity of noise:
            # Kaiser showed adverse effects at 24dB fading in pilot tests.
            if fade>=12:
                return "nominal","high_envelope_variation"
            if near and fade<9:
                return "selective","nearby_narrowband_interference"
            # Hysteretic proxy thresholds across *separate* bursts.
            if prev=="selective" and snr<=12 and fade<9:
                return "selective","hold_low_quality_hysteresis"
            if snr<=8 and fade<8:
                return "selective","low_spectral_quality_proxy"
            return "nominal","adequate_quality_or_uncertain"
        # Conservative blind-offset acquisition only with coherent-looking,
        # stable-enough wanted carrier; no futile weak-noise hunting.
        if near or fade>=12:
            return "nominal","adjacent_or_deep_fading"
        if (snr>=11 if prev!="blind" else snr>=8):
            return "blind","stable_carrier_permits_code_aware_frequency_search"
        return "nominal","weak_or_ambiguous_carrier"

    def _start(self, buffered):
        self.features=analyze_audio(buffered,tone_hz=self.tone_hz,speed=self.speed)
        chosen,why=self._select(self.features)
        self.selected=chosen
        self.reason=why
        self._last_selected=chosen
        if chosen=="blind":
            rx=BlindQPSKAcquirer(tone_hz=self.tone_hz,speed=self.speed,
                                 reverse=self.reverse)
        else:
            rx=StreamingPSK(tone_hz=self.tone_hz,modulation=self.modulation,
                            speed=self.speed,reverse=self.reverse)
            if chosen=="selective":configure_kaiser055(rx)
        self.receiver=rx
        # Keep chunks small enough to avoid giant intermediate convolution
        # or huge decoder allocations; state remains chunk-invariant.
        return "".join(rx.process(buffered[i:i+8192])
                       for i in range(0,len(buffered),8192))

    def process(self,samples):
        x=np.asarray(samples,dtype=np.float64).reshape(-1)
        if not len(x):return ""
        self._total_samples+=len(x)
        if self.receiver is not None:
            return self.receiver.process(x)
        self._pending.append(x.copy())
        self._size+=len(x)
        if self._size<self.probe_samples:
            return ""
        buf=np.concatenate(self._pending)
        self._pending=[]
        self._size=0
        return self._start(buf)

    def finish(self):
        if self.receiver is None:
            if not self._pending:return ""
            buffered=np.concatenate(self._pending)
            self._pending=[];self._size=0
            out=self._start(buffered)
        else:out=""
        if isinstance(self.receiver,BlindQPSKAcquirer):
            out+=self.receiver.finish()
        return out

    def diagnostics(self):
        d=self.receiver.diagnostics() if self.receiver is not None else {}
        return {**d,
                "adaptive_policy":self.policy,
                "adaptive_selected":self.selected,
                "adaptive_reason":self.reason,
                "adaptive_features":self.features,
                "adaptive_burst_number":self._burst,
                "adaptive_receiver_locked_for_burst":True,
                "adaptive_burst_reset_requires_verified_gap":True,
                "afc_reenabled":False,
                "provisional_thresholds_not_validated":True,
                "probe_buffer_s":self.probe_samples/SR}
