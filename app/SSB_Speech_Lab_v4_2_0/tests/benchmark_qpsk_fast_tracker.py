#!/usr/bin/env python3
"""Independent heldout comparison of unbuffered code-aware QPSK acquisition.

Comparator: nominal streaming QPSK vs 112-symbol buffered blind vs 24-symbol
concurrent trellis frequency tracker. The latter consumes all audio at once
and adjusts the NCO phase-continuously; does not see known text or true SNR.
All results include complete Levenshtein CER and measured wall-clock RTF.
"""
from __future__ import annotations
import argparse,hashlib,json,re,sys,time
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.streaming import StreamingPSK
from experimental_qpsk_blind_acquisition import BlindQPSKAcquirer
from experimental_qpsk_streaming_tracker import StreamingQPSKTracker
from benchmark_digital_awgn_qsb_20261121 import mix,draw_gaussian,repeat_to
from benchmark_psk_filter_pilot import read_real_noise

SR=48000
TEXTS=("CQ DE W1XYZ TEST 599 QSO 73 K",
       "DE VE3ABC PSK QRP 579 ONTARIO K")
OTHER="QRZ QRZ DE W6ABC 599 73 TEST"
SHA="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
STRIP=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
MODES=("nominal","buffered112","streaming24")


def receive(x,mode,speed):
    rx=(StreamingPSK(modulation="qpsk",speed=speed) if mode=="nominal" else
        BlindQPSKAcquirer(speed=speed) if mode=="buffered112" else
        StreamingQPSKTracker(speed=speed))
    t0=time.perf_counter()
    out=[]
    first_char_s=None
    step=4096
    for i in range(0,len(x),step):
        s=rx.process(x[i:i+step])
        if s and first_char_s is None and not s.startswith("\n["):
            first_char_s=round(min(len(x),i+step)/SR,3)
        out.append(s)
    if mode=="buffered112":out.append(rx.finish())
    sec=time.perf_counter()-t0
    got=STRIP.sub("","".join(out))
    d=rx.diagnostics()
    return got,d,round(float(sec),4),first_char_s


def waveforms(text,speed,seed,hf):
    def encode(off):
        return psk_encode(text,modulation="qpsk",speed=speed,
                          tone_hz=1000+off)
    base=encode(0)
    rng=np.random.default_rng(seed)
    noise=draw_gaussian(len(base),seed)
    cases=[("clean",base,None)]
    for off in (-8,-5,5,8):
        cases.append((f"clean_offset_{off:+d}",encode(off),None))
    for db in (-10,0):
        for off in (-5,0,5):
            x=encode(off)
            y,post=mix(x,draw_gaussian(len(x),seed),db)
            cases.append((f"awgn_{db:+d}_offset_{off:+d}",y,
                          dict(injected_snr_db=db,after_fading_db=post)))
    for off in (-5,0,5):
        x=encode(off)
        y,post=mix(x,draw_gaussian(len(x),seed+74),0,
                   fade_depth=12,rate=0.18)
        cases.append((f"awgn_0_qsb12_offset_{off:+d}",y,
                      dict(injected_snr_db=0,after_fading_db=post)))
    for off in (-5,5):
        x=encode(off)
        y,post=mix(x,hf,-10,fade_depth=0)
        cases.append((f"recorded_hf_-10_offset_{off:+d}",y,
                      dict(injected_snr_db=-10,after_fading_db=post)))
    for sep in (30,):
        other=psk_encode(OTHER,modulation="qpsk",speed=speed,
                         tone_hz=1000+sep)
        y,post=mix(base,repeat_to(other,len(base)),-6)
        cases.append((f"adjacent_{sep}_plus6",y,
                      dict(injected_desired_to_qrm_db=-6)))
    cases.append(("gaussian_only",noise[:SR*6],None))
    cases.append(("recorded_hf_only",repeat_to(hf,SR*6),None))
    return cases


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--speed",type=int,choices=(31,63),required=True)
    a.add_argument("--hf",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    args=a.parse_args()
    actual=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if actual!=SHA:raise ValueError("Unexpected recorded HF file "+actual)
    hf=read_real_noise(args.hf,start=180,duration=36)
    rows=[]
    for rep,text in enumerate(TEXTS):
        seed=76031+args.speed+rep*1703
        for condition,x,detail in waveforms(text,args.speed,seed,hf):
            truth=None if condition.endswith("_only") else text
            for method in MODES:
                got,diag,elapsed,first=receive(x,method,args.speed)
                cer=(Levenshtein.distance(truth,got)/len(truth)
                     if truth else None)
                row=dict(mode=f"QPSK{args.speed}",replicate=rep,
                         condition=condition,method=method,
                         injected=detail,seed=seed,
                         ref_chars=len(truth) if truth else None,
                         recovered_chars=len(got),
                         cer=round(cer,6) if cer is not None else None,
                         false_chars=len(got) if truth is None else None,
                         audio_duration_s=round(len(x)/SR,3),
                         process_wall_s=elapsed,
                         realtime_factor=round(elapsed/(len(x)/SR),4),
                         first_decoded_char_audio_s=first,
                         carrier_hz=diag.get("carrier_tone_now_hz"),
                         carrier_corrections=diag.get("carrier_correction_count"),
                         correction_events=diag.get("carrier_corrections"),
                         long_buffer_delay_s=diag.get("acquisition_delay_s"),
                         tracker_window_s=diag.get("acquisition_window_s"),
                         recovered_excerpt=repr(got[:120]))
                rows.append(row)
                print("FAST_QPSK_TRIAL "+json.dumps(row),flush=True)
    outcomes={}
    for mode in MODES:
        z=[r for r in rows if r["method"]==mode and r["cer"] is not None]
        n=[r for r in rows if r["method"]==mode and r["cer"] is None]
        outcomes[mode]={
            "n_known_text":len(z),
            "unweighted_mean_cer":round(float(np.mean([r["cer"] for r in z])),6),
            "max_realtime_factor":round(float(max(r["realtime_factor"] for r in z)),4),
            "median_realtime_factor":round(float(np.median([r["realtime_factor"] for r in z])),4),
            "false_chars_noise_interference":sum(r["false_chars"] for r in n),
            "carrier_change_count":sum(r["carrier_corrections"] or 0 for r in z)}
    obj={"purpose":"Validate 24-symbol streaming code-aware QPSK correction against nominal and 112-symbol buffered acquisition",
         "speed":args.speed,"rows":rows,"summary":outcomes,
         "transmitter":"SSB Lab project test modulator, NOT independent modem",
         "reference_messages":TEXTS,"recording":"W6IWI on-air March RTTY signal used as HF interference (contains transmissions)",
         "source_sha256":actual,"real_hf_window_s":[180,216],
         "truth_policy":"Tracker gets only audio, none of text/SNR/offset/condition labels",
         "realtime_factor_note":"GitHub runner CPU wall-clock / audio duration; not validated Mac timing",
         "buffer_note":"tracker streams audio with no acquisition buffer; decoder Viterbi traceback still creates inherent text latency",
         "new_noise_seeds":True}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(obj,indent=2))
    print("FAST_QPSK_SUMMARY "+json.dumps({"speed":args.speed,
            "rows":len(rows),"outcomes":outcomes}),flush=True)

if __name__=="__main__":main()
