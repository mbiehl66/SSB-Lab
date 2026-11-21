#!/usr/bin/env python3
"""No-known-preamble QPSK blind frequency-hypothesis search validation.

Applies independently checked F6CTE MultiPSK original QPSK WAVs and
artificial frequency shifts to an unmodified staged QPSK decoder with a
front-end frequency picker based on 4-fold phase and Viterbi cost.
External test has no known sent-text reference, so *not* ground-truth CER.

Plus project-generated known-text offsets and negative noise controls.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))

from benchmark_qpsk_external_acquisition import (
    EXPECTED_SHA256,CASES,wav_from_zip,frequency_shift)
from benchmark_qpsk_acquisition import (
    MSG,WARN,sample_cases,demod)
from benchmark_psk_filter_pilot import read_real_noise
from experimental_qpsk_blind_acquisition import BlindQPSKAcquirer
from pydigi_vendor.transmit import psk_encode


def blind_decode(audio,speed,chunk=8192):
    rx=BlindQPSKAcquirer(tone_hz=1000,speed=speed)
    out=[rx.process(audio[i:i+chunk]) for i in range(0,len(audio),chunk)]
    out.append(rx.finish())
    return WARN.sub("","".join(out)),rx.diagnostics()


def rows_external(archive,selected_speed):
    with zipfile.ZipFile(archive) as z:
        for name,speed in CASES:
            if speed!=selected_speed:continue
            original=z.read(name)
            x,sr=wav_from_zip(original)
            canonical,_=demod(x,speed,"baseline")
            info={"source_kind":"external","mode":f"QPSK{speed}",
                  "waveform":name,"wav_sha256":hashlib.sha256(original).hexdigest(),
                  "baseline_unshifted_decoded_chars":len(canonical),
                  "baseline_unshifted_text_preview":repr(canonical[:200]),
                  "reference_type":"baseline decoded text; NOT independently verified sent text"}
            for off in (-8,-5,0,5,8):
                shifted=frequency_shift(x,off)
                for method in ("baseline","blind"):
                    if method=="blind":
                        out,stat=blind_decode(shifted,speed)
                    else:
                        out,stat=demod(shifted,speed,"baseline")
                    item={**info,"method":method,"injected_offset_hz":off,
                          "decoded_chars":len(out),
                          "self_consistency_edit_distance":
                              Levenshtein.distance(canonical,out),
                          "self_consistency_ratio":round(
                              Levenshtein.distance(canonical,out)/max(1,len(canonical)),6),
                          "blind_acquired":stat.get("blind_acquired"),
                          "estimated_offset_hz":stat.get("estimated_offset_hz"),
                          "fourth_coherence":stat.get("fourth_coherence"),
                          "acquisition_reason":stat.get("reason"),
                          "candidate_scores":stat.get("frequency_candidates"),
                          "excerpt":repr(out[:120])}
                    yield item


def rows_synthetic(march,selected_speed):
    noise=read_real_noise(march,start=600,duration=30)
    for speed in (selected_speed,):
        # Reuse tested synthetic cases; no thresholds tuned against text.
        for label,audio,reference,offset in sample_cases(speed,noise):
            if label not in (
                "offset_-8hz","offset_-5hz","offset_+5hz","offset_+8hz",
                "awgn_minus10db_offset_-5","hf_minus10db_offset_+5",
                "adjacent_plus30hz_6db","hf_noise_only","awgn_only",
                "unmodulated_carrier","wrong_mode_bpsk"):
                continue
            for method in ("baseline","blind"):
                if method=="blind":
                    out,stat=blind_decode(audio,speed)
                else:
                    out,stat=demod(audio,speed,"baseline")
                is_negative=reference is None
                item={"source_kind":"synthetic_known_text" if not is_negative else "negative_control",
                      "mode":f"QPSK{speed}","waveform":label,
                      "method":method,"injected_offset_hz":offset,
                      "reference_chars":len(reference) if reference else None,
                      "cer":round(Levenshtein.distance(reference,out)/len(reference),6)
                          if reference is not None else None,
                      "false_chars":len(out) if is_negative else None,
                      "decoded_chars":len(out),
                      "blind_acquired":stat.get("blind_acquired"),
                      "estimated_offset_hz":stat.get("estimated_offset_hz"),
                      "fourth_coherence":stat.get("fourth_coherence"),
                      "acquisition_reason":stat.get("reason"),
                      "candidate_scores":stat.get("frequency_candidates"),
                      "excerpt":repr(out[:120])}
                yield item


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--zip",type=Path,required=True)
    p.add_argument("--march",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--speed",type=int,choices=(31,63),required=True)
    args=p.parse_args()
    actual=hashlib.sha256(args.zip.read_bytes()).hexdigest()
    if actual!=EXPECTED_SHA256:
        raise ValueError("P-Q source archive SHA mismatch: "+actual)
    rows=[]
    for row in rows_external(args.zip,args.speed):
        rows.append(row)
        print("QPSK_BLIND_EXTERNAL "+json.dumps(row),flush=True)
    for row in rows_synthetic(args.march,args.speed):
        rows.append(row)
        print("QPSK_BLIND_SYNTHETIC "+json.dumps(row),flush=True)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps({
        "scope":"experimental, zero-reference (blind) acquisition",
        "no_true_cer_on_external":True,
        "external_archive_hash":actual,
        "reference_message":MSG,
        "assumes_tx_preamble":False,
        "continuous_afc":False,
        "rows":rows},indent=2))
    print("QPSK_BLIND_SUMMARY "+json.dumps(
        {"n":len(rows),"external":sum(x["source_kind"]=="external" for x in rows),
         "out":str(args.out)}),flush=True)


if __name__=="__main__":
    main()
