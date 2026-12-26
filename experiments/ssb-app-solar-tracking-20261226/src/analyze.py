"""Weighted WRR and paired-speaker bootstrap for the app replay."""
import csv, pathlib, collections, json
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parent.parent/'results'
rows=list(csv.DictReader((ROOT/'counts.csv').open()))
assert len(rows)==480 and all(int(r['N'])==sum(int(r[k]) for k in ('H','S','D')) for r in rows)
speakers=sorted({r['speaker'] for r in rows})
anchors=[-10,-5,0,5,10]
w=np.array([.1,.325,.325,.2,.05])
rng=np.random.default_rng(20261226)
draw=rng.integers(0,len(speakers),(10000,len(speakers)))
summary=[];contrasts=[];tracking=[]
for source in ['solar1a','solar2a']:
 for condition in ['steady','jumps','drift']:
  data={}
  for method in ['bypass','app_solar']:
   a=np.zeros((len(speakers),5,3))
   sub=[r for r in rows if r['source']==source and r['condition']==condition and r['method']==method]
   for r in sub:
    a[speakers.index(r['speaker']),anchors.index(int(r['snr']))]+=[int(r[k]) for k in ('N','H','I')]
   assert (a[:,:,0]>0).all()
   def calc(v):
    z=v.sum(axis=-3)
    return 100*np.sum(w*z[...,1]/z[...,0],axis=-1)
   z=a.sum(axis=0);data[method]=(calc(a),calc(a[draw]))
   summary.append(dict(source=source,condition=condition,method=method,snr='weighted',
       WRR=calc(a),IR=100*np.dot(w,z[:,2]/z[:,0])))
   for i,snr in enumerate(anchors):
    summary.append(dict(source=source,condition=condition,method=method,snr=snr,
        WRR=100*z[i,1]/z[i,0],IR=100*z[i,2]/z[i,0]))
   if method=='app_solar':
    modes=collections.Counter(e[1] for r in sub for e in json.loads(r['events']))
    tracking.append(dict(source=source,condition=condition,inputs=len(sub),
        inputs_any_notch=sum(int(r['peak_notches'])>0 for r in sub),
        inputs_any_lock=sum(int(r['locked_scans'])>0 for r in sub),
        total_scans=sum(int(r['scans']) for r in sub),
        locked_scans=sum(int(r['locked_scans']) for r in sub),
        max_notches=max(int(r['peak_notches']) for r in sub),mode_events=json.dumps(dict(modes))))
  lo,hi=np.quantile(data['app_solar'][1]-data['bypass'][1],[.025,.975])
  contrasts.append(dict(source=source,condition=condition,delta_pp=data['app_solar'][0]-data['bypass'][0],low95=lo,high95=hi))
for fn,data in [('summary.csv',summary),('contrasts.csv',contrasts),('tracking.csv',tracking)]:
 with (ROOT/fn).open('w',newline='') as f:
  out=csv.DictWriter(f,fieldnames=list(data[0]));out.writeheader();out.writerows(data)
for r in contrasts:print(r)
for r in tracking:print(r)
