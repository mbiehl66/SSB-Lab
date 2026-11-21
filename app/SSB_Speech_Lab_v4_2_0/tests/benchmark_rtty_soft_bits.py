#!/usr/bin/env python3
"""Baseline-controlled RTTY bit-integration/timing experiments on real W6IWI.

The original (soft_bit_window=0, edge_timing_gain=0) decoder is always
re-tested in this run, on identical raw input. The FOX test tape reference
is reconstructed (not a verified line-by-line transcript). Do not optimize
only for fewer emitted characters; score full Levenshtein edit distance,
complete phrases, and R/Y counts together.

Examples:
 python tests/benchmark_rtty_soft_bits.py --phase windows --march A.wav \
    --june B.wav --april C.wav
 python tests/benchmark_rtty_soft_bits.py --phase full --march A.wav \
    --june B.wav --april C.wav
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
from benchmark_rtty_w6iwi import PHRASE, FOX_REFERENCE, PRESETS

WINDOW_CONFIGS = (
    ("baseline",0.0,0.0,"smoothed",0.0),
    ("soft35",0.35,0.0,"smoothed",0.0),
    ("soft35_raw",0.35,0.0,"raw",0.0),
    ("soft55_raw",0.55,0.0,"raw",0.0),
    ("soft35_adapt50",0.35,0.0,"smoothed",0.5),
    ("soft35_adapt75",0.35,0.0,"smoothed",0.75),
    ("soft35_raw_adapt50",0.35,0.0,"raw",0.5),
)
FULL_CONFIGS = (
    ("baseline",0.0,0.0,"smoothed",0.0),
    ("soft35",0.35,0.0,"smoothed",0.0),
    ("soft35_raw",0.35,0.0,"raw",0.0),
    ("soft35_adapt50",0.35,0.0,"smoothed",0.5),
    ("soft35_raw_adapt50",0.35,0.0,"raw",0.5),
)


def receive(x,mark,space,win,timing,source="smoothed",fallback=0.0,chunk=8192):
    codes=[]
    d=RTTYDecoder(baud=45.45,shift=mark-space,stop_bits=1.5,
        sample_rate=8000,frequency=(mark+space)/2,
        use_ita2=False,use_afc=False,use_dcd=False,
        soft_bit_window=win,edge_timing_gain=timing,
        bit_evidence_source=source,adaptive_decision_threshold=fallback,
        text_callback=codes.append)
    for i in range(0,len(x),chunk):
        d.process(x[i:i+chunk])
    return "".join(codes),d.get_statistics()


def report(name,phase,start,x,mark,space,kind,setting,win,timing,source,fallback):
    out,d=receive(x,mark,space,win,timing,source,fallback)
    data={
      "recording":name, "phase":phase, "window_start_s":round(start,2),
      "seconds":round(len(x)/8000,2), "method":setting,
      "bit_window":win,"timing_gain":timing,
      "evidence_source":source,"adaptive_threshold":fallback,
      "decoded_characters":len(out),"framing_errors":d["errors"],
      "start_edges":d["frames_received"]+d["errors"],
      "timing_adjustments":d["timing_adjustments"],
      "full_fox_phrases":out.count(PHRASE),
      "full_test_headers":out.count("TEST DE W6IWI"),
      "R_count":out.count("R"),"Y_count":out.count("Y"),
      "excerpt":repr(out[:170]),
    }
    if kind=="fox" and phase=="full":
        edit=Levenshtein.distance(FOX_REFERENCE,out)
        data.update(
            reference_chars=len(FOX_REFERENCE),
            reconstructed_reference_edit_distance=edit,
            reconstructed_reference_cer=round(edit/len(FOX_REFERENCE),6),
            reference_verified=False)
    if kind=="ry" and phase=="full":
        data.update(expected_R=1050,expected_Y=1050,
                    reference_verified=False)
    print("RTTY_BIT_RECOVERY "+json.dumps(data),flush=True)
    return data


def read_excerpt(f,start,length):
    f.seek(min(max(0,int(start*8000)),len(f)))
    return f.read(int(length*8000),dtype="float32")


def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--phase",choices=("windows","full"),required=True)
    arg.add_argument("--output",type=Path,default=Path("/tmp/rtty_bit_recovery.json"))
    for label in PRESETS:
        arg.add_argument("--"+label,type=Path)
    a=arg.parse_args()
    cfg=WINDOW_CONFIGS if a.phase=="windows" else FULL_CONFIGS
    rows=[]
    for name,(mark,space,kind) in PRESETS.items():
        file=getattr(a,name)
        if file is None:continue
        with sf.SoundFile(file) as wav:
            if wav.samplerate!=8000 or wav.channels!=1:
                raise ValueError(f"{file} must be 8kHz mono")
            duration=len(wav)/8000
            if a.phase=="windows":
                # Fixed sample windows chosen BEFORE inspecting outputs,
                # including early, middle and late sections for drift.
                window_length=75.
                starts=(min(0., max(0.,duration-window_length)),
                        max(0.,0.40*duration-window_length/2),
                        max(0.,0.77*duration-window_length/2))
                for start in starts:
                    x=read_excerpt(wav,start,window_length)
                    for label,win,timing,source,fallback in cfg:
                        rows.append(report(name,a.phase,start,x,mark,space,kind,
                                           label,win,timing,source,fallback))
            else:
                x=read_excerpt(wav,0,duration)
                for label,win,timing,source,fallback in cfg:
                    rows.append(report(name,a.phase,0,x,mark,space,kind,
                                       label,win,timing,source,fallback))
    if a.phase=="windows":
        # Additional 45s noise-only negative controls, 8kHz:
        rng=np.random.default_rng(20261121)
        t=np.arange(45*8000)/8000
        broad=rng.normal(size=len(t)).astype("float32")
        sos=butter(4,[1800,2400],btype="bandpass",fs=8000,output="sos")
        narrow=sosfiltfilt(sos,broad).astype("float32")
        for label,x in (("wideband_noise",broad),
                        ("channel_limited_noise",narrow),
                        ("mark_tone",np.sin(2*np.pi*2122*t).astype("float32"))):
            for method,win,timing,source,fallback in cfg:
                out,d=receive(x,2122,2292,win,timing,source,fallback)
                entry={"recording":label,"phase":"negative",
                    "method":method,"false_characters":len(out),
                    "framing_errors":d["errors"],"excerpt":repr(out[:80])}
                rows.append(entry)
                print("RTTY_BIT_RECOVERY_NEGATIVE "+json.dumps(entry),flush=True)
    a.output.write_text(json.dumps(rows,indent=2))
    print("RTTY_BIT_RECOVERY_SUMMARY "+json.dumps({
       "phase":a.phase,"records":len(rows),"path":str(a.output),
       "warning":"Do not classify reconstructed-reference CER as verified transcript accuracy"}),flush=True)

if __name__=="__main__":
    main()
