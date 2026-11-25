import pandas as pd,numpy as np
from pathlib import Path
from scipy.ndimage import maximum_filter1d
R=Path(__file__).resolve().parent
P=[(0,0),(50,0),(70,0),(90,0),(0,50),(0,70),(0,90),(50,50),(50,70),(70,50),(70,70),(90,90)]
from collections import Counter
files=sorted((R/'df_frames').glob('*.npz'));counts=Counter(int(f.stem.split('_')[0]) for f in files);ids={k for k,v in counts.items() if v==9};d=[]
for f in files:
 i,s,v=map(int,f.stem.split('_'))
 if i not in ids:continue
 a=dict(np.load(f));cf=dict(np.load(R/'frames'/f.name));p=np.concatenate([cf['p'],a['p'][None]],axis=0);a['p']=p;a['hold']=maximum_filter1d(p,size=25,axis=1,origin=12,mode='nearest');a['power']=np.concatenate([cf['power'],a['power'][None]],axis=0);a.update(id=i,s=s,snr=v);d.append(a)
labels=[f'{m}/{s}' for m,s in P]+['DPDF'];rows=[];out=[]
for a in d:
 b=[q['hold'][:,q['quiet']] for q in d if q['id']!=a['id'] and q['snr']==a['snr']];thr=np.quantile(np.concatenate(b,axis=1),.95,axis=1);l=a['lab'];q=a['quiet'];o=a['onset']
 for j,name in enumerate(labels):
  hit=a['hold'][j]>thr[j];rows.append(dict(id=a['id'],speaker=a['s'],snr=a['snr'],path=name,tp=(hit&l).sum(),pos=l.sum(),fp=(hit&q).sum(),neg=q.sum()))
  h=maximum_filter1d(a['hold'][j],46,origin=-23,mode='nearest');z=np.where(h>=.5,1.,10**(-.5));g=[];last=1.
  for k in z:last+=(k-last)*(1-np.exp(-.02/(.012 if k>last else .2)));g.append(last)
  g=np.array(g);power=a['power'][j];out.append(dict(id=a['id'],speaker=a['s'],snr=a['snr'],path=name,noise_before=power[q].sum(),noise_after=(power*g*g)[q].sum(),speech_affected=((g<10**(-3/20))&l).sum(),speech_n=l.sum(),on_affected=((g<10**(-3/20))&o).sum(),on_n=o.sum(),raw_power=a['power'][0][q].sum()))
r=pd.DataFrame(rows);r.to_csv(R/'df_detection_observations.csv',index=False);r=r.groupby(['id','snr','path'],as_index=False)[['tp','pos','fp','neg']].sum();r['recall']=100*r.tp/r.pos;r['fpr']=100*r.fp/r.neg;r=r.groupby(['snr','path'],as_index=False)[['recall','fpr']].mean();r.to_csv(R/'df_detection_summary.csv',index=False)
o=pd.DataFrame(out);o.to_csv(R/'df_output_observations.csv',index=False);a=o.groupby(['id','snr','path'],as_index=False).sum(numeric_only=True);a['extra_db']=10*np.log10(a.noise_before/a.noise_after);a['total_db']=10*np.log10(a.raw_power/a.noise_after);a['speech_pct']=100*a.speech_affected/a.speech_n;a['onset_pct']=100*a.on_affected/a.on_n;a=a.groupby(['snr','path'],as_index=False)[['extra_db','total_db','speech_pct','onset_pct']].mean();a.to_csv(R/'df_output_summary.csv',index=False)
print('IDs:',sorted(ids),'mixtures',len(d));print(r[r.path.isin(['0/0','0/50','70/0','70/70','DPDF'])].round(2).to_string(index=False));print(a[a.path.isin(['0/0','0/50','70/0','70/70','DPDF'])].round(2).to_string(index=False))
