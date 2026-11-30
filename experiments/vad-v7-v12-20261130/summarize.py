import json,csv
from pathlib import Path
import numpy as np
O=Path(__file__).resolve().parent
thresholds=np.arange(.01,1,.01)
def load(split):
 data=[];rows=[]
 for p in sorted(O.glob(split+'*.npz')):
  data.extend(np.load(p)['values']);rows.extend(json.loads(p.with_suffix('.json').read_text()))
 return np.stack(data),rows
def metrics(a,which,th,hold=0):
 y=a[:,:,1];p=a[:,:,which];pred=p>=th
 if hold:
  # gate semantics, inclusive trigger and 50-frame 1 second hold.
  times=np.arange(pred.shape[1])[None,:];last=np.maximum.accumulate(np.where(pred,times,-100000),axis=1);pred=(times-last)<hold
 pos=y==1;neg=y==0
 recall=float(pred[pos].mean());fpr=float(pred[neg].mean());precision=float((pred&pos).sum()/max(1,(pred&(pos|neg)).sum()))
 delays=[];missed=0
 for r,ps in zip(a,pred):
  idx=np.flatnonzero(r[:,1]==1);hit=idx[ps[idx]]
  if not len(hit):missed+=1
  else:delays.append(float((r[hit[0],0]-r[idx[0],0])*1000))
 return dict(recall=recall,fpr=fpr,precision=precision,balanced_accuracy=(recall+1-fpr)/2,median_onset_ms=float(np.median(delays)) if delays else None,missed_passages=missed,conditions=len(a),speech_frames=int(pos.sum()),noise_frames=int(neg.sum()))
a,rows=load('dev');cfg={}
for m,k,default in [('v7',2,.5),('v12',3,.83)]:
 raw=[(float(t),metrics(a,k,t)) for t in thresholds];t,r=max(raw,key=lambda z:z[1]['balanced_accuracy']);gates=[(float(t),metrics(a,k,t,50)) for t in thresholds];eligible=[z for z in gates if z[1]['recall']>=.95];g,rg=min(eligible,key=lambda z:z[1]['fpr']) if eligible else max(gates,key=lambda z:z[1]['recall']);cfg[m]={'general_threshold':t,'gate_threshold':g,'general_dev':r,'gate_dev':rg,'gate_target_met':bool(eligible),'default_raw_dev':metrics(a,k,default),'default_gate_dev':metrics(a,k,.83,50)}
(O/'calibration.json').write_text(json.dumps(cfg,indent=2));print(json.dumps(cfg,indent=2))
if not list(O.glob('test*.npz')):raise SystemExit
b,rows=load('test');results=[]
for name,k in [('v7',2),('v12',3)]:
 for role,th,hold in [('raw_default',.5,0),('raw_calibrated',cfg[name]['general_threshold'],0),('gate_default',.83,50),('gate_calibrated',cfg[name]['gate_threshold'],50)]:
  for typ in ['all','broadband','solar','furnace']:
   for snr in ['all',-20,-15,-10,-5,0,5,10]:
    keep=[i for i,r in enumerate(rows) if (typ=='all' or typ==r['noise']) and (snr=='all' or snr==r['snr'])]
    if keep:results.append(dict(model=name,role=role,threshold=th,noise=typ,snr=snr,**metrics(b[keep],k,th,hold)))
with (O/'results.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=results[0].keys());w.writeheader();w.writerows(results)
for r in results:
 if r['snr']=='all':print(r['model'],r['role'],r['noise'],r['threshold'],round(r['recall'],3),round(r['fpr'],3),round(r['balanced_accuracy'],3),r['median_onset_ms'],r['missed_passages'])
