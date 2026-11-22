#!/usr/bin/env python3
"""Filtered-decoder audit on byte-identical historical uploaded recordings.

Important: independent real recorded audio provides NO exact transcript
for BPSK63 and QPSK31/63. We therefore output actual decoded excerpts,
frequency-correction counts, legible phrase counts, and DCD/framing metrics,
not fictitious CER. The RTTY beacon's repeated header/RY structure is
known from station documentation; counts are not CER.

The source SHA-256 is compared to the exact uploads measured previously.
Freesound preview SHA must match original uploaded *LQ MP3*, not HQ preview.
"""
from __future__ import annotations
import argparse,hashlib,io,json,re,sys,time,zipfile
from pathlib import Path
from scipy.signal import resample_poly
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_uploaded_audio_20261121 import download,read_audio,URLS,UPLOADED_SHA
from benchmark_digital_noise_suppressors_20261122 import apply_filter,decode

PROFILES=("raw","bp_wide","bp_target","bp_tight",
          "notch_1030","spectral_025","mask_025","multi_025","spectral_mask_035")
RADIO={
    "BPSK63":{"key":"bpsk63","tone":1000,"start":0,"dur":48},
    "QPSK31":{"key":"pq","tone":1000,"start":0,"dur":34},
    "QPSK63":{"key":"pq","tone":1000,"start":0,"dur":34},
    "RTTY":{"key":"rttyapril","tone":2203,"start":30,"dur":75},
}
PANGRAM=("THE QUICK BROWN FOX","JUMPS OVER THE LAZY DOG")


def run(mode,path,out):
    spec=RADIO[mode]
    key=spec["key"]
    source=path/key
    source.parent.mkdir(parents=True,exist_ok=True)
    url=download(URLS[key],source)
    sha=hashlib.sha256(source.read_bytes()).hexdigest()
    # Some Freesound preview selection helpers choose HQ rather than LQ;
    # if so, archive SHA and state not byte-identical. Do NOT hide mismatch.
    matches=(sha==UPLOADED_SHA[key])
    if key=="pq":
        if not matches:raise RuntimeError("MultiPSK WAV archive changed: "+sha)
        with zipfile.ZipFile(source) as z:
            pcm=z.read("QPSK"+mode[-2:]+"-1000_Hz.WAV")
        local=path/(mode+".wav")
        local.write_bytes(pcm)
        source_audio=local
    else:source_audio=source
    x=read_audio(source_audio,spec["start"],spec["dur"],48000)
    rows=[]
    for profile in PROFILES:
        t0=time.perf_counter()
        y,implementation=apply_filter(x,mode,profile,tone_hz=spec["tone"])
        apply_time=time.perf_counter()-t0
        decoded,diag,rx_time=decode(y,mode,tone_hz=spec["tone"])
        row=dict(mode=mode,profile=profile,
                 filter_implementation=implementation,
                 source_sha256=sha,
                 byte_identical_to_uploaded=matches,
                 audio_start_s=spec["start"],
                 audio_duration_s=round(len(x)/48000,2),
                 source_text_exactly_known=False,
                 character_error_rate=None,
                 decoded_chars=len(decoded),
                 decoded_excerpt_start=repr(decoded[:300]),
                 decoded_excerpt_end=repr(decoded[-120:]),
                 decoded_words=len(decoded.split()),
                 filter_wall_s=round(apply_time,3),
                 decoder_wall_s=round(rx_time,3),
                 real_time_factor=round((apply_time+rx_time)/(len(x)/48000),3),
                 framing_errors=diag.get("errors"),
                 decoded_frames=diag.get("frames_received"),
                 estimated_carrier_hz=diag.get("carrier_tone_now_hz"),
                 frequency_adjustments=diag.get("carrier_correction_count"),
                 pangram_fox_count=decoded.upper().count(PANGRAM[0]) if mode=="BPSK63" else None,
                 pangram_dog_count=decoded.upper().count(PANGRAM[1]) if mode=="BPSK63" else None,
                 rtty_beacon_header_count=decoded.count("TEST DE W6IWI") if mode=="RTTY" else None,
                 rtty_R_count=decoded.count("R") if mode=="RTTY" else None,
                 rtty_Y_count=decoded.count("Y") if mode=="RTTY" else None)
        rows.append(row)
        print("REAL_AUDIO_FILTER_TRIAL "+json.dumps(row),flush=True)
    result=dict(mode=mode,source_name=key,url=URLS[key],download_url=url,
                sha256=sha,expected_uploaded_sha=UPLOADED_SHA[key],
                matches_exact_uploaded_bytes=matches,
                source_kind="independent public real PSK/RTTY recordings, originally uploaded by user",
                note="The exact TX message is unavailable. Do not infer CER or code quality from character count alone.",
                filters="App broadband_chain offline prototypes versus causal bandpass/notch DSP",
                rows=rows)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2))
    print("REAL_AUDIO_FILTER_SUMMARY "+json.dumps(dict(mode=mode,sha=sha,
          exact_upload=matches,rows=len(rows),
          decoded_by_filter={r["profile"]:r["decoded_chars"] for r in rows},
          beacon_by_filter={r["profile"]:r["rtty_beacon_header_count"] for r in rows if mode=="RTTY"},
          pangram_by_filter={r["profile"]:r["pangram_fox_count"] for r in rows if mode=="BPSK63"})),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=RADIO,required=True)
    p.add_argument("--cache",type=Path,default=Path("/tmp/real_suppressor_audio"))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    run(a.mode,a.cache,a.output)
