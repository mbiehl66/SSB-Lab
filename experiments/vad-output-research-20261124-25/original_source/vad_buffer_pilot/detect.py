from sweep import masks
from scipy.ndimage import maximum_filter1d
import numpy as np,pandas as pd,pathlib
ROOT=pathlib.Path(__file__).resolve().parent
rows=[]; data=[]
for engine,folder in [('raw','previous'),('DPDF','previous'),('CF','cf_frames')]:
 for f in sorted((ROOT/folder).glob('*.npz')):
  s,n,snr=f.stem.split('_');d=dict(np.load(f));
  if engine=='raw':d['lag']=0
  lab,quiet,onset=masks(d);z=d['p'] if engine=='raw' else d['q'];
  for hold in [0,200,500]:
   x=maximum_filter1d(z,size=hold//20+1,origin=(hold//20)//2,mode='constant') if hold else z
   data.append((engine,s,n,float(snr),hold,x,lab,quiet))
for e,s,n,snr,h,x,lab,quiet in data:
 train=np.concatenate([a[5][a[7]] for a in data if a[0]==e and a[1]!=s and a[2]==n and a[3]==snr and a[4]==h]);
 for typ,th in [('fixed',.5),('calibrated',np.nextafter(np.quantile(train,.95),np.inf))]:
  y=x>=th;rows.append(dict(engine=e,speaker=s,noise=n,snr=snr,hold=h,method=typ,threshold=th,tp=(y&lab).sum(),fn=(~y&lab).sum(),fp=(y&quiet).sum(),tn=(~y&quiet).sum()))
r=pd.DataFrame(rows);r.to_csv(ROOT/'detect_observations.csv',index=False)
for by,name in [([], 'summary'),(['noise'],'by_noise')]:
 g=r.groupby(by+['engine','snr','hold','method'])[['tp','fn','fp','tn']].sum().reset_index();g['recall']=100*g.tp/(g.tp+g.fn);g['fpr']=100*g.fp/(g.fp+g.tn);g.to_csv(ROOT/f'detect_{name}.csv',index=False)
