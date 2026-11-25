"""Independent, sample-indexed 8 kHz CF/DPDF evidence for the QSO output gate.

The 48 kHz input packet contains reference then audible AF (4800 samples each).
Never changes the listening engine. No model downloads. All state is per session.
"""
from collections import deque
from pathlib import Path
import os
import numpy as np
from scipy import signal as sg

PACKET = 4800
HOP = 160
MODEL = 'dpdfnet2_8khz'
# Measured native DPDFNet-2 8k waveform delay; don't substitute a different model.
DF_DELAY = 320

class Decimator:
    def __init__(self):
        self.b = sg.firwin(253, 3600, fs=48000, window=('kaiser',8))
        self.z = np.zeros(252)
        self.skip = 21  # group delay exactly 126 input samples = 21 output samples
    def process(self, x):
        y,self.z=sg.lfilter(self.b,[1.],x,zi=self.z)
        y=y[::6]; k=min(self.skip,len(y)); self.skip-=k
        return y[k:].astype(np.float32)

class CFStage:
    def __init__(self, mask, strength=.7):
        self.mask=mask;self.strength=strength;self.noise=None;self.sm=None;self.gain=np.ones(257)
    def process(self,s):
        p=abs(s)**2+1e-11
        if self.noise is None:self.noise=p.copy();self.sm=p.copy()
        else:
            self.sm=.85*self.sm+.15*p;r=self.sm/np.maximum(self.noise,1e-11)
            a=np.where(r<1,.035,np.where(r<1.6,.014,np.where(r<2.5,.003,.0003)))
            self.noise=np.maximum(1e-11,self.noise+a*(self.sm-self.noise))
        i=self.strength;floor=10**(-(25 if self.mask else 30)*i/20)
        if self.mask:
            e=np.convolve(np.pad(p,(2,2),mode='edge'),np.ones(5)/5,mode='valid')
            d=10*np.log10(np.maximum(e,1e-11)/self.noise);q=1/(1+np.exp(-np.clip((d-2)/2.2,-30,30)))
            v=1-i*(1-np.maximum(floor,q));self.gain=.55*self.gain+.45*v
        else:
            v=np.maximum(floor,np.sqrt(np.maximum(0,1-5*i**1.5*self.noise/np.maximum(self.sm,1e-11))))
            self.gain=.75*self.gain+.25*v
        return s*self.gain

class CFProbe:
    """64 ms Hann STFT, 16 ms hop; mask .7 then spectral .7; 8 kHz bins.

    Centered zero-pad start, streaming overlap-add, emits only committed samples.
    Same time/bin geometry as the offline 16 kHz/1024-point probe; resampling differs.
    """
    def __init__(self):
        self.win=sg.windows.hann(512,sym=False);self.scale=self.win.sum();self.buf=np.zeros(256)
        self.ola=np.zeros(512);self.norm=np.zeros(512);self.skip=256
        self.mask=CFStage(True);self.spectral=CFStage(False)
    def process(self,x):
        self.buf=np.concatenate((self.buf,x));out=[]
        while len(self.buf)>=512:
            z=np.fft.rfft(self.buf[:512]*self.win)/self.scale
            z=self.spectral.process(self.mask.process(z))
            self.ola+=np.fft.irfft(z,n=512)*self.scale*self.win;self.norm+=self.win**2
            y=self.ola[:128]/np.maximum(self.norm[:128],1e-12);out.append(y.copy())
            self.ola[:-128]=self.ola[128:];self.ola[-128:]=0
            self.norm[:-128]=self.norm[128:];self.norm[-128:]=0;self.buf=self.buf[128:]
        y=np.concatenate(out) if out else np.zeros(0);k=min(self.skip,len(y));self.skip-=k
        return y[k:].astype(np.float32)

