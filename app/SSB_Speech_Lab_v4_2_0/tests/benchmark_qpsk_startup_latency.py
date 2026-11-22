#!/usr/bin/env python3
"""Measure real first-character time, CER and runtime of short QPSK variants.

Development matrix only, NOT a statistically stable or independent heldout.
Modulation source: SSB Lab qpsk_encode (project TX); receiver: the exact
QPSK streaming code-aware frequency tracker, with configurable initial
frequency scoring window, Viterbi traceback, and TX phase-reversal preamble.

Only transmitted text enters CER calculation. No transmitted text, known
carrier offset or reference noise conditions reach the live receiver.

The first visible character time includes transmitter preamble, receiver
carrier acquisition, Viterbi traceback, the Varicode character length and
the 21.3ms measurement chunk; it is NOT a measurement of an added buffer.
"""
from __future__ import annotations
import argparse,json,hashlib,re,sys,time
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from benchmark_digital_awgn_qsb_20261121 import draw_gaussian,mix

SR=48000
TEXTS=("CQ DE VE3LZR TEST QPSK 599 K",
       "QRZ QRZ DE W2NCC PSK TEST 73")
WARNING=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
PHASES=("traceback","preamble","acquisition")


def run(x,speed,traceback,acquire_symbols):
    rx=StreamingQPSKTracker(tone_hz=1000,speed=speed,
                            traceback_symbols=traceback,
                            acquire_symbols=acquire_symbols)
    first=None
    out=[]
    start=time.perf_counter()
    for i in range(0,len(x),1024):
        txt=WARNING.sub("",rx.process(x[i:i+1024]))
        if txt and first is None:
            first=round(min(i+1024,len(x))/SR,4)
        out.append(txt)
    elapsed=time.perf_counter()-start
    d=rx.diagnostics()
    return "".join(out),first,elapsed,d


def make_signal(ref,speed,preamble,condition,seed):
    offsets={
        "clean0":0.0,
        "clean-5":-5.0,
        "clean+5":5.0,
        "awgn0+5":5.0,
        "awgn0qsb12+5":5.0,
        "awgn-5zero":0.0,
        "noise_only":0.0,
    }
    off=offsets[condition]
    x=psk_encode(ref,modulation="qpsk",speed=speed,tone_hz=1000+off,
                 qpsk_preamble_symbols=preamble)
    if condition=="noise_only":
        return draw_gaussian(SR*5,seed),dict(offset_hz=None,initial_audio_s=5)
    if condition.startswith("awgn"):
        noise=draw_gaussian(len(x),seed)
        snr=-5 if condition=="awgn-5zero" else 0
        fade=12 if "qsb12" in condition else 0
        x,post=mix(x,noise,snr,fade_depth=fade,rate=0.18)
        return x,dict(offset_hz=off,snr_db_pre_qsb=snr,
                      qsb_depth_db=fade,snr_db_post_qsb=post)
    return x,dict(offset_hz=off,snr_db_pre_qsb=None,qsb_depth_db=0)


