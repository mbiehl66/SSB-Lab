import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal',SSB_REQUIRE_FFT='1')
import pathlib,subprocess,tempfile,json,csv
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import validate as v
P=pathlib.Path
root=P('validation').resolve();src=P('project_sources').resolve()
f=s=None
variants=['fast','soft','both','gated']
def init():
 v.init(str(root/'model'),f,s,str(root/'app'),str(root/'app'),str(root/'repro/render.cjs'),str(root/'tmp'))
def job(arg):
 sp,i,cond,snr=arg
 x,sl,gain=v.mix(sp,i,cond,snr,f,s)
 mode='furnace_only' if cond=='furnace' else 'both'
 rows=[]
 with tempfile.TemporaryDirectory(dir=root/'tmp') as td:
  d=P(td);x.tofile(d/'in')
  for variant in variants:
   subprocess.run(['node',str(root/'repro/render.cjs'),str(root/('furnace_'+variant)),str(d/'in'),str(d/'out'),mode],check=True,stdout=subprocess.DEVNULL)
   y=np.fromfile(d/'out',dtype='<f4')
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,de,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],condition=cond,snr=snr,method=variant,N=n,H=h,S=sub,D=de,I=ins,
    reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
if __name__=='__main__':
 out=root/'furnace_results_v2';out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
 speakers=v.select(src,8)
 f=[v.decode(src/n) for n in ['13-Furnace-Noise-1.mp4','14-Furnace-noise-2a.mp4']]
 s=[v.decode(src/n) for n in ['12-Solar-noise-1a.mp4','15-Solar-noise-2a.mp4']]
 jobs=[(sp,i,c,snr) for i,sp in enumerate(speakers) for c in ['furnace','mixed'] for snr in v.SNRS]
 rows=[];todo=[]
 for j,a in enumerate(jobs):
  p=ck/(str(j)+'.json')
  if p.exists():rows.extend(json.loads(p.read_text()))
  else:todo.append((j,a))
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  fs={pool.submit(job,a):j for j,a in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
   if len(rows)%48==0:print('completed',len(rows)//4,'/',len(jobs),flush=True)
 v.writecsv(out/'counts.csv',rows)
 with (root/'results/counts.csv').open() as f0:base=list(csv.DictReader(f0))
 summary=[];anchors=[];paired=[]
 for cond in ['furnace','mixed']:
  mode='furnace_only' if cond=='furnace' else 'both'
  baseline=[r for r in base if r['condition']==cond and r['method']==mode]
  for r in rows:
   if r['condition']!=cond:continue
   b=next(b for b in baseline if b['speaker']==r['speaker'] and int(b['snr'])==r['snr'])
   assert b['input_sha']==r['input_sha'] and b['reference']==r['reference']
  ids=sorted(set(r['speaker'] for r in baseline))
  for method in ['current']+variants:
   a=baseline if method=='current' else [r for r in rows if r['condition']==cond and r['method']==method]
   wr=[];we=[]
   for snr in v.SNRS:
    rr=[r for r in a if int(r['snr'])==snr]
    n,h,sub,d,i=[sum(int(r[k]) for r in rr) for k in ['N','H','S','D','I']]
    wr.append(h/n);we.append((sub+d+i)/n)
    anchors.append(dict(condition=cond,method=method,snr=snr,WRR=100*h/n,WER=100*(sub+d+i)/n))
   val=100*np.dot(v.WEIGHTS,wr)
   summary.append(dict(condition=cond,method=method,weighted_WRR=val,weighted_WER=100*np.dot(v.WEIGHTS,we)))
   if method=='current':continue
   mat=np.zeros((len(ids),len(v.SNRS),3))
   for j,sp in enumerate(ids):
    for k,snr in enumerate(v.SNRS):
     ar=next(r for r in a if r['speaker']==sp and int(r['snr'])==snr)
     br=next(r for r in baseline if r['speaker']==sp and int(r['snr'])==snr)
     mat[j,k]=[int(ar['H']),int(br['H']),int(ar['N'])]
   rng=np.random.default_rng(20261227);draw=mat[rng.integers(0,len(ids),(10000,len(ids)))].sum(axis=1)
   diff=100*((draw[:,:,0]-draw[:,:,1])/draw[:,:,2])@np.array(v.WEIGHTS)
   lo,hi=np.percentile(diff,[2.5,97.5])
   paired.append(dict(condition=cond,method=method,delta_pp=val-summary[-2 if method=='fast' else -(variants.index(method)+2)]['weighted_WRR'],ci_low=lo,ci_high=hi))
 for name,data in [('summary.csv',summary),('anchors.csv',anchors),('paired.csv',paired)]:v.writecsv(out/name,data)
 print(json.dumps(summary,indent=2))
