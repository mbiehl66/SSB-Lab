#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""RTTY 45.45 baud, 170-Hz shift: level 1 and individual conventional-stage screen.

Applies the unchanged app-generated live_worklet.js on continuous 128-sample
48-kHz quanta with persistent DSP state. Processes result through staged
pydigi StreamingRTTY, 4096 samples per call, with independent decoder state.
No neural filter, notch, blanker, gate, or app production modifications.

Two matched signal seeds x 2 partitioned case groups; noise-only input measures
spurious decoded characters separately from known-reference character errors.
"""
from __future__ import annotations
import argparse, hashlib, json, tempfile, sys
from pathlib import Path
import numpy as np
from benchmark_streaming_psk_conventional_grid_20261122 import profiles
from benchmark_worklet_streaming_digital_20261122 import (
    SR, SHA_REAL, cases, fft_padding, worklet, band_edges, measure)
from benchmark_digital_noise_suppressors_20261122 import QRM, synth, decode
from digital_test_signals import draw_gaussian, mix, repeat_to, read_real_noise

CATEGORIES={
 "broadband": ("clean", "gauss_m5", "gauss_0_fade", "gauss_m12"),
 "interference": ("adjacent_m6","adjacent_50hz_plus3db",
                  "adjacent_170hz_plus3db","hf_0","noise_only"),
}

def make_cases(seed_index,hf):
    mode="RTTY"
    seed,clips=cases(mode,seed_index,hf)
    wanted=clips[0][1]; truth=clips[0][2]
    # Additional independent Gaussian realization; reuse across every profile.
    harder=draw_gaussian(len(wanted),seed+74147)
    y,_=mix(wanted,harder,-12,fade_depth=0)
    clips.append(("gauss_m12",y,truth))
    # Two nearby RTTY competitors, including a +170 Hz shift that can overlap
    # the desired 170 Hz mark/space frequency separation.
    for label,offset,snr in (
        ("adjacent_50hz_plus3db",50,-3),
        ("adjacent_170hz_plus3db",170,-3),
    ):
        qrm=synth(QRM,mode,1000+offset)
        mixed,_=mix(wanted,repeat_to(qrm,len(wanted)),snr,fade_depth=0)
        clips.append((label,mixed,truth))
    order={c:i for i,c in enumerate(CATEGORIES["broadband"]+CATEGORIES["interference"])}
    clips.sort(key=lambda c:order[c[0]])
    assert [c[0] for c in clips]==list(order),[c[0] for c in clips]
    return seed,clips

def run(args):
    if hashlib.sha256(args.hf.read_bytes()).hexdigest()!=SHA_REAL:
        raise RuntimeError("HF sample SHA mismatch")
    hf=read_real_noise(args.hf,start=180,duration=30)
    grid=profiles()
    lo,hi=band_edges("RTTY")
    collected=[]
    for rep in args.reps:
        seed,clips=make_cases(rep,hf)
        clips=[c for c in clips if c[0] in CATEGORIES[args.group]]
        if len(clips)!=len(CATEGORIES[args.group]):raise RuntimeError("Missing condition")
        for label,wave,reference in clips:
            x=fft_padding(wave)
            with tempfile.TemporaryDirectory(prefix="rttycf_") as directory:
                tmp=Path(directory)
                for name,(bandpass,strengths) in grid.items():
                    active=any(strengths.values())
                    settings=dict(level=2 if active else 0,
                        bandpass=bandpass,low=lo,high=hi,
                        chain_strength=strengths,chain_order=["multi","mask","spectral"],
                        _already_padded=True)
                    out,metadata=worklet(tmp,x,"conv",settings)
                    decoded,diagnostics,dt=decode(out,"RTTY")
                    row=dict(mode="RTTY",rep=rep,seed=seed,group=args.group,
                        condition=label,profile=name,
                        strength=strengths,bandpass=bandpass,
                        n_chars=None if reference is None else len(reference),
                        decoded_chars=len(decoded),
                        decode_seconds=round(dt,3),
                        output_excerpt=decoded[:110],
                        render_quanta=metadata["quanta"])
                    if reference is None:
                        row["false_chars"]=len(decoded)
                    else:row.update(measure(reference,decoded))
                    collected.append(row)
                    print("RTTY_CF_TRIAL "+json.dumps(row),flush=True)
    summary={}
    for name in grid:
        records=[r for r in collected if r["profile"]==name]
        known=[r for r in records if "cer" in r]
        silence=[r for r in records if "false_chars" in r]
        summary[name]=dict(
            n=len(known),noise_only_inputs=len(silence),
            mean_cer=round(float(np.mean([r["cer"] for r in known])),6) if known else None,
            first8_cer=round(float(np.mean([r["onset_first8_cer"] for r in known])),6) if known else None,
            remainder_cer=round(float(np.mean([r["remainder_cer"] for r in known])),6) if known else None,
            noise_false_chars=sum(r["false_chars"] for r in silence),
            by_condition={
                cond:round(float(np.mean([r["cer"] for r in known
                        if r["condition"]==cond])),6)
                for cond in sorted(set(r["condition"] for r in known))
            },
            strengths=dict(grid[name][1]),bandpass=grid[name][0])
    payload=dict(status="completed",mode="RTTY",baud=45.45,shift_hz=170,
        profiles=len(grid),reps=args.reps,group=args.group,source_sha256=SHA_REAL,
        worklet="app/worklets/live_worklet.js",render_block=128,sample_rate=48000,
        receiver="staged pydigi StreamingRTTY, use_ita2=False (not fldigi)",
        cases=CATEGORIES[args.group],
        caveats=[
            "Offline audio content continuously streamed into actual generated app AudioWorklet with persistent state, not batch STFT",
            "Node worklet simulation is not macOS hardware or fldigi",
            "Known-text TX/RX from same experimental modem family",
            "Only two message/noise seeds and a few preselected interference cases",
            "30Hz RTTY offset not tested; test offsets here are 50,170,180 Hz",
            "W6IWI recording contains actual on-air transmissions, not noise-only",
            "Noise-only control is 6s per seed, separate from CER",
            "First 8-reference-char edit error rate is not timed first-milliseconds latency",
            "Production defaults unchanged; this is parameter-screen exploratory analysis"
        ],summary=summary,rows=collected)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(payload,indent=2))
    print("RTTY_CF_SUMMARY "+json.dumps({k:v for k,v in payload.items() if k!="rows"}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--hf",type=Path,required=True)
    p.add_argument("--rep",type=int,choices=[0,1])
    p.add_argument("--group",choices=tuple(CATEGORIES),required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.reps=[0,1] if a.rep is None else [a.rep]
    run(a)
