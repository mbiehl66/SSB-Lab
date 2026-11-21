#!/usr/bin/env python3
"""Controlled pilot: front-end PSK filter families against identical waveforms.

Only experiment-time FIR coefficients and their state vectors are changed.
No transmit, radio I/O, production defaults, AFC, timing algorithm or squelch
thresholds are modified. Actual 48k StreamingPSK receive path is exercised.

All rows use 40-ish symbol/s baud-dependent signal durations and full
Levenshtein character error, not counts of successfully emitted characters.
SNRs are audio 200-3500Hz power ratios, NOT calibrated Eb/N0. Interfering
signal generated independently of desired text, with a separate message.
The held-out validation should use *different* messages/noise windows.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
import soundfile as sf
from scipy.signal import firwin, butter, sosfiltfilt, resample_poly, freqz
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode

SR=48000
MESSAGE="CQ DE VA3MQS 599 73 K"
OTHER="QRZ W2ABC TEST TEST 599 599 73 DE W2ABC"
MODES=(("BPSK31","bpsk",31),("BPSK63","bpsk",63),
       ("QPSK31","qpsk",31),("QPSK63","qpsk",63))
CONFIGS=("baseline","ma2","kaiser_070","kaiser_055",
         "rrc_035","rrc_065","aa_kaiser_070")
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
FREQ_OFFSETS=(-3.0, 3.0)
INTERFERERS=((30,0),(30,6),(50,6),(100,6),(-30,6))


def root_raised_cosine(sps: int, beta: float, span_symbols:int=4):
    """Discrete unit-DC-gain RRC, 4 symbol spans, sps=16 in current receiver."""
    tt=np.arange(-span_symbols*sps//2,span_symbols*sps//2+1,dtype=float)/sps
    h=np.empty(len(tt),dtype=np.float64)
    for i,t in enumerate(tt):
        if abs(t)<1e-12:
            h[i]=1+beta*(4/np.pi-1)
        elif abs(abs(t)-1/(4*beta))<1e-12:
            h[i]=(beta/np.sqrt(2))*(
                (1+2/np.pi)*np.sin(np.pi/(4*beta))+
                (1-2/np.pi)*np.cos(np.pi/(4*beta)))
        else:
            h[i]=(np.sin(np.pi*t*(1-beta))+
                  4*beta*t*np.cos(np.pi*t*(1+beta))) / (
                  np.pi*t*(1-(4*beta*t)**2))
    return h/h.sum()


def set_filter(rx, configuration):
    """Change only FIR coefficients/states on an unused fresh receiver."""
    if configuration=="baseline":
        return
    dec=rx.decoder
    rate=dec.sample_rate/dec.decimate1
    sps=int(round(rate/dec.baud))
    assert sps==16, ("Expected current 16 internal samples/symbol",sps)
    original_first=np.asarray(dec.fir1_coeffs,dtype=float)
    if configuration=="ma2":
        second=np.ones(2*sps,dtype=float)/(2*sps)
    elif configuration in ("kaiser_070","aa_kaiser_070"):
        second=firwin(4*sps+1,0.70*dec.baud,fs=rate,
                      window=("kaiser",6.0))
    elif configuration=="kaiser_055":
        second=firwin(4*sps+1,0.55*dec.baud,fs=rate,
                      window=("kaiser",6.0))
    elif configuration=="rrc_035":
        second=root_raised_cosine(sps,0.35)
    elif configuration=="rrc_065":
        second=root_raised_cosine(sps,0.65)
    else:
        raise ValueError(configuration)
    if configuration=="aa_kaiser_070":
        # Anti-alias baseband before 8k -> 500/1000Hz decimation.
        # 97 taps at 8kHz, cutoff 35% of output sampling frequency:
        # 175Hz for 31.25 baud; 350Hz for 62.5 baud.
        first=firwin(97,0.35*rate,fs=dec.sample_rate,window=("kaiser",7.0))
    else:
        first=original_first
    dec.fir1_coeffs=np.asarray(first)
    dec.fir1_buffer=np.zeros(len(first),dtype=complex)
    dec.fir2_coeffs=np.asarray(second)
    dec.fir2_buffer=np.zeros(len(second),dtype=complex)


def receive(audio,mode,speed,configuration,chunk=8192):
    rx=StreamingPSK(modulation=mode,speed=speed,tone_hz=1000)
    set_filter(rx,configuration)
    pieces=[]
    for start in range(0,len(audio),chunk):
        pieces.append(rx.process(audio[start:start+chunk]))
    text=WARN.sub("","".join(pieces))
    return text,rx.diagnostics()


def bandlim(x):
    sos=butter(4,[200,3500],btype="bandpass",fs=SR,output="sos")
    return sosfiltfilt(sos,x).astype("float32")


def mix_ratio(wanted,interferer,ratio_db):
    # Desired/interferer ratio = -ratio_db; +6 => 6dB stronger interferer.
    n=len(wanted)
    z=np.zeros(n,dtype=np.float64)
    end=min(len(interferer),n)
    z[:end]=interferer[:end]
    ref_power=np.mean(wanted.astype(float)**2)
    other_power=np.mean(z*z)
    z*=np.sqrt(ref_power/max(other_power,1e-20))*10**(ratio_db/20)
    y=wanted.astype(float)+z
    peak=np.max(np.abs(y))
    if peak>0.9:y*=0.9/peak
    return y.astype("float32")


def audio_noise_mix(wanted,noise,snr_db):
    noise=np.resize(noise,len(wanted))
    wanted_band=bandlim(wanted)
    noise_band=bandlim(noise)
    sig_power=np.mean(wanted_band.astype(float)**2)
    noise_power=np.mean(noise_band.astype(float)**2)
    level=np.sqrt(sig_power/max(noise_power,1e-20)/10**(snr_db/10))
    y=wanted.astype(float)+noise_band.astype(float)*level
    peak=np.max(abs(y))
    if peak>0.9:y*=0.9/peak
    return y.astype("float32")


def read_real_noise(path, start=120.0, duration=30.0):
    with sf.SoundFile(path) as f:
        if f.channels!=1:
            raise ValueError("Expected mono W6IWI WAV")
        start=min(start,max(0,len(f)/f.samplerate-duration))
        f.seek(int(start*f.samplerate))
        v=f.read(int(duration*f.samplerate),dtype="float32")
        sr=f.samplerate
    if len(v)<sr:
        raise ValueError("Real noise WAV too short")
    if sr!=SR:
        g=math.gcd(sr,SR)
        v=resample_poly(v,SR//g,sr//g).astype("float32")
    return bandlim(v)


def test_cases(mod,rate,real_noise):
    wanted=psk_encode(MESSAGE,modulation=mod,speed=rate,tone_hz=1000)
    cases=[("clean",wanted,None)]
    for offset in FREQ_OFFSETS:
        shifted=psk_encode(MESSAGE,modulation=mod,speed=rate,
                           tone_hz=1000+offset)
        cases.append((f"carrier_offset_{offset:+g}hz",shifted,None))
    for delta,gain in INTERFERERS:
        other=psk_encode(OTHER,modulation=mod,speed=rate,
                         tone_hz=1000+delta)
        cases.append((f"adjacent_{delta:+g}hz_plus{gain}db",
                      mix_ratio(wanted,other,gain),None))
    gaussian=np.random.default_rng(20261121+rate+(100 if mod=="qpsk" else 0))
    white=gaussian.standard_normal(len(wanted)).astype("float32")
    cases.append(("awgn_audio_minus10db",audio_noise_mix(wanted,white,-10),None))
    if real_noise is not None:
        cases.append(("w6iwi_audio_minus10db",
                      audio_noise_mix(wanted,real_noise,-10),None))
        # Real recorded noise alone is a negative control; tune to the
        # same 1000Hz receive carrier, without synthesized PSK.
        cases.append(("w6iwi_noise_only",real_noise[:int(6*SR)],"noise"))
    return cases


def filter_characteristics(mode,rate,config):
    rx=StreamingPSK(modulation=mode,speed=rate,tone_hz=1000)
    set_filter(rx,config)
    dec=rx.decoder
    def attenuation(freq):
        f1=np.sum(dec.fir1_coeffs*np.exp(
            -2j*np.pi*freq*np.arange(len(dec.fir1_coeffs))/8000))
        fs2=8000/dec.decimate1
        f2=np.sum(dec.fir2_coeffs*np.exp(
            -2j*np.pi*freq*np.arange(len(dec.fir2_coeffs))/fs2))
        return float(20*np.log10(max(abs(f1*f2),1e-12)))
    return {"fir1_taps":len(dec.fir1_coeffs),
            "fir2_taps":len(dec.fir2_coeffs),
            "theoretical_complex_baseband_gain_db":{
                 str(hz):round(attenuation(hz),2) for hz in (0,15,30,50,100)}}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--websdr",type=Path,required=False,
                        help="W6IWI full original WAV, not required for synthetic-only")
    parser.add_argument("--output",type=Path,default=Path("psk_filter_pilot.json"))
    parser.add_argument("--mode",choices=("all","bpsk","qpsk"),default="all")
    parser.add_argument("--configs",nargs="*",default=list(CONFIGS),
                        choices=CONFIGS)
    args=parser.parse_args()
    source=None
    sha=None
    if args.websdr:
        sha=hashlib.sha256(args.websdr.read_bytes()).hexdigest()
        source=read_real_noise(args.websdr,start=120,duration=30)
    rows=[]
    for title,mod,rate in MODES:
        if args.mode!="all" and args.mode!=mod:continue
        cases=test_cases(mod,rate,source)
        for config in args.configs:
            response=filter_characteristics(mod,rate,config)
            print("PSK_FILTER_RESPONSE "+json.dumps({
                "mode":title,"config":config,**response}),flush=True)
            for label,audio,kind in cases:
                result,stats=receive(audio,mod,rate,config)
                is_noise=kind=="noise"
                row={
                    "mode":title,"configuration":config,"case":label,
                    "reference_chars":None if is_noise else len(MESSAGE),
                    "decoded_chars":len(result),
                    "cer":None if is_noise else round(
                        Levenshtein.distance(MESSAGE,result)/len(MESSAGE),6),
                    "false_chars":len(result) if is_noise else None,
                    "text_excerpt":repr(result[:100]),
                    "dcd_active_at_end":bool(stats["dcd"]),
                    "carrier_metric_not_snr":round(float(stats["metric"]),3)
                }
                rows.append(row)
                print("PSK_FILTER_RESULT "+json.dumps(row),flush=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({
        "scope":"Exploratory PSK filtering only; no change to deployment",
        "message":MESSAGE,
        "interferer_message":OTHER,
        "w6iwi_sha256":sha,
        "noise_note":"W6IWI recording includes transmitted RTTY; used only as recorded HF interference background",
        "audio_snr_note":"200-3500Hz passband ratio, not Eb/N0",
        "frequency_note":"Filter gains are for complex baseband response; excludes symbol timing, DCD and aliasing",
        "results":rows},indent=2))
    print("PSK_FILTER_SUMMARY "+json.dumps({
         "rows":len(rows),"mode":args.mode,"output":str(args.output),
         "reference_chars":len(MESSAGE)}),flush=True)

if __name__=="__main__":
    main()
