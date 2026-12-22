import os
os.environ['OMP_NUM_THREADS']='1';os.environ['OPENBLAS_NUM_THREADS']='1'
from recover_subset import *
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from scipy.ndimage import uniform_filter1d
from scipy.fft import rfft
# Reuse the archived notch runner, adding an optional existing-slot-order pass.
import inspect
src=inspect.getsource(notch_run.py_func).replace('def notch_run(', 'def notch_stable(')
src=src.replace('n2=0\n  for k','n2=0;slots=np.full(60,1000)\n  for k').replace('claimed[match]=True;m2','slots[n2]=match;claimed[match]=True;m2').replace('f2[n2]=F[l];','slots[n2]=l;f2[n2]=F[l];').replace('F=f2;W=w2;D=d2;M=m2;Z1=z12;Z2=z22;n=n2','order=np.argsort(slots[:n2]);F=f2[order];W=w2[order];D=d2[order];M=m2[order];Z1=z12[order];Z2=z22[order];n=n2')
# keep njit decorator in source, since inspect on py_func includes decorator.
exec(src,globals())
# cap, width multiplier applied to estimated width before clamp, depth scale,
# noise-evidence score/depth weighting, stable order
CFG={'off':(0,2,1,False,False),'baseline':(48,2,1,False,False),
 'cap24':(24,2,1,False,False),'cap12':(12,2,1,False,False),
 'narrow':(48,1,1,False,False),'soft':(48,2,.65,False,False),
 'cap24_narrow':(24,1,1,False,False),'profile':(48,2,1,True,False),
 'profile_narrow':(36,1,1,True,False),'stable':(48,2,1,False,True)}
# Detect once and recover uncapped FWHM before the final width clamp (same baseline otherwise).
rawsrc=inspect.getsource(detect.py_func).replace('def detect(','def detect_raw(').replace('width[j,n]=max(8,min(80,w*2+4))','width[j,n]=w')
exec(rawsrc,globals())

def prepare(x):
 n=4096;h=384;z=np.pad(x,(n,0)); frames=np.lib.stride_tricks.sliding_window_view(z,n)[::h][:int(np.ceil(len(x)/h))];mag=abs(rfft(frames*np.blackman(n),axis=1))/n;mag=s.lfilter([.8],[1,-.2],mag,axis=0);db=20*np.log10(mag+1e-12);F,W,D=detect_raw(db,FS/n)
 P=mag**2;N=np.mean(P[int(.15*FS/h):int(2.85*FS/h)],axis=0);N=uniform_filter1d(N,5,mode='nearest');P=uniform_filter1d(P,3,axis=1,mode='nearest');k=np.clip(np.rint(F/(FS/n)).astype(int),0,len(N)-1);pr=np.clip(N[k]/np.maximum(np.take_along_axis(P,k,axis=1),1e-20),0,1);return F,W,D,pr

def configure(p,cfg):
 F,W,D,pr=p;cap,mul,depth,prof,stable=cfg
 if prof:
  # Reweight detection by predicted noise fraction, attenuate less when speech dominates.
  # Floor .2 preserves ability to track transient interference; no clean reference.
  score=D*(.2+.8*pr);order=np.argsort(-score,axis=1,kind='stable')[:,:cap];F=np.take_along_axis(F,order,axis=1);W=np.take_along_axis(W,order,axis=1);D=np.take_along_axis(D*(.2+.8*pr),order,axis=1)
 else:F=F[:,:cap];W=W[:,:cap];D=D[:,:cap]
 return np.ascontiguousarray(F),np.ascontiguousarray(np.clip(W*mul+4,8,80)),np.ascontiguousarray(D*depth)

