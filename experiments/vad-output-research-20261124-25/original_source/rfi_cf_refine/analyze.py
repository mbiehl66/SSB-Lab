import numpy as np,pandas as pd
from pathlib import Path
from scipy.ndimage import maximum_filter1d
R=Path(__file__).resolve().parent
P=[(0,0),(60,0),(80,0),(0,60),(0,80),(60,60),(60,70),(60,80),(70,60),(70,70),(70,80),(80,60),(80,70),(80,80)]
inv=pd.read_csv(R/'inventory.csv').set_index('id'); rec=[]; raw=[]; out=[]
for f in sorted((R/'frames').glob('*.npz')):
 i,s,snr=map(int,f.stem.split('_'));d=dict(np.load(f));d.update(id=i,speaker=s,snr=snr);raw.append(d)
for d in raw:
 p=d['p'];d['hold']=maximum_filter1d(p,size=25,axis=1,origin=12,mode='nearest')
for d in raw:
 i,s,v=d['id'],d['speaker'],d['snr']; lab,quiet,on=d['lab'],d['quiet'],d['onset']; typ=inv.loc[i,'screen_class']
 # each score calibrated on the other two speakers for same capture; and all other captures (same SNR).
 a=[k['hold'][:,k['quiet']] for k in raw if k['id']==i and k['snr']==v and k['speaker']!=s];b=[k['hold'][:,k['quiet']] for k in raw if k['id']!=i and k['snr']==v];c=[k['hold'][:,k['quiet']] for k in raw if k['id']!=i and k['snr']==v and inv.loc[k['id'],'screen_class']==typ]
 thresholds={'within':np.quantile(np.concatenate(a,axis=1),.95,axis=1),'other_recordings':np.quantile(np.concatenate(b,axis=1),.95,axis=1),'other_same_class':np.quantile(np.concatenate(c,axis=1),.95,axis=1),'fixed':np.full(len(P),.5)}
 for j,(m,t) in enumerate(P):
  for method,thr in thresholds.items():
   hit=d['hold'][j]>thr[j];rec.append(dict(id=i,speaker=s,snr=v,category=typ,mask=m,spectral=t,method=method,threshold=thr[j],tp=int((hit&lab).sum()),pos=int(lab.sum()),fp=int((hit&quiet).sum()),neg=int(quiet.sum())))
  # 500 ms trailing hold plus 1000 ms lookahead. 20 ms frame envelope, 12 ms reopen, 200 ms close.
  for th in [.35,.5,.65]:
   # maximum over next 50 frames and current trailing hold. Delayed audio uses this future information.
   h=d['hold'][j]; future=maximum_filter1d(h,size=46,origin=-23,mode='nearest');target=np.where(future>=th,1.,10**(-10/20));g=np.empty(len(target));last=1.
   for k,z in enumerate(target):last+= (z-last)*(1-np.exp(-.02/(.012 if z>last else .2)));g[k]=last
   for listening,pp in [('raw',d['power'][0]),('same_cf',d['power'][j])]:
    out.append(dict(id=i,speaker=s,snr=v,category=typ,mask=m,spectral=t,threshold=th,listening=listening,noise_before=pp[quiet].sum(),noise_after=(pp*g*g)[quiet].sum(),speech_affected=int(((g<10**(-3/20))&lab).sum()),speech_n=int(lab.sum()),on_affected=int(((g<10**(-3/20))&on).sum()),on_n=int(on.sum())))
f=pd.DataFrame(rec);f.to_csv(R/'detection_observations.csv',index=False)
# recording-weighted summary (equal weights for each capture after pooling speaker frames)
def detect(g):
 a=f.groupby(g+['id'],as_index=False)[['tp','pos','fp','neg']].sum();a['recall']=100*a.tp/a.pos;a['fpr']=100*a.fp/a.neg;return a.groupby(g,as_index=False)[['recall','fpr']].mean()
for group,name in [(['snr','method','mask','spectral'],'detection_summary'),(['category','snr','method','mask','spectral'],'detection_by_class')]:detect(group).to_csv(R/(name+'.csv'),index=False)
f['recall']=100*f.tp/f.pos;f['fpr']=100*f.fp/f.neg;f.groupby(['id','snr','method','mask','spectral'],as_index=False)[['recall','fpr']].mean().merge(inv.reset_index()[['id','file']],on='id').to_csv(R/'detection_by_recording.csv',index=False)
o=pd.DataFrame(out);o.to_csv(R/'output_observations.csv',index=False)
for group,name in [(['snr','mask','spectral','threshold','listening'],'output_summary'),(['category','snr','mask','spectral','threshold','listening'],'output_by_class')]:
 a=o.groupby(group+['id'],as_index=False)[['noise_before','noise_after','speech_affected','speech_n','on_affected','on_n']].sum();a['noise_db']=10*np.log10(a.noise_before/a.noise_after);a['speech_pct']=100*a.speech_affected/a.speech_n;a['onset_pct']=100*a.on_affected/a.on_n;a.groupby(group,as_index=False)[['noise_db','speech_pct','onset_pct']].mean().to_csv(R/(name+'.csv'),index=False)
print('mixtures',len(raw),'repeated',sum(x['looped'] for x in raw));print('DETECTION');a=pd.read_csv(R/'detection_summary.csv');print(a[a.method=='within'].pivot(index=['mask','spectral'],columns='snr',values='recall').round(1));print('OTHER');print(a[a.method=='other_recordings'].pivot(index=['mask','spectral'],columns='snr',values=['recall','fpr']).round(1));print('CLASS at -10');a=pd.read_csv(R/'detection_by_class.csv');print(a[(a.method=='within')&(a.snr==-10)].pivot(index=['mask','spectral'],columns='category',values='recall').round(1));print('OUTPUT -10');a=pd.read_csv(R/'output_summary.csv');print(a[(a.snr==-10)&(a.threshold==.5)&(a.listening=='raw')][['mask','spectral','noise_db','speech_pct','onset_pct']].round(2).to_string(index=False))
