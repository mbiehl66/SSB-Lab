"""Summarize paired speaker-bootstrap WRR by source and SNR."""
import csv, pathlib
import numpy as np
P=pathlib.Path(__file__).resolve().parent.parent/'results'
rows=list(csv.DictReader((P/'counts.csv').open()))
assert len(rows)==600 and all(int(r['N'])==sum(int(r[k]) for k in ('H','S','D')) for r in rows)
speakers=sorted({r['speaker'] for r in rows})
methods=['nr','old_fixed','phase_fixed','phase_fast','phase_fade']
anchors=[-10,-5,0,5,10]
weights=np.array([.1,.325,.325,.2,.05])
rng=np.random.default_rng(20261226)
draw=rng.integers(0,len(speakers),(10000,len(speakers)))
summary=[]; contrasts=[]
for source in ['solar1a','solar2a']:
    scores={}
    for method in methods:
        a=np.zeros((len(speakers),5,3))
        for r in rows:
            if r['source']==source and r['method']==method:
                a[speakers.index(r['speaker']),anchors.index(int(r['snr']))]+=[int(r[k]) for k in ('N','H','I')]
        assert (a[:,:,0]>0).all()
        def calc(v):
            z=v.sum(axis=-3)
            return 100*np.sum(weights*z[...,1]/z[...,0],axis=-1)
        z=a.sum(axis=0)
        scores[method]=(calc(a),calc(a[draw]))
        summary.append(dict(source=source,method=method,snr='weighted',WRR=calc(a),IR=100*np.dot(weights,z[:,2]/z[:,0])))
        for i,snr in enumerate(anchors):
            summary.append(dict(source=source,method=method,snr=snr,WRR=100*z[i,1]/z[i,0],IR=100*z[i,2]/z[i,0]))
    for m,b in [('phase_fast','nr'),('phase_fast','phase_fixed'),('phase_fade','phase_fast'),('phase_fade','nr')]:
        lo,hi=np.quantile(scores[m][1]-scores[b][1],[.025,.975])
        contrasts.append(dict(source=source,contrast=m+' minus '+b,delta_pp=scores[m][0]-scores[b][0],low95=lo,high95=hi))
for name,data in [('summary.csv',summary),('contrasts.csv',contrasts)]:
    with (P/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
for r in summary:
    if r['snr']=='weighted': print(r)
for r in contrasts: print(r)
