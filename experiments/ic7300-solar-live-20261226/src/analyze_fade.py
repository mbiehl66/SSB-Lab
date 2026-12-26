import pathlib,csv
import numpy as np
P=pathlib.Path(__file__).resolve().parent.parent.parent/'live7300/results'
a=list(csv.DictReader((P/'fade_counts.csv').open()))
b=list(csv.DictReader((P/'live_counts.csv').open()))
sp=sorted({r['speaker'] for r in a});sn=[-10,-5,0,5,10];w=np.array([.1,.325,.325,.2,.05])
assert len(a)==4*4*5 and len(sp)==4
rng=np.random.default_rng(20261226);draw=rng.integers(0,4,(10000,4))
v={}
for m,rows in [('phase_fade',a),('phase_fast',b),('nr',b)]:
 z=np.zeros((4,5,2))
 for r in rows:
  if r['method']==m and r['speaker'] in sp:z[sp.index(r['speaker']),sn.index(int(r['snr']))]+=[int(r['H']),int(r['N'])]
 assert (z[:,:,1]>0).all()
 def calc(x):
  y=x.sum(axis=-3);return 100*np.sum(w*y[...,0]/y[...,1],axis=-1)
 v[m]=(calc(z),calc(z[draw]))
for m,(val,_) in v.items():print(m,round(float(val),3))
for m in ['phase_fast','nr']:
 d=v['phase_fade'][1]-v[m][1]
 print('fade minus',m,round(float(v['phase_fade'][0]-v[m][0]),3),np.quantile(d,[.025,.975]))
