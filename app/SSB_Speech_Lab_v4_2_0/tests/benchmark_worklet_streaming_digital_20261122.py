#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run app's actual continuous AudioWorklets at 48kHz/128-frame quanta.

THIS IS A STATEFUL STREAMING DSP TEST, not a batch STFT test. The exact app
live_worklet.js and neural_worklet.js are executed using Node's VM. The real
neural_stream.StreamBackend sees 20-ms packets, keeps its own recurrent state,
and its output is delivered over the real neural worklet's 'result' messages
on a simulated 40-ms delivery schedule. The Node AudioWorklet is real source,
but this is not a browser hardware/HTTP timing or Mac performance test.

No data leaks into noise PSD/decoder except the causal received waveform.
Paired configurations use the same generated audio. Do not use these small
pilot outcomes to set production defaults without independent holdout.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, tempfile, time
from pathlib import Path

import numpy as np
from rapidfuzz.distance import Levenshtein

from benchmark_digital_noise_suppressors_20261122 import (
    SR, synth, decode, TX_TEXTS, RTTY_TEXTS, QRM, SHA_REAL)
from benchmark_digital_awgn_qsb_20261121 import draw_gaussian, mix, repeat_to
from benchmark_psk_filter_pilot import read_real_noise
from neural_stream import StreamBackend, PACKET_SIZE

ROOT=Path(__file__).resolve().parent.parent
NODE=Path(__file__).with_name("stream_audio_worklet.js")
ONSET=8

def band_edges(mode):
    return (820,1180) if mode=="RTTY" else (945,1055)

