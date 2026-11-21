#!/usr/bin/env python3
"""Run actual compiled fldigi benchmark against same generated known-text QPSK WAVs.

fldigi pinned: w1hkj/fldigi commit 61b97f4133c488063f3de1795c894d22d5032e8a,
build with --enable-benchmark. Independent fldigi RX, same project TX;
this is not independent over-the-air source text verification.
"""
from __future__ import annotations
import argparse,json,subprocess,sys
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.transmit import psk_encode
from benchmark_qpsk_acquisition import MSG,demod
from benchmark_qpsk_blind_acquisition import blind_decode

FLDIGI_IDS={31:72,63:73}
OFFSETS=(-8,-5,0,5,8)

def run_fldigi(exe,wav,out,mode,afc):
    argv=["xvfb-run","-a",str(exe),"--benchmark-modem",str(FLDIGI_IDS[mode]),
          "--benchmark-frequency","1000","--benchmark-afc",str(int(afc)),
          "--benchmark-squelch","0","--benchmark-input",str(wav),
          "--benchmark-output",str(out)]
    p=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,text=True,errors="replace",timeout=120)
    if p.returncode!=0:
        raise RuntimeError(f"fldigi benchmark process exited {p.returncode}: {p.stdout[-1600:]}")
    text=out.read_bytes().decode("latin1") if out.exists() else ""
    return text,{"argv":argv,"return_code":p.returncode,
                 "benchmark_log_end":p.stdout[-1500:],
                 "output_exists":out.exists()}

def compare(reference,got):
    raw=Levenshtein.distance(reference,got)
    n=len(reference)
    best=(raw,0)
    if len(got)>=n:
        best=min((Levenshtein.distance(reference,got[i:i+n]),i)
                 for i in range(len(got)-n+1))
    return {"decoded_chars":len(got),"raw_edit_distance":raw,
            "raw_cer":round(raw/n,6),
            "best_fixed_reference_length_edits":best[0],
            "best_fixed_reference_length_fraction":round(best[0]/n,6),
            "best_window_start":best[1],
            "decoded_repr":repr(got[:240])}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--fldigi",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--mode",type=int,choices=(31,63),required=True)
    p.add_argument("--wav-dir",type=Path,required=True)
    args=p.parse_args()
    args.wav_dir.mkdir(parents=True,exist_ok=True)
    rows=[]
    for delta in OFFSETS:
        audio=psk_encode(MSG,modulation="qpsk",speed=args.mode,tone_hz=1000+delta)
        name=f"qpsk{args.mode}_offset_{delta:+d}"
        wav=args.wav_dir/(name+".wav")
        sf.write(wav,resample_poly(audio,1,6),8000,subtype="PCM_16")
        for receiver in ("ssblab_nominal","ssblab_blind","fldigi_no_afc","fldigi_afc"):
            if receiver=="ssblab_nominal":
                got,diag=demod(audio,args.mode,"baseline")
                meta={"receiver_carrier_hz":1000}
            elif receiver=="ssblab_blind":
                got,diag=blind_decode(audio,args.mode)
                meta={"receiver_carrier_hz":1000+diag.get("estimated_offset_hz",0),
                      "blind_acquired":diag.get("blind_acquired"),
                      "blind_reason":diag.get("reason")}
            else:
                output=args.wav_dir/(name+"_"+receiver+".txt")
                got,meta=run_fldigi(args.fldigi,wav,output,args.mode,
                                    afc=receiver=="fldigi_afc")
            row={"mode":"QPSK"+str(args.mode),"offset_hz":delta,
                 "receiver":receiver,"reference_chars":len(MSG),
                 "reference":MSG,**compare(MSG,got),**meta}
            rows.append(row)
            print("QPSK_FLDIGI_RESULT "+json.dumps(row),flush=True)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps({
       "scope":"matched project-generated QPSK audio, real fldigi RX",
       "fldigi_commit":"61b97f4133c488063f3de1795c894d22d5032e8a",
       "fldigi_ids":FLDIGI_IDS,
       "sample_rate_note":"same source 48kHz into SSB Lab, 8kHz resampled WAV to fldigi",
       "caveat":"no independently verified on-air QPSK reference",
       "results":rows},indent=2))
    print("QPSK_FLDIGI_SUMMARY "+json.dumps(
        {"mode":args.mode,"rows":len(rows),"output":str(args.out)}),flush=True)
if __name__=="__main__":main()
