import csv,json, pathlib
import numpy as np
P=pathlib.Path(__file__).parent/'results'
r=list(csv.DictReader((P/'counts.csv').open()))
snrs=[-15,-10,-5,0,5,10];w=np.array([.05,.1,.3,.3,.2,.05]);sp=sorted({x['speaker'] for x in r})
m=['input','current','18','24']; a=np.zeros((len(sp),6,4,2))
for x in r:
 i=sp.index(x['speaker']);j=snrs.index(int(x['snr']));k=m.index(x['method'])
 a[i,j,k]=int(x['H']),int(x['N'])
assert (a[:,:,:,1]>0).all()
def score(z):return 100*np.sum(w[:,None]*z[:,:,0]/z[:,:,1],axis=0)
v=score(a.sum(axis=0));rng=np.random.default_rng(20261225)
pairs=[('18','current'),('24','current'),('18','input'),('24','input'),('current','input')]
d={p:[] for p in pairs}
for _ in range(10000):
 b=score(a[rng.integers(0,len(sp),len(sp))].sum(axis=0))
 for p in pairs:d[p].append(b[m.index(p[0])]-b[m.index(p[1])])
out=[dict(method=p[0],baseline=p[1],delta_pp=float(v[m.index(p[0])]-v[m.index(p[1])]),ci_low=float(np.percentile(d[p],2.5)),ci_high=float(np.percentile(d[p],97.5))) for p in pairs]
(P/'paired.json').write_text(json.dumps(out,indent=2)+'\n')
with (P/'anchors.csv').open('w',newline='') as h:
 wr=csv.writer(h);wr.writerow(['snr',*m])
 for j,s in enumerate(snrs):wr.writerow([s,*list(100*a[:,j,:,0].sum(axis=0)/a[:,j,:,1].sum(axis=0))])
print(json.dumps(out,indent=2))
