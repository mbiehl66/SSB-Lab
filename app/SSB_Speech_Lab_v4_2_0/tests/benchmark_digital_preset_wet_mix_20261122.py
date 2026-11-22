#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Digital-mode filter pilot: actual SSB Lab preset strengths and neural blends.

The conventional run_chain is an offline STFT prototype, NOT validated live DSP.
The neural engines use the actual 20-ms stateful StreamBackend, aligned before
dry/wet blending. No oracle text/clean audio participates in filtering.
Save all per-condition comparisons, including initial-reference errors and
noise-only false characters. This is a small two-seed pilot, not a holdout.
"""
from __future__ import annotations
import argparse, hashlib, json, sys, time
from pathlib import Path

import numpy as np
from scipy.signal import correlate, correlation_lags
from rapidfuzz.distance import Levenshtein

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from broadband_chain import run_chain
from neural_stream import StreamBackend, PACKET_SIZE, installed_models
from benchmark_digital_noise_suppressors_20261122 import (
    synth, decode, apply_filter, SR, TX_TEXTS, RTTY_TEXTS, QRM)
from benchmark_digital_awgn_qsb_20261121 import draw_gaussian, mix, repeat_to
from benchmark_psk_filter_pilot import read_real_noise

HF_SHA = "2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
WETS = (0.60, 0.80, 0.95, 1.00)
STRENGTHS = {
    2: {"multi": 0.04, "mask": 0.20, "spectral": 0.34},
    3: {"multi": 0.06, "mask": 0.22, "spectral": 0.39},
}
ONSET_CHARS = 8

def convention(x, level):
    strength = STRENGTHS[level]
    return run_chain(np.asarray(x,np.float32), SR,
        ["mask","spectral","multi"],
        {k: True for k in ("spectral","mask","multi")},
        strength).astype(np.float32)

def model_process(x, engine):
    model = StreamBackend(engine, packet_ms=20, model_variant="pretrained")
    try:
        src = np.asarray(x,np.float32)
        pad = (-len(src)) % PACKET_SIZE
        padded = np.pad(src,(0,pad))
        parts = [model.process(padded[k:k+PACKET_SIZE])
                 for k in range(0,len(padded),PACKET_SIZE)]
        out = np.concatenate(parts)[:len(src)]
        return out.astype(np.float32), {
            "startup_padding": int(model.startup_padding),
            "steady_underflows": int(model.post_start_underflows)}
    finally:
        model.close()

def estimate_lag(x, y, engine):
    if engine == "rnnoise":
        return 960, "app_fixed_rnnoise_20ms", None
    # Emulate the app's non-oracle cross-correlation. A single global lag is
    # frozen for this offline trial; the live app adapts periodically.
    start = min(int(.5*SR),max(0,len(x)//4))
    n = min(2*SR,len(x)-start)
    if n < SR//2: return 0, "insufficient_audio", None
    xx=np.asarray(x[start:start+n],np.float64)
    yy=np.asarray(y[start:start+n],np.float64)
    if np.linalg.norm(xx)*np.linalg.norm(yy)<1e-12:
        return 0,"low_energy",None
    corr=correlate(yy,xx,mode="full",method="fft")
    lags=correlation_lags(len(yy),len(xx),mode="full")
    mask=(lags >= -int(.012*SR))&(lags <= int(.085*SR))
    valid=np.flatnonzero(mask)
    best=valid[int(np.argmax(corr[mask]))]
    lag=int(lags[best])
    corr_norm=float(corr[best]/(np.linalg.norm(xx)*np.linalg.norm(yy)+1e-12))
    zero_i=np.flatnonzero(lags==0)[0]
    zero=float(corr[zero_i]/(np.linalg.norm(xx)*np.linalg.norm(yy)+1e-12))
    if corr_norm > .16 and corr_norm > max(0.0,zero)+.035:
        return lag, "adaptive_input_output_corr",round(corr_norm,4)
    return 0, "correlation_gate_retained_zero",round(corr_norm,4)

def shifted_dry(x, lag):
    if lag==0:return x.copy()
    if lag>0:
        return np.pad(x,(lag,0))[:len(x)]
    return np.pad(x[-lag:],(0,-lag))

def gain_db(a,b):
    aa=float(np.mean(np.square(np.asarray(a,np.float64))))
    bb=float(np.mean(np.square(np.asarray(b,np.float64))))
    return round(10*np.log10((bb+1e-16)/(aa+1e-16)),3)

def neural_family(x, engine):
    y,meta=model_process(x, engine)
    lag,source,corr=estimate_lag(x,y,engine)
    dry=shifted_dry(np.asarray(x,np.float32),lag)
    s=max(0,lag)
    e=min(len(x),s+int(.12*SR))
    t=min(len(x),s+int(1.0*SR))
    v=min(len(x),t+int(1.0*SR))
    meta.update({"lag_samples":lag,"lag_source":source,
                 "correlation":corr,
                 "gain_first_120ms_db":gain_db(dry[s:e],y[s:e]) if e>s else None,
                 "gain_1to2s_db":gain_db(dry[t:v],y[t:v]) if v>t else None})
    return {f"n{int(w*100)}":((1-w)*dry+w*y).astype(np.float32)
            for w in WETS},meta

def examples(mode, rep, hf):
    ref=(RTTY_TEXTS if mode=="RTTY" else TX_TEXTS)[rep]
    seed=771991+1099*rep+(23 if mode.startswith("Q") else 0)
    x=synth(ref,mode,1000)
    gaussian=draw_gaussian(len(x),seed)
    interferer=synth(QRM,mode,1180 if mode=="RTTY" else 1030)
    cases=[("clean",x,ref)]
    for label,background,snr,fade in (
        ("gauss_minus5",gaussian,-5,0),
        ("recorded_hf_0",hf,0,0),
        ("adjacent_plus6",interferer,-6,0),
    ):
        y,_=mix(x,repeat_to(background,len(x)),snr,fade_depth=fade,rate=.18)
        cases.append((label,y,ref))
    if mode=="RTTY":
        cases.append(("noise_only",gaussian[:6*SR],None))
    return seed,cases

def scores(truth,decoded):
    ops=Levenshtein.editops(truth,decoded)
    errors0=sum(o.src_pos<min(len(truth),ONSET_CHARS) for o in ops)
    err_rest=len(ops)-errors0
    return dict(cer=round(len(ops)/len(truth),6),
                first8_errors=errors0,
                first8_cer=round(errors0/min(len(truth),ONSET_CHARS),6),
                remaining_errors=err_rest,
                remaining_cer=round(err_rest/max(1,len(truth)-ONSET_CHARS),6))

def run(args):
    sha=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if sha!=HF_SHA:raise ValueError("HF background SHA mismatch")
    background=read_real_noise(args.hf,start=180,duration=30)
    rows=[]
    failed=[]
    for rep in range(2):
        seed,cases=examples(args.mode,rep,background)
        for label,raw,truth in cases:
            raw=np.asarray(raw,np.float32)
            bp,_=apply_filter(raw,args.mode,"bp_target")
            variants={
                "raw":raw,
                "bp_only":bp,
                "conv2":convention(raw,2),
                "conv3":convention(raw,3),
                "bp_conv2":convention(bp,2),
                "bp_conv3":convention(bp,3),
            }
            metadata={}
            for source,x in (("raw",raw),("bp",bp)):
                try:
                    signals,diag=neural_family(x,args.engine)
                    metadata[source]=diag
                    for name,wave in signals.items():
                        variants[("bp_" if source=="bp" else "")+name]=wave
                except Exception as exc:
                    failed.append(dict(mode=args.mode,rep=rep,condition=label,
                                       source=source,error=repr(exc)))
            for name,wave in variants.items():
                t0=time.perf_counter()
                decoded,diagnostics,seconds=decode(wave,args.mode)
                record=dict(mode=args.mode,engine=args.engine,rep=rep,seed=seed,
                            condition=label,profile=name,
                            reference_chars=len(truth) if truth is not None else None,
                            output_chars=len(decoded),
                            audio_seconds=round(len(raw)/SR,3),
                            decode_seconds=round(seconds,4),
                            decoder_errors=diagnostics.get("errors"),
                            decoded_excerpt=decoded[:100],
                            neural_alignment=metadata.get("bp" if name.startswith("bp_n") else "raw")
                                if "n" in name and name.endswith(("60","80","95","100")) else None)
                if truth is not None:
                    record.update(scores(truth,decoded))
                else:
                    record["false_chars"]=len(decoded)
                rows.append(record)
                print("DIGITAL_BLEND_TRIAL "+json.dumps(record),flush=True)
    summary={}
    for p in sorted({r["profile"] for r in rows}):
        valid=[r for r in rows if r["profile"]==p and "cer" in r]
        noise=[r for r in rows if r["profile"]==p and "false_chars" in r]
        summary[p]=dict(n=len(valid),
                        mean_cer=round(float(np.mean([v["cer"] for v in valid])),6) if valid else None,
                        first8_cer=round(float(np.mean([v["first8_cer"] for v in valid])),6) if valid else None,
                        remainder_cer=round(float(np.mean([v["remaining_cer"] for v in valid])),6) if valid else None,
                        noise_false_chars=sum(v["false_chars"] for v in noise),
                        by_condition={name:round(float(np.mean([v["cer"] for v in valid if v["condition"]==name])),6)
                        for name in sorted({v["condition"] for v in valid})})
    payload=dict(study="SSB Digital preset 2/3 vs neural wet blends, 2-seed pilot",
                 mode=args.mode, engine=args.engine,
                 app_neural_backend=installed_models(),
                 source_sha256=sha, noise_background_contains_transmissions=True,
                 caveats=["SSB Lab same-project TX/RX, not independent external modem",
                 "Two seeds × four signal conditions only: not powered for fine differences",
                 "Conventionals are app broadband_chain OFFLINE STFT approximations, not real-time verified",
                 "RNNoise is pretrained speech model, not user's radio-trained checkpoint",
                 "DPDFNet is DPDFNet-8 native 16kHz on this experimental branch, not uploaded DPDFNet-2",
                 "Neural lag aligned to dry for each example; DPDF uses non-oracle input/output correlation",
                 "First8 CER partitions aligned reference edit operations, not exact timed-symbol onset",
                 "No carrier validity / DCD tuning; no CW implementation in this pilot"],
                 rows=rows,summary=summary,neural_failures=failed)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(payload,indent=2))
    print("DIGITAL_BLEND_SUMMARY "+json.dumps({ "mode":args.mode, "engine":args.engine,
             "profiles":summary,"failed":failed }),flush=True)
    if failed: raise RuntimeError("Neural inference failures recorded in result JSON")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("BPSK31","QPSK31","RTTY"),required=True)
    p.add_argument("--engine",choices=("rnnoise","dpdfnet"),required=True)
    p.add_argument("--hf",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args())
