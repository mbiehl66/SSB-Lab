#!/usr/bin/env python3
"""Diagnostic: true-carrier oracle vs thresholded initial QPSK acquisition.

Designed to distinguish insufficient training-preamble coherence from
intrinsic inability to decode QPSK63 in severe AWGN. This is exploratory,
does not calibrate thresholds or establish a production policy.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import numpy as np
from scipy.signal import butter,sosfiltfilt
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from experimental_qpsk_acquisition import PreambleAcquiringQPSK
from benchmark_qpsk_acquisition import MSG,sample_cases,WARN
from benchmark_psk_filter_pilot import read_real_noise
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode

SR=48000
METHODS=("nominal","oracle","preamble_0.80","preamble_0.65","preamble_0.55")

def decode(audio,speed,method,actual_offset):
    if method=="nominal":
        rx=StreamingPSK(modulation="qpsk",speed=speed,tone_hz=1000)
    elif method=="oracle":
        rx=StreamingPSK(modulation="qpsk",speed=speed,
                        tone_hz=1000+actual_offset)
    else:
        threshold=float(method.removeprefix("preamble_"))
        rx=PreambleAcquiringQPSK(speed=speed,tone_hz=1000,
                                min_coherence=threshold)
    chunks=[rx.process(audio[i:i+7711]) for i in range(0,len(audio),7711)]
    if isinstance(rx,PreambleAcquiringQPSK):
        chunks.append(rx.finish())
    return WARN.sub("","".join(chunks)),rx.diagnostics()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--march",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--speed",type=int,choices=(31,63),required=True)
    args=p.parse_args()
    real=read_real_noise(args.march,start=600,duration=30)
    scenarios=[]
    for title,audio,ref,offset in sample_cases(args.speed,real):
        if title.startswith(("awgn_minus10db","hf_minus10db")):
            scenarios.append((title,audio,ref,offset))
        elif title in ("hf_noise_only","awgn_only","wrong_mode_bpsk",
                        "adjacent_plus30hz_6db",
                        "adjacent_plus30hz_6db_offset_5hz"):
            scenarios.append((title,audio,ref,offset))
    # Bandpassed Gaussian noise is a separate, hostile false-lock control.
    for low,high in ((975,1025),(920,1080)):
        noise=np.random.default_rng(900+low).standard_normal(6*SR)
        sos=butter(4,[low,high],fs=SR,btype="bandpass",output="sos")
        noise=sosfiltfilt(sos,noise).astype("float32")
        scenarios.append((f"bandpassed_gaussian_only_{low}_{high}",
                          noise,None,None))
    rows=[]
    for title,audio,reference,offset in scenarios:
        for method in METHODS:
            # Oracle is only defined for trials with specified known signal
            # carrier; skip negative controls where no reference exists.
            if method=="oracle" and offset is None:
                continue
            got,diag=decode(audio,args.speed,method,offset or 0)
            item={"mode":"QPSK"+str(args.speed),"case":title,
                  "method":method,"actual_offset_hz":offset,
                  "cer":round(Levenshtein.distance(reference,got)/len(reference),6)
                      if reference is not None else None,
                  "decoded_chars":len(got),
                  "false_chars":len(got) if reference is None else None,
                  "acquired":diag.get("acquired"),
                  "coherence":diag.get("coherence"),
                  "estimated_offset_hz":diag.get("estimated_offset_hz"),
                  "reason":diag.get("acquisition_reason")}
            rows.append(item)
            print("QPSK_ORACLE_RESULT "+json.dumps(item),flush=True)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps({
        "scope":"Exploratory threshold ablation and exact-tone oracle; not production",
        "known_reference":MSG,"source":"W6IWI March recording plus project-generated transmissions",
        "methods":METHODS,"results":rows},indent=2))
    print("QPSK_ORACLE_SUMMARY "+json.dumps(
        {"speed":args.speed,"rows":len(rows),"output":str(args.out)}),flush=True)

if __name__=="__main__":
    main()