class Power:
    """K-weighting at 8 kHz obtained by bilinear remapping 48 kHz stages.

    Not a standards-compliant LUFS meter. All three analysis powers share this scale.
    """
    def __init__(self):
        self.stages=[]
        for b,a in [([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,.73248077421585]),([1,-2,1],[1,-1.99004745483398,.99007225036621])]:
            z,p,k=sg.tf2zpk(b,a);za=96000*(z-1)/(z+1);pa=96000*(p-1)/(p+1)
            ka=k*np.real(np.prod(96000-pa)/np.prod(96000-za));b8,a8=sg.zpk2tf(*sg.bilinear_zpk(za,pa,ka,fs=8000))
            self.stages.append([b8,a8,np.zeros(max(len(b8),len(a8))-1)])
    def measure(self,x):
        for s in self.stages:x,s[2]=sg.lfilter(s[0],s[1],x,zi=s[2])
        return float(np.mean(x*x))

class QsoAnalysis:
    def __init__(self, vad_path=None, dpdf_path=None):
        import torch
        from .vad_model import CausalCNNGRU
        from dpdfnet import StreamEnhancer
        from dpdfnet.models import resolve_model
        models=Path(__file__).resolve().parent/'models'
        vad_path=Path(vad_path or models/'vad_v7_cnn_gru.pt')
        explicit=dpdf_path or os.environ.get('SSB_LAB_QSO_DPDF_MODEL')
        if not explicit and (models/'dpdfnet2_8khz.onnx').is_file():explicit=models/'dpdfnet2_8khz.onnx'
        resolved=resolve_model(model=MODEL,onnx_path=explicit,auto_download=False)
        self.df=StreamEnhancer(model=MODEL,onnx_path=str(resolved.onnx_path));self.df_skip=DF_DELAY
        if self.df._model_sr!=8000 or self.df._win_len!=160:raise ValueError('QSO analysis requires the DPDFNet-2 8 kHz 20 ms model')
        self.torch=torch;self.net=CausalCNNGRU();o=torch.load(vad_path,map_location='cpu',weights_only=False)
        self.net.load_state_dict(o.get('state_dict',o.get('model',o.get('model_state_dict',o))) if isinstance(o,dict) else o);self.net.eval()
        torch.set_num_threads(min(2,torch.get_num_threads()))
        self.rawrate=Decimator();self.audrate=Decimator();self.cf=CFProbe()
        self.fifo=[np.zeros(0,dtype=np.float32) for _ in range(4)];self.seq=0
        self.k=[Power() for _ in range(3)];self.history=[np.zeros(96,dtype=np.float32) for _ in range(2)]
        self.feats=[deque(maxlen=128),deque(maxlen=128)];self.window=np.hanning(256)
    def process(self,audio):
        x=np.asarray(audio,dtype=np.float32)
        if x.shape!=(2*PACKET,) or not np.isfinite(x).all():raise ValueError('Expected reference and audible 100 ms packets')
        raw=self.rawrate.process(x[:PACKET]);aud=self.audrate.process(x[PACKET:]);cf=self.cf.process(raw)
        df=self.df.process(raw,sample_rate=8000);k=min(self.df_skip,len(df));self.df_skip-=k;df=df[k:]
        self.fifo=[np.concatenate((a,b)) for a,b in zip(self.fifo,(raw,aud,cf,df))]
        frames=[]
        while min(map(len,self.fifo))>=HOP:
            r,a,c,d=[v[:HOP] for v in self.fifo];self.fifo=[v[HOP:] for v in self.fifo]
            for j,y in enumerate((c,d)):
                w=np.concatenate((self.history[j],y));self.history[j]=w[-96:].copy()
                self.feats[j].append(np.log1p(35*abs(np.fft.rfft(w*self.window))/256).astype(np.float32))
            with self.torch.inference_mode():
                f=np.stack([np.stack(tuple(v),axis=1) for v in self.feats]);pr=self.torch.sigmoid(self.net(self.torch.from_numpy(f))[:,-1]).numpy()
            frames.append(dict(sequence=self.seq,rawPower=self.k[0].measure(r),audiblePower=self.k[1].measure(a),dpdfPower=self.k[2].measure(d),cfVad=float(pr[0]),dpdfVad=float(pr[1])));self.seq+=1
        if max(map(len,self.fifo))>1600:raise RuntimeError('QSO evidence alignment exceeded bound')
        return {'frames':frames}
