import os
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,tarfile,io,json
import numpy as np, scipy.signal as sg, soundfile as sf, pandas as pd
from numba import njit
import torch
from inventory import bp,FS,R
sys.path.insert(0,str(R/'model'))
from vad_model import CausalCNNGRU
from broadband_chain import run_chain
H=160;W=256
P=[(0,0),(60,0),(80,0),(0,60),(0,80),(60,60),(60,70),(60,80),(70,60),(70,70),(70,80),(80,60),(80,70),(80,80)]
def rms(x):return np.sqrt(np.mean(x*x))
@njit(cache=True)
def stage(S,I,mask):
 T,B=S.shape;O=np.empty_like(S);n=np.zeros(B);sm=np.zeros(B);g=np.ones(B);p=np.empty(B);floor=10**(-(25 if mask else 30)*I/20);over=5*I**1.5
 for t in range(T):
  for b in range(B):
   z=S[t,b];p[b]=z.real*z.real+z.imag*z.imag+1e-11
   if t==0:n[b]=p[b];sm[b]=p[b]
   else:
    sm[b]=.85*sm[b]+.15*p[b];r=sm[b]/max(n[b],1e-11);a=.035 if r<1 else (.014 if r<1.6 else (.003 if r<2.5 else .0003));n[b]=max(1e-11,n[b]+a*(sm[b]-n[b]))
  for b in range(B):
   if mask:
    e=0.
    for k in range(-2,3):e+=p[min(B-1,max(0,b+k))]
    d=10*np.log10(max(e/5,1e-11)/max(n[b],1e-11));q=1/(1+np.exp(-min(30,max(-30,(d-2)/2.2))));v=1-I*(1-max(floor,q));g[b]=.55*g[b]+.45*v
   else:
    v=max(floor,np.sqrt(max(0.,1-over*n[b]/max(sm[b],1e-11))));g[b]=.75*g[b]+.25*v
   O[t,b]=S[t,b]*g[b]
 return O
def paths(x):
 w=sg.resample_poly(x,2,1);_,_,z=sg.stft(w,fs=16000,window='hann',nperseg=1024,noverlap=768);S=z.T.astype(np.complex128).copy();ms={0:S};out=[]
 for m,s in P:
  if m==s==0:out.append(x);continue
  if m not in ms:ms[m]=stage(S,m/100,True)
  Z=stage(ms[m],s/100,False) if s else ms[m];_,y=sg.istft(Z.T,fs=16000,window='hann',nperseg=1024,noverlap=768);out.append(sg.resample_poly(y[:len(w)].astype('float32'),1,2)[:len(x)])
 return np.stack(out)
def feat(x):
 f=np.lib.stride_tricks.sliding_window_view(x,W,axis=-1)[:,::H,:];return np.log1p(35*np.abs(np.fft.rfft(f*np.hanning(W),axis=-1))/W).astype('float32')
def init():
 global net
 torch.set_num_threads(1);net=CausalCNNGRU();o=torch.load(R/'model/vad_v7_cnn_gru.pt',map_location='cpu',weights_only=False);net.load_state_dict(o.get('state_dict',o.get('model',o.get('model_state_dict',o))));net.eval()
def prob(x):
 f=feat(x)
 with torch.inference_mode():return torch.sigmoid(net(torch.from_numpy(f.transpose(0,2,1).copy()))).numpy()
def task(args):
 i,s,v,x=args;path=R/'frames'/f'{i:02}_{s}_{v}.npz'
 if path.exists():return
 n=np.load(R/'noise'/f'{i:02}.npy');clean=np.r_[np.zeros(6*FS),x,np.zeros(3*FS)].astype('float32');L=len(clean);rng=np.random.default_rng(int(s)+324);a=n if len(n)>=L else np.tile(np.r_[n,n[::-1]],int(np.ceil(L/max(1,len(n))))+1);start=int(rng.integers(0,len(a)-L+1));noise=a[start:start+L].copy();noise*=rms(x)/max(rms(noise[6*FS:6*FS+len(x)]),1e-10)*10**(-v/20);ys=paths(clean+noise);p=prob(ys);f=np.lib.stride_tricks.sliding_window_view(clean,W)[::H];level=np.sqrt(np.mean(f*f,axis=1));lab=level>=max(.001,level.max()*10**(-35/20));t=(np.arange(len(lab))*H+W)/FS;quiet=((t>=3)&(t<5.9))|(t>=6+len(x)/FS+.5);on=lab&(t>=t[lab][0])&(t<t[lab][0]+.2);power=np.mean(np.lib.stride_tricks.sliding_window_view(ys,H,axis=-1)[:,W-H::H,:]**2,axis=-1)[:,:len(lab)];np.savez_compressed(path,p=p,lab=lab,quiet=quiet,onset=on,power=power,t=t,offset=start/FS,looped=len(n)<L)
if __name__=='__main__':
 (R/'frames').mkdir(exist_ok=True);(R/'speech').mkdir(exist_ok=True);clips={};exclude={'61','121','237','260','2830','6930'}
 if not (R/'speech_sources.json').exists():
  with tarfile.open(R.parent/'test-clean.tar.gz','r|gz') as tar:
   for m in tar:
    if not m.name.endswith('.flac'):continue
    s=Path(m.name).name.split('-')[0]
    if s in exclude or s in clips:continue
    x,fs=sf.read(io.BytesIO(tar.extractfile(m).read()),dtype='float32')
    if 4<=len(x)/fs<=6:
     x=bp(sg.resample_poly(x,1,2));clips[s]=m.name;np.save(R/'speech'/f'{s}.npy',x/rms(x)*.05)
    if len(clips)>=3:break
  (R/'speech_sources.json').write_text(json.dumps(clips,indent=2))
 clips={f.stem:np.load(f) for f in (R/'speech').glob('*.npy')};print('speakers',list(clips),flush=True)
 init();x=np.load(R/'noise'/'00.npy')[:80000];ys=paths(x)
 if not (R/'checks.json').exists():
  checks={}
  for j,(m,s) in enumerate(P):
   if m==s==0:continue
   st={'multi':0.,'mask':m/100,'spectral':s/100};ref=sg.resample_poly(run_chain(sg.resample_poly(x,2,1),16000,['multi','mask','spectral'],{k:v>0 for k,v in st.items()},st),1,2)[:len(x)];checks[f'{m}/{s}']=float(np.max(abs(ys[j]-ref)))
  f=feat(ys[:1])[0];p=prob(ys[:1])[0];ww=np.lib.stride_tricks.sliding_window_view(f,128,axis=0);q=[]
  with torch.inference_mode():
   for i in range(0,len(ww),64):q.extend(torch.sigmoid(net(torch.from_numpy(ww[i:i+64].copy()))[:,-1]).numpy())
  checks['full_vs_128_max']=float(np.max(abs(p[127:]-q)));checks['full_vs_128_mean']=float(np.mean(abs(p[127:]-q)));(R/'checks.json').write_text(json.dumps(checks,indent=2));print(checks,flush=True)
 import concurrent.futures as cf
 lo,hi=map(int,sys.argv[1:3]);tasks=[(i,s,v,x) for i in range(lo,hi) for s,x in clips.items() for v in [-10,-5,0]]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=init) as ex:
  for i,_ in enumerate(ex.map(task,tasks),1):
   if i%9==0:print('done',i,'/',len(tasks),flush=True)
