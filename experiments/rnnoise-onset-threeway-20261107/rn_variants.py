"""Controlled RNNoise-onset interventions.

This module does not change RNNoise's neural weights or pretend to expose a native
attack parameter. It modifies *the measured RNNoise output transfer*, only
around onsets selected by a causal noisy-audio+RNNoise-VAD detector:

- ``stock``: exact standard RNNoise output.
- ``fast-rise``: 20 ms future-gain anticipation with 20 ms extra lookahead.
- ``onset-floor``: lower bound on magnitude transfer for 50 ms around onset.

Corrections are frequency-local, no full-time dry/wet blend. Gains estimated
from STFT(input), STFT(RNNoise output) are an approximation to native gains,
not a read-out of RNNoise's hidden band-gain predictions. The onset correction
adds back selected input-spectrum components; it cannot reconstruct speech that
is fundamentally indistinguishable from noise. Do NOT claim this is a modified
RNNoise C-network architecture.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from scipy.signal import stft, istft, resample_poly
import numpy as np

FS=8000
HOP=80 # 10 ms
NFFT=320 # 40 ms analysis window, 20 ms centered analysis lookaround
EPS=1e-8

@dataclass(frozen=True)
class Parameters:
    # Fixed a priori: no tuning to the same speakers used in comparison.
    vad_on: float = 0.65
    vad_off: float = 0.40
    minimum_rise_db: float = 1.5
    energy_margin_db: float = 3.5
    refractory_frames: int = 25
    # Approximate gain-lookahead intervention; costs 20 ms extra.
    lookahead_frames: int = 2
    future_gain_retention: float = 0.94
    # Causal trigger + short release; 50 ms total protective window.
    onset_floor: float = 0.32
    floor_frames: int = 5
    floor_low_hz: int = 400
    floor_high_hz: int = 3100


def _frame_rms_db(x):
    x=np.asarray(x,dtype=np.float64).reshape(-1)
    if x.size==0:return np.empty(0)
    rem=(-x.size)%HOP
    if rem:x=np.pad(x,(0,rem))
    rms=np.sqrt(np.mean(x.reshape(-1,HOP)**2,axis=1))
    return 20*np.log10(np.maximum(rms,1.e-7))


def get_onsets(x, vad_probs, params=Parameters()):
    """Conservative, strictly past-dependent detector on 10-ms frames.

    A rising RNNoise VAD transition plus energy increase above *past* noise
    reference is required. No clean signal/onset oracle is used. Returns frame
    indices; noise-only false positives must be separately evaluated.
    """
    energy=_frame_rms_db(x)
    vad=np.asarray(vad_probs,dtype=np.float32).reshape(-1)
    n=min(len(energy),len(vad))
    hits=[]
    last=-params.refractory_frames-1
    for t in range(20,n):
        # Previous 2.0 to 0.03 s, excluding the current signal transition.
        history=energy[max(0,t-200):t-3]
        if len(history)<17:continue
        floor=float(np.percentile(history,20))
        recent=float(np.median(energy[max(t-3,0):t]))
        current=float(energy[t])
        vad_rise=(vad[t]>=params.vad_on and np.nanmin(vad[max(0,t-8):t])<=params.vad_off)
        if (vad_rise and current-floor >= params.energy_margin_db
            and current-recent >= params.minimum_rise_db
            and t-last>params.refractory_frames):
            hits.append(t)
            last=t
    return hits


def post_correction(x, stock, onsets, mode, p=Parameters()):
    """Localized spectral correction, preserving stock EXACTLY elsewhere.

    This offline STFT uses a 40 ms Hann analysis window. The 20 ms 'fast-rise'
    gain lookahead plus analysis buffering is NOT suitable for contest mode.
    The stock condition is always the unmodified native output.
    """
    x=np.asarray(x,dtype=np.float32)
    stock=np.asarray(stock,dtype=np.float32)
    if x.shape!=stock.shape or x.ndim!=1:raise ValueError('Input and stock must match 1-D length')
    if not np.isfinite(x).all() or not np.isfinite(stock).all():raise ValueError('Non-finite audio')
    if mode=='stock':return stock.copy(), {'modified_frames':0, 'modified_bins':0}
    if mode not in ('fast-rise','onset-floor'):raise ValueError(mode)
    if len(onsets)==0:return stock.copy(), {'modified_frames':0,'modified_bins':0}
    f,t,X=stft(x,FS,nperseg=NFFT,noverlap=NFFT-HOP,boundary='zeros',padded=True)
    _,_,Y=stft(stock,FS,nperseg=NFFT,noverlap=NFFT-HOP,boundary='zeros',padded=True)
    # Avoid division by zero where the input band has negligible energy.
    absx=np.abs(X)
    nearzero=np.maximum(1.e-5*np.max(absx),EPS)
    gain=np.clip(np.abs(Y)/(absx+nearzero),0,1)
    adjusted=gain.copy()
    valid=(f>=p.floor_low_hz)&(f<=p.floor_high_hz)
    n=len(t)
    for onset in onsets:
        if not 0<=onset<n:continue
        if mode=='fast-rise':
            # Anticipate impending gain recovery by up to 20 ms, but only
            # locally during a high-confidence detected voice transition.
            for ti in range(max(0,onset-p.lookahead_frames),min(n,onset+p.floor_frames)):
                future=min(ti+p.lookahead_frames,n-1)
                adjusted[valid,ti]=np.maximum(adjusted[valid,ti],
                    p.future_gain_retention*gain[valid,future])
        else:
            # Temporal magnitude transfer floor; 32% max for first 30 ms,
            # then tapered to minimize hiss leakage and modulation artifacts.
            for j in range(p.floor_frames):
                ti=onset+j
                if ti>=n:break
                tap=1.0 if j<=2 else float(np.exp(-(j-2)/2.))
                adjusted[valid,ti]=np.maximum(adjusted[valid,ti], p.onset_floor*tap)
    delta=np.maximum(0,adjusted-gain)
    active=delta>1e-6
    if not np.any(active):return stock.copy(),{'modified_frames':0,'modified_bins':0}
    # Reintroduce only a *limited onset-specific complex spectral component*.
    # It is not continuous mixing in the dry audio and is not a native gain edit.
    _,correction=istft(X*delta,FS,nperseg=NFFT,noverlap=NFFT-HOP,input_onesided=True,boundary=True)
    correction=np.pad(correction,(0,max(0,len(x)-len(correction))))[:len(x)]
    result=stock+correction.astype(np.float32)
    result=np.clip(result,-1,1)
    return result,{'modified_frames':int(np.any(active,axis=0).sum()),
                   'modified_bins':int(active.sum()),
                   'max_correction':float(np.max(np.abs(correction))),
                   'clip_fraction':float(np.mean(np.abs(stock+correction)>1))}


def rnnoise_stock_and_vad(x):
    """Use the authentic bundled Xiph RNNoise native C model.

    Operates at native 48 kHz in 480-sample frames; compensates a verified
    20 ms acoustic pipeline offset. RNNoise VAD describes the incoming frame.
    No Python audiolab dependency or surrogate network is involved.
    """
    from native_core import native_stock
    return native_stock(x)


def process_three(x, p=Parameters()):
    stock,vad=rnnoise_stock_and_vad(x)
    onsets=get_onsets(x,vad,p)
    fast,fastdiag=post_correction(x,stock,onsets,'fast-rise',p)
    floor,floordiag=post_correction(x,stock,onsets,'onset-floor',p)
    return {'rn-stock':stock,'rn-fast-rise':fast,'rn-onset-floor':floor}, {
        'onsets_frames':onsets,'vad_avg':float(np.mean(vad)),
        'fast':fastdiag,'floor':floordiag,'parameters':asdict(p)}