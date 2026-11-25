import numpy as np, pandas as pd, pathlib, sys
from scipy.signal import lfilter
from scipy.ndimage import maximum_filter1d
from sklearn.metrics import roc_auc_score
ROOT=pathlib.Path(__file__).resolve().parent

def smooth(x,ms):
 n=max(1,round(ms/20)); return lfilter(np.ones(n)/n,[1.],x)
def variants(d):
 p,q=d['p'],d['q']; signals=[('pre',p),('post',q),('either',np.maximum(p,q)),('both',np.minimum(p,q)),('mean',(p+q)/2)]; result={f'{name}_{ms}ms':smooth(x,ms) for name,x in signals for ms in [20,200,500,1000]}; result.update({f'{name}_hold{ms}ms':maximum_filter1d(x,size=ms//20,origin=(ms//20-1)//2,mode='constant',cval=0) for name,x in signals for ms in [200,500,1000]}); return result
records=[]; pred=[]; loaded=[]
for f in sorted(ROOT.glob('*.npz')):
 s,n,snr=f.stem.split('_'); d=dict(np.load(f)); t=d['t']; lab=d['label']; interval=d['interval']; quiet=(~interval)&(~lab)&(t>.5)
 for a,b in zip(d['starts'],d['ends']):quiet&=~((t>=a-.1)&(t<b+.5))
 valid=lab|quiet; lag=d['lag']/8000
 scores=variants(d); loaded.append((s,n,float(snr),d,scores,lab,quiet))
 for name,z in scores.items():
  y=z>=.5; tp=int(np.sum(y&lab)); fn=int(np.sum(~y&lab)); fp=int(np.sum(y&quiet)); tn=int(np.sum(~y&quiet)); delays=[]; missed=0
  for a,b in zip(d['starts'],d['ends']):
   start=t[(t>=a)&(t<b)&lab]; hits=t[(t>=a)&(t<b)&y];
   if len(hits) and len(start):delays.append(max(0,hits[0]-start[0]))
   else:missed+=1
  # transmission-level active (including internal pauses); ignore transition region only for steady noise
  at=int(np.sum(y&interval)); an=int(np.sum(interval));
  records.append(dict(speaker=s,noise=n,snr=float(snr),method=name,tp=tp,fn=fn,fp=fp,tn=tn,active_transmission=at,transmission_frames=an,missed=missed,events=2,delay_sum=sum(delays),delay_count=len(delays),lag_ms=lag*1000,auc=roc_auc_score(lab[valid],z[valid])))
if not records:sys.exit('No completed observations yet')
r=pd.DataFrame(records);r.to_csv(ROOT/'observations.csv',index=False)
def summary(r,groups):
 z=r.groupby(groups).agg({k:'sum' for k in ['tp','fn','fp','tn','active_transmission','transmission_frames','missed','events','delay_sum','delay_count']}|{'auc':'mean','speaker':'nunique'}).reset_index();z['recall']=100*z.tp/(z.tp+z.fn);z['fpr']=100*z.fp/(z.fp+z.tn);z['precision']=100*z.tp/(z.tp+z.fp);z['transmission_recall']=100*z.active_transmission/z.transmission_frames;z['delay_ms']=1000*z.delay_sum/z.delay_count;return z
summary(r,['noise','snr','method']).to_csv(ROOT/'by_noise.csv',index=False);summary(r,['snr','method']).to_csv(ROOT/'summary.csv',index=False)
# held-out-speaker calibration: threshold to target <=5% of steady noise decisions in other speakers, separately by noise/SNR (known in this simulation)
cv=[]
for s,n,snr,d,scores,lab,quiet in loaded:
 train=[x for x in loaded if x[0]!=s and x[1]==n and x[2]==snr];
 if len(train)<2:continue
 for name,z in scores.items():
  neg=np.concatenate([x[4][name][x[6]] for x in train]); threshold=np.nextafter(np.quantile(neg,.95),np.inf); y=z>=threshold
  cv.append(dict(speaker=s,noise=n,snr=snr,method=name,threshold=threshold,tp=int(np.sum(y&lab)),fn=int(np.sum(~y&lab)),fp=int(np.sum(y&quiet)),tn=int(np.sum(~y&quiet))))
if cv:
 v=pd.DataFrame(cv);v.to_csv(ROOT/'calibrated_observations.csv',index=False); g=v.groupby(['snr','method'])[['tp','fn','fp','tn']].sum().reset_index();g['recall']=100*g.tp/(g.tp+g.fn);g['fpr']=100*g.fp/(g.fp+g.tn);g.to_csv(ROOT/'calibrated_summary.csv',index=False)
print('Completed mixtures:',len(loaded));print(summary(r,['snr','method']).query("method in ['pre_20ms','post_20ms','either_20ms','both_20ms','either_500ms','post_500ms','pre_500ms']")[['snr','method','recall','fpr','transmission_recall','missed','events','delay_ms','auc']].round(2).to_string(index=False))
