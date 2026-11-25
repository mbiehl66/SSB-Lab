import os,sys,pathlib
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
ROOT=pathlib.Path(__file__).resolve().parent; BASE=ROOT.parent/'vad_buffer_pilot';sys.path.insert(0,str(BASE))
import reproduce as r
from run_cf_asr import mix_for
from broadband_chain import run_chain
from sweep import masks,control
import numpy as np, pandas as pd, scipy.signal as sig, concurrent.futures as cf
from scipy.ndimage import maximum_filter1d
# percentages in actual offline Wiener/mask/spectral order
PROFILES=[(0,70,70),(0,0,70),(0,70,0),(0,50,70),(0,70,50),(0,90,90),(0,0,90),(0,90,0)]
SNRS=[-10,-5,0]
ORDER=['multi','mask','spectral']
FRAME=ROOT/'gaussian_frames';FRAME.mkdir(exist_ok=True)
def work(task):
 s,n,snr=task; mix,meta=mix_for(s,n,snr);d=dict(np.load(BASE/'previous'/f'{s}_{n}_{snr}.npz')); t=d['t'];x=sig.resample_poly(mix,2,1)
 for profile in PROFILES:
  name='-'.join(map(str,profile)); path=FRAME/f'{s}_{n}_{snr}_{name}.npz'
  if path.exists():continue
  if profile==(0,0,0):
   lag=0; p=d['p']; power=d['rawpow']
  elif profile==(10,25,50):
   old=dict(np.load(BASE/'cf_frames'/f'{s}_{n}_{snr}.npz'));lag=int(old['lag']);p=old['q'];power=old['outpow']
  else:
   v=dict(zip(ORDER,[a/100 for a in profile]));y=run_chain(x,16000,ORDER,{k:v[k]>0 for k in ORDER},v);y=np.pad(sig.resample_poly(y,1,2),(512,0))[:len(mix)];lag=512;p=r.prob(y);power=np.array([np.mean(y[max(0,i-r.H):i]**2) for i in np.rint(t*8000).astype(int)])
  dd=dict(d,lag=lag);lab,quiet,onset=masks(dd);np.savez_compressed(path,p=p,power=power,lab=lab,quiet=quiet,onset=onset)
 return task
if __name__=='__main__':
 tasks=[(s,n,v) for v in SNRS for n in ['gaussian'] for s in r.SPEAKERS]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=r.init) as ex:
  for z in ex.map(work,tasks):print(z,flush=True)
