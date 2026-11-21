#!/usr/bin/env python3
"""Reproducible PSK 31/63 stress benchmark with recorded noise.

This uses the *actual checked-in* StreamingPSK RX and PSK TX modulator.
The independently generated dog63.wav is an external BPSK63 reference.
No fldigi baseline and no full-channel receiver AGC are implied.

Examples:
 python tests/benchmark_psk_noise_stress.py \
   --websdr /path/websdr_14086.wav --solar '/path/Solar noise 1a.mp4' \
   --dog63 /path/dog63.wav --out results.json

Numerical SNR: total passband signal/noise power in the 200--3500 Hz
audio band; this is NOT Eb/N0 or symbol-level SNR.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from math import gcd
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
import soundfile as sf
from rapidfuzz.distance import Levenshtein
from scipy.signal import butter, resample_poly, sosfiltfilt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode

MESSAGE="CQ CQ TEST DE VA3MQS VA3MQS RST 599 73 K"
DOG_MESSAGE="The Quick Brown Fox Jumped Over The Lazy Dog 1234567890 Times!"
MODES=[("BPSK31","bpsk",31),("BPSK63","bpsk",63),
       ("QPSK31","qpsk",31),("QPSK63","qpsk",63)]
SNR_LEVELS=[-10.,-7.5,-5.,-2.5,0.,2.5,5.,10.]
WARNING=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^]]+\]\n")


def load_audio(path, start=0, seconds=23):
    with sf.SoundFile(path) as wav:
        wav.seek(int(start*wav.samplerate))
        x=wav.read(int(seconds*wav.samplerate),dtype="float32",always_2d=True)
        sr=wav.samplerate
    if not len(x):raise ValueError("No audio at the specified offset")
    power=np.mean(x.astype("float64")**2,axis=0)
    x=x[:,int(np.argmax(power))]
    if sr!=48000:
        g=gcd(sr,48000)
        x=resample_poly(x,48000//g,sr//g)
    return x.astype("float32")


def mp4_audio(path):
    result=subprocess.run(["ffmpeg","-nostdin","-v","error","-ss","5",
        "-i",str(path),"-t","23","-vn","-ac","1","-ar","48000",
        "-f","f32le","pipe:1"],capture_output=True,check=True)
    return np.frombuffer(result.stdout,dtype="<f4").copy()


def bandlim(x):
    sos=butter(4,[200,3500],fs=48000,btype="bandpass",output="sos")
    return sosfiltfilt(sos,x).astype("float32")


def mix(signal,noise,snr_db):
    noise=np.tile(noise,int(np.ceil(len(signal)/len(noise))))[:len(signal)]
    noise=bandlim(noise).astype("float64")
    power_sig=np.mean(bandlim(signal).astype("float64")**2)
    power_noise=np.mean(noise**2)
    if power_noise<=1e-20:raise ValueError("Empty noise reference")
    y=signal.astype("float64")+noise*np.sqrt(
        power_sig/power_noise/10**(snr_db/10))
    peak=np.max(np.abs(y))
    if peak>0.9:y*=0.9/peak
    return y.astype("float32")


def decode(y,mod,rate,squelch=True):
    receiver=StreamingPSK(tone_hz=1000,modulation=mod,speed=rate)
    receiver.decoder.squelch_enabled=squelch
    text="".join(receiver.process(y[i:i+48000]) for i in range(0,len(y),48000))
    return WARNING.sub("",text),receiver.diagnostics()


def row(label,source,snr,reference,signal,mod,rate,squelch=True):
    got,diag=decode(signal,mod,rate,squelch=squelch)
    return dict(mode=label,source=source,wideband_snr_db=snr,
                squelch=squelch,reference_chars=len(reference),
                decoded_chars=len(got),cer=round(
                    Levenshtein.distance(reference,got)/len(reference),5),
                text_excerpt=repr(got[:150]),
                quality_metric=round(float(diag["metric"]),2))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--websdr",type=Path,required=True)
    p.add_argument("--solar",type=Path,required=True)
    p.add_argument("--dog63",type=Path,required=True)
    p.add_argument("--out",type=Path,default=Path("psk_noise_stress.json"))
    args=p.parse_args()
    recordings={
       "WebSDR HF":bandlim(load_audio(args.websdr,start=120,seconds=23)),
       "Solar electrical noise":bandlim(mp4_audio(args.solar)),
    }
    signals=[(label,mod,rate,MESSAGE,
           psk_encode(MESSAGE,modulation=mod,speed=rate,tone_hz=1000))
           for label,mod,rate in MODES]
    signals.append(("BPSK63 external", "bpsk",63,DOG_MESSAGE,
                    load_audio(args.dog63,start=0,seconds=8.24)))
    rows=[]
    for label,mod,rate,reference,audio in signals:
        rows.append(row(label,"clean",None,reference,audio,mod,rate))
        print("CLEAN",label,rows[-1]["cer"],flush=True)
        for title,noise in recordings.items():
            for snr in SNR_LEVELS:
                mixture=mix(audio,noise,snr)
                r=row(label,title,snr,reference,mixture,mod,rate)
                rows.append(r)
                print("SNR",title,label,snr,"CER",r["cer"],flush=True)
    for title,noise in recordings.items():
        for label,mod,rate in MODES:
            got,stats=decode(noise,mod,rate)
            rows.append(dict(source=title,mode=label,condition="noise_only",
                             emitted_chars=len(got),quality_metric=float(stats["metric"])))
    metadata=dict(
        source_sha256={str(path):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (args.websdr,args.solar,args.dog63)},
        SNR_LEVELS=SNR_LEVELS,
        source_audio_windows={"WebSDR HF":"120s..143s",
                              "Solar electrical noise":"5s..28s"},
        definition="RMS signal/noise power ratio in 200-3500Hz audio band",
        caveats="One fixed passage per background/mode/SNR; not calibrated Eb/N0")
    args.out.write_text(json.dumps(dict(metadata=metadata,results=rows),indent=2))
    print("RESULT_SAVED",str(args.out),"rows",len(rows),flush=True)


if __name__=="__main__":
    main()
