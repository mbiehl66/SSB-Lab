#!/usr/bin/env python3
"""Freesound PSK31 crowded-band and HF static public-preview audit.

Input is PUBLIC lossy preview audio, NOT the authenticated original WAV.
Receiver is the exact staged pydigi_vendor.streaming.StreamingPSK.
Freesound sources:
  https://freesound.org/people/kb7clx/sounds/242994/ (CC0)
  https://freesound.org/people/CZghost/sounds/840209/ (CC BY 4.0)
Credit CZghost when using the second recording.
No fldigi results are inferred by this script.
"""
from __future__ import annotations

from html.parser import HTMLParser
import hashlib
import json
import math
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests

import numpy as np
import soundfile as sf
from rapidfuzz.distance import Levenshtein
from scipy.signal import butter, find_peaks, resample_poly, sosfiltfilt, welch

from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode

BASE=Path("/tmp/freesound_psk")
BASE.mkdir(parents=True,exist_ok=True)
WARNING=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^]]+\]\n")
MESSAGE="CQ CQ TEST DE VA3MQS VA3MQS RST 599 73 K"
SOURCES=[
 ("crowded_psk31", "https://freesound.org/people/kb7clx/sounds/242994/"),
 ("hf_radio_static", "https://freesound.org/people/CZghost/sounds/840209/"),
]


class AudioMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.preview=None
    def handle_starttag(self,tag,attrs):
        if tag!="meta":return
        a=dict(attrs)
        if a.get("property")=="og:audio" or a.get("name")=="twitter:player:stream":
            self.preview=a.get("content")


def get_public_preview(key,url):
    # This does not use an authenticated download endpoint or bypass login.
    res=requests.get(url,timeout=25,headers={"User-Agent":"Mozilla/5.0 (compatible; educational audio QA)"})
    res.raise_for_status()
    parser=AudioMeta();parser.feed(res.text)
    candidates=[]
    for val in [parser.preview]+re.findall(r"https://cdn\.freesound\.org/previews/[^\"'\s<>\\]+\.mp3",res.text):
        if not val:continue
        match=re.search(r"https://cdn\.freesound\.org/previews/[^\s\"'<>&]+?\.mp3",val)
        if match:candidates.append(match.group(0).replace("-lq.mp3","-hq.ogg"))
    if not candidates:
        print("PREVIEW_URL_MISSING",key,"HTTP",res.status_code,"meta:",parser.preview,flush=True)
        return None
    candidates=list(dict.fromkeys(candidates))
    for original in candidates:
        for link in [original,original.replace("-hq.ogg","-hq.mp3"),
                     original.replace("-hq.ogg","-lq.mp3")]:
            try:
                stream=requests.get(link,timeout=60)
                if not stream.ok:continue
                data=stream.content
                if not (data.startswith(b"OggS") or data[:3]==b"ID3" or
                        data[:2] in (b"\xff\xfb",b"\xff\xf3",b"\xff\xf2")):
                    continue
                kind=".ogg" if data.startswith(b"OggS") else ".mp3"
                p=BASE/(key+kind);p.write_bytes(data)
                print("PREVIEW_FETCHED",json.dumps({
                    "key":key,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
                    "preview_only":True,"url":link}),flush=True)
                return p
            except requests.RequestException as exc:
                print("PREVIEW_ATTEMPT_ERROR",key,str(exc)[:150],flush=True)
    print("PREVIEW_DOWNLOAD_UNAVAILABLE",key,flush=True)
    return None


