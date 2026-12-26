import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import csv,json,pathlib,time,hashlib
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,soundfile as sf
from scipy import signal
import run_tracking as r,tracking as tr,phase_detector as pd
P=r.P.parent/'live7300'
def job(args):
 sp,uid,ref,clean,idx,start,snr,live=args
 lead=16000;tail=8000;n=lead+len(clean)+tail;sl=slice(lead,lead+len(clean))
 noise=live[round(start*8000):round(start*8000)+n].copy()
 assert len(noise)==n
 st=np.pad(clean,(lead,tail))
 noise*=r.rms(st[sl])/r.rms(noise[sl])*10**(-snr/20)
 x=st+noise;x*=min(1,.95/np.max(abs(x)))
 old=tr.scans(x);new=pd.scans(x,1)
 outputs={'nr':x}
 for name,scan,mode in [('old_fixed',old,'fixed'),('phase_fixed',new,'fixed'),('phase_fast',new,'fast')]:
  outputs[name],_=tr.process(x,scan,mode)
 rows=[];cache={}
 for name,z in outputs.items():
  y=r.nr(z)[sl];key=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest()
  if key not in cache:cache[key]=r.score(y,ref)
  hyp,(N,H,S,D,I)=cache[key]
  rows.append(dict(start_s=start,speaker=sp,utterance=uid,snr=snr,method=name,N=N,H=H,S=S,D=D,I=I,reference=ref,hypothesis=hyp,output_sha=key))
 return rows
def main():
 c=r.corpus()
 x,fs=sf.read(next(P.glob('*.wav')))
 live=signal.resample_poly(x,8000,fs)
 live=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),live)
 jobs=[(sp,uid,ref,x,i,start,snr,live) for i,(sp,uid,ref,x) in enumerate(c) for start in [4,15,26,47] for snr in r.ANCH]
 rows=[];t=time.monotonic()
 with ProcessPoolExecutor(max_workers=6,initializer=r.init) as pool:
  for f in as_completed([pool.submit(job,j) for j in jobs]):
   rows.extend(f.result())
   if len(rows)%80==0:print('done',len(rows),round(time.monotonic()-t),flush=True)
 out=P/'results/live_counts.csv'
 with out.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda x:(x['start_s'],x['speaker'],x['snr'],x['method'])))
 print('complete',len(rows),flush=True)
if __name__=='__main__':main()
