from pathlib import Path
import json,pandas as pd,numpy as np
ROOT=Path(__file__).resolve().parent
weights=pd.Series({-10:.1,-5:.325,0:.325,5:.2,10:.05})
methods=['off','original','12k_8ms','12k_16ms','12k_32ms']
d=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'cases').glob('*.json'))]); assert not d.duplicated(['utterance','snr','method']).any(); assert ((d.H+d.S+d.D)==d.N).all(); assert (d.groupby(['utterance','snr']).input_sha256.nunique()==1).all()
complete=d.groupby(['utterance','snr']).method.nunique();print('rows',len(d),'matched',sum(complete==5));keep=complete[complete==5].index;d=d.set_index(['utterance','snr']).loc[keep].reset_index();d.to_csv(ROOT/'counts.csv',index=False)
a=d.groupby(['method','snr'])[['N','H','S','D','I']].sum();a['WRR']=100*a.H/a.N;a['IR']=100*a.I/a.N;a.to_csv(ROOT/'per_snr.csv');print(a.round(3).to_string())
out=[]
for m in methods:
 if m not in a.index.get_level_values(0):continue
 g=a.loc[m];out.append({'method':m,'weighted_WRR':(g.WRR*weights).sum() if len(g)==5 else float('nan'),'weighted_IR':(g.IR*weights).sum() if len(g)==5 else float('nan'),'cases':len(d[d.method==m])})
summary=pd.DataFrame(out);summary.to_csv(ROOT/'summary.csv',index=False);print(summary.to_string(index=False))
