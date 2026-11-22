#!/usr/bin/env python3
"""Compare irreversible-convergence QPSK output to fixed-depth Viterbi.

Staged, project-generated TX (preamble 64 unchanged), heldout messages and
seeds. Measures full Levenshtein CER, first-character time and processing RTF.
No input audio buffer; all strategies receive identical audio blocks and
code-aware carrier tracker thresholds.
"""
from __future__ import annotations
import argparse,hashlib,json,re,sys,time
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from benchmark_qpsk_fast_tracker import waveforms
from benchmark_psk_filter_pilot import read_real_noise

SR=48000
REFERENCE=("CQ CQ DE VE3LAT QPSK SURVIVOR TEST 579 73 K",
           "QRZ DE W2FEC QPSK RADIO TEST 12345 QSL")
SHA="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
CONFIGS={
    "fixed32":(32,False,12),
    "fixed24":(24,False,12),
    "fixed16":(16,False,12),
    "survivor12":(32,True,12),
    "survivor16":(32,True,16),
}


def run_receiver(audio,speed,settings):
    traceback,early,min_symbols=settings
    rx=StreamingQPSKTracker(speed=speed,traceback_symbols=traceback,
                             early_survivor_release=early,
                             early_min_symbols=min_symbols)
    chunks=[];first=None
    t0=time.perf_counter()
    for i in range(0,len(audio),1024):
        x=WARN.sub("",rx.process(audio[i:i+1024]))
        if x and first is None:first=round(min(i+1024,len(audio))/SR,4)
        chunks.append(x)
    sec=time.perf_counter()-t0
    return "".join(chunks),first,sec,rx.diagnostics()


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--speed",type=int,choices=(31,63),required=True)
    a.add_argument("--hf",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    opts=a.parse_args()
    sha=hashlib.sha256(opts.hf.read_bytes()).hexdigest()
    if sha!=SHA:raise ValueError("Unexpected HF source SHA: "+sha)
    # Distinct window from earlier 180-216s and development 600-630s.
    hf=read_real_noise(opts.hf,start=370,duration=35)
    rows=[]
    for rep,ref in enumerate(REFERENCE):
        seed=120223+opts.speed+1309*rep
        for condition,audio,provenance in waveforms(ref,opts.speed,seed,hf):
            truth=None if condition.endswith("_only") else ref
            for config,settings in CONFIGS.items():
                got,first,elapsed,diagnostics=run_receiver(audio,opts.speed,settings)
                cer=(Levenshtein.distance(truth,got)/len(truth)
                     if truth is not None else None)
                row=dict(mode=f"QPSK{opts.speed}",seed=seed,replicate=rep,
                         test=condition,method=config,
                         traceback_symbols=settings[0],
                         early_convergence=settings[1],
                         min_convergence_symbols=settings[2],
                         reference_chars=len(truth) if truth is not None else None,
                         decoded_chars=len(got),cer=round(float(cer),6) if cer is not None else None,
                         false_chars=len(got) if truth is None else None,
                         first_char_audio_s=first,
                         wall_s=round(elapsed,4),
                         realtime_factor=round(elapsed/(len(audio)/SR),4),
                         early_bits=diagnostics.get("viterbi_early_released_bits"),
                         median_release_depth=diagnostics.get("viterbi_median_recent_release_symbols"),
                         carrier_corrections=diagnostics.get("carrier_corrections"),
                         carrier_hz=diagnostics.get("carrier_tone_now_hz"),
                         input_audio_buffered=False,
                         sample_excerpt=repr(got[:100]))
                print("SURVIVOR_TRIAL "+json.dumps(row),flush=True)
                rows.append(row)
    sums={}
    for config in CONFIGS:
        known=[x for x in rows if x["method"]==config and x["cer"] is not None]
        clean=[x for x in known if x["test"]=="clean"]
        nom=[x for x in known if x["test"] in ("clean_offset_+5","clean_offset_-5")]
        rest=[x for x in rows if x["method"]==config and x["cer"] is None]
        first=[x["first_char_audio_s"] for x in clean if x["first_char_audio_s"] is not None]
        sums[config]=dict(count=len(known),
                          mean_cer=round(float(np.mean([x["cer"] for x in known])),6),
                          median_clean_first_char_s=round(float(np.median(first)),4) if first else None,
                          clean_offset_mean_cer=round(float(np.mean([x["cer"] for x in nom])),6),
                          median_rtf=round(float(np.median([x["realtime_factor"] for x in known])),4),
                          max_rtf=round(float(max(x["realtime_factor"] for x in known)),4),
                          false_chars=sum(x["false_chars"] or 0 for x in rest),
                          early_bits_total=sum(x["early_bits"] or 0 for x in known))
    payload=dict(title="Real-time QPSK survivor-convergence vs fixed-depth traceback",
                 modes=f"QPSK{opts.speed}",source_sha256=sha,
                 audio_background="W6IWI March 2022 on-air HF RTTY, window 370-405 sec; contains transmissions",
                 reference_messages=REFERENCE,summary=sums,rows=rows,
                 caveats=["Same-project TX, not external modem interoperability",
                          "Two messages and seeds; no statistical error bounds",
                          "No audio buffering but real TX preamble remains 64 symbols",
                          "Linux runner timing cannot guarantee Mac audio callback timing",
                          "Survivor agreement guarantees invariant committed Viterbi bit decisions, not that the received signal is error free",
                          "Output may vary in presence of DCD hysteresis because bits are emitted earlier"])
    opts.out.parent.mkdir(parents=True,exist_ok=True)
    opts.out.write_text(json.dumps(payload,indent=2))
    print("SURVIVOR_SUMMARY "+json.dumps(dict(speed=opts.speed,
         rows=len(rows),summary=sums)),flush=True)


if __name__=="__main__":main()
