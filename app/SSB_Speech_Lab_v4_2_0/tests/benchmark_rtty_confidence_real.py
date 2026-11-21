#!/usr/bin/env python3
"""Compare optional RTTY frame-confidence gating with the current baseline.

Uses full real W6IWI audio (published on-air recordings). The known
repeated FOX phrase is a *reconstructed* reference, not an independently
verified character-by-character transcript. Report phrase counts, control
characters, rejected candidate frames and noise-only outputs. This
benchmark intentionally does not claim that deleting characters improves
CER; it must compare complete-edit-distance before any release.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import sys
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder

PHRASE="THE QUICK BROWN FOX JUMPED OVER THE LAZY DOG'S BACK. TEST DE W6IWI"
PRESETS={
    "march":(2047.,2215.,"fox",[(0,90),(600,90),(1100,90)]),
    "june":(2122.,2292.,"fox",[(0,90),(800,90),(1700,90)]),
    "april":(2118.,2288.,"ry",[(0,90),(120,90),(300,90)]),
}
GATES=[
    ("baseline",False,0.,-15.),
    ("loose",True,0.10,0.),
    ("moderate",True,0.20,2.),
    ("strict",True,0.30,5.),
]


def decode(x,mark,space,enabled,contrast,guard_db):
    chars=[]
    decoder=RTTYDecoder(baud=45.45,shift=mark-space,
                        stop_bits=1.5,sample_rate=8000,
                        frequency=(mark+space)/2,use_ita2=False,
                        use_afc=False,use_dcd=False,
                        experimental_frame_gate=enabled,
                        min_frame_contrast=contrast,
                        min_tone_to_guard_db=guard_db,
                        text_callback=chars.append)
    for i in range(0,len(x),8192):
        decoder.process(x[i:i+8192])
    txt="".join(chars)
    stats=decoder.get_statistics()
    return {"decoded_chars":len(txt),"full_fox_phrases":txt.count(PHRASE),
            "full_headers":txt.count("TEST DE W6IWI"),
            "r_characters":txt.count("R"),"y_characters":txt.count("Y"),
            "errors":decoder.errors,"frames":decoder.frames_received,
            "suppressed_frames":stats["frames_rejected_by_confidence"],
            "excerpt":repr(txt[:130]),
            "last_frame_contrast":stats["last_frame_contrast"],
            "last_guard_db":stats["last_tone_to_guard_db"]}


def load(path,start,seconds):
    with sf.SoundFile(path) as f:
        if f.samplerate!=8000 or f.channels!=1:
            raise ValueError("Expected mono 8000Hz W6IWI audio")
        f.seek(min(len(f)-1,int(start*f.samplerate)))
        x=f.read(int(seconds*f.samplerate),dtype="float32")
    return x


def main():
    parser=argparse.ArgumentParser()
    for label in PRESETS:
        parser.add_argument("--"+label,type=Path)
    parser.add_argument("--output",type=Path,default=Path("/tmp/rtty_frame_comparison.json"))
    a=parser.parse_args()
    rows=[]
    for name,(mark,space,kind,windows) in PRESETS.items():
        path=getattr(a,name)
        if not path:continue
        for start,duration in windows:
            x=load(path,start,duration)
            for label,enabled,contrast,guard in GATES:
                result=decode(x,mark,space,enabled,contrast,guard)
                row=dict(file=name,test="on_air",start_s=start,
                         input_s=len(x)/8000,setting=label,frame_confidence_gate=enabled,
                         min_contrast=contrast,min_tone_to_guard_db=guard,
                         reference_kind="reconstructed repeated FOX" if kind=="fox"
                                        else "documented RY pattern",**result)
                rows.append(row)
                print("RTTY_REAL",json.dumps(row),flush=True)
    # Negative controls: same fixed seed, both broad and channel-bandpassed
    # noise; these two negative classes are NOT a complete false-alarm study.
    rng=np.random.default_rng(20261121)
    noise=(.15*rng.normal(size=8000*45)).astype("float32")
    for mode in ("broad","channel_noise","continuous_mark"):
        if mode=="channel_noise":
            sos=butter(4,[1875,2400],fs=8000,btype="bandpass",output="sos")
            x=sosfiltfilt(sos,noise).astype("float32")
        elif mode=="continuous_mark":
            t=np.arange(len(noise))/8000
            x=(0.35*np.sin(2*np.pi*2122*t)).astype("float32")
        else:
            x=noise
        for label,enabled,contrast,guard in GATES:
            result=decode(x,2122.,2292.,enabled,contrast,guard)
            row=dict(file=mode,test="negative",input_s=len(x)/8000,
                     setting=label,frame_confidence_gate=enabled,**result)
            rows.append(row)
            print("RTTY_NEGATIVE",json.dumps(row),flush=True)
    a.output.write_text(json.dumps(rows,indent=2))
    print("RTTY_SUMMARY",json.dumps({"rows":len(rows),
        "data_path":str(a.output),
        "warning":"No independently verified full on-air reference; exact CER not reported"}),
        flush=True)


if __name__=="__main__":
    main()
