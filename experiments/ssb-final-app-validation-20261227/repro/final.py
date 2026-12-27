import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal',SSB_REQUIRE_FFT='1')
import sys, pathlib, subprocess, tempfile, json, csv, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import validate as v
P=pathlib.Path
root=P('validation').resolve();src=P('project_sources').resolve()
methods=['input','solar_only','furnace_only','both','spectral','bothspec']
renderer=str(root/'repro/render.cjs')
app=str(root/'app')
f=s=None
def init():
 v.init(str(root/'model'),f,s,app,app,renderer,str(root/'tmp'))
def job(arg):
 sp,i,cond,snr=arg
 x,sl,gain=v.mix(sp,i,cond,snr,f,s)
 rows=[]
 with tempfile.TemporaryDirectory(dir=root/'tmp') as td:
  d=P(td);x.tofile(d/'in')
  for method in methods:
   if method=='input': y=x
   else:
    subprocess.run(['node',renderer,app,str(d/'in'),str(d/'out'),method],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(d/'out',dtype='<f4')
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,de,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],clip=sp['clip'],utterance=sp['utterance'],condition=cond,snr=snr,
    method=method,N=n,H=h,S=sub,D=de,I=ins,reference=sp['reference'],hypothesis=hyp,
    input_sha=v.sha(x),output_sha=v.sha(y),peak_gain=gain))
 return rows
if __name__=='__main__':
 (root/'tmp').mkdir(exist_ok=True);out=root/'results';out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
 speakers=v.select(src,8)
 f=[v.decode(src/n) for n in ['13-Furnace-Noise-1.mp4','14-Furnace-noise-2a.mp4']]
 s=[v.decode(src/n) for n in ['12-Solar-noise-1a.mp4','15-Solar-noise-2a.mp4']]
 jobs=[(sp,i,c,snr) for i,sp in enumerate(speakers) for c in v.CONDITIONS for snr in v.SNRS]
 rows=[];todo=[]
 for j,a in enumerate(jobs):
  p=ck/(str(j)+'.json')
  if p.exists():rows.extend(json.loads(p.read_text()))
  else:todo.append((j,a))
 t=__import__('time').monotonic()
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  fs={pool.submit(job,a):j for j,a in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
   if len(rows)//len(methods)%12==0:print('completed',len(rows)//len(methods),'/',len(jobs),'seconds',round(__import__('time').monotonic()-t),flush=True)
 v.writecsv(out/'counts.csv',rows)
 anchors=[];summ=[];paired=[]
 for cond in v.CONDITIONS:
  rates={}
  for method in methods:
   wr=[];ins=[]
   for snr in v.SNRS:
    rr=[r for r in rows if r['condition']==cond and r['method']==method and r['snr']==snr]
    n,h,sub,d,i=[sum(r[k] for r in rr) for k in ['N','H','S','D','I']]
    wr.append(h/n);ins.append(i/n)
    anchors.append(dict(condition=cond,method=method,snr=snr,N=n,H=h,S=sub,D=d,I=i,WRR=100*h/n,WER=100*(sub+d+i)/n))
   rates[method]=100*np.dot(v.WEIGHTS,wr)
   summ.append(dict(condition=cond,method=method,weighted_WRR=rates[method],weighted_WER=100*(1-np.dot(v.WEIGHTS,wr)+np.dot(v.WEIGHTS,ins))))
  ids=sorted(set(r['speaker'] for r in rows))
  rng=np.random.default_rng(20261227);draws=rng.integers(0,len(ids),(10000,len(ids)))
  for a,b in [('both','input'),('solar_only','input'),('furnace_only','input'),('spectral','input'),('bothspec','spectral'),('bothspec','both')]:
   mat=np.zeros((len(ids),len(v.SNRS),3))
   for j,sp in enumerate(ids):
    for k,snr in enumerate(v.SNRS):
     for m,method in enumerate([a,b]):
      r=next(r for r in rows if r['speaker']==sp and r['snr']==snr and r['condition']==cond and r['method']==method)
      mat[j,k,m]=r['H']
     mat[j,k,2]=r['N']
   sums=mat[draws].sum(axis=1);diff=100*((sums[:,:,0]-sums[:,:,1])/sums[:,:,2])@np.array(v.WEIGHTS)
   lo,hi=np.percentile(diff,[2.5,97.5])
   paired.append(dict(condition=cond,comparison=a+' minus '+b,delta_pp=rates[a]-rates[b],ci_low=lo,ci_high=hi))
 for name,data in [('anchors.csv',anchors),('summary.csv',summ),('paired.csv',paired)]:v.writecsv(out/name,data)
 print(json.dumps(summ,indent=2),flush=True)
