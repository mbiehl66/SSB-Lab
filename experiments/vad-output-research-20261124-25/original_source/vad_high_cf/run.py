import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import pathlib,sys,json,concurrent.futures as cf
import numpy as np, scipy.signal as sig
ROOT=pathlib.Path(__file__).resolve().parent; BASE=ROOT.parent/'vad_buffer_pilot'; PREV=ROOT.parent/'vad_furnace3';sys.path.insert(0,str(BASE));sys.path.insert(0,str(PREV))
import reproduce as r
import run as furnace
from broadband_chain import run_chain
FS=8000; ORDER=['multi','mask','spectral']; PROFILES=[(0,70,70),(0,0,70),(0,70,0),(0,50,70),(0,70,50),(0,50,50),(0,90,90),(0,0,90),(0,90,0),(0,70,90),(0,90,70)]
def work(task):
 s,snr=task; old=dict(np.load(PREV/'frames'/f'{s}_furnace3_{snr}.npz'));clean=np.load(BASE/f'clean_{s}.npy');meta=json.loads((BASE/f'clean_{s}.json').read_text());x=np.pad(clean,(7*FS,0));starts=np.array(meta['starts'])+7*FS;ends=np.array(meta['ends'])+7*FS;mask=np.zeros(len(x),bool)
 for a,b in zip(starts,ends):mask[a:b]=True
 a=np.load(PREV/'furnace3.npy');a=np.tile(np.r_[a,a[::-1]],3);rng=np.random.default_rng(int(s)+113);off=rng.integers(0,len(a)-len(x));noise=a[off:off+len(x)].copy();noise*=r.rms(x[mask])/r.rms(noise[mask])*10**(-snr/20);mix=x+noise
 comb,events=furnace.notch(mix,'furnace3'); t=old['t'];tt=np.rint(t*FS).astype(int);lab0=old['label']; lag=512; lab=np.interp(t-lag/FS,t,lab0.astype(float),left=0,right=0)>=.5;quiet=t>=8;on=np.zeros(len(t),bool)
 for a,b in zip(starts/FS,ends/FS):
  quiet &= ~((t>=a+lag/FS-.1)&(t<b+lag/FS+.5));first=t[(t>=a+lag/FS)&(t<b+lag/FS)&lab]
  if len(first):on|=(t>=first[0])&(t<first[0]+.2)
 for path,w in [('comb_cf',comb),('cf',mix)]:
  w16=sig.resample_poly(w,2,1)
  for p in PROFILES:
   name=path+'_'+'-'.join(map(str,p));target=ROOT/'frames'/f'{s}_{snr}_{name}.npz'
   if target.exists():continue
   v=dict(zip(ORDER,[a/100 for a in p]));y=run_chain(w16,16000,ORDER,{k:v[k]>0 for k in ORDER},v);y=np.pad(sig.resample_poly(y,1,2),(lag,0))[:len(w)];z=r.prob(y);power=np.array([np.mean(y[max(0,i-r.H):i]**2) for i in tt]);np.savez_compressed(target,p=z,power=power,lab=lab,quiet=quiet&~lab,onset=on&lab)
  print(s,snr,path,flush=True)
 return task
if __name__=='__main__':
 tasks=[(s,v) for v in [-5,-10,0] for s in r.SPEAKERS]
 with cf.ProcessPoolExecutor(max_workers=5,initializer=r.init) as ex:
  for z in ex.map(work,tasks): print('done',z,flush=True)
