"""Matched-noise SSB SNR study helper.

Keep the same underlying noise realization across SNRs and processors;
normalize once per scored interval, not separately for every SNR.
No suppression or ASR is performed here.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.signal import butter, sosfilt

@dataclass(frozen=True)
class Mixture:
    target_snr_db: float
    realized_snr_db: float
    mixture: np.ndarray
    clean: np.ndarray
    scaled_noise: np.ndarray

def rms(x):
    x=np.asarray(x,dtype=np.float64)
    return float(np.sqrt(np.mean(x*x)))

def make_shared_noise(clean, noise_source, *, rate=8000, f_low=300, f_high=3100):
    """Return speech/noise after one identical causal SSB filter application.

    `noise_source` should be fixed for each speaker/noise-family/seed and reused
    at all SNRs; a recorded noise source may be tiled or chosen at a frozen offset.
    """
    clean=np.asarray(clean,dtype=np.float32)
    noise=np.asarray(noise_source,dtype=np.float32)
    if len(clean)!=len(noise):raise ValueError('Require matched clean/noise lengths')
    if not 0<f_low<f_high<rate/2:raise ValueError('Invalid passband')
    sos=butter(5,[f_low,f_high],fs=rate,btype='bandpass',output='sos')
    return sosfilt(sos,clean).astype(np.float32),sosfilt(sos,noise).astype(np.float32)

def snr_family(clean, noise, levels=(-10,-7.5,-5,-2.5,0,2.5,5,10), scored_slice=None):
    """Scale one *identical* filtered noise realization, measured on scored window."""
    x=np.asarray(clean,dtype=np.float32)
    n=np.asarray(noise,dtype=np.float32)
    if x.shape!=n.shape or x.ndim!=1:raise ValueError('Require equal-length mono signals')
    if scored_slice is None:scored_slice=slice(None)
    rx=rms(x[scored_slice]);rn=rms(n[scored_slice])
    if rx<=0 or rn<=0:raise ValueError('Silent speech/noise interval')
    for snr in levels:
        scaled=(n*(rx/rn)*10**(-float(snr)/20)).astype(np.float32)
        actual=20*np.log10(rms(x[scored_slice])/rms(scaled[scored_slice]))
        yield Mixture(float(snr),float(actual),(x+scaled).astype(np.float32),x,scaled)