def config_grid(phase):
    if phase=="traceback":
        return [(64,tb,24) for tb in (8,12,16,20,24,32,40)]
    if phase=="preamble":
        return [(pre,tb,24) for pre in (8,12,16,24,32,48,64)
                for tb in (12,16,24,32)]
    return [(64,tb,acq) for tb in (16,24)
            for acq in (12,16,20,24,32)]


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--speed",type=int,choices=(31,63),required=True)
    a.add_argument("--phase",choices=PHASES,required=True)
    a.add_argument("--output",type=Path,required=True)
    opts=a.parse_args()
    if opts.phase=="preamble":
        conditions=("clean0","clean+5","awgn0+5","awgn0qsb12+5")
    elif opts.phase=="acquisition":
        conditions=("clean0","clean-5","clean+5","awgn0+5",
                    "awgn0qsb12+5","noise_only")
    else:
        conditions=("clean0","clean+5","awgn0+5","awgn0qsb12+5",
                    "awgn-5zero")
    rows=[]
    for rep,ref in enumerate(TEXTS):
        seed=631110+opts.speed+1999*rep
        # Cache waveforms across alternative traceback / acquisition configs.
        signals={}
        for pre,tb,acq in config_grid(opts.phase):
            for cond in conditions:
                key=pre,cond
                if key not in signals:
                    signals[key]=make_signal(ref,opts.speed,pre,cond,seed)
                x,provenance=signals[key]
                got,first,elapsed,d=run(x,opts.speed,tb,acq)
                reference=None if cond=="noise_only" else ref
                cer=(Levenshtein.distance(reference,got)/len(reference)
                     if reference is not None else None)
                row=dict(speed=opts.speed,phase=opts.phase,
                         text_seed=seed,replication=rep,
                         preamble_symbols=pre,traceback_symbols=tb,
                         acquisition_symbols=acq,condition=cond,
                         waveform=provenance,decoded_chars=len(got),
                         reference_chars=len(reference) if reference is not None else None,
                         cer=round(cer,6) if cer is not None else None,
                         false_chars=len(got) if reference is None else None,
                         first_char_audio_s=first,
                         first_char_after_data_start_s=(
                             round(first-pre/(31.25 if opts.speed==31 else 62.5),4)
                             if first is not None else None),
                         elapsed_wall_s=round(elapsed,4),
                         real_time_factor=round(elapsed/(len(x)/SR),4),
                         correction_events=d.get("carrier_corrections"),
                         carrier_hz=d.get("carrier_tone_now_hz"),
                         excerpt=repr(got[:75]))
                rows.append(row)
                print("LATENCY_TRIAL "+json.dumps(row),flush=True)
    results={
        "scope":"Development grid (not heldout); TX source generated by same project",
        "phase":opts.phase,"speed":opts.speed,"rows":rows,
        "message_texts":TEXTS,
        "input_audio_buffered":False,
        "no_unsafe_phase_afc":True,
        "note_first_char":"Includes TX preamble, Varicode, Viterbi traceback and chunk timing; not all RX-side latency",
        "note_false_detection":"Noise-only control in acquisition grid; results on small sample are not a proof of zero false signals",
        "note_independence":"Short TX preambles are not yet tested for third-party interoperability",
        "note_real_time":"Linux runner processing factor; not certified Mac callback latency"
    }
    opts.output.parent.mkdir(parents=True,exist_ok=True)
    opts.output.write_text(json.dumps(results,indent=2))
    summary=[]
    for pre,tb,acq in config_grid(opts.phase):
        rs=[x for x in rows if (x["preamble_symbols"],x["traceback_symbols"],x["acquisition_symbols"])==(pre,tb,acq)]
        wanted=[x for x in rs if x["cer"] is not None]
        nominal=[x for x in wanted if x["condition"]=="clean0"]
        cleanoff=[x for x in wanted if x["condition"] in ("clean-5","clean+5")]
        snr0=[x for x in wanted if x["condition"]=="awgn0+5"]
        fades=[x for x in wanted if x["condition"]=="awgn0qsb12+5"]
        summary.append(dict(preamble=pre,traceback=tb,acquire=acq,
                    clean_0_cer=round(float(np.mean([r["cer"] for r in nominal])),5),
                    clean_offset_cer=round(float(np.mean([r["cer"] for r in cleanoff])),5),
                    snr0_offset_cer=round(float(np.mean([r["cer"] for r in snr0])),5),
                    fading_offset_cer=round(float(np.mean([r["cer"] for r in fades])),5),
                    first_char_median_s=round(float(np.median([
                        r["first_char_audio_s"] for r in nominal
                        if r["first_char_audio_s"] is not None])),4) if any(
                        r["first_char_audio_s"] is not None for r in nominal) else None,
                    noise_false_chars=sum(r["false_chars"] or 0 for r in rs if r["cer"] is None),
                    total_mean_cer=round(float(np.mean([r["cer"] for r in wanted])),5)))
    print("LATENCY_SUMMARY "+json.dumps(dict(phase=opts.phase,speed=opts.speed,
                                          rows=len(rows),summary=summary)),flush=True)

if __name__=="__main__":
    main()
