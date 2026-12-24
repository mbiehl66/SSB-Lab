"""Paired speaker-cluster bootstrap of pooled word hits at the five SNR anchors."""
import csv,json,pathlib,sys
import numpy as np
P=pathlib.Path(sys.argv[1])
with (P/'counts.csv').open() as f: rows=list(csv.DictReader(f))
anchors=[-10,-5,0,5,10];weights=np.array([.1,.325,.325,.2,.05])
speakers=sorted({r['speaker'] for r in rows})
rng=np.random.default_rng(20261224)
draws=rng.integers(0,len(speakers),size=(10000,len(speakers)))
results=[]
for condition in sorted({r['condition'] for r in rows}):
 arrays={}
 for method in ['input','shared','separate']:
  a=np.zeros((len(speakers),len(anchors),2))
  for r in rows:
   if r['condition']==condition and r['method']==method:
    i=speakers.index(r['speaker']);j=anchors.index(int(r['snr']))
    a[i,j]=[int(r['H']),int(r['N'])]
  assert np.all(a[:,:,1]>0)
  arrays[method]=a
 def wr(a):
  z=a.sum(axis=-3)
  return 100*np.sum(weights*z[...,0]/z[...,1],axis=-1)
 s=wr(arrays['shared']);t=wr(arrays['separate'])
 delta=wr(arrays['shared'][draws])-wr(arrays['separate'][draws])
 per=[]
 for j,snr in enumerate(anchors):
  av=arrays['shared'][:,j].sum(axis=0);bv=arrays['separate'][:,j].sum(axis=0)
  per.append(dict(snr=snr,shared=100*av[0]/av[1],separate=100*bv[0]/bv[1],delta=100*(av[0]/av[1]-bv[0]/bv[1])))
 results.append(dict(condition=condition,input=float(wr(arrays['input'])),shared=float(s),separate=float(t),
  delta_shared_minus_separate=float(s-t),speaker_cluster_percentile_95=np.quantile(delta,[.025,.975]).tolist(),anchors=per))
(P/'paired.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results,indent=2))
