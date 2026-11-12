"""IC-7300 receive-only 12 kHz *real* IF auto-detection and AF conversion.

The IC-7300's ACC/USB Output Select permits AF or 12 kHz IF. Process
at 48 kHz BEFORE decimation: a premature conversion to 16 kHz aliases IF.
This module never operates on transmit audio or writes radio settings.
"""
from __future__ import annotations
from pathlib import Path
from scipy import signal
import numpy as np
import soundfile as sf

FS_IN = 48000
FS_OUT = 16000
IF_CENTER = 12000


def identify_wav(path: str | Path) -> dict:
    """Detect 12 kHz IF by relative spectral occupancy, never file name.

    Low-level silence is indeterminate. Return AF as a safe default, along
    with the confidence and an explicit uncertain flag.
    """
    with sf.SoundFile(str(path)) as f:
        if f.samplerate != FS_IN:
            raise ValueError('IF auto-detector requires a 48 kHz recording')
        x = f.read(frames=min(72000, len(f)), dtype='float32', always_2d=True)[:, 0]
    if x.size < 1024:
        return {'mode':'af','confidence_db':0.,'uncertain':True}
    freqs, psd = signal.welch(x, fs=FS_IN, nperseg=4096, noverlap=2048, average='median')
    af = float(np.sum(psd[(freqs >= 100) & (freqs < 4000)]))
    ifb = float(np.sum(psd[(freqs >= 8500) & (freqs <= 15500)]))
    ratio = 10*np.log10(max(ifb, 1e-16)/max(af, 1e-16))
    loud = max(ifb,af) > 1e-11
    mode = 'if' if loud and ratio > 13.0 else 'af'
    return {'mode':mode, 'confidence_db':round(float(ratio),1),
            'uncertain':bool(not loud or -13 < ratio < 13)}


def demodulate_if_48k_to_16k(source: str | Path, destination: str | Path, carrier_hz: float = 12000.0) -> None:
    """Causal, 12-kHz, real-IF coherent mixing and anti-alias decimation.

    Baseband bandwidth 165-3400 Hz. Independent 48k -> 16k output.
    Sos filter state survives chunk boundaries; no long-file memory growth.
    """
    # Sixth-order LP and fourth-order HP mimic the live AudioWorklet.
    lp = signal.butter(6, 3400, fs=FS_IN, btype='lowpass', output='sos')
    hp = signal.butter(4, 165, fs=FS_IN, btype='highpass', output='sos')
    lp_z = signal.sosfilt_zi(lp)*0
    hp_z = signal.sosfilt_zi(hp)*0
    absolute = 0
    carrier=float(carrier_hz)
    inc=2.0*np.pi*carrier/FS_IN
    phase=0.0
    with sf.SoundFile(str(source)) as reader:
        if reader.samplerate != FS_IN:
            raise ValueError('Input must be 48 kHz before IF demodulation')
        with sf.SoundFile(str(destination),mode='w',samplerate=FS_OUT,
                          channels=1,subtype='PCM_24') as writer:
            while True:
                block=reader.read(48000,dtype='float64',always_2d=True)
                if len(block)==0: break
                # Numerically controlled oscillator at the radio's IF carrier.
                n=np.arange(len(block),dtype=np.float64)
                osc=2.0*np.cos(phase+inc*n)
                phase=(phase+inc*len(block))%(2.0*np.pi)
                mixed=block[:,0]*osc
                bb,lp_z=signal.sosfilt(lp,mixed,zi=lp_z)
                bb,hp_z=signal.sosfilt(hp,bb,zi=hp_z)
                indices=np.flatnonzero((absolute+np.arange(len(bb)))%3 == 0)
                writer.write(bb[indices])
                absolute+=len(block)
