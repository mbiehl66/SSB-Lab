"""Reproduce the paired SSB comb experiments. Run from the workspace root."""
import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal')
import validate as v
import validate_train as vt
from pathlib import Path as P
from concurrent.futures import ProcessPoolExecutor,as_completed
import argparse,csv,json,subprocess,tempfile,numpy as np
p=argparse.ArgumentParser()
p.add_argument('phase',choices=['pilot','pilot2','pilot3','pilot4','holdout','confirm','confirm2','finalcheck','final2'])
a=p.parse_args()
src=P('project_sources').resolve()
if a.phase.startswith('pilot'):
 speakers=v.select(src,6);start=0;snrs=[-5,0]
elif a.phase=='holdout':
 speakers=v.select(src,18)[6:];start=6;snrs=v.SNRS
else:
 startidx,n, start={'confirm':(0,12,18),'confirm2':(12,12,30),
                     'finalcheck':(24,8,0),'final2':(24,8,0)}[a.phase]
 speakers=vt.select(src,startidx+n)[startidx:];snrs=v.SNRS
methods={
 'pilot':['input','current','overlap','f50','f50narrow','f25narrow','both65','f75'],
 'pilot2':['input','current','f10narrow','f25thin','f15s75','f25s65','f10s85','f25s90'],
 'pilot3':['input','current','both25thin','both50thin','f10s50','f25s50','f10s25','f10s65','f50s25'],
 'pilot4':['input','current','adapt25','adapt50','adapt10','adaptfast','adaptslow','adaptfurnace'],
 'holdout':['input','current','f50narrow','solar_only','furnace_only'],
 'confirm':['input','current','f25thin','solar_only','furnace_only'],
 'confirm2':['input','current','f10s50','solar_only','furnace_only'],
 'finalcheck':['input','current','f50narrow','solar_only','furnace_only'],
 'final2':['input','gated','ungated','adaptive']}[a.phase]
f=[v.decode(next(src.glob('*13-Furnace*')))];s=[v.decode(next(src.glob('*15-Solar*')))]
renderer=str(P('work/experiment/render.cjs').resolve())
def init():
 v.init(str(P('work/model').resolve()),f,s,str(P('work/app').resolve()),str(P('work').resolve()),renderer,None)
def job(arg):
 sp,i,snr=arg;x,sl,_=v.mix(sp,i,'mixed',snr,f,s);rows=[]
 with tempfile.TemporaryDirectory() as td:
  d=P(td);x.tofile(d/'in')
  for method in methods:
   if method=='input':y=x
   else:
    app=({'ungated':'app','adaptive':'adaptfurnace'}.get(method) or ('app' if method in ['current','solar_only','furnace_only'] else method))
    mode=method if method in ['solar_only','furnace_only'] else 'both'
    subprocess.run(['node',renderer,str(P('work',app).resolve()),str(d/'in'),str(d/'out'),mode],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(d/'out',dtype='<f4')
   hyp,(n,h,sub,delete,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],condition='mixed',snr=snr,method=method,N=n,H=h,S=sub,D=delete,I=ins,reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
jobs=[(sp,i,snr) for i,sp in enumerate(speakers,start) for snr in snrs]
out=P('work',a.phase);out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
rows=[];todo=[]
for j,arg in enumerate(jobs):
 path=ck/(str(j)+'.json')
 if path.exists():rows.extend(json.loads(path.read_text()))
 else:todo.append((j,arg))
with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
 fs={pool.submit(job,arg):j for j,arg in todo}
 for fut in as_completed(fs):
  j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
for name in ['counts.csv','summary.csv']:
 if name=='counts.csv':data=rows
 else:
  data=[]
  for method in sorted(set(methods)):
   rates=[sum(r['H'] for r in rows if r['method']==method and r['snr']==s)/sum(r['N'] for r in rows if r['method']==method and r['snr']==s) for s in snrs]
   weights=[.5,.5] if a.phase.startswith('pilot') else v.WEIGHTS
   data.append(dict(condition='mixed',method=method,weighted_WRR=100*np.dot(weights,rates),**{f'WRR_{s}':100*z for s,z in zip(snrs,rates)}))
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