def load_mono(path,offset,seconds):
    try:
        with sf.SoundFile(path) as f:
            sr=f.samplerate
            f.seek(min(int(offset*sr),max(0,len(f)-int(seconds*sr))))
            x=f.read(int(seconds*sr),dtype="float32",always_2d=True)
    except Exception:
        # Some ffmpeg container decoders are more compatible with MP3/OGG.
        import subprocess
        wav=BASE/(path.stem+"_converted.wav")
        subprocess.run(["ffmpeg","-nostdin","-y","-v","error","-i",str(path),
                        "-ar","8000","-ac","1",str(wav)],check=True)
        return load_mono(wav,offset,seconds)
    if len(x)<8000:raise ValueError("Preview too short")
    x=np.mean(x,axis=1)
    if sr!=48000:
        g=math.gcd(sr,48000)
        x=resample_poly(x,48000//g,sr//g)
    return x.astype("float32")


def demod(x,mod="bpsk",rate=31,hz=1000,reverse=False):
    d=StreamingPSK(tone_hz=hz,modulation=mod,speed=rate,reverse=reverse)
    chunks=[d.process(x[i:i+48000]) for i in range(0,len(x),48000)]
    return WARNING.sub("","".join(chunks)),d.diagnostics()


def bandlim(x):
    sos=butter(4,[200,3500],fs=48000,btype="bandpass",output="sos")
    return sosfiltfilt(sos,x).astype("float32")


def sum_noise(noise,signal,snr):
    if len(noise)<len(signal):
        noise=np.tile(noise,int(np.ceil(len(signal)/len(noise))))
    n=bandlim(noise[:len(signal)])
    ss=bandlim(signal)
    factor=np.sqrt(np.mean(ss.astype("float64")**2)/
                   max(1e-20,np.mean(n.astype("float64")**2))/
                   10**(snr/10))
    y=signal.astype("float64")+n.astype("float64")*factor
    peak=np.max(np.abs(y))
    if peak>0.9:y*=0.9/peak
    return y.astype("float32")


def crowded_scan(path,rows):
    x=load_mono(path,0,25)
    f,p=welch(x,fs=48000,nperseg=32768)
    ix=np.flatnonzero((f>=350)&(f<=3200))
    peaks,_=find_peaks(10*np.log10(p[ix]+1e-20),prominence=5)
    highest=sorted(ix[peaks],key=lambda i:p[i],reverse=True)
    tones=[]
    for i in highest:
        hz=round(float(f[i]),1)
        if all(abs(hz-j)>32 for j in tones):tones.append(hz)
        if len(tones)>=6:break
    print("CROWDED_PEAKS",tones,flush=True)
    for hz in tones:
        for mod,reverse in [("bpsk",False),("qpsk",False),("qpsk",True)]:
            text,stats=demod(x,mod,31,hz,reverse=reverse)
            row=dict(test="crowded_preview",hz=hz,mode=mod,reverse=reverse,
                     text_chars=len(text),text_excerpt=repr(text[:160]),
                     quality_metric=float(stats["metric"]),has_reference_transcript=False)
            rows.append(row)
            print("CROWDED_RESULT",json.dumps(row),flush=True)


def static_stress(path,rows):
    for offset in [0,300]:
        try: background=bandlim(load_mono(path,offset,22))
        except Exception as exc:
            print("STATIC_WINDOW_UNAVAILABLE",offset,str(exc)[:150],flush=True)
            continue
        # Evaluate real static without any synthesized PSK transmission.
        # Count spurious characters; the new DCD must not win on CER by
        # simply admitting noise-only Varicode.
        for speed in (31,63):
            out,stats=demod(background,"qpsk",speed)
            row=dict(test="static_noise_only",source_offset_s=offset,
                     mode="qpsk"+str(speed),false_chars=len(out),
                     decoded_excerpt=repr(out[:80]),
                     dcd_method=stats.get("dcd_method"),
                     viterbi_path_cost=round(float(
                         stats.get("viterbi_path_cost",float("nan"))),3))
            rows.append(row)
            print("STATIC_NOISE_ONLY",json.dumps(row),flush=True)
        for mod in ("bpsk","qpsk"):
            for speed in (31,63):
                waveform=psk_encode(MESSAGE,modulation=mod,speed=speed,
                                    tone_hz=1000,sample_rate=48000)
                clean,_=demod(waveform,mod,speed)
                print("STATIC_BASELINE",mod,speed,clean==MESSAGE,flush=True)
                for db in (-15,-10,-7.5,-5,0,5):
                    x=sum_noise(background,waveform,db)
                    out,stats=demod(x,mod,speed)
                    row=dict(test="static_preview_mix",source_offset_s=offset,
                             mode=mod+str(speed),wideband_audio_snr_db=db,
                             reference_chars=len(MESSAGE),decoded_chars=len(out),
                             cer=round(Levenshtein.distance(MESSAGE,out)/len(MESSAGE),5),
                             quality_metric=round(float(stats["metric"]),2),
                             clean_baseline_exact=clean==MESSAGE)
                    rows.append(row)
                    print("STATIC_RESULT",json.dumps(row),flush=True)


def main():
    rows=[];meta=[]
    for key,url in SOURCES:
        p=get_public_preview(key,url)
        meta.append(dict(key=key,page=url,preview_file=str(p) if p else None))
        if not p:continue
        if key=="crowded_psk31":crowded_scan(p,rows)
        else:static_stress(p,rows)
    result=dict(source_kind="public Freesound lossy preview (not original)",
                sources=meta,results=rows,
                snr_definition="wanted/noise power in 200-3500Hz audio passband")
    out=BASE/"result.json";out.write_text(json.dumps(result,indent=2))
    print("FREESOUND_SUMMARY",json.dumps({
        "available":{m["key"]:bool(m["preview_file"]) for m in meta},
        "crowded_trials":sum(x["test"]=="crowded_preview" for x in rows),
        "static_trials":sum(x["test"]=="static_preview_mix" for x in rows),
        "static_noise_only":{x["mode"]+"@"+str(x["source_offset_s"]):x["false_chars"]
           for x in rows if x["test"]=="static_noise_only"},
        "results_path":str(out)}),flush=True)


if __name__=="__main__":main()