def fft_padding(x):
    # 1920 samples are divisible by both 960 model packet and 128 AudioWorklet
    # render quantum. Also allow 600ms of tail to flush decoder framing.
    need=len(x)+int(.6*SR)
    size=((need+1919)//1920)*1920
    return np.pad(np.asarray(x,np.float32),(0,size-len(x)))

def worklet(tmp, wave, mode, setting, packets=None):
    wave=fft_padding(wave) if not setting.get("_already_padded") else np.asarray(wave,np.float32)
    src=tmp/"input.f32";dst=tmp/"out.f32";cfg=tmp/"config.json"
    src.write_bytes(wave.tobytes());cfg.write_text(json.dumps(setting))
    metrics=tmp/"metrics.json"
    args=["node",str(NODE),f"mode={mode}",f"source={src}",f"dest={dst}",
          f"config={cfg}",f"metrics={metrics}"]
    if mode=="neural-front":
        args.append(f"packets={tmp/'input_packets.f32'}")
    elif mode=="neural-replay":
        args.append(f"packets={packets}")
    run=subprocess.run(args,cwd=ROOT,capture_output=True,text=True)
    if run.returncode:
        raise RuntimeError("AudioWorklet runner error: "+run.stdout[-1000:]+run.stderr[-4000:])
    return np.fromfile(dst,dtype="<f4"),json.loads(metrics.read_text())

def neural_packets(path,output_path,engine):
    wave=np.fromfile(path,dtype="<f4")
    if len(wave)%PACKET_SIZE:
        raise RuntimeError("Model input must be integral number of 20ms packets")
    model=StreamBackend(engine,packet_ms=20,model_variant="pretrained")
    start=time.perf_counter()
    try:
        processed=[]
        for i in range(0,len(wave),PACKET_SIZE):
            frame=model.process(np.asarray(wave[i:i+PACKET_SIZE],np.float32))
            if len(frame)!=PACKET_SIZE:
                raise RuntimeError("Neural packet sample count changed")
            processed.append(frame)
        result=np.concatenate(processed).astype("<f4")
        result.tofile(output_path)
        return dict(stream_packets=len(processed),
             model_seconds=round(time.perf_counter()-start,4),
             audio_seconds=round(len(wave)/SR,4),
             model_startup_padding=int(model.startup_padding),
             model_steady_underflows=int(model.post_start_underflows))
    finally:
        model.close()

def cases(mode,rep,hf):
    reference=(RTTY_TEXTS if mode=="RTTY" else TX_TEXTS)[rep]
    seed=891776+rep*2179+(39 if mode.startswith("Q") else 0)
    clean=synth(reference,mode,1000)
    gaussian=draw_gaussian(len(clean),seed)
    adjacent=synth(QRM,mode,1180 if mode=="RTTY" else 1030)
    clips=[("clean",clean,reference)]
    for name,bg,snr,depth in [
        ("gauss_m5",gaussian,-5,0),
        ("gauss_0_fade",gaussian,0,12),
        ("adjacent_m6",adjacent,-6,0),
        ("hf_0",hf,0,0),
    ]:
        mixed,_=mix(clean,repeat_to(bg,len(clean)),snr,fade_depth=depth,rate=.18)
        clips.append((name,mixed,reference))
    if mode=="RTTY":
        clips.append(("noise_only",gaussian[:SR*6],None))
    return seed,clips

def measure(reference,got):
    if reference is None:return dict(false_chars=len(got))
    ops=Levenshtein.editops(reference,got)
    n0=min(ONSET,len(reference))
    first=sum(op.src_pos<n0 for op in ops)
    rest=len(ops)-first
    return dict(cer=round(len(ops)/len(reference),6),
      onset_first8_errors=first,onset_first8_cer=round(first/n0,6),
      remainder_errors=rest,remainder_cer=round(rest/max(1,len(reference)-n0),6))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--mode",required=True,choices=("BPSK31","QPSK31","RTTY"))
    ap.add_argument("--engine",required=True,choices=("rnnoise","dpdfnet"))
    ap.add_argument("--hf",required=True,type=Path)
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--seeds",type=int,default=2)
    ap.add_argument("--quick",action="store_true",help="smoke clean case, only 1 seed")
    ap.add_argument("--delivery-ms",type=int,default=40)
    args=ap.parse_args()
    checkpoint = os.environ.get("SSB_DPDF8_16K_TRAINED_ONNX")
    if args.engine == "dpdfnet":
        if not checkpoint:
            raise RuntimeError("Trained DPDFNet-8 16 kHz model unavailable: "
                               "set SSB_DPDF8_16K_TRAINED_ONNX; no pretrained fallback")
        checkpoint_path = Path(checkpoint).expanduser().resolve(strict=True)
        if not checkpoint_path.is_file() or checkpoint_path.suffix.lower() != ".onnx":
            raise RuntimeError("SSB-trained 16 kHz DPDFNet-8 must be an ONNX file")
        model_sha = hashlib.sha256(checkpoint_path.read_bytes()).hexdigest()
    else:
        model_sha = None
    source_sha=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if source_sha!=SHA_REAL:raise RuntimeError("HF source SHA mismatch")
    hf=read_real_noise(args.hf,start=180,duration=30)
    lo,hi=band_edges(args.mode)
    rows=[]
    wet=(.60,.80,.95,1.)
    for rep in range(1 if args.quick else args.seeds):
        seed,clips=cases(args.mode,rep,hf)
        if args.quick: clips=clips[:1]
        for case,wave,reference in clips:
            x=fft_padding(wave)
            with tempfile.TemporaryDirectory() as directory:
                tmp=Path(directory)
                experiments=[]
                # EXACT conventional app processor: shared 2048/512-sample
                # overlap-add, *not* the broadband_chain batch implementation.
                for bp in (False,True):
                    for level in (0,2,3):
                        name=("bp_" if bp else "")+("only" if level==0 else f"conv{level}")
                        settings=dict(level=level,bandpass=bp,low=lo,high=hi,
                                      _already_padded=True)
                        y,meta=worklet(tmp,x,"conv",settings)
                        experiments.append((name,y,meta))
                for bp in (False,True):
                    source=("bp_" if bp else "")+"neural"
                    base={ "engine":args.engine,"bandpass":bp,"low":lo,"high":hi,
                           "_already_padded":True}
                    _,prep=worklet(tmp,x,"neural-front",base)
                    model_path=tmp/"model_packets.f32"
                    model_details=neural_packets(tmp/"input_packets.f32",model_path,args.engine)
                    for w in wet:
                        name=("bp_" if bp else "")+f"neural{round(100*w)}"
                        config={**base,"wet":w,"delivery_ms":args.delivery_ms}
                        y,meta=worklet(tmp,x,"neural-replay",config,packets=model_path)
                        meta["model_stream"]=model_details
                        experiments.append((name,y,meta))
                for profile,audio,metrics in experiments:
                    got,diag,decoder_seconds=decode(audio,args.mode)
                    record=dict(mode=args.mode,engine=args.engine,rep=rep,seed=seed,
                      condition=case,profile=profile,expected=reference,
                      decoded_excerpt=got[:150],decoded_chars=len(got),
                      sample_rate=SR,stream_block_samples=128,model_packet_samples=960,
                      model_delivery_ms=args.delivery_ms,
                      decoder_seconds=round(decoder_seconds,4),
                      worklet=metrics)
                    record.update(measure(reference,got))
                    rows.append(record)
                    print("STREAMING_DIGITAL_TRIAL "+json.dumps({k:v for k,v in record.items()
                       if k not in ("expected","worklet")}),flush=True)
    summary={}
    for profile in sorted({r["profile"] for r in rows}):
        known=[r for r in rows if r["profile"]==profile and "cer" in r]
        silence=[r for r in rows if r["profile"]==profile and "false_chars" in r]
        summary[profile]=dict(n=len(known),
          cer=round(float(np.mean([r["cer"] for r in known])),6) if known else None,
          onset_cer=round(float(np.mean([r["onset_first8_cer"] for r in known])),6) if known else None,
          remainder_cer=round(float(np.mean([r["remainder_cer"] for r in known])),6) if known else None,
          noise_false_chars=sum(r["false_chars"] for r in silence),
          by_condition={condition:round(float(np.mean([r["cer"] for r in known
            if r["condition"]==condition])),6)
            for condition in sorted({r["condition"] for r in known})})
    output=dict(benchmark="actual app streaming audio worklets and 20-ms stateful neural model",
       status="measured",mode=args.mode,engine=args.engine,seeds=(1 if args.quick else args.seeds),
       model_id=("dpdfnet8_16khz_SSB_finetuned" if args.engine=="dpdfnet" else "RNNoise pretrained"),
       trained_onnx_sha256=model_sha,
       source_sha256=source_sha,profiles=sorted(summary),summary=summary,rows=rows,
       limitations=[
        "Actual generated AudioWorklet code, but Node VM simulation not browser device",
        "20ms model packets via actual app StreamBackend, with causal scheduled 40ms arrival; deterministic timing rather than actual HTTP jitter",
        "128-sample render quanta and 4096-sample digital decode chunks carry state",
        "Conventional processing uses live_worklet.js, not offline broadband_chain",
        "Neural dry/wet alignment uses the actual neural_worklet.js adaptive/fixed alignment",
        "No speaker output RMS/limiter to alter decoder signal",
        "PSK modes also have their internal decoder FIR; this tests adding filters",
        "DPDFNet-8 native 16 kHz via app StreamBackend, not user DPDFNet-2",
        "Small pilot from SSB Lab transmitter; no independent external known-text transmitter",
        "First-8-character error segmentation is reference-aligned, not precise timed-edge detection",
        "CW external binary not present in this test; RTTY noise-only false characters measured",
       ])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(output,indent=2))
    print("STREAMING_DIGITAL_SUMMARY "+json.dumps({"mode":args.mode,
      "engine":args.engine,"summary":summary}),flush=True)

if __name__=="__main__":
    main()
