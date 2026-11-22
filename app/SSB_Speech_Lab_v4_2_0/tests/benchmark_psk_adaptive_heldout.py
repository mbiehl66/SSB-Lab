#!/usr/bin/env python3
"""Heldout known-text, independent of threshold-selection pilot, adaptive PSK test.

Compare the same audio through three actual streaming receivers:
  nominal, fixed alternative (Kaiser for BPSK / blind for QPSK), adaptive.
No CER or transmitted characters are used by the adaptive classifier.
Sources and signals are reproducible. Report loss vs the fixed nominal,
regret relative to the better fixed receiver, switches and false chars.
Long transmission-level buffering is included in measured processing time.
"""
from __future__ import annotations
import argparse,hashlib,json,time,re,sys
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.streaming import StreamingPSK
from benchmark_psk_filter_pilot import audio_noise_mix,mix_ratio,read_real_noise
from experimental_adaptive_psk import AdaptivePSK
from benchmark_digital_awgn_qsb_20261121 import fading,mix,draw_gaussian,repeat_to

SR=48000
REFS=[
 "CQ CQ DE VE3ABC PSK TEST NUMBER 2468 RST 579 73 K",
 "TEST DIGITAL MODES DE VA2XYZ ONTARIO SIGNAL REPORT 599 QRZ"
]
OTHER="QRZ QRZ DE W9XYZ W9XYZ CONTEST 599 TEST K"
WARNING=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
MODES={"BPSK31":("bpsk",31),"BPSK63":("bpsk",63),
       "QPSK31":("qpsk",31),"QPSK63":("qpsk",63)}
VARIANTS=("nominal","fixed_candidate","adaptive")


def decode(x,mod,speed,method,chunk=8192):
    if method=="adaptive":
        rx=AdaptivePSK(tone_hz=1000,modulation=mod,speed=speed,policy="adaptive")
    elif method=="fixed_candidate":
        rx=AdaptivePSK(tone_hz=1000,modulation=mod,speed=speed,
                       policy="selective" if mod=="bpsk" else "blind")
    else:
        rx=StreamingPSK(tone_hz=1000,modulation=mod,speed=speed)
    t0=time.perf_counter()
    out=[rx.process(x[i:i+chunk]) for i in range(0,len(x),chunk)]
    if method!="nominal":out.append(rx.finish())
    elapsed=time.perf_counter()-t0
    text=WARNING.sub("","".join(out))
    return text,rx.diagnostics(),round(elapsed,4)


