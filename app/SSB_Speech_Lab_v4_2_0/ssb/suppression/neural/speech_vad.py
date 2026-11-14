"""Optional, causal WebRTC GMM voice activity detector for 48-kHz receiver AF.

Used only as a parallel control/diagnostic signal: NEVER delays or gates audio.
Samples have passed the application's common receiver bandpass.  Each 100-ms
packet is classified as five independent 20-ms, 8-kHz PCM frames.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import resample_poly

INPUT_FS = 48000
INPUT_SAMPLES = 4800
VAD_FS = 8000
VAD_FRAME = 160


def vad_available():
    try:
        import webrtcvad  # imported lazily to keep the whole app optional
        return True
    except (ImportError, OSError):
        return False


class MildWienerProbe:
    """Low-strength, causal 8-kHz spectral Wiener probe for SECOND VAD only.

    This analyzes the same receiver reference after modest preconditioning;
    it does not insert extra latency into the audible signal or claim to be
    the exact multi-frame Wiener implementation in the browser DSP chain.
    """
    def __init__(self):
        self.history=np.zeros(160,dtype=np.float64)
        self.noise=None
        self.smoothed=None

    def process(self, y):
        y=np.asarray(y,dtype=np.float64)
        if y.shape!=(800,): raise ValueError('Expected 800 8-kHz probe samples')
        output=np.empty_like(y)
        for offset in range(0,800,160):
            current=y[offset:offset+160]
            # Overlap-save: the latest 20 ms emerge from a past-only 40-ms frame.
            frame=np.concatenate((self.history,current))
            self.history=current.copy()
            spectrum=np.fft.rfft(frame)
            power=np.abs(spectrum)**2+1e-11
            if self.noise is None:
                self.noise=power.copy();self.smoothed=power.copy()
            else:
                self.smoothed=.85*self.smoothed+.15*power
                ratio=self.smoothed/np.maximum(self.noise,1e-11)
                speed=np.where(ratio<1,.035,np.where(ratio<1.6,.014,
                       np.where(ratio<2.5,.003,.0003)))
                self.noise=np.maximum(1e-11,self.noise+speed*(self.smoothed-self.noise))
            # 10% mix with conservative Wiener gain: preserve weak phonemes.
            wiener=np.maximum(.18,1-self.noise/np.maximum(self.smoothed,1e-11))
            gain=.90+.10*wiener
            output[offset:offset+160]=np.fft.irfft(spectrum*gain,n=320)[160:]
        return np.asarray(output,dtype=np.float32)


class WebRtcVoiceDetector:
    def __init__(self, aggressiveness=0, dual=False):
        if type(aggressiveness) is not int or aggressiveness not in (0, 1, 2, 3):
            raise ValueError('WebRTC VAD mode must be 0, 1, 2, or 3')
        try:
            import webrtcvad
        except (ImportError, OSError) as exc:
            raise RuntimeError('Install optional VAD: python -m pip install webrtcvad-wheels') from exc
        self.vad = webrtcvad.Vad(aggressiveness)
        self.dual=bool(dual)
        self.vad_refined=webrtcvad.Vad(aggressiveness) if self.dual else None
        self.probe=MildWienerProbe() if self.dual else None

    def process(self, samples):
        x = np.asarray(samples, dtype=np.float32)
        if x.shape != (INPUT_SAMPLES,) or not np.isfinite(x).all():
            raise ValueError('Expected 4,800 finite 48-kHz mono float samples')
        # Anti-alias before 48k -> 8k; do not hand WebRTC raw decimated IF/RFI.
        y = resample_poly(x, 1, 6)
        assert y.size == 800
        pcm = np.rint(np.clip(y, -1, 1) * 32767).astype('<i2')
        flags = [int(bool(self.vad.is_speech(pcm[i:i+VAD_FRAME].tobytes(), VAD_FS)))
                 for i in range(0, pcm.size, VAD_FRAME)]
        # Real WebRTC VAD returns binary results, not calibrated probabilities.
        result={'speech_fraction': sum(flags)/len(flags), 'voiced_frames':sum(flags),
                'total_frames':len(flags), 'frames': flags}
        if self.dual:
            refined=self.probe.process(y)
            refined_pcm=np.rint(np.clip(refined,-1,1)*32767).astype('<i2')
            refined_flags=[int(bool(self.vad_refined.is_speech(
                refined_pcm[i:i+VAD_FRAME].tobytes(),VAD_FS)))
                for i in range(0,refined_pcm.size,VAD_FRAME)]
            agreed=[int(a and b) for a,b in zip(flags,refined_flags)]
            result.update(refined_fraction=sum(refined_flags)/len(refined_flags),
                          refined_frames=refined_flags, agreement_fraction=sum(agreed)/len(agreed),
                          agreement_frames=agreed)
        return result
