import os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal',SSB_REQUIRE_FFT='1')
import pathlib,subprocess,tempfile,json,csv
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import validate as v
P=pathlib.Path
root=P('validation').resolve();src=P('project_sources').resolve()
f=s=None
def init():
 v.init(str(root/'model'),f,s,str(root/'fade_app'),str(root/'fade_app'),str(root/'repro/render.cjs'),str(root/'tmp'))
def job(arg):
 sp,i,cond,snr=arg
 x,sl,gain=v.mix(sp,i,cond,snr,f,s)
 rows=[]
 with tempfile.TemporaryDirectory(dir=root/'tmp') as td:
  d=P(td);x.tofile(d/'in')
  for mode in ['solar_only','both']:
   subprocess.run(['node',str(root/'repro/render.cjs'),str(root/'fade_app'),str(d/'in'),str(d/'out'),mode],check=True,stdout=subprocess.DEVNULL)
   y=np.fromfile(d/'out',dtype='<f4')
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,de,ins)=v.score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],condition=cond,snr=snr,method=mode+'_fade',N=n,H=h,S=sub,D=de,I=ins,
    reference=sp['reference'],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
if __name__=='__main__':
 out=root/'fade_results';out.mkdir(exist_ok=True);ck=out/'checkpoints';ck.mkdir(exist_ok=True)
 speakers=v.select(src,8)
 f=[v.decode(src/n) for n in ['13-Furnace-Noise-1.mp4','14-Furnace-noise-2a.mp4']]
 s=[v.decode(src/n) for n in ['12-Solar-noise-1a.mp4','15-Solar-noise-2a.mp4']]
 jobs=[(sp,i,c,snr) for i,sp in enumerate(speakers) for c in ['solar','mixed'] for snr in v.SNRS]
 rows=[];todo=[]
 for j,a in enumerate(jobs):
  p=ck/(str(j)+'.json')
  if p.exists():rows.extend(json.loads(p.read_text()))
  else:todo.append((j,a))
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  fs={pool.submit(job,a):j for j,a in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+'.json')).write_text(json.dumps(r));rows.extend(r)
   if len(rows)%24==0:print('completed',len(rows)//2,'/',len(jobs),flush=True)
 v.writecsv(out/'fade_counts.csv',rows)
 with (root/'results/counts.csv').open() as f0:base=list(csv.DictReader(f0))
 for r in rows:
  b=next(b for b in base if b['speaker']==r['speaker'] and b['condition']==r['condition'] and int(b['snr'])==r['snr'] and b['method']==r['method'].replace('_fade',''))
  assert b['input_sha']==r['input_sha'] and b['reference']==r['reference']
 summ=[];anchors=[];paired=[]
 for cond in ['solar','mixed']:
  for mode in ['solar_only','both']:
   a=[r for r in rows if r['condition']==cond and r['method']==mode+'_fade']
   b=[r for r in base if r['condition']==cond and r['method']==mode]
   ids=sorted(set(r['speaker'] for r in a));mat=np.zeros((len(ids),len(v.SNRS),3))
   for k,snr in enumerate(v.SNRS):
    aa=[r for r in a if r['snr']==snr];bb=[r for r in b if int(r['snr'])==snr]
    for label,rr in [(mode+'_fade',aa),(mode,bb)]:
     n,h,sub,d,i=[sum(int(r[z]) for r in rr) for z in ['N','H','S','D','I']]
     anchors.append(dict(condition=cond,method=label,snr=snr,WRR=100*h/n,WER=100*(sub+d+i)/n))
    for j,sp in enumerate(ids):
     ar=next(r for r in aa if r['speaker']==sp);br=next(r for r in bb if r['speaker']==sp)
     mat[j,k]=[ar['H'],int(br['H']),ar['N']]
   vals=[]
   for label,idx in [(mode+'_fade',0),(mode,1)]:
    agg=mat.sum(axis=0);val=100*np.dot(v.WEIGHTS,agg[:,idx]/agg[:,2]);vals.append(val)
    summ.append(dict(condition=cond,method=label,weighted_WRR=val))
   rng=np.random.default_rng(20261227);draw=mat[rng.integers(0,len(ids),(10000,len(ids)))].sum(axis=1)
   diff=100*((draw[:,:,0]-draw[:,:,1])/draw[:,:,2])@np.array(v.WEIGHTS)
   lo,hi=np.percentile(diff,[2.5,97.5])
   paired.append(dict(condition=cond,comparison=mode+'_fade minus '+mode,delta_pp=vals[0]-vals[1],ci_low=lo,ci_high=hi))
 for name,data in [('summary.csv',summ),('anchors.csv',anchors),('paired.csv',paired)]:v.writecsv(out/name,data)
 print(json.dumps(paired,indent=2))
