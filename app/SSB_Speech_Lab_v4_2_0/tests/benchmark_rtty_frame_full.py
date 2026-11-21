#!/usr/bin/env python3
"""Whole-recording RTTY check: baseline vs experimental frame-gated decoding.

100-line repeated FOX reference reconstructed from W6IWI test tape.
Reference is NOT independently transcribed line-by-line. Levenshtein CER
includes omissions of correctly framed characters, so improvement must
not be claimed merely because the receiver emits fewer garbage symbols.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
import soundfile as sf

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
from benchmark_rtty_w6iwi import FOX_REFERENCE, PHRASE, PRESETS


def decode(path,mark,space,gate):
    chars=[]
    decoder=RTTYDecoder(
        baud=45.45,shift=mark-space,stop_bits=1.5,
        sample_rate=8000,frequency=(mark+space)/2,
        use_ita2=False,use_afc=False,use_dcd=False,
        experimental_frame_gate=gate,
        min_frame_contrast=0.35,min_tone_to_guard_db=2.,
        text_callback=chars.append)
    with sf.SoundFile(path) as f:
        if f.channels!=1 or f.samplerate!=8000:
            raise RuntimeError("Expected mono 8000Hz from W6IWI")
        duration=len(f)/f.samplerate
        while True:
            audio=f.read(65536,dtype="float32")
            if len(audio)==0:break
            decoder.process(audio)
    text="".join(chars)
    out={"duration_s":duration,"characters":len(text),
         "full_fox_phrases":text.count(PHRASE),
         "headers":text.count("TEST DE W6IWI"),
         "framing_errors":decoder.errors,
         "suppressed_frames":decoder.frames_rejected_by_confidence}
    return text,out


def main():
    p=argparse.ArgumentParser()
    for name in ("march","june","april"):
        p.add_argument("--"+name,type=Path)
    args=p.parse_args()
    try:
        from rapidfuzz.distance import Levenshtein
    except ImportError:
        raise SystemExit("pip install rapidfuzz")
    rows=[]
    for name in ("march","june","april"):
        path=getattr(args,name)
        if not path:continue
        mark,space,test=PRESETS[name]
        for gate in (False,True):
            txt,stats=decode(path,mark,space,gate)
            entry={"file":name,"experimental_gate":gate,**stats,
                   "independently_verified_ground_truth":False}
            if test=="fox":
                edit=Levenshtein.distance(FOX_REFERENCE,txt)
                entry["reference_chars"]=len(FOX_REFERENCE)
                entry["edit_distance"]=edit
                entry["estimated_full_stream_cer"]=round(edit/len(FOX_REFERENCE),6)
            else:
                entry["R_count"]=txt.count("R")
                entry["Y_count"]=txt.count("Y")
                entry["expected_R_and_Y_each"]=1050
            print("RTTY_FULL",json.dumps(entry),flush=True)
            rows.append(entry)
    Path("/tmp/rtty_full_comparison.json").write_text(json.dumps(rows,indent=2))
    print("RTTY_FULL_DONE",len(rows),flush=True)


if __name__=="__main__":main()
