#!/usr/bin/env python3
"""Held-out-message PSK FIR validation, distinct from pilot selection material.

Candidate set fixed before this validation: baseline, Kaiser 0.55/0.70 baud,
and RRC beta .65. Reuse the ACTUAL 48k StreamingPSK receive pipeline and
the filter experiment's coefficient switch. New transmitted messages, March
W6IWI off-air background (not June pilot), ±5Hz tuning offsets, new nearby
interferer message, seeded AWGN, and independent Scott Harden BPSK63 WAV.
No transmitter/PTT, no production decoder changes. The shaped TX waveform
is not strictly RRC, so RRC here is a receiver front-end candidate rather
than a mathematically exact matched filter for the project transmitter.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import soundfile as sf
import numpy as np
from scipy.signal import resample_poly
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark_psk_filter_pilot as pilot
from pydigi_vendor.transmit import psk_encode

SR=48000
MESSAGE="TEST PSK FILTER WITH DIFFERENT TEXT DE W1AW 599 73"
OTHER="QRZ DE VA2ABC VA2ABC CQ DX THIS IS AN ADJACENT STATION 73"
DOG63="The Quick Brown Fox Jumped Over The Lazy Dog 1234567890 Times!"
MODES=pilot.MODES
CONFIGS=("baseline","kaiser_055","kaiser_070","rrc_065")


def input_wav(path):
    with sf.SoundFile(path) as f:
        x=f.read(dtype="float32",always_2d=True).mean(axis=1)
        sr=f.samplerate
    if sr!=SR:
        g=math.gcd(sr,SR)
        x=resample_poly(x,SR//g,sr//g).astype("float32")
    return x.astype("float32")


def scenarios(mod,rate,noise):
    wanted=psk_encode(MESSAGE,modulation=mod,speed=rate,tone_hz=1000)
    other={}
    for df in (30,-30,50,-50):
        other[df]=psk_encode(OTHER,modulation=mod,speed=rate,tone_hz=1000+df)
    x=[
        ("clean",wanted,MESSAGE),
        ("offset_minus5hz",psk_encode(MESSAGE,modulation=mod,speed=rate,tone_hz=995),MESSAGE),
        ("offset_plus5hz",psk_encode(MESSAGE,modulation=mod,speed=rate,tone_hz=1005),MESSAGE),
    ]
    for df in (30,-30,50,-50):
        x.append((f"adjacent_{df:+d}hz_stronger_6db",
                  pilot.mix_ratio(wanted,other[df],6),MESSAGE))
    rng=np.random.default_rng(9201+rate+(101 if mod=="qpsk" else 0))
    awgn=rng.standard_normal(len(wanted)).astype("float32")
    x.append(("awgn_audio_minus12db",pilot.audio_noise_mix(wanted,awgn,-12),MESSAGE))
    x.append(("march_w6iwi_minus10db",pilot.audio_noise_mix(wanted,noise,-10),MESSAGE))
    x.append(("march_w6iwi_minus15db",pilot.audio_noise_mix(wanted,noise,-15),MESSAGE))
    x.append(("march_noise_only",noise[:int(8*SR)],None))
    return x


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--march",type=Path,required=True)
    p.add_argument("--dog63",type=Path,required=True)
    p.add_argument("--modulation",choices=("bpsk","qpsk"),required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    noise=pilot.read_real_noise(args.march,start=600.0,duration=30.0)
    dog=input_wav(args.dog63)
    rows=[]
    for label,mod,rate in MODES:
        if mod!=args.modulation:continue
        conditions=scenarios(mod,rate,noise)
        if label=="BPSK63":
            conditions.append(("independent_dog63_clean",dog,DOG63))
        for conf in CONFIGS:
            for name,audio,reference in conditions:
                decoded,diag=pilot.receive(audio,mod,rate,conf)
                is_noise=reference is None
                row={
                    "mode":label,"configuration":conf,"test":name,
                    "expected_length":len(reference) if reference else None,
                    "recovered_length":len(decoded),
                    "edit_distance":Levenshtein.distance(reference,decoded) if reference else None,
                    "cer":round(Levenshtein.distance(reference,decoded)/len(reference),6) if reference else None,
                    "false_characters":len(decoded) if is_noise else None,
                    "dcd_at_end":bool(diag["dcd"]),
                    "decoded_excerpt":repr(decoded[:120])
                }
                rows.append(row)
                print("PSK_FILTER_VALIDATION "+json.dumps(row),flush=True)
            # Baseline vs candidate streaming state consistency on same clean
            # waveform; a decimation/filter-state bug must not pass unnoticed.
            clean=conditions[0][1]
            continuous,_=pilot.receive(clean,mod,rate,conf,chunk=len(clean))
            chunked,_=pilot.receive(clean,mod,rate,conf,chunk=1237)
            if continuous!=chunked:
                raise AssertionError(f"Streaming chunk mismatch: {label} {conf}")
            print("PSK_FILTER_CHUNKS "+json.dumps(
                {"mode":label,"configuration":conf,"exact":continuous==MESSAGE,
                 "chunk_invariant":True}),flush=True)
    meta={
        "pilot_independent":True,
        "message":MESSAGE,"other_transmission":OTHER,
        "noise_source":"W6IWI March 2022 40m RTTY WebSDR off-air WAV, 600-630 seconds",
        "march_sha256":hashlib.sha256(args.march.read_bytes()).hexdigest(),
        "external_dog63_sha256":hashlib.sha256(args.dog63.read_bytes()).hexdigest(),
        "reference_note":"User-independent published BPSK63 dog63 known text; remaining transmitted PSK is generated by project TX",
        "snr_definition":"200-3500Hz audio-wideband SNR, not Eb/N0",
        "measured_in_sample":False,
        "modulation":args.modulation,
        "results":rows
    }
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(meta,indent=2))
    print("PSK_FILTER_VALIDATION_SUMMARY "+json.dumps({
        "n":len(rows),"modulation":args.modulation,
        "output":str(args.output)}),flush=True)


if __name__=="__main__":
    main()
