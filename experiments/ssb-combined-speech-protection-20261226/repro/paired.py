import csv,json
from pathlib import Path as P
import numpy as np
def read(p):return list(csv.DictReader(P(p).open()))
a=read('exp/confirm/counts.csv');b=read('exp/currentcheck/counts.csv')
ref={(r['speaker'],r['snr']):r['input_sha'] for r in a if r['method']=='input'}
assert all(ref[(r['speaker'],r['snr'])]==r['input_sha'] for r in b)
rows=a+b
speakers=sorted(set(r['speaker'] for r in rows));snrs=[-15,-10,-5,0,5,10]
w=np.array([.05,.1,.3,.3,.2,.05])
rng=np.random.default_rng(20261225);idx=rng.integers(0,len(speakers),(10000,len(speakers)))
out=[]
for method in ['baseline','current18','cap10','cap10speech60','solar_only','furnace_only','input']:
 for base in ['baseline','current18']:
  if method==base:continue
  arr=np.zeros((len(speakers),6,3))
  for i,sp in enumerate(speakers):
   for j,s in enumerate(snrs):
    q={r['method']:r for r in rows if r['speaker']==sp and int(r['snr'])==s}
    arr[i,j]=int(q[method]['H']),int(q[base]['H']),int(q[base]['N'])
  boot=arr[idx].sum(axis=1);delta=100*((boot[:,:,0]-boot[:,:,1])/boot[:,:,2])@w
  t=arr.sum(axis=0)
  out.append(dict(method=method,baseline=base,delta_pp=float(100*((t[:,0]-t[:,1])/t[:,2])@w),
                  ci_low=float(np.percentile(delta,2.5)),ci_high=float(np.percentile(delta,97.5)),speakers=len(speakers)))
P('exp/paired.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=2))
