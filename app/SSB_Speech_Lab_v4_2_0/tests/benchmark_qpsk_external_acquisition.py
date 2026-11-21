#!/usr/bin/env python3
"""Independent MultiPSK QPSK31/63 WAV acquisition experiment.

Inputs are original F6CTE MultiPSK QPSK test WAVs from published P-Q.zip.
No transcript is available. Consequently compare frequency-shifted outputs
to the unshifted baseline received string as *self-consistency*, never claim
its error as ground-truth character error rate. Also display complete prefix
of unshifted output and SHA256 of unmodified inputs.

Frequency shifts are analytic-signal multiplications of independent WAVs
(equivalent to digital oscillator offset); no in-project TX generation.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

import numpy as np
import soundfile as sf
from scipy.signal import hilbert,resample_poly
from math import gcd
from rapidfuzz.distance import Levenshtein

sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_qpsk_acquisition import demod

SR=48000
CASES=(("QPSK31-1000_Hz.WAV",31),("QPSK63-1000_Hz.WAV",63))
METHODS=("baseline","preamble","preamble_kaiser055")
SHIFTS=(-8,-5,0,5,8)
EXPECTED_SHA256="6800de10946f5774d8a74971a412898aeb5c9757e5c5b401f03d073a882d02ee"


def wav_from_zip(blob):
    x,sr=sf.read(io.BytesIO(blob),dtype="float32",always_2d=True)
    x=x.mean(axis=1)
    if sr!=SR:
        g=gcd(sr,SR)
        x=resample_poly(x,SR//g,sr//g)
    return x.astype("float32"),sr


def frequency_shift(audio,hz):
    if not hz:
        return audio
    # Hilbert analytic representation: rotate the measured independent
    # transmission by exactly hz, maintaining phase and amplitude.
    complex_audio=hilbert(audio.astype("float64"))
    phase=np.exp(2j*np.pi*float(hz)*np.arange(len(audio))/SR)
    return np.real(complex_audio*phase).astype("float32")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--zip",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    sha=hashlib.sha256(args.zip.read_bytes()).hexdigest()
    if sha!=EXPECTED_SHA256:
        raise ValueError("Independent MultiPSK ZIP SHA-256 mismatch: "+sha)
    rows=[]
    with zipfile.ZipFile(args.zip) as f:
        names=f.namelist()
        for fname,speed in CASES:
            if fname not in names:
                raise ValueError("Published archive lacks "+fname+": "+str(names[:20]))
            blob=f.read(fname)
            x,original_sr=wav_from_zip(blob)
            canonical,_=demod(x,speed,"baseline",chunk=8192)
            if len(canonical)<8:
                print("QPSK_EXTERNAL_CANONICAL_SHORT "+json.dumps({
                    "name":fname,"decoded":repr(canonical)}),flush=True)
            meta={"mode":f"QPSK{speed}","source_file":fname,
                  "source_sha256":hashlib.sha256(blob).hexdigest(),
                  "original_sample_rate":original_sr,
                  "duration_s":round(len(x)/SR,4),
                  "unshifted_baseline_chars":len(canonical),
                  "unshifted_baseline_excerpt":repr(canonical[:220])}
            print("QPSK_EXTERNAL_SOURCE "+json.dumps(meta),flush=True)
            for offset in SHIFTS:
                y=frequency_shift(x,offset)
                for method in METHODS:
                    got,diag=demod(y,speed,method)
                    row={**meta,"shift_hz":offset,"method":method,
                         "decoded_chars":len(got),
                         "unshifted_baseline_edit_distance":
                             Levenshtein.distance(canonical,got),
                         "unshifted_baseline_normalized_difference":
                             round(Levenshtein.distance(canonical,got)/
                                   max(1,len(canonical)),6),
                         "acquired":diag.get("acquired"),
                         "estimated_offset_hz":diag.get("estimated_offset_hz"),
                         "preamble_coherence":diag.get("coherence"),
                         "acquisition_reason":diag.get("acquisition_reason"),
                         "decoded_excerpt":repr(got[:160]),
                         "independent_sent_text_available":False}
                    rows.append(row)
                    print("QPSK_EXTERNAL_RESULT "+json.dumps(row),flush=True)
    out={"source_archive_url":"https://f6cte.free.fr/P-Q.zip",
         "source_archive_sha256":sha,
         "matched_fldigi_comparison":False,
         "independently_verified_transcript":False,
         "interpretation":"Only compares decoded text consistency under frequency shifts relative to unshifted project baseline; NOT CER or fidelity",
         "results":rows}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(out,indent=2))
    print("QPSK_EXTERNAL_SUMMARY "+json.dumps(
        {"rows":len(rows),"file":str(args.out)}),flush=True)


if __name__=="__main__":
    main()
