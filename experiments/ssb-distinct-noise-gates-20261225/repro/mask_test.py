import json,pathlib as p
import numpy as np
from scipy.ndimage import median_filter,uniform_filter1d
from scipy.signal.windows import blackman
N=4096;hz=48000/N;lo=int(np.ceil(800/hz));hi=int(np.floor(2950/hz));freq=np.arange(lo,hi+1)*hz
ref=np.array(json.loads(p.Path('expanded/experiment/furnace_template.json').read_text()))
def norm(x):
 x=x-x.mean(axis=-1,keepdims=True);return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
def v(path):
 x=np.fromfile(path,dtype='<f4');frames=np.lib.stride_tricks.sliding_window_view(x,N)[::1536]
 d=20*np.log10(np.maximum(abs(np.fft.rfft(frames*blackman(N),axis=1))[:,:N//2],1e-12))
 return uniform_filter1d((d-median_filter(d,size=(1,17),mode='nearest'))[:,lo:hi+1],size=16,axis=0)
def score(a,mask):
 return np.sum(norm(a[:,mask])*norm(ref[mask]),axis=1)
files=list(p.Path('expanded/gate-mixtures').glob('*.f32'))+[p.Path('expanded')/n for n in ['12-Solar-noise-1a.mp4.f32','13-Furnace-Noise-1.mp4.f32','15-Solar-noise-2a.mp4.f32','gaussian.f32']]
res={}
for file in files:
 a=v(file);key=file.stem.split('_')[1] if '_' in file.stem else file.stem[:2]
 # omit lead and trailing edges for mixture
 if '_' in file.stem:a=a[100:-20]
 for width in [0,8,12,16,20]:
  if width==0: z=score(a,np.ones(len(freq),dtype=bool))
  else:
   phases=np.arange(0,60,1)
   # estimate solar phase globally over the local window
   phase=np.angle(np.sum(np.maximum(a,0)*np.exp(2j*np.pi*freq/60),axis=1))*60/(2*np.pi)%60
   phase=np.round(phase).astype(int)%60
   z=np.zeros(len(a))
   for ph in range(60):
    ix=phase==ph;mask=abs((freq-ph+30)%60-30)>width
    if ix.any():z[ix]=score(a[ix],mask)
  res.setdefault((key,width),[]).extend(z.tolist())
for key in sorted(set(k[0] for k in res)):
 print(key,[(w, np.round(np.percentile(res[key,w],[5,50,95]),2).tolist()) for w in [0,8,12,16,20]])
