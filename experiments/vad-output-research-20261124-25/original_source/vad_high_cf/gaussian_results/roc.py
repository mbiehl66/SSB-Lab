import numpy as np,pandas as pd,pathlib
from scipy.ndimage import maximum_filter1d
R=pathlib.Path(__file__).resolve().parent.parent;rows=[]
for f in list((R/'gaussian_frames').glob('*.npz'))+list((R.parent/'vad_cf_sweep'/'frames').glob('*_gaussian_*.npz')):
 s,n,v,p=f.stem.split('_');
 if not p.startswith('0-'):continue
 d=dict(np.load(f));z=maximum_filter1d(d['p'],size=26,origin=12,mode='constant');rows.append((s,int(v),p,z[d['lab']],z[d['quiet']]))
out=[]
for v,p in sorted(set((v,p) for s,v,p,_,_ in rows)):
 ds=[(pos,neg) for s,vv,pp,pos,neg in rows if (vv,pp)==(v,p)]
 if len(ds)!=6:continue
 pos=np.concatenate([a for a,b in ds]);neg=np.concatenate([b for a,b in ds]);th=np.nextafter(np.quantile(neg,.95),np.inf);out.append(dict(snr=v,profile=p,threshold=th,recall=100*np.mean(pos>=th),fpr=100*np.mean(neg>=th)))
d=pd.DataFrame(out);d.to_csv(R/'gaussian_results/empirical_roc.csv',index=False);print(d.pivot(index='profile',columns='snr',values='recall').round(2).to_string());print(d.pivot(index='profile',columns='snr',values='fpr').round(2).to_string())
