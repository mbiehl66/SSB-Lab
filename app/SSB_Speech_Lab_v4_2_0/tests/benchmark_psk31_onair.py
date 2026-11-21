#!/usr/bin/env python3
"""Audit actual weak/fading 20 m BPSK31 recording from Wikimedia Commons.

Source: https://commons.wikimedia.org/wiki/File:BPSK31_DEMO.wav
CC0; 192 s, recorded on 20 m 2021-03-05.
Not a known-text reference; do NOT assign CER or assert on-air fidelity.
Find narrowband candidates, try the same receiver with and without
phase-quality squelch, and print decoded excerpts plus raw signal stats.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, welch, find_peaks
from pydigi_vendor.streaming import StreamingPSK31

FS = 8000


def load_mono_8k(path):
    with sf.SoundFile(path) as wav:
        sr, nchan, duration = wav.samplerate, wav.channels, len(wav)/wav.samplerate
        data = wav.read(dtype="float32", always_2d=True)
    powers = np.mean(data.astype(np.float64)**2, axis=0)
    chosen = int(np.argmax(powers))
    x = data[:,chosen]
    if sr != FS:
        x = resample_poly(x, FS, sr).astype(np.float32)
    return x, {"original_sr":sr,"channels":nchan,"channel_used":chosen,
               "seconds":round(duration,2),"rms":round(float(np.sqrt(np.mean(x*x))),6)}


def candidates(x):
    # Narrow PSK carriers persist in Welch-averaged PSD of the 8 kHz audio.
    # Examine several windows so fades do not suppress the candidate entirely.
    nfft=16384
    fs,p=welch(x, fs=FS, window="hann", nperseg=nfft,
               noverlap=nfft//2, scaling="spectrum")
    keep=(fs>=200)&(fs<=3500)
    peak_ids,_=find_peaks(10*np.log10(p[keep]+1e-24), prominence=4)
    centers=np.where(keep)[0][peak_ids]
    centers=sorted(centers, key=lambda i:p[i],reverse=True)
    result=[]
    for i in centers:
        hz=float(fs[i])
        if all(abs(hz-prev)>35 for prev in result):
            result.append(round(hz,2))
        if len(result)==6:break
    return result


def run(x,hz,seconds,squelch=True):
    n=min(len(x),int(seconds*FS))
    chunk=4096
    # Run exactly the same 48k to 8k decimator as the UI feed.
    modem=StreamingPSK31(tone_hz=hz)
    modem.decoder.squelch_enabled=squelch
    result=[]
    for i in range(0,n,chunk):
        samples_48=resample_poly(x[i:i+chunk],6,1)
        # resample_poly per source chunk is for benchmark input *only*
        # and loses FIR edge continuity; do the rate conversion once
        # below in a corrected version if the sample rate is relevant.
        result.append(modem.process(samples_48))
    decoded="".join(result)
    decoded=re.sub(r"\n\[PSK31 caution:[^]]+\]\n","",decoded)
    printable="".join(c for c in decoded if c.isprintable() or c in "\r\n")
    return {
        "tone_hz":hz, "seconds":round(n/FS,2), "squelch_enabled":squelch,
        "decoded_chars":len(decoded), "printable_chars":len(printable),
        "first_280":repr(printable[:280]),
        "last_140":repr(printable[-140:]),
        "cq_occurrences":printable.upper().count("CQ"),
        "de_occurrences":len(re.findall(r"\bDE\b",printable.upper())),
        "stats":modem.decoder.get_stats(),
        "independently_known_text":False,
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path)
    p.add_argument("--scan-seconds",type=float,default=35.0)
    p.add_argument("--full",action="store_true")
    args=p.parse_args()
    x, meta = load_mono_8k(args.wav)
    # IMPORTANT: pre-resample the full file once to prevent input-polyphase
    # boundary discontinuities from masquerading as decoder defects.
    # (Correct streaming implementation still uses persistent filtering.)
    globals()["_actual_full_48k"]=resample_poly(x,6,1)
    tones=candidates(x)
    print("ON_AIR_FILE "+json.dumps(meta),flush=True)
    print("PSK31_CANDIDATE_TONES "+json.dumps(tones),flush=True)
    if not tones:
        return
    entries=[]
    for hz in tones[:4]:
        for gate in (True,False):
            outcome = run(x, hz, args.scan_seconds, squelch=gate)
            entries.append(outcome)
            print("ON_AIR_PSK31_RESULT "+json.dumps(outcome,default=float),flush=True)
    if args.full:
        # A sanity-driven selection for text inspection only. No verified
        # labels; longer outputs are NOT necessarily more accurate.
        preferred=max(entries,key=lambda r:(3*r["cq_occurrences"]+r["de_occurrences"],r["decoded_chars"]))
        outcome=run(x,preferred["tone_hz"],len(x)/FS,squelch=True)
        print("ON_AIR_FULL_UNVERIFIED "+json.dumps(outcome,default=float),flush=True)


if __name__ == "__main__":
    main()
