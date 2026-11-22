#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Streaming app AudioWorklet level-1 and individual CF-stage PSK31 pilot.

Run each matched seeded recording through a new persistent actual app worklet
at 48kHz/128-sample render quanta, then process with staged pydigi 4096-sample
streaming receiver. This is not the app's external fldigi decoder; see report.
No neural suppression tested; no production settings modified.
"""
from __future__ import annotations
import argparse, json, hashlib, tempfile, time
from pathlib import Path
from collections import OrderedDict
import numpy as np

from benchmark_worklet_streaming_digital_20261122 import (
    ROOT, SR, SHA_REAL, worklet, fft_padding, band_edges, cases, measure)
from benchmark_digital_noise_suppressors_20261122 import QRM, synth, decode
from digital_test_signals import draw_gaussian,mix,repeat_to,read_real_noise

STAGES=('multi','mask','spectral')
LEVELS={
 1:dict(multi=.02,mask=.18,spectral=.28),
 2:dict(multi=.04,mask=.20,spectral=.34),
 3:dict(multi=.06,mask=.22,spectral=.39)
}
def profiles():
    d=OrderedDict()
    d['raw']=(False,dict(multi=0.,mask=0.,spectral=0.))
    d['bp_only']=(True,dict(multi=0.,mask=0.,spectral=0.))
    for level in (1,2,3):
        d[f'level{level}']=(False,LEVELS[level].copy())
        d[f'bp_level{level}']=(True,LEVELS[level].copy())
    for stage in STAGES:
        d[f'{stage}_only2']=(False,{k:(LEVELS[2][k] if k==stage else 0.) for k in STAGES})
        d[f'without_{stage}2']=(False,{k:(0. if k==stage else LEVELS[2][k]) for k in STAGES})
    for stage in STAGES:
        for direction,target in [('low',LEVELS[1][stage]),('high',LEVELS[3][stage])]:
            strengths=LEVELS[2].copy()
            strengths[stage]=target
            d[f'{stage}_{direction}_vs2']=(False,strengths)
    for off in STAGES:
        d[f'bp_without_{off}2']=(True,{k:(0. if k==off else LEVELS[2][k]) for k in STAGES})
    for stage in STAGES:
        strengths={k:0. for k in STAGES}
        strengths[stage]=LEVELS[2][stage]
        d[f'bp_{stage}_only2']=(True,strengths)
    return d

def make_cases(mode,seed_index,hf):
    seed,clips=cases(mode,seed_index,hf)
    wanted=clips[0][1]; reference=clips[0][2]
    extra=draw_gaussian(len(wanted),seed+74147)
    x,_=mix(wanted,extra,-12,fade_depth=0)
    clips.append(('gauss_m12',x,reference))
    adjacent=synth(QRM,mode,1050)
    x,_=mix(wanted,repeat_to(adjacent,len(wanted)),-3,fade_depth=0)
    clips.append(('adjacent_50hz_plus3db',x,reference))
    return seed,clips

def run(args):
    if hashlib.sha256(args.hf.read_bytes()).hexdigest()!=SHA_REAL:
        raise RuntimeError('HF source SHA does not match pinned expected SHA')
    hf=read_real_noise(args.hf,start=180,duration=30)
    lo,hi=band_edges(args.mode)
    grid=profiles()
    rows=[]
    for rep in args.reps:
        seed,clips=make_cases(args.mode,rep,hf)
        for name,wave,ref in clips:
            padded=fft_padding(wave)
            with tempfile.TemporaryDirectory(prefix='pskcf_') as tmpdir:
                tmp=Path(tmpdir)
                for profile,(bp,strengths) in grid.items():
                    setting=dict(level=2 if any(strengths.values()) else 0,
                        bandpass=bp,low=lo,high=hi,chain_strength=strengths,
                        chain_order=['multi','mask','spectral'],
                        _already_padded=True)
                    output,meta=worklet(tmp,padded,'conv',setting)
                    text,decoder_diag,dt=decode(output,args.mode)
                    result=dict(mode=args.mode,rep=rep,seed=seed,condition=name,
                        profile=profile,bandpass=bp,strength=strengths,
                        n_chars=len(ref),decoded_chars=len(text),
                        decoder_seconds=round(dt,3),output_excerpt=text[:105],
                        render_quanta=meta['quanta'],
                        worklet=meta.get('monitor',{}))
                    result.update(measure(ref,text))
                    rows.append(result)
                    print('PSK_CF_TRIAL '+json.dumps({k:v for k,v in result.items() if k!='worklet'}),flush=True)
    summary={}
    for profile in grid:
        x=[r for r in rows if r['profile']==profile]
        summary[profile]=dict(n=len(x),
            mean_cer=round(float(np.mean([r['cer'] for r in x])),6),
            first8_cer=round(float(np.mean([r['onset_first8_cer'] for r in x])),6),
            remainder_cer=round(float(np.mean([r['remainder_cer'] for r in x])),6),
            by_condition={c:round(float(np.mean([r['cer'] for r in x if r['condition']==c])),6)
                    for c in sorted(set(r['condition'] for r in x))},
            by_rep={str(rep):round(float(np.mean([r['cer'] for r in x if r['rep']==rep])),6)
                    for rep in sorted(set(r['rep'] for r in x))},
            strengths=dict(grid[profile][1]),bandpass=grid[profile][0])
    result=dict(status='completed',mode=args.mode,reps=args.reps,profiles=len(grid),
        source_sha256=SHA_REAL,worklet='app/worklets/live_worklet.js',
        render_block=128,sample_rate=48000,
        modem='staged pydigi streaming PSK (not external fldigi)',
        methodology='same seeded TX/noise per profile, new independent continuous worklet and streaming decoder per case',
        limitations=['Two paired input seeds; exploratory parameter screen, no holdout.',
           'Strong adjacent case can dominate mean CER; inspect per-condition tables.',
           'Generated signal and staged modem share the same project, not independent external hardware.',
           'Node V8 worklet uses true app DSP but not Mac audio scheduling/USB device timing.',
           'First 8-character CER uses edit operation positions, not timestamped edges.',
           'No notch, blanker, neural model, auto level-match or time gate.'],
        summary=summary,rows=rows)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2))
    print('PSK_CF_SUMMARY '+json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=('BPSK31','QPSK31'),required=True)
    p.add_argument('--hf',type=Path,required=True)
    p.add_argument('--rep',type=int,choices=(0,1),default=None)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    a.reps=[0,1] if a.rep is None else [a.rep]
    run(a)
