#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproducible SSB Lab DIGITAL character-error tests across the *app's* filters.

Receivers: BPSK31/63 optimized continuous Kaiser; QPSK31/63 24-symbol
no-buffer code-aware carrier tracker + variable-depth Viterbi; corrected RTTY.
Filter inputs: clean known project-TX data, Gaussian, *recorded* HF
interference, stronger nearby project-TX signal, synthetic amplitude QSB.

Only the modem receiver sees filtered audio; no oracle text/SNR is used by
the filter. SNR/condition labels are used only to construct test waveforms.
Real HF audio is an independent recording which CONTAINS transmissions,
NOT a noise-only source. A known text is the synthesized target only.

The app's broadband_chain.run_chain is currently an OFFLINE STFT prototype,
not a verified live streaming implementation. Thus label its profiles
"offline_stft" and DO NOT recommend them as deployable real-time filters.
Causal SOS notch and bandpass alternatives have stable streaming state.
Filter timing includes processing + demodulation but is not Mac audio callback.

For reproducibility, all rows include exact source SHA, version/seed,
decoded excerpt and impairment settings. CI logs all rows and saves JSON.
"""
from __future__ import annotations
import argparse,hashlib,json,math,re,sys,time
from pathlib import Path
import numpy as np
from scipy.signal import butter,iirnotch,sosfilt,lfilter
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from broadband_chain import run_chain
from pydigi_vendor.transmit import psk_encode,rtty_encode
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from pydigi_vendor.rtty_streaming import StreamingRTTY
from benchmark_digital_awgn_qsb_20261121 import mix,draw_gaussian,repeat_to
from benchmark_psk_filter_pilot import read_real_noise

SR=48000
SHA_REAL="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
MODES=("BPSK31","BPSK63","QPSK31","QPSK63","RTTY")
PROFILES={
  "causal":("raw","bp_wide","bp_target","bp_tight","notch_1030","bp_target_notch_1030"),
  "single":("spectral_025","spectral_055","mask_025","mask_055","multi_025","multi_055"),
  "combo":("spectral_mask_035","multi_spectral_035","multi_mask_035","all_025"),
}
TX_TEXTS=(
    "CQ CQ DE VE3MQS RST 579 QSL 73 TEST 12345 K",
    "QRZ QRZ DE W2ABC PSK RADIO TEST 599 RYRY 73 K",
)
RTTY_TEXTS=(
    "CQ CQ DE VE3MQS 599 73 RYRY TEST",
    "QRZ DE W2ABC RST 579 TEST RYRY K",
)
QRM="CQ DX DE W6HFR TEST RST 599 QRZ 73"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")


def synth(text,mode,hz):
    if mode=="RTTY":
        return rtty_encode(text,tone_hz=hz)
    mod="qpsk" if mode.startswith("Q") else "bpsk"
    speed=63 if mode.endswith("63") else 31
    return psk_encode(text,modulation=mod,speed=speed,tone_hz=hz)


def receiver(mode,tone_hz=1000):
    if mode=="RTTY":return StreamingRTTY(tone_hz=tone_hz,use_ita2=False)
    speed=63 if mode.endswith("63") else 31
    if mode.startswith("Q"):
        return StreamingQPSKTracker(tone_hz=tone_hz,speed=speed,
            acquire_symbols=24,traceback_symbols=32,
            early_survivor_release=True,early_min_symbols=16)
    return StreamingPSK(tone_hz=tone_hz,modulation="bpsk",speed=speed,
                        filter_profile="kaiser055")


def apply_filter(x,mode,profile,tone_hz=1000):
    x=np.asarray(x,dtype=np.float32)
    if profile=="raw":return x.copy(),"causal_passthrough"
    baud=45.45 if mode=="RTTY" else (62.5 if mode.endswith("63") else 31.25)
    if profile in ("bp_wide","bp_target","bp_tight","bp_target_notch_1030"):
        if profile=="bp_wide":
            lo,hi=((tone_hz-350,tone_hz+350) if mode=="RTTY" else
                   (tone_hz-300,tone_hz+300))
        elif profile=="bp_tight":
            lo,hi=((tone_hz-135,tone_hz+135) if mode=="RTTY" else
                   (tone_hz-0.92*baud,tone_hz+0.92*baud))
        else:
            lo,hi=((tone_hz-180,tone_hz+180) if mode=="RTTY" else
                   (tone_hz-1.75*baud,tone_hz+1.75*baud))
        sos=butter(4,[lo,hi],btype="bandpass",fs=SR,output="sos")
        y=sosfilt(sos,x.astype(np.float64))
        if profile=="bp_target_notch_1030":
            # Narrow notch: can reject strong signal at 1030Hz, but may harm
            # wanted PSK at +-30Hz; consider as QRM-specific experimental.
            b,a=iirnotch(tone_hz+30,35,fs=SR)
            y=lfilter(b,a,y)
        return np.asarray(y,dtype=np.float32),"causal_iir_stateful"
    if profile=="notch_1030":
        b,a=iirnotch(tone_hz+30,35,fs=SR)
        return lfilter(b,a,x).astype(np.float32),"causal_iir_stateful"
    order=["spectral","mask","multi"]
    if profile=="spectral_025": strengths={"spectral":.25}
    elif profile=="spectral_055":strengths={"spectral":.55}
    elif profile=="mask_025":strengths={"mask":.25}
    elif profile=="mask_055":strengths={"mask":.55}
    elif profile=="multi_025":strengths={"multi":.25}
    elif profile=="multi_055":strengths={"multi":.55}
    elif profile=="spectral_mask_035":strengths={"spectral":.35,"mask":.35}
    elif profile=="multi_spectral_035":
        strengths={"multi":.35,"spectral":.35}
        order=["multi","spectral","mask"]
    elif profile=="multi_mask_035":
        strengths={"multi":.35,"mask":.35}
        order=["multi","mask","spectral"]
    elif profile=="all_025":strengths={"spectral":.25,"mask":.25,"multi":.25}
    else:raise ValueError("Unknown filter profile "+profile)
    enabled={k:(k in strengths) for k in ("spectral","mask","multi")}
    full={k:strengths.get(k,0.0) for k in ("spectral","mask","multi")}
    return run_chain(x,SR,order,enabled,full),"offline_stft_NOT_yet_streamable"


def decode(x,mode,tone_hz=1000):
    rx=receiver(mode,tone_hz=tone_hz)
    t=time.perf_counter()
    out=[]
    for i in range(0,len(x),4096):out.append(rx.process(x[i:i+4096]))
    txt=WARN.sub("","".join(out))
    return txt,rx.diagnostics(),time.perf_counter()-t


def cases(mode,rep,background):
    ref=(RTTY_TEXTS if mode=="RTTY" else TX_TEXTS)[rep]
    seed=17111+rep*1987+(63 if mode.endswith("63") else 31)+(1201 if mode.startswith("Q") else 0)
    clean=synth(ref,mode,1000)
    gaussian=draw_gaussian(len(clean),seed)
    other=synth(QRM,mode,1030 if mode!="RTTY" else 1180)
    data=[("clean",clean,0,None,0,0,None)]
    for snr,depth in [(-10,0),(0,12)]:
        noisy,post=mix(clean,gaussian,snr,fade_depth=depth,rate=.18)
        data.append((f"awgn_{snr:+d}_qsb{depth}",noisy,depth,snr,post,0,"gaussian"))
    for snr,depth in [(-10,0),(0,12)]:
        noisy,post=mix(clean,background,snr,fade_depth=depth,rate=.18)
        data.append((f"recorded_hf_{snr:+d}_qsb{depth}",noisy,depth,snr,post,0,"recorded_hf_with_transmissions"))
    for depth in (0,12):
        noisy,post=mix(clean,repeat_to(other,len(clean)),-6,fade_depth=depth,rate=.18)
        data.append((f"nearby_digital_plus6_qsb{depth}",noisy,depth,-6,post,0,"adjacent_mode"))
    data.append(("awgn_only",gaussian[:SR*6].copy(),0,None,None,0,"gaussian"))
    return ref,seed,data


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",required=True,choices=MODES)
    p.add_argument("--group",required=True,choices=PROFILES)
    p.add_argument("--hf",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    digest=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if digest!=SHA_REAL:raise RuntimeError("Wrong HF background: "+digest)
    # Independent actual HF recorded 7086-kHz receiver audio;
    # use a window independently validated by earlier benchmarks.
    source=read_real_noise(args.hf,start=180,duration=30)
    rows=[]
    for rep in range(2):
        ref,seed,samples=cases(args.mode,rep,source)
        for label,x,depth,snr,post,offset,background in samples:
            for profile in PROFILES[args.group]:
                t0=time.perf_counter()
                y,stream_type=apply_filter(x,args.mode,profile)
                apply_sec=time.perf_counter()-t0
                got,diag,decode_sec=decode(y,args.mode)
                truth=None if label=="awgn_only" else ref
                ed=Levenshtein.distance(truth,got) if truth is not None else None
                row=dict(mode=args.mode,group=args.group,profile=profile,
                         filter_implementation=stream_type,
                         reference_chars=len(ref) if truth else None,
                         decoded_chars=len(got),
                         condition=label,
                         replicate=rep,seed=seed,
                         snr_db_pre_qsb=snr,
                         snr_db_post_qsb=post,
                         fade_depth_db=depth,
                         audio_seconds=round(len(x)/SR,4),
                         cer=round(ed/len(truth),6) if truth else None,
                         false_chars=len(got) if truth is None else None,
                         filter_wall_s=round(apply_sec,4),
                         decode_wall_s=round(decode_sec,4),
                         total_rtf=round((apply_sec+decode_sec)/(len(x)/SR),4),
                         decoder_framing_errors=diag.get("errors"),
                         carrier_corrections=diag.get("carrier_correction_count"),
                         decoded_excerpt=repr(got[:125]))
                rows.append(row)
                print("DIGITAL_FILTER_TRIAL "+json.dumps(row),flush=True)
    summary={}
    for profile in PROFILES[args.group]:
        real=[r for r in rows if r["profile"]==profile and r["cer"] is not None]
        safe=[r for r in rows if r["profile"]==profile and r["cer"] is None]
        groups={}
        for label in sorted(set(r["condition"] for r in real)):
            d=[r for r in real if r["condition"]==label]
            groups[label]=dict(n=len(d),mean_cer=round(float(np.mean([v["cer"] for v in d])),6))
        summary[profile]=dict(n=len(real),
            mean_cer=round(float(np.mean([r["cer"] for r in real])),6),
            avg_total_rtf=round(float(np.mean([r["total_rtf"] for r in real])),4),
            worst_total_rtf=round(float(max(r["total_rtf"] for r in real)),4),
            noise_only_false_chars=sum(r["false_chars"] or 0 for r in safe),
            by_condition=groups)
    payload=dict(scope="Experimental known-text digital decoding with actual app DSP suppressors",
                 target_mode=args.mode,profile_group=args.group,
                 source="https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav",
                 source_sha256=digest,source_window_s=[180,210],
                 actual_hf_contains_transmissions=True,
                 transmitter="SSB Lab's own PSK/RTTY TX modulator",
                 snr_definition="200-3500 Hz pre-QSB audio-band RMS, NOT Eb/N0",
                 replicate_count=2,
                 speech_filters="Actual app broadband_chain.run_chain: offline STFT, not yet production real-time",
                 causal_filters="Actual scipy SOS/IIR notch, valid stateful causal filters",
                 neural_suppressors="NOT included in this matrix; no loaded trained radio RNNoise weights and no DPDFNet runtime in CI",
                 rows=rows,summary=summary)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(payload,indent=2))
    print("DIGITAL_FILTER_SUMMARY "+json.dumps(dict(mode=args.mode,group=args.group,
         rows=len(rows),summary=summary)),flush=True)


if __name__=="__main__":main()
