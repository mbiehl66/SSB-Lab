import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal')
import validate as v
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import argparse,json,csv,subprocess,tempfile,numpy as np
P=Path
ap=argparse.ArgumentParser();ap.add_argument('--phase',default='pilot');ap.add_argument('--speakers',type=int,default=6);ap.add_argument('--best',default='f50narrow');a=ap.parse_args()
src=P('project_sources').resolve()
offset=30 if a.phase=='confirm2' else 18 if a.phase=='confirm' else 6 if a.phase=='holdout' else 0
if a.phase in ["confirm","confirm2","confirm3","finalcheck","final2"]:
 import validate_train as vt
 sp=vt.select(src,a.speakers+(24 if a.phase in ["confirm3","finalcheck","final2"] else 12 if a.phase=="confirm2" else 0))[24 if a.phase in ["confirm3","finalcheck","final2"] else 12 if a.phase=="confirm2" else 0:]
else:sp=v.select(src,a.speakers+offset)[offset:]
f=[v.decode(next(src.glob('*13-Furnace*')))];s=[v.decode(next(src.glob('*15-Solar*')))]
renderer=str(P('work/experiment/render.cjs').resolve())
def init():
 global model
 v.init(str(P('work/model').resolve()),f,s,str(P('work/app').resolve()),str(P('work').resolve()),renderer,None)
def job(arg):
 sp,i,cond,snr=arg
 x,sl,gain=v.mix(sp,i,cond,snr,f,s)
 methods=[('input',None),('gated','gated'),('ungated','app'),('adaptive','adaptfurnace')]
 rows=[]
 with tempfile.TemporaryDirectory() as td:
  p=P(td);x.tofile(p/'in')
  for label,app in methods:
   if app:
    mode=label if label in ['solar_only','furnace_only'] else 'both'
    subprocess.run(['node',renderer,str(P('work',app).resolve()),str(p/'in'),str(p/'out'),mode],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(p/'out',dtype='<f4')
   else:y=x
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,d,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],condition=cond,snr=snr,method=label,N=n,H=h,S=sub,D=d,I=ins,reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
conds=['mixed'] if a.phase in ['pilot','pilot2','pilot3','pilot4','holdout','confirm','confirm2','confirm3','finalcheck','final2'] else ['furnace','solar','mixed','gaussian']
snrs=[-5,0] if a.phase in ['pilot','pilot2','pilot3','pilot4'] else v.SNRS
jobs=[(x,i,c,snr) for i,x in enumerate(sp,start=offset) for c in conds for snr in snrs]
out=P('work',a.phase);out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
rows=[];todo=[]
for j,x in enumerate(jobs):
 p=ck/(str(j)+'.json')
 if p.exists():rows.extend(json.loads(p.read_text()))
 else:todo.append((j,x))
with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
 fs={pool.submit(job,x):j for j,x in todo}
 for future in as_completed(fs):
  j=fs[future];r=future.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
  print('completed',len(rows),flush=True)
def save(n,rr):
 with (out/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
save('counts.csv',rows)
summary=[]
for c in conds:
 for method in sorted(set(r['method'] for r in rows)):
  rates=[sum(r['H'] for r in rows if r['condition']==c and r['method']==method and r['snr']==s)/sum(r['N'] for r in rows if r['condition']==c and r['method']==method and r['snr']==s) for s in snrs]
  weights=[.5,.5] if a.phase in ['pilot','pilot2','pilot3','pilot4'] else v.WEIGHTS
  summary.append(dict(condition=c,method=method,weighted_WRR=100*np.dot(weights,rates),**{f'WRR_{s}':100*r for s,r in zip(snrs,rates)}))
save('summary.csv',summary)
print(json.dumps(summary,indent=2))
