import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal')
import validate as v,validate_train as vt
from pathlib import Path as P
from concurrent.futures import ProcessPoolExecutor,as_completed
import argparse,csv,json,subprocess,tempfile,numpy as np
p=argparse.ArgumentParser();p.add_argument('phase',choices=['pilot','confirm']);p.add_argument('--best',default='cap10speech60');a=p.parse_args()
src=P('project_sources').resolve()
if a.phase=='pilot':
 speakers=v.select(src,6);snrs=[-5,0];methods=['input','baseline','overlap','cap6','cap10','cap14','speech30','speech60','cap10speech60','overlapspeech60']
else:
 speakers=vt.select(src,37)[24:];snrs=v.SNRS;methods=['input','baseline','cap10','cap10speech60','solar_only','furnace_only']
f=[v.decode(next(src.glob('*13-Furnace*')))];s=[v.decode(next(src.glob('*15-Solar*')))]
renderer=str(P('exp/repro/render.cjs').resolve())
def init():
 v.init(str(P('exp/model').resolve()),f,s,str(P('exp/app').resolve()),str(P('exp').resolve()),renderer,None)
def job(arg):
 sp,i,snr=arg;x,sl,_=v.mix(sp,i,'mixed',snr,f,s);rows=[]
 with tempfile.TemporaryDirectory() as td:
  d=P(td);x.tofile(d/'in')
  for m in methods:
   if m=='input':y=x
   else:
    app='app' if m in ['baseline','solar_only','furnace_only'] else m
    mode=m if m in ['solar_only','furnace_only'] else 'both'
    subprocess.run(['node',renderer,str(P('exp',app).resolve()),str(d/'in'),str(d/'out'),mode],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(d/'out',dtype='<f4')
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,de,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],snr=snr,method=m,N=n,H=h,S=sub,D=de,I=ins,reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
out=P('exp',a.phase);out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
rows=[];todo=[]
for j,arg in enumerate((sp,i,snr) for i,sp in enumerate(speakers) for snr in snrs):
 z=ck/(str(j)+'.json')
 if z.exists():rows.extend(json.loads(z.read_text()))
 else:todo.append((j,arg))
with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
 fs={pool.submit(job,x):j for j,x in todo}
 for fut in as_completed(fs):
  j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
  print('completed',len(rows)//len(methods),flush=True)
summary=[]
for m in methods:
 rates=[sum(r['H'] for r in rows if r['method']==m and r['snr']==s)/sum(r['N'] for r in rows if r['method']==m and r['snr']==s) for s in snrs]
 weights=[.5,.5] if a.phase=='pilot' else v.WEIGHTS
 summary.append(dict(method=m,weighted_WRR=100*np.dot(weights,rates),**{f'WRR_{s}':100*z for s,z in zip(snrs,rates)}))
for n,data in [('counts.csv',rows),('summary.csv',summary)]:
 with (out/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
print(json.dumps(summary,indent=2))
