import csv,json
from pathlib import Path
import numpy as np
rows=list(csv.DictReader(Path('work/final2/counts.csv').open()))
speakers=sorted(set(r['speaker'] for r in rows));snrs=[-15,-10,-5,0,5,10]
w=np.array([.05,.1,.3,.3,.2,.05])
rng=np.random.default_rng(20261225);idx=rng.integers(0,len(speakers),(10000,len(speakers)))
out=[]
for method in ['ungated','adaptive']:
 a=np.zeros((len(speakers),len(snrs),3))
 for i,sp in enumerate(speakers):
  for j,s in enumerate(snrs):
   rr={r['method']:r for r in rows if r['speaker']==sp and int(r['snr'])==s}
   a[i,j]=int(rr[method]['H']),int(rr['gated']['H']),int(rr['gated']['N'])
 b=a[idx].sum(axis=1);d=100*((b[:,:,0]-b[:,:,1])/b[:,:,2])@w
 t=a.sum(axis=0);v=100*((t[:,0]-t[:,1])/t[:,2])@w
 out.append(dict(method=method,baseline='gated',delta_pp=float(v),ci_low=float(np.percentile(d,2.5)),ci_high=float(np.percentile(d,97.5)),speakers=len(speakers)))
p=Path('work/final2/paired.json');p.write_text(json.dumps(out,indent=2));print(p.read_text())
