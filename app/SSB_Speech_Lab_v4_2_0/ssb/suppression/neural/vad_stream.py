"""Optional strictly causal v7 CNN-GRU VAD; no downloads or training at runtime."""
from collections import deque
from pathlib import Path
import numpy as np

MODEL_PATH=Path(__file__).resolve().parent/'models'/'vad_v7_cnn_gru.pt'

class SpeechState:
    def __init__(self, attack_ms=40., hold_ms=120., release_ms=300., threshold=.5):
        self.attack_ms=float(attack_ms);self.hold_ms=float(hold_ms)
        self.release_ms=float(release_ms);self.threshold=float(threshold)
        self.value=0.;self.hold_left=0.
    def update(self,p,dt_ms=20.):
        p=float(np.clip(p,0,1));dt_ms=float(dt_ms)
        if p>=self.threshold:self.hold_left=self.hold_ms
        else:self.hold_left=max(0.,self.hold_left-dt_ms)
        target=p if self.hold_left<=0 else max(p,self.value)
        tau=self.attack_ms if target>self.value else self.release_ms
        a=1-np.exp(-dt_ms/max(1.,tau))
        self.value=float(np.clip(self.value+a*(target-self.value),0,1))
        return self.value

class VADStream:
    """48 kHz mono in, 8 kHz 32-ms past-only windows at 20-ms intervals.

    Replays up to 128 previous frames per inference; this truncates GRU memory
    to 2.56 s but preserves strict causality. Output is diagnostic only.
    """
    def __init__(self, model_path=MODEL_PATH, safe_weights=False):
        import torch
        from scipy.signal import resample_poly
        from .vad_model import CausalCNNGRU
        self.torch=torch;self.resample_poly=resample_poly
        self.model=CausalCNNGRU()
        obj=torch.load(model_path,map_location='cpu',weights_only=safe_weights)
        weights=obj.get('state_dict',obj.get('model',obj.get('model_state_dict',obj))) if isinstance(obj,dict) else obj
        self.model.load_state_dict(weights)
        self.model.eval();torch.set_num_threads(min(torch.get_num_threads(),2))
        self.samples=np.empty(0,dtype=np.float32)
        self.frame_start=0;self.feats=deque(maxlen=128)
        self.window=np.hanning(256).astype(np.float32)
        self.state=SpeechState();self.last_probability=0.;self.last_state=0.
    def feature(self, mag):
        return np.log1p(35*mag).astype(np.float32)
    def on_probability(self, probability):
        pass
    def process(self, audio_48k):
        x=np.asarray(audio_48k,dtype=np.float32)
        if x.ndim!=1 or not np.isfinite(x).all():raise ValueError('Invalid VAD audio')
        # Packets must be multiples of 3 input samples; resampling is block-
        # aligned and no future samples are read. Boundary artifacts possible.
        if len(x)%3:raise ValueError('48 kHz packet must be divisible by 3')
        y=self.resample_poly(x,1,6).astype(np.float32)
        self.samples=np.concatenate((self.samples,y))
        count=0
        while self.frame_start+256<=len(self.samples):
            w=self.samples[self.frame_start:self.frame_start+256]
            feat=self.feature(np.abs(np.fft.rfft(w*self.window))/256)
            self.feats.append(feat);self.frame_start+=160;count+=1
            with self.torch.inference_mode():
                batch=self.torch.from_numpy(np.stack(tuple(self.feats),axis=1)[None,:,:])
                logit=self.model(batch)[0,-1]
                self.last_probability=float(self.torch.sigmoid(logit).item())
            self.on_probability(self.last_probability)
            self.last_state=self.state.update(self.last_probability)
        if self.frame_start:
            self.samples=self.samples[self.frame_start:]
            self.frame_start=0
        return {'probability':self.last_probability,'speech_state':self.last_state,'new_frames':count}

# Optional local research checkpoint supplied in the updater, never downloaded
# or activated by the server. Its mandatory normalization matches training.
V12_PATH = MODEL_PATH.parent / 'vad_v12_norm.pt'
class GateVADStream(VADStream):
    def __init__(self, threshold=.83, hold_ms=1000):
        if not V12_PATH.is_file():
            raise RuntimeError('Normalized v12 checkpoint missing; install the v12 model with Speech Lab Updater')
        super().__init__(V12_PATH, safe_weights=True)
        self.threshold = float(np.clip(threshold, .01, .99))
        self.hold_ms = float(np.clip(hold_ms, 0, 2000))
        self.remaining = 0.
        self.power = None
        self.hann_power = float(np.mean(self.window**2))
        self.alpha = 1.-np.exp(-.02/.4)
    def feature(self, mag):
        p = float((2*np.sum(mag**2)-mag[0]**2-mag[-1]**2)/self.hann_power)
        self.power = p if self.power is None else self.power+self.alpha*(p-self.power)
        gain = np.clip(10**(-26/20)/np.sqrt(max(self.power,1e-12)),10**(-12/20),10**(12/20))
        return np.log1p(35*mag*gain).astype(np.float32)
    def on_probability(self, probability):
        self.remaining = self.hold_ms if probability >= self.threshold else max(0., self.remaining-20.)
    def process(self, audio_48k):
        result=super().process(audio_48k)
        return {**result,'protected': bool(self.remaining > 0 or self.last_probability>=self.threshold),
                'remaining_ms':self.remaining}
