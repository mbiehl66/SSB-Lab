#!/usr/bin/env python3
"""Sweep experimental RTTY confidence thresholds on fixed known-text and noise.

The operating default decoder does NOT enable frame gating. Run on CI only.
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_rtty_fixed import independent_fsk, SHORT, SAMPLE_RATE
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder


def decode(audio,c,g):
    d=RTTYDecoder(experimental_frame_gate=True,
                  min_frame_contrast=c,min_tone_to_guard_db=g)
    out=[]
    d.text_callback=out.append
    for i in range(0,len(audio),4096):
        d.process(audio[i:i+4096])
    return "".join(out),d.get_statistics()


def generate():
    noise=[]
    for seed in (51,52,53):
        rng=np.random.default_rng(seed)
        base=(.2*rng.standard_normal(SAMPLE_RATE*8)).astype("float32")
        sos=butter(4,[810,1190],fs=SAMPLE_RATE,btype="bandpass",output="sos")
        noise.extend([(seed,"wide",base),
                      (seed,"narrow",sosfiltfilt(sos,base).astype("float32"))])
    rng=np.random.default_rng(20261121)
    clean=independent_fsk(SHORT)
    noisy=independent_fsk(SHORT,snr_db=0)
    return noise,[("clean",clean),("awgn_0db",noisy)]


def main():
    controls,signals=generate()
    ranked=[]
    for contrast,g in itertools.product((0.2,0.35,0.5,0.65),(2.,5.,8.,12.)):
        noise_details=[]
        for seed,label,audio in controls:
            out,stats=decode(audio,contrast,g)
            noise_details.append([seed,label,len(out)])
        wanted=[]
        for label,audio in signals:
            out,stats=decode(audio,contrast,g)
            wanted.append([label,out==SHORT,len(out),
                           stats["frames_rejected_by_confidence"]])
        row={"contrast":contrast,"guard_db":g,
             "false_chars":sum(t[2] for t in noise_details),
             "noise_by_source":noise_details,"wanted":wanted,
             "clean_ok":wanted[0][1],"awgn0_ok":wanted[1][1]}
        print("RTTY_SWEEP",json.dumps(row),flush=True)
        ranked.append(row)
    winner=sorted(ranked,key=lambda v:(
        v["false_chars"],not v["clean_ok"],not v["awgn0_ok"]))[:4]
    print("RTTY_TOP",json.dumps(winner),flush=True)


if __name__=="__main__":
    main()
