"""Paired speaker-cluster bootstrap; run after experiment.py."""
import csv,json,pathlib
import numpy as np
root=pathlib.Path(__file__).resolve().parent/'results_v3'
with (root/'counts.csv').open() as f: rows=list(csv.DictReader(f))
snrs=[-10,-5,0,5,10];w=np.array([.1,.325,.325,.2,.05])
speakers=sorted({r['speaker'] for r in rows});rng=np.random.default_rng(20261224)
draw=rng.integers(0,len(speakers),size=(10000,len(speakers)))
contrasts={'FS_minus_F':{'FS':1,'F':-1},'FS_minus_S':{'FS':1,'S':-1},
 'FSR_minus_FS':{'FSR':1,'FS':-1},'FSR_minus_R':{'FSR':1,'R':-1},
 'FSR_minus_off':{'FSR':1,'off':-1},'FSR_minus_FR':{'FSR':1,'FR':-1},
 'FSR_minus_SR':{'FSR':1,'SR':-1},
 'F_S_interaction':{'FS':1,'F':-1,'S':-1,'off':1},
 'comb_NR_interaction':{'FSR':1,'FS':-1,'R':-1,'off':1},
 'r5_minus_r8':{'FSR_r5':1,'FSR':-1},'r11_minus_r8':{'FSR_r11':1,'FSR':-1}}
out=[]
for condition in ['furnace','solar','mixed']:
 data={}
 for m in sorted({r['method'] for r in rows}):
  a=np.zeros((len(speakers),5,2))
  for r in rows:
   if r['condition']==condition and r['method']==m:
    a[speakers.index(r['speaker']),snrs.index(int(r['snr']))]=[int(r['H']),int(r['N'])]
  assert np.all(a[:,:,1]>0)
  def calc(z):
   v=z.sum(axis=-3);return 100*np.sum(w*v[...,0]/v[...,1],axis=-1)
  data[m]=(calc(a),calc(a[draw]))
 for name,coeff in contrasts.items():
  est=sum(c*data[m][0] for m,c in coeff.items())
  boot=sum(c*data[m][1] for m,c in coeff.items())
  lo,hi=np.quantile(boot,[.025,.975])
  out.append(dict(condition=condition,contrast=name,delta_pp=est,low95=lo,high95=hi))
with (root/'contrasts.csv').open('w',newline='') as f:
 wri=csv.DictWriter(f,fieldnames=list(out[0]));wri.writeheader();wri.writerows(out)
print(json.dumps(out,indent=2))
