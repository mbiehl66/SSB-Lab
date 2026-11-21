#!/usr/bin/env python3
"""Experimental QPSK31/63 preamble carrier-acquisition stress test.

Known-text comparisons use actual project StreamingPSK receiver and TX.
Distinct 2022 March W6IWI 40m recorded radio noise; seeded AWGN.
Reference is full message (Levenshtein CER) and noise-only false chars.
Acquisition must not silently erase clean decoding or choose a CW
carrier, BPSK wrong-mode signal or nearby stronger carrier as target.

Not a continuous AFC or a true independent on-air QPSK ground truth.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark_psk_filter_pilot as pilot
from experimental_qpsk_acquisition import PreambleAcquiringQPSK
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.streaming import StreamingPSK
from rapidfuzz.distance import Levenshtein

SR=48000
MSG="CQ CQ TEST OF PSK FREQUENCY ACQUISITION DE W1AW 599 73 K"
OTHER="QRZ CQ CQ VA2XYZ VA2XYZ ON NEARBY FREQUENCY 599 73"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
METHODS=("baseline","preamble","preamble_kaiser055")
OFFSETS=(-8,-5,-3,0,3,5,8)


def sample_cases(speed, noise):
    base=psk_encode(MSG,modulation="qpsk",speed=speed,tone_hz=1000)
    cases=[(f"offset_{f:+d}hz",
            psk_encode(MSG,modulation="qpsk",speed=speed,
                       tone_hz=1000+f),MSG,f)
           for f in OFFSETS]
    rng=np.random.default_rng(20261121+speed)
    for f in (-5,5):
        tx=psk_encode(MSG,modulation="qpsk",speed=speed,tone_hz=1000+f)
        awgn=rng.standard_normal(len(tx)).astype(np.float32)
        cases.append((f"awgn_minus10db_offset_{f:+d}",
                      pilot.audio_noise_mix(tx,awgn,-10),MSG,f))
        cases.append((f"hf_minus10db_offset_{f:+d}",
                      pilot.audio_noise_mix(tx,noise,-10),MSG,f))
    adj=psk_encode(OTHER,modulation="qpsk",speed=speed,tone_hz=1030)
    cases.append(("adjacent_plus30hz_6db",
                  pilot.mix_ratio(base,adj,6),MSG,0))
    shifted=psk_encode(MSG,modulation="qpsk",speed=speed,tone_hz=1005)
    cases.append(("adjacent_plus30hz_6db_offset_5hz",
                  pilot.mix_ratio(shifted,adj,6),MSG,5))
    cases.extend([
        ("hf_noise_only",noise[:int(SR*6)],None,None),
        ("awgn_only",(0.13*rng.standard_normal(SR*6)).astype(np.float32),None,None),
        ("unmodulated_carrier",(
            0.3*np.cos(2*np.pi*1005*np.arange(SR*5)/SR)).astype("float32"),None,None),
        ("wrong_mode_bpsk",psk_encode(MSG,modulation="bpsk",
                                     speed=speed,tone_hz=1005),None,None)
    ])
    return cases


def demod(audio,speed,method,chunk=8192):
    if method=="baseline":
        rx=StreamingPSK(tone_hz=1000,modulation="qpsk",speed=speed)
    else:
        filter_mod=None
        if method=="preamble_kaiser055":
            filter_mod=lambda receiver: pilot.set_filter(receiver,"kaiser_055")
        rx=PreambleAcquiringQPSK(tone_hz=1000,speed=speed,
                                filter_modifier=filter_mod)
    pieces=[rx.process(audio[i:i+chunk]) for i in range(0,len(audio),chunk)]
    if isinstance(rx,PreambleAcquiringQPSK):
        pieces.append(rx.finish())
    return WARN.sub("","".join(pieces)),rx.diagnostics()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--march",type=Path,required=True)
    p.add_argument("--speed",type=int,choices=(31,63),required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    noise=pilot.read_real_noise(args.march,start=600,duration=30)
    rows=[]
    for case,audio,ref,offset in sample_cases(args.speed,noise):
        for method in METHODS:
            got,diag=demod(audio,args.speed,method)
            row={
                "mode":f"QPSK{args.speed}","case":case,
                "method":method,"actual_offset_hz":offset,
                "reference_chars":len(ref) if ref is not None else None,
                "recovered_chars":len(got),
                "edit_distance":Levenshtein.distance(ref,got) if ref is not None else None,
                "cer":round(Levenshtein.distance(ref,got)/len(ref),6)
                      if ref is not None else None,
                "false_chars":len(got) if ref is None else None,
                "estimated_offset_hz":diag.get("estimated_offset_hz"),
                "preamble_coherence":diag.get("coherence"),
                "acquired":diag.get("acquired"),
                "acquisition_reason":diag.get("acquisition_reason"),
                "dcd_at_end":bool(diag["dcd"]),
                "decoded_excerpt":repr(got[:95])
            }
            rows.append(row)
            print("QPSK_ACQUISITION_RESULT "+json.dumps(row),flush=True)
    # Packet-size invariance: all samples buffered then single replay,
    # versus QPSK receiver receiving arbitrary-sized realtime chunks.
    clean=next(a for label,a,_,_ in sample_cases(args.speed,noise)
               if label=="offset_+5hz")
    for method in METHODS:
        a,_=demod(clean,args.speed,method,chunk=len(clean))
        b,_=demod(clean,args.speed,method,chunk=1253)
        row={"method":method,"speed":args.speed,"chunk_invariant":a==b,
             "reference_exact":a==MSG}
        print("QPSK_ACQUISITION_CHUNK "+json.dumps(row),flush=True)
        if not row["chunk_invariant"]:
            raise AssertionError(f"Chunk state differs: {row}")
    args.out.parent.mkdir(exist_ok=True,parents=True)
    args.out.write_text(json.dumps({
        "scope":"experimental zero-preamble QPSK acquisition, not production AFC",
        "reference":MSG,"interferer_text":OTHER,
        "w6iwi_march_noise_sha256_expected":
          "2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6",
        "noise_snr":"200-3500Hz audio-wideband, not Eb/N0",
        "results":rows},indent=2))
    print("QPSK_ACQUISITION_SUMMARY "+json.dumps(
        {"speed":args.speed,"rows":len(rows),"out":str(args.out)}),flush=True)

if __name__=="__main__":
    main()
