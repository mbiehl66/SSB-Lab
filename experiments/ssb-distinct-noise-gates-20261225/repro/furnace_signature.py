"""Derive and test a spectral fingerprint from the provided furnace recording."""
import json,pathlib
import numpy as np
from scipy.ndimage import median_filter,uniform_filter1d
from scipy.signal.windows import blackman
P=pathlib.Path
N=4096; H=384; FS=48000; hz=FS/N
lo=int(np.ceil(800/hz)); hi=int(np.floor(2950/hz))
def vectors(x):
 frames=np.lib.stride_tricks.sliding_window_view(x,N)[::H]
 out=[]
 for part in np.array_split(frames, max(1,len(frames)//64)):
  mag=np.abs(np.fft.rfft(part*blackman(N),axis=1))[:,:N//2]
  out.append(20*np.log10(np.maximum(mag,1e-12)))
 d=np.concatenate(out)
 # local baseline uses samples every ~12 Hz across +/-90 Hz
 base=median_filter(d,size=(1,17),mode='nearest')
 w=d-base
 return uniform_filter1d(w,size=64,axis=0,mode='nearest')[:,lo:hi+1]
def norm(x):
 x=x-x.mean(axis=-1,keepdims=True)
 return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
files=sorted(P('expanded').glob('*.mp4.f32'))+[P('expanded/gaussian.f32')]
vs={p.name:vectors(np.fromfile(p,dtype='<f4')) for p in files}
name=next(k for k in vs if k.startswith('13-'))
ref=norm(vs[name][100:650].mean(axis=0))
P('expanded/experiment/furnace_template.json').write_text(json.dumps([round(float(x),7) for x in ref]))
for k,v in vs.items():
 sc=norm(v)@ref
 if k==name:sc=sc[800:]
 print(k,'score p05/50/95',np.round(np.percentile(sc,[5,50,95]),3),'max',round(float(sc.max()),3))