def cases(cohort):
 noise=[bp(load(name)[4800:-4800]) for name in sources]
 for split,sp,uid,ref,a in select_speech():
  if (split=='dev-clean')!=(cohort=='dev'):continue
  lead=3*FS;tail=FS;size=lead+len(a)+tail;target=np.pad(a,(lead,tail))
  for ni,src in enumerate(noise,1):
   start=0 if cohort=='dev' else len(src)-size;v=src[start:start+size].copy();assert len(v)==size
   for snr in SNR:
    b=v*(rms(a)/rms(v[lead:lead+len(a)]))*10**(-snr/20);x=target+b;scale=min(1,.95/np.max(abs(x)));x*=scale;st=target*scale;bn=b*scale
    meta=dict(cohort=cohort,speaker=sp,utterance=uid,reference=ref,recording=ni,source_start_s=start/FS,snr=snr,input_sha256=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest())
    yield meta,x,st,bn,slice(lead,lead+len(a)),slice(lead+len(a)+int(.25*FS),len(x))

def process(job):
 meta,x,st,bn,sl,pause,arms=job;p=prepare(x);out=[]
 for m in arms:
  if m=='off':y,sy,ny=x,st,bn
  else:
   params=configure(p,CFG[m]);runner=notch_stable if CFG[m][-1] else notch_run;y,sy,ny=(runner(v,*params,384,FS) for v in (x,st,bn))
  g=10*np.log10((rms(sy[sl])/rms(ny[sl]))**2)-meta['snr'];r=dict(meta,method=m,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),pause_att=20*np.log10(rms(x[pause])/rms(y[pause])),speech_att=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain=g)
  out.append((r,y[sl].astype('float32')))
 return out

def run(cohort,arms,stage,recognize=True):
 path=ROOT/stage;path.mkdir(exist_ok=True); jobs=[(*a,arms) for a in cases(cohort)]
 # one writer per case, atomic per-case CSV; no read while writing.
 with ProcessPoolExecutor(max_workers=3,initializer=initialize if recognize else None) as pool:
  # worker scores immediately so no large waveform accumulation
  fn=process_score if recognize else process_acoustic
  for i,rows in enumerate(pool.map(fn,jobs,chunksize=1)):
   tmp=path/f'{i:02d}.tmp';with_write(tmp,rows);tmp.rename(path/f'{i:02d}.csv');print(stage,i,len(rows),flush=True)
 d=pd.concat([pd.read_csv(p) for p in sorted(path.glob('*.csv'))],ignore_index=True);assert len(d)==len(jobs)*len(arms);d.to_csv(ROOT/f'{stage}.csv',index=False);return d

def process_score(job):return [score((m,y)) for m,y in process(job)]
def process_acoustic(job):return [m for m,y in process(job)]
def summarize(d):
 rows=[]
 for m,g in d.groupby('method'):
  a=g.groupby('snr');w=np.array([WEIGHTS[SNR.index(k)] for k in sorted(g.snr.unique())]);r=dict(method=m,cases=len(g),pause_att=np.dot(w,a.pause_att.mean()),speech_att=np.dot(w,a.speech_att.mean()),snr_gain=np.dot(w,a.snr_gain.mean()))
  if 'H' in g:r['WRR']=100*np.dot(w,a.H.sum()/a.N.sum());r['IR']=100*np.dot(w,a.I.sum()/a.N.sum())
  rows.append(r)
 return pd.DataFrame(rows)
if __name__=='__main__':
 import sys
 stage=sys.argv[1]
 if stage=='screen':
  # compiled ahead of fork, small arrays
  dummy=np.zeros((2,48));notch_run(np.zeros(768),dummy,dummy,dummy,384,FS);notch_stable(np.zeros(768),dummy,dummy,dummy,384,FS);detect_raw(np.full((2,2049),-100.),FS/4096)
  d=run('dev',list(CFG),stage,False)
 elif stage=='dev':d=run('dev',sys.argv[2].split(','),stage,True)
 elif stage=='validation':d=run('validation',sys.argv[2].split(','),stage,True)
 sm=summarize(d);sm.to_csv(ROOT/f'{stage}_summary.csv',index=False);print(sm.to_string(index=False),flush=True)
