"""Paired speaker bootstrap for the SSB gate validation counts."""
import csv,json
from pathlib import Path
import numpy as np
p=Path('expanded/gate-wrr-final')
rows=list(csv.DictReader((p/'counts.csv').open()))
snrs=[-15,-10,-5,0,5,10];weights=np.array([.05,.10,.30,.30,.20,.05])
speakers=sorted(set(r['speaker'] for r in rows))
rng=np.random.default_rng(20261225);idx=rng.integers(0,len(speakers),size=(10000,len(speakers)))
out=[]
for condition in ['furnace','solar','mixed','gaussian']:
 a=np.zeros((len(speakers),len(snrs),3))
 for i,sp in enumerate(speakers):
  for j,s in enumerate(snrs):
   q={r['method']:r for r in rows if r['speaker']==sp and r['condition']==condition and int(r['snr'])==s}
   a[i,j]=int(q['current']['H']),int(q['gated']['H']),int(q['current']['N'])
 b=a[idx].sum(axis=1);delta=100*((b[:,:,1]-b[:,:,0])/b[:,:,2])@weights
 t=a.sum(axis=0);d=100*((t[:,1]-t[:,0])/t[:,2])@weights
 out.append(dict(condition=condition,delta_pp=float(d),ci_low=float(np.percentile(delta,2.5)),ci_high=float(np.percentile(delta,97.5)),speakers=len(speakers)))
with (p/'paired.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
print(json.dumps(out,indent=2))
