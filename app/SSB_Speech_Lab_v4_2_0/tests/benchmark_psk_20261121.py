#!/usr/bin/env python3
"""Real audio PSK benchmark using the STAGED SSB Lab StreamingPSK decoder.

The independent diagnostic experiment is deliberately separate. This script
does NOT transmit, key PTT, or alter decoder parameters. It reports actual
decoded text, carrier metrics, source SHA-256 and limited verification:
 - dog63: independent known-text BPSK63 exact-character reference.
 - P-Q: manufacturer MultiPSK QPSK31/QPSK63 waveforms, untranscribed.
 - KA3WCA: paired received PSK31 normal and Doppler variants, untranscribed.
 - contest: off-air PSK63 clips; filename callsign is only partial reference.

Run after downloading sources listed in psk-new-recordings.yml:
  python tests/benchmark_psk_20261121.py --directory /tmp/psk_bench \
       --output /tmp/psk_results.json

GPLv3+ terms apply to the imported vendored pydigi decoder.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, welch, find_peaks

from pydigi_vendor.streaming import StreamingPSK

KNOWN_DOG63 = "The Quick Brown Fox Jumped Over The Lazy Dog 1234567890 Times!"
HASHES = {
    "P-Q.zip": "6800de10946f5774d8a74971a412898aeb5c9757e5c5b401f03d073a882d02ee",
    "eapsk63-2017-40m-imd.tar.bz2": "e33e753afd612234d37fe98ab08b0cbdd0863e7cb39ee10219b3b69b67875fa7",
    "KA3WCA-originalPsk31_44_1ksps.wav": "bd91589d22aee844cb4fc4c61c6c2e14aeaa9aaccd3a2d5b51f81ec46b0d4c7f",
    "KA3WCA-dopplerRatePsk31_44_1ksps.wav": "2415314bfe8097e9c2191487db16356b45cee698e954ae19535866ed24064bec",
    "dog63.wav": "12b72d072f7cd9501cf4f4d212365cf4ad7ab35fcd911956d710c236f91ecb3d",
}
WARNING = re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")


def read_wav_bytes(contents):
    x, sr = sf.read(io.BytesIO(contents), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != 48000:
        import math
        g = math.gcd(sr, 48000)
        x = resample_poly(x, 48000 // g, sr // g).astype("float32")
    return x, sr


def trial(label, blob, baud, modulation, carrier, reverse=False, reference=None):
    x, sr = read_wav_bytes(blob)
    modem = StreamingPSK(tone_hz=float(carrier), modulation=modulation,
                         speed=baud, reverse=reverse)
    chunks = []
    for pos in range(0, len(x), 48000):
        chunks.append(modem.process(x[pos:pos + 48000]))
    text = WARNING.sub("", "".join(chunks))
    stats = modem.diagnostics()
    result = {
        "file": label, "origin_sample_rate": sr,
        "duration_s": round(len(x)/48000, 2),
        "mode": ("QPSK" if modulation == "qpsk" else "BPSK") + str(baud),
        "carrier_hz": float(carrier), "reverse": reverse,
        "decoded_chars": len(text),
        "decoded_first_150": repr(text[:150]),
        "decoded_last_80": repr(text[-80:]),
        "constellation_metric_not_snr": round(float(stats.get("metric", 0)), 2),
        "reference_text_available": bool(reference),
        "reference_exactly_contained": reference in text if reference else None,
        "contains_filename_callsign": None,
    }
    if reference:
        from rapidfuzz.distance import Levenshtein
        result["estimated_full_stream_cer"] = round(
            Levenshtein.distance(reference,text)/len(reference), 6)
    if label.endswith(".wav") and "eapsk63-" in label:
        # Prefix is the benchmark group, the next token is the real
        # transmitter callsign from Estévez's clip filename.
        call = Path(label).stem.split("-")[1].upper()
        result["contains_filename_callsign"] = call in text.upper()
    print("PSK_RESULT " + json.dumps(result,ensure_ascii=True),flush=True)
    return result


def candidate_tones(blob):
    x,sr=sf.read(io.BytesIO(blob),dtype="float32",always_2d=True)
    x=x.mean(axis=1)
    if sr != 8000:
        import math
        g=math.gcd(sr,8000)
        x=resample_poly(x,8000//g,sr//g)
    f,p=welch(x,fs=8000,nperseg=min(8192,len(x)))
    keep=(f>300)&(f<3200)
    pi,_=find_peaks(10*np.log10(p[keep]+1e-22),prominence=4)
    idx=np.flatnonzero(keep)[pi]
    idx=sorted(idx,key=lambda k:p[k],reverse=True)
    candidates=[1500.0]
    for k in idx:
        hz=round(float(f[k]),2)
        if all(abs(hz-x)>30 for x in candidates):
            candidates.append(hz)
        if len(candidates)==4:break
    return candidates


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--directory",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    folder=args.directory
    rows=[]
    meta={}
    for name,sha in HASHES.items():
        f=folder/name
        if not f.exists():
            meta[name]={"present":False}
            continue
        actual=hashlib.sha256(f.read_bytes()).hexdigest()
        meta[name]={"present":True,"sha256":actual,"identical_to_uploaded":actual==sha,
                    "bytes":f.stat().st_size}
        print("PSK_SOURCE "+json.dumps({"file":name,**meta[name]}),flush=True)
    dog=folder/"dog63.wav"
    if dog.exists():
        rows.append(trial("dog63.wav",dog.read_bytes(),63,"bpsk",
                          1000,reference=KNOWN_DOG63))
    pq=folder/"P-Q.zip"
    if pq.exists():
        with zipfile.ZipFile(pq) as z:
            for name,speed in [("QPSK31-1000_Hz.WAV",31),("QPSK63-1000_Hz.WAV",63)]:
                if name not in z.namelist():continue
                blob=z.read(name)
                for reversed_sideband in (False,True):
                    rows.append(trial(name,blob,speed,"qpsk",
                                      1000,reverse=reversed_sideband))
    for name in ("KA3WCA-originalPsk31_44_1ksps.wav",
                 "KA3WCA-dopplerRatePsk31_44_1ksps.wav"):
        f=folder/name
        if f.exists():
            blob=f.read_bytes()
            for hz in candidate_tones(blob):
                rows.append(trial(name,blob,31,"bpsk",hz))
    archive=folder/"eapsk63-2017-40m-imd.tar.bz2"
    if archive.exists():
        with tarfile.open(archive, "r:bz2") as t:
            for m in t.getmembers():
                if not m.isfile() or not m.name.lower().endswith(".wav"):
                    continue
                blob=t.extractfile(m).read()
                for hz in candidate_tones(blob):
                    rows.append(trial("eapsk63-"+Path(m.name).name,blob,63,"bpsk",hz))
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps({"sources":meta,"results":rows},indent=2))
    print("PSK_SUMMARY "+json.dumps({
      "number_of_trials":len(rows),
      "dog63_reference_exact":next((x["reference_exactly_contained"]
         for x in rows if x["file"]=="dog63.wav"),None),
      "contest_distinct_files":len({x["file"] for x in rows if x["file"].startswith("eapsk63-")}),
      "contest_callsigns_found_in_any_candidate":sum(
         any(y["contains_filename_callsign"] for y in rows if y["file"]==name)
         for name in {x["file"] for x in rows if x["file"].startswith("eapsk63-")}),
      "uploaded_sha_match":{k:v.get("identical_to_uploaded") for k,v in meta.items()}
    }),flush=True)


if __name__=="__main__":
    main()
