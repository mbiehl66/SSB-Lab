#!/usr/bin/env python3
"""Pre-registered exploratory RTTY front-end grid on identical W6IWI WAVs.

This script does NOT change the deployed decoder. It tests the original 24s/7ms
baseline and opt-in 0.35-bit centre evidence against alternate *causal*
mark/space envelope equalization and discriminator smoothing parameters.
All WAVs must be original 8kHz mono. Ground truth is reconstructed, not
independently transcribed. False-output controls are deterministic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from rapidfuzz.distance import Levenshtein
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
from benchmark_rtty_w6iwi import PHRASE, FOX_REFERENCE, PRESETS

# Freeze the candidate space BEFORE examining these runs.
# label, equalizer tau in seconds, smoothing ms, central bit evidence in bits
CONFIGS = (
    ("baseline",       24.0, 7.0, 0.00),
    ("soft35_control", 24.0, 7.0, 0.35),
    ("tau06",           6.0, 7.0, 0.35),
    ("tau12",          12.0, 7.0, 0.35),
    ("tau48",          48.0, 7.0, 0.35),
    ("smooth04",       24.0, 4.0, 0.35),
    ("smooth10",       24.0,10.0, 0.35),
    ("tau06_s04",       6.0, 4.0, 0.35),
    ("tau12_s04",      12.0, 4.0, 0.35),
    ("tau12_s10",      12.0,10.0, 0.35),
    ("tau48_s04",      48.0, 4.0, 0.35),
)

def decoder(mark, space, cfg):
    _, tau, smooth, soft = cfg
    out=[]
    r=RTTYDecoder(
        baud=45.45, shift=mark-space, frequency=(mark+space)/2.0,
        sample_rate=8000, stop_bits=1.5, use_ita2=False,
        use_afc=False, use_dcd=False,
        noise_equalization_tau_s=tau,
        discriminator_smoothing_ms=smooth,
        soft_bit_window=soft,
        edge_timing_gain=0.0,
        text_callback=out.append,
    )
    return r, out

def measured_recording(name, filename, cfg):
    mark, space, kind = PRESETS[name]
    r, out = decoder(mark, space, cfg)
    digest=hashlib.sha256()
    with open(filename, "rb") as raw:
        for b in iter(lambda: raw.read(1048576), b""):
            digest.update(b)
    with sf.SoundFile(filename) as f:
        if f.samplerate != 8000 or f.channels != 1:
            raise ValueError(f"{filename}: expected 8kHz mono, got {f.samplerate}Hz {f.channels}ch")
        seconds = len(f)/f.samplerate
        while True:
            x=f.read(8192, dtype="float32", always_2d=False)
            if len(x)==0:break
            r.process(x)
    decoded="".join(out)
    result={
        "recording": name, "method":cfg[0], "phase":"full",
        "tau_seconds": cfg[1], "smoothing_ms":cfg[2],
        "soft_bit_window":cfg[3], "wav_sha256":digest.hexdigest(),
        "duration_s":round(seconds,2),"decoded_characters":len(decoded),
        "framing_errors":r.errors, "full_fox_phrases":decoded.count(PHRASE),
        "full_test_headers":decoded.count("TEST DE W6IWI"),
        "source_reference_verified":False,
    }
    if kind=="fox":
        dist=Levenshtein.distance(FOX_REFERENCE,decoded)
        result.update(reference_chars=len(FOX_REFERENCE), edit_distance=dist,
                      estimated_cer=round(dist/len(FOX_REFERENCE),6))
    else:
        result.update(R_count=decoded.count("R"),Y_count=decoded.count("Y"),
                      expected_R=1050,expected_Y=1050)
    return result

def measured_noise(cfg):
    rng=np.random.default_rng(20261121)
    x=rng.standard_normal(45*8000).astype("float32")
    bp=butter(4,[1800,2400],btype="bandpass",fs=8000,output="sos")
    narrow=sosfiltfilt(bp,x).astype("float32")
    t=np.arange(len(x))/8000.0
    controls=(("wideband_noise",x),("bandlimited_noise",narrow),
              ("mark_tone",np.sin(2*np.pi*2122*t).astype("float32")))
    for label, y in controls:
        r, output=decoder(2122.0,2292.0,cfg)
        for i in range(0,len(y),8192):
            r.process(y[i:i+8192])
        yield {"recording":label,"method":cfg[0],"phase":"negative",
               "false_characters":len(output),"framing_errors":r.errors}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in PRESETS:
        p.add_argument("--"+name,required=True)
    p.add_argument("--output",type=Path,default=Path("rtty_frontend_grid.json"))
    args=p.parse_args()
    rows=[]
    for cfg in CONFIGS:
        for name in PRESETS:
            row=measured_recording(name,getattr(args,name),cfg)
            rows.append(row)
            print("RTTY_FRONTEND_GRID "+json.dumps(row,sort_keys=True),flush=True)
        for row in measured_noise(cfg):
            rows.append(row)
            print("RTTY_FRONTEND_NEGATIVE "+json.dumps(row,sort_keys=True),flush=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(rows,indent=2,sort_keys=True))
    print("RTTY_FRONTEND_SUMMARY "+json.dumps({
        "methods":len(CONFIGS),"measurements":len(rows),
        "path":str(args.output),
        "caution":"In-sample exploration; FOX reference reconstructed, not independently verified",
        "promotion":"No production change"
    }),flush=True)

if __name__=="__main__":
    main()
