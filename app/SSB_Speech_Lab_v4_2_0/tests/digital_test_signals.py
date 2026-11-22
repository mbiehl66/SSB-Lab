#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched digital signal/noise stimuli; pre-QSB 200-3500 Hz audio-band SNR."""
from __future__ import annotations
import math
import numpy as np
import soundfile as sf
from scipy.signal import butter,sosfiltfilt,resample_poly
SR=48000
SOS=butter(4,[200,3500],btype="bandpass",fs=SR,output="sos")
def band(x):
    return sosfiltfilt(SOS,np.asarray(x,dtype=np.float64))
def power(x):
    return float(np.mean(np.square(np.asarray(x,dtype=np.float64))))
def repeat_to(a,n):
    if len(a)==0:raise ValueError("empty noise")
    return np.resize(a,n) if len(a)<n else np.asarray(a[:n])
def draw_gaussian(n,seed):
    return band(np.random.default_rng(seed).standard_normal(n)).astype(np.float32)
def mix(wanted,background,snr_db,fade_depth=0,rate=0.18,phase=0.7):
    raw=np.asarray(wanted,dtype=np.float64)
    bg=band(repeat_to(background,len(raw)).astype(np.float64))
    bg*=np.sqrt(max(power(band(raw)),1e-20)/max(power(bg),1e-20)/10**(snr_db/10))
    if fade_depth>0:
        t=np.arange(len(raw))/SR
        fade_db=-fade_depth*.5*(1-np.cos(2*np.pi*rate*t+phase))
        faded=raw*10**(fade_db/20)
    else:faded=raw.copy()
    mixed=faded+bg
    pk=float(np.max(np.abs(mixed)))
    if pk>.90:mixed*=.90/pk
    post=10*np.log10(max(power(band(faded)),1e-20)/max(power(bg),1e-20))
    return mixed.astype(np.float32),round(float(post),3)
def read_real_noise(path,start=180.,duration=30.):
    # This source contains real off-air transmissions; do NOT label it
    # noise-only. Its existing traffic acts as independent interference.
    with sf.SoundFile(path) as f:
        if f.channels!=1:raise ValueError("Expected mono W6IWI WAV")
        start=min(start,max(0,len(f)/f.samplerate-duration))
        f.seek(int(start*f.samplerate))
        audio=f.read(int(duration*f.samplerate),dtype="float32")
        sr=f.samplerate
    if len(audio)<sr:raise ValueError("W6IWI source too short")
    if sr!=SR:
        g=math.gcd(sr,SR)
        audio=resample_poly(audio,SR//g,sr//g).astype(np.float32)
    return band(audio).astype(np.float32)
