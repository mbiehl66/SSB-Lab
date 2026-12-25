"""Paired pilot of current and gated SSB front ends using weighted WRR."""
import os
os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_LOG_LEVEL="fatal")
import validate as v
import pathlib as p,json,csv,subprocess,tempfile
from concurrent.futures import ProcessPoolExecutor,as_completed
P=p.Path
def job(a):
 sp,idx,cond,snr=a
 x,sl,gain=v.mix(sp,idx,cond,snr,v.FNOISE,v.SNOISE)
 rows=[]
 with tempfile.TemporaryDirectory() as td:
  d=P(td);x.tofile(d/'in')
  for method,app in [('input',None),('current',v.OLD),('gated',v.NEW)]:
   if app:
    subprocess.run(['node',v.RENDERER,app,str(d/'in'),str(d/'out')],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(d/'out',dtype='<f4')
   else:y=x
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,s,de,i)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],condition=cond,snr=snr,method=method,N=n,H=h,S=s,D=de,I=i,
    reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
import numpy as np
if __name__=='__main__':
 src=P('project_sources').resolve();sp=v.select(src,8)
 f=[v.decode(next(src.glob('*13-Furnace*')))];s=[v.decode(next(src.glob('*15-Solar*')))]
 init=(str(P('expanded/model').resolve()),f,s,str(P('expanded/baseline').resolve()),str(P('expanded/new').resolve()),str(P('expanded/experiment/render.cjs').resolve()),None)
 jobs=[(x,i,c,snr) for i,x in enumerate(sp) for c in ['furnace','solar','mixed','gaussian'] for snr in v.SNRS]
 out=P('expanded/gate-wrr-final');out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
 rows=[];todo=[]
 for j,a in enumerate(jobs):
  z=ck/(str(j)+'.json')
  if z.exists():rows.extend(json.loads(z.read_text()))
  else:todo.append((j,a))
 with ProcessPoolExecutor(max_workers=4,initializer=v.init,initargs=init) as pool:
  fs={pool.submit(job,a):j for j,a in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
   print('completed',len(rows)//3,'/',len(jobs),flush=True)
 def save(name,rr):
  with (out/name).open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
 save('counts.csv',rows)
 summary=[]
 for c in ['furnace','solar','mixed','gaussian']:
  for method in ['input','current','gated']:
   a=[r for r in rows if r['condition']==c and r['method']==method]
   rates=[sum(r['H'] for r in a if r['snr']==s)/sum(r['N'] for r in a if r['snr']==s) for s in v.SNRS]
   summary.append(dict(condition=c,method=method,**{f'WRR_{snr}':100*z for snr,z in zip(v.SNRS,rates)},weighted_WRR=100*np.dot(v.WEIGHTS,rates)))
 save('summary.csv',summary);print(json.dumps(summary,indent=2))
