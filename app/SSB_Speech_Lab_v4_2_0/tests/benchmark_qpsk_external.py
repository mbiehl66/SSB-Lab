#!/usr/bin/env python3
"""Independent gMFSK-generated 16-second QPSK31 sample interoperability audit.

https://commons.wikimedia.org/wiki/File:PSK31_sample.ogg (public domain).
Documented transmitted message:
  Welcome to Wikipedia, the free encyclopedia that anyone can edit.

Do not conflate same-project TX/RX roundtrips with this independent test.
The sample is lossy Vorbis and tuning polarity is uncertain; print all
results rather than silently calling a miss a successful QPSK decoder.
"""
from __future__ import annotations

import json
import re
import sys

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, welch, find_peaks

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from pydigi_vendor.streaming import StreamingPSK

REF="Welcome to Wikipedia, the free encyclopedia that anyone can edit."


def decode(audio, hz, reverse):
    d=StreamingPSK(tone_hz=hz,modulation="qpsk",speed=31,reverse=reverse)
    chunks=[]
    for i in range(0,len(audio),48000):
        chunks.append(d.process(audio[i:i+48000]))
    decoded=re.sub(r"\n\[QPSK31 caution:[^]]+\]\n","","".join(chunks))
    return decoded, d.diagnostics()


def main(filename):
    with sf.SoundFile(filename) as wav:
        data=wav.read(dtype="float32",always_2d=True)
        sr=wav.samplerate
    mono=np.mean(data,axis=1)
    input48=resample_poly(mono,48000,sr).astype(np.float32)
    fs,p=welch(mono,fs=sr,nperseg=min(len(mono),16384))
    good=(fs>200)&(fs<3500)
    inds,_=find_peaks(p[good],prominence=0.005*max(p[good]))
    indices=np.where(good)[0][inds]
    peaks=sorted(indices,key=lambda i:p[i],reverse=True)[:5]
    freqs=[1000.0]+[round(float(fs[i]),2) for i in peaks]
    candidates=[]
    for f in freqs:
        if all(abs(f-g)>1 for g in candidates):
            candidates.append(f)
    print("QPSK_REFERENCE "+json.dumps({"source":filename,"rate":sr,
          "duration_s":len(mono)/sr,"expected_text":REF,"audio_peaks":candidates}),flush=True)
    for hz in candidates[:5]:
        for rev in (False,True):
            text,stats=decode(input48,hz,rev)
            print("QPSK_RESULT "+json.dumps({
                "tone_hz":hz,"reverse":rev,"decoded":text[:450],
                "nchars":len(text),"exact_known_text":REF in text,
                "stats":stats},default=float),flush=True)


if __name__=="__main__":
    main(sys.argv[1])
