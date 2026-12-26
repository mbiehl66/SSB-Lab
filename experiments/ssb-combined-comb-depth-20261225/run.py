import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal',SSB_REQUIRE_FFT='1')
import validate as v, validate_train as vt
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import csv,json,subprocess,tempfile,sys
import numpy as np
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/('currentexperiment/confirm' if '--confirm' in sys.argv else 'currentexperiment/results');OUT.mkdir(exist_ok=True)
def init():
 v.init(str(ROOT/'model'),[],[],None,None,None,None)
def job(args):
 sp,ix,snr,f,s=args
 x,sl,g=v.mix(sp,ix,'mixed',snr,[f],[s])
 rows=[]
 with tempfile.TemporaryDirectory() as td:
  p=Path(td);x.tofile(p/'in')
  for method,app in ([('input',None),('current','currentapp'),('18','candidate18')] if '--confirm' in sys.argv else [('input',None),('current','currentapp'),('18','candidate18'),('24','candidate24')]):
   if app:
    subprocess.run(['node',str(ROOT/'currentexperiment/render.cjs'),str(ROOT/app),str(p/'in'),str(p/'out')],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(p/'out',dtype='<f4')
   else:y=x
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(N,H,S,D,I)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],snr=snr,method=method,N=N,H=H,S=S,D=D,I=I,
                    reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
def main():
 f=v.decode(ROOT/'recordings/Furnace Noise 1.mp4');s=v.decode(ROOT/'recordings/Solar noise 2a.mp4')
 sp=v.select(ROOT/'project_sources',8)
 if '--confirm' in sys.argv:
  used={a['speaker'] for a in sp}
  v.EXCLUDE.difference_update({'260','7021','2830','3570'})
  sp=[a for a in v.select(ROOT/'project_sources',15) if a['speaker'] not in used]
  assert len(sp)==7
 jobs=[(a,j,snr,f,s) for j,a in enumerate(sp) for snr in v.SNRS]
 if '--smoke' in sys.argv:jobs=jobs[:1]
 rows=[]
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  for j,r in enumerate(pool.map(job,jobs)):
   rows.extend(r)
   with (OUT/'counts.csv').open('w',newline='') as h:
    w=csv.DictWriter(h,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
   print(j+1,'/',len(jobs),flush=True)
 if "--smoke" in sys.argv:return
 assert all(r['N']==r['H']+r['S']+r['D'] for r in rows)
 summary=[]
 for method in (['input','current','18'] if '--confirm' in sys.argv else ['input','current','18','24']):
  a=[r for r in rows if r['method']==method];wr=ir=0
  for snr,w in zip(v.SNRS,v.WEIGHTS):
   g=[r for r in a if r['snr']==snr];N=sum(r['N'] for r in g)
   wr+=w*sum(r['H'] for r in g)/N;ir+=w*sum(r['I'] for r in g)/N
  summary.append(dict(method=method,weighted_WRR=100*wr,weighted_IR=100*ir))
 with (OUT/'summary.csv').open('w',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
 print(summary,flush=True)
if __name__=='__main__':main()
