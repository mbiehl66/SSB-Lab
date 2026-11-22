#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent-SEED validation of limited, frozen filter selection shortlist.

This is a heldout test: profile shortlist fixed BEFORE generating new six
TX messages, independent PRNG noise, unrelated HF recording slices, and
smooth stochastic amplitude fades. The profile selector sees no true
condition labels; these profiles are fixed, not reactive. Raw is always
a paired comparison on exact same waveform. SNR is pre-fade 200-3500 Hz
audio-band RMS wanted/background, NOT Eb/N0.

Independent radio recordings W6IWI station transmission is *interference*,
never labelled as silence. Test only the same exact existing receivers
without changing production audio or enabling PTT.
"""
from __future__ import annotations
import argparse,hashlib,json,time
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d
from rapidfuzz.distance import Levenshtein
from benchmark_digital_noise_suppressors_20261122 import synth,decode,apply_filter,SR,PROFILES
from benchmark_digital_awgn_qsb_20261121 import band,power,repeat_to,draw_gaussian
from benchmark_psk_filter_pilot import read_real_noise

SHA_REAL="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
MODES={
    "BPSK31":("raw","bp_tight","bp_target_notch_1030","mask_055"),
    "BPSK63":("raw","bp_target","bp_tight","multi_mask_035"),
    "QPSK31":("raw","bp_tight","bp_target_notch_1030","spectral_025"),
    "QPSK63":("raw","bp_tight","multi_025","mask_025"),
    "RTTY":("raw","bp_target","bp_target_notch_1030","multi_025"),
}


def message(mode,rep):
    # Six nonidentical messages not used in initial profile tuning.
    if mode=="RTTY":
        return (f"CQ CQ DE VE3{rep+1}XY TEST 599 RYRY 73 K")
    return (f"CQ CQ DE VE3{rep+1}XY QRP TEST {500+rep*7} 73 " +
            f"QSL RADIO {rep*21+17} K")


def stochastic_fade(n,depth_db,seed):
    if depth_db<=0:return np.ones(n,dtype=np.float32)
    rng=np.random.default_rng(seed)
    # 4-Hz envelope anchor points smoothed over several consecutive
    # 250ms blocks; randomized non-sinusoidal slow amplitude variation.
    knots=max(20,int(np.ceil(n/SR*4))+1)
    z=gaussian_filter1d(rng.normal(0,1,knots),2.0)
    z=(z-z.min())/max(z.max()-z.min(),1e-8)
    fade_db=-depth_db*np.interp(np.arange(n,dtype=np.float64),
                               np.linspace(0,n-1,knots),z)
    return np.power(10.0,fade_db/20.0).astype(np.float32)


def mix_precisely(wanted,background,snr_db,depth_db,seed):
    x=np.asarray(wanted,dtype=np.float64)
    faded=x*stochastic_fade(len(x),depth_db,seed)
    bg=band(repeat_to(background,len(x)).astype(np.float64))
    energy_bg=max(power(bg),1e-18)
    scale=np.sqrt(max(power(band(x)),1e-18)/energy_bg/(10**(snr_db/10)))
    bg*=scale
    observed=faded+bg
    peak=float(np.max(np.abs(observed)))
    if peak>0.90:observed*=0.90/peak
    snr_post=10*np.log10(max(power(band(faded)),1e-20)/max(power(bg),1e-20))
    return observed.astype(np.float32),round(float(snr_post),3)


def make_cases(mode,rep,recorded):
    seed=915009+rep*1013+(7 if mode.startswith("Q") else 0)
    text=message(mode,rep)
    clean=synth(text,mode,1000)
    noise=draw_gaussian(len(clean),seed)
    qrm=synth("QRZ DE K9ZZZ RYRY 599 QSL 73 K",mode,
              1030 if mode!="RTTY" else 1180)
    samples=[("clean",clean,None,0,0)]
    for label,bg,snr,fade in [
        ("awgn_-10",noise,-10,0),
        ("awgn_-5_qsb10",noise,-5,10),
        ("awgn_0_qsb12",noise,0,12),
        ("hf_-10",recorded,-10,0),
        ("hf_0_qsb12",recorded,0,12),
        ("adjacent_plus6",qrm,-6,0),
        ("adjacent_plus6_qsb12",qrm,-6,12),
    ]:
        y,post=mix_precisely(clean,bg,snr,fade,seed+47)
        samples.append((label,y,snr,fade,post))
    samples.append(("awgn_only",noise[:SR*6],None,0,None))
    return text,seed,samples


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=MODES,required=True)
    p.add_argument("--hf",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    sha=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if sha!=SHA_REAL:raise ValueError("Wrong HF recording SHA")
    # Two alternatives to original 180-210s development window; ensure
    # no same 30s segment is used both for selecting/testing profiles.
    hf=[read_real_noise(args.hf,start=t,duration=30) for t in (30,90,130)]
    profiles=MODES[args.mode]
    rows=[]
    for rep in range(6):
        text,seed,cases=make_cases(args.mode,rep,hf[rep%len(hf)])
        for condition,x,snr,fade,post in cases:
            for profile in profiles:
                t=time.perf_counter()
                y,implementation=apply_filter(x,args.mode,profile)
                filter_s=time.perf_counter()-t
                out,diag,demod_s=decode(y,args.mode)
                truth=None if condition=="awgn_only" else text
                dist=Levenshtein.distance(truth,out) if truth else None
                row=dict(mode=args.mode,rep=rep,seed=seed,
                         condition=condition,profile=profile,
                         filter_implementation=implementation,
                         reference_chars=len(truth) if truth else None,
                         decoded_chars=len(out),
                         cer=round(dist/len(truth),6) if truth else None,
                         false_chars=len(out) if truth is None else None,
                         snr_db_pre_fade=snr,
                         snr_db_post_fade=post,
                         fading_depth_db=fade,
                         processing_rtf=round((filter_s+demod_s)/(len(x)/SR),4),
                         decoded_excerpt=repr(out[:90]))
                rows.append(row)
                print("DIGITAL_FILTER_HOLDOUT "+json.dumps(row),flush=True)
    summaries={}
    for profile in profiles:
        r=[x for x in rows if x["profile"]==profile]
        valid=[x for x in r if x["cer"] is not None]
        controls=[x for x in r if x["false_chars"] is not None]
        summaries[profile]=dict(n=len(valid),mean_cer=round(float(np.mean([x["cer"] for x in valid])),6),
                   median_rtf=round(float(np.median([x["processing_rtf"] for x in valid])),5),
                   false_chars_noise_only=sum(x["false_chars"] for x in controls),
                   by_condition={label:round(float(np.mean([x["cer"] for x in valid if x["condition"]==label])),6)
                        for label in sorted(set(x["condition"] for x in valid))})
    # Cluster replicate bootstrap: resample the six independent noise seeds,
    # not the 48 paired profile/condition rows as though independent.
    rng=np.random.default_rng(310091)
    lookup={(x["rep"],x["condition"],x["profile"]):x["cer"]
            for x in rows if x["cer"] is not None}
    conds=sorted(set(x["condition"] for x in rows if x["cer"] is not None))
    intervals={}
    for profile in profiles:
        if profile=="raw":continue
        differences=np.array([np.mean([
            lookup[(rep,c,profile)]-lookup[(rep,c,"raw")] for c in conds
        ]) for rep in range(6)])
        draws=rng.integers(0,6,size=(4000,6))
        bootstrap=np.mean(differences[draws],axis=1)
        intervals[profile]=dict(mean_delta_cer_vs_raw=round(float(np.mean(differences)),6),
                                replicate_count=6,
                                bootstrap_95_percentile_ci_delta=[
                                    round(float(np.quantile(bootstrap,.025)),6),
                                    round(float(np.quantile(bootstrap,.975)),6)],
                                improvement_fraction_replicates=round(float(np.mean(differences<0)),4))
    output=dict(mode=args.mode,replicates=6,known_conditions_per_seed=len(conds),
        profiles=profiles,summary=summaries,paired_delta_ci=intervals,
        rows=rows,source="W6IWI March independent off-air HF RTTY source; 30/90/130s windows contain transmissions",
        source_sha256=sha,
        caveats=["Same-project modulator/receiver not independent known text source",
                "Non-sinusoidal synthetic smooth fades, not true fading-channel Doppler/multipath",
                "Six independent noise seeds, limited precision; CI is cluster bootstrap across only six replicates",
                "No trained radio RNNoise nor user DPDFNet2 weights; neural modeled separately",
                "Speech multi/mask/spectral run_chain offline STFT, NOT real-time deployable as-is",
                "SNR pre-fade 200-3500Hz audio-band RMS, NOT Eb/N0"])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(output,indent=2))
    print("DIGITAL_FILTER_HOLDOUT_SUMMARY "+json.dumps({
        "mode":args.mode,"rows":len(rows),"summary":summaries,
        "paired_delta_ci":intervals}),flush=True)


if __name__=="__main__":main()