def test_conditions(msg,mod,speed,seed,hf):
    wanted=psk_encode(msg,modulation=mod,speed=speed,tone_hz=1000)
    rng=np.random.default_rng(seed)
    noise=rng.standard_normal(len(wanted)).astype(np.float32)
    Gaussian=draw_gaussian(len(wanted),seed)
    tests=[("clean",wanted,None,0,0)]
    for db in (-15,-10,-5,0,5):
        for depth,rate in ((0,0),(12,0.18),(24,0.33)):
            mixed,post=mix(wanted,Gaussian,db,fade_depth=depth,rate=rate,
                           phase=0.7)
            tests.append((f"awgn_{db:+d}_qsb{depth}",mixed,db,depth,post))
    for db in (-10,0):
        for depth,rate in ((0,0),(12,0.18)):
            mixed,post=mix(wanted,hf,db,fade_depth=depth,rate=rate)
            tests.append((f"hf_interference_{db:+d}_qsb{depth}",mixed,db,depth,post))
    for sep in (30,50):
        other=psk_encode(OTHER,modulation=mod,speed=speed,tone_hz=1000+sep)
        for depth,rate in ((0,0),(12,0.18)):
            mixed,post=mix(wanted,repeat_to(other,len(wanted)),-6,
                           fade_depth=depth,rate=rate)
            tests.append((f"adjacent_{sep}hz_plus6_qsb{depth}",mixed,-6,depth,post))
    for offset in (-5,5):
        shifted=psk_encode(msg,modulation=mod,speed=speed,tone_hz=1000+offset)
        for depth,rate in ((0,0),(12,0.18)):
            mixed,post=mix(shifted,Gaussian,0,fade_depth=depth,rate=rate)
            tests.append((f"offset_{offset:+d}_awgn0_qsb{depth}",mixed,0,depth,post))
    tests.append(("gaussian_only",Gaussian[:SR*6],None,None,None))
    tests.append(("recorded_hf_only",repeat_to(hf,SR*6),None,None,None))
    return tests


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=MODES,required=True)
    p.add_argument("--recorded-rtty",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--replications",type=int,default=2)
    args=p.parse_args()
    mod,speed=MODES[args.mode]
    h=hashlib.sha256(args.recorded_rtty.read_bytes()).hexdigest()
    if h!="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6":
        raise ValueError("Unexpected recorded HF source "+h)
    # Distinct windows to avoid relying on the earlier pilot's 600-630s.
    hf=read_real_noise(args.recorded_rtty,start=180,duration=35)
    rows=[]
    for rep in range(args.replications):
        ref=REFS[rep%len(REFS)]
        seed=140000+rep*1007+speed+(12345 if mod=="qpsk" else 0)
        for name,audio,requested_snr,fade_depth,post in test_conditions(ref,mod,speed,seed,hf):
            truth=None if name.endswith("_only") else ref
            variants={}
            for method in VARIANTS:
                got,diag,sec=decode(audio,mod,speed,method)
                distance=Levenshtein.distance(truth,got) if truth is not None else None
                item={"mode":args.mode,"replicate":rep,"seed":seed,"test":name,
                    "method":method,"reference_chars":len(truth) if truth else None,
                    "decoded_chars":len(got),"cer":round(distance/len(truth),6) if truth else None,
                    "false_chars":len(got) if truth is None else None,
                    "snr_db_pre_qsb":requested_snr,
                    "snr_db_post_qsb":post,
                    "fade_depth_db":fade_depth,
                    "selected":diag.get("adaptive_selected"),
                    "reason":diag.get("adaptive_reason"),
                    "features":diag.get("adaptive_features"),
                    "blind_acquired":diag.get("blind_acquired"),
                    "processed_wall_s":sec,
                    "excerpt":repr(got[:115])}
                variants[method]=item
                rows.append(item)
                print("ADAPTIVE_HELDOUT "+json.dumps(item),flush=True)
            a,b,c=tuple(variants[k] for k in VARIANTS)
            if truth is not None:
                delta=round(c["cer"]-a["cer"],6)
                regret=round(c["cer"]-min(a["cer"],b["cer"]),6)
                print("ADAPTIVE_COMPARE "+json.dumps({"mode":args.mode,"rep":rep,
                     "test":name,"delta_vs_nominal":delta,"regret_vs_oracle":regret,
                     "selected":c["selected"]}),flush=True)
    opts={"scope":"Pilot adaptive classifier evaluated on heldout message/seed/windows, NOT production validated",
          "reference_texts":REFS,"mode":args.mode,"rows":rows,
          "source_sha256":h,"recorded_hf_window_s":[180,215],
          "thresholds_frozen_before_heldout":True,
          "snr_note":"Known injected 200-3500Hz audio-band SNR is NOT available to adaptive classifier",
          "observed_metrics":"Classifier reads ONLY received audio spectral proxies; no true CER/text/seed/label",
          "same_project_modulator":True}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(opts,indent=2))
    grouped={}
    for row in rows:
        key=(row["replicate"],row["test"])
        grouped.setdefault(key,{})[row["method"]]=row
    valid=[g for g in grouped.values() if g["nominal"]["cer"] is not None]
    adaptive=[g["adaptive"]["cer"] for g in valid]
    nominal=[g["nominal"]["cer"] for g in valid]
    candidate=[g["fixed_candidate"]["cer"] for g in valid]
    result={"mode":args.mode,"rows":len(rows),"known_cases":len(valid),
         "mean_cer_nominal":round(float(np.mean(nominal)),6),
         "mean_cer_fixed":round(float(np.mean(candidate)),6),
         "mean_cer_adaptive":round(float(np.mean(adaptive)),6),
         "cases_adaptive_improved_vs_nominal":sum(a+1e-7<b for a,b in zip(adaptive,nominal)),
         "cases_adaptive_worse_vs_nominal":sum(a>b+1e-7 for a,b in zip(adaptive,nominal)),
         "cases_adaptive_tied_vs_nominal":sum(abs(a-b)<=1e-7 for a,b in zip(adaptive,nominal)),
         "cases_adaptive_reaches_better_fixed":sum(a<=min(b,c)+1e-7 for a,b,c in zip(adaptive,nominal,candidate)),
         "number_selected_candidate":sum(r["selected"] in ("selective","blind") for r in rows if r["method"]=="adaptive"),
         "false_characters_total_adaptive":sum((r["false_chars"] or 0) for r in rows if r["method"]=="adaptive"),
         "output":str(args.out)}
    print("ADAPTIVE_HELDOUT_SUMMARY "+json.dumps(result),flush=True)


if __name__=="__main__":main()
