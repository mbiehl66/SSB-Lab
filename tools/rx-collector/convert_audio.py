#!/usr/bin/env python3
"""Read-only AF detection and offline resampling in Speech Lab's Python."""
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from ssb.radio.ic7300.if_auto import identify_wav
import soundfile as sf
from scipy.signal import resample_poly
raw,af=map(Path,sys.argv[2:4]); d=identify_wav(raw)
if d['mode']=='af' and not d['uncertain']:
    x,sr=sf.read(raw,dtype='float32')
    if sr!=48000 or x.ndim!=1: raise ValueError('Expected mono 48 kHz')
    sf.write(af,resample_poly(x,1,3),16000,subtype='PCM_16')
print(json.dumps(d,allow_nan=False))
