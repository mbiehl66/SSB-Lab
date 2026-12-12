from pathlib import Path
import json,csv
import numpy as np
from eval_lib import *
from optimize import BASE,apply,analyze,atten
P=Path(__file__).parent
ps=[r['power'] for r in json.loads((P/'profile.json').read_text())['levels']];cs=build_cases('/mnt/data','dev',8)[4:];rows=[]
for c in cs:
 for snr in SNR_LIST:
  s,n=mixture(c,snr,1);a=analyze(s,n,256);o=c['offset']
  for i,p in enumerate(ps):
   sp,np_=apply(s,n,{**BASE,'power':p},a);rows.append(dict(case=c['id'],snr=snr,level=i+1,power=p,noise=atten(n[o:],np_[o:]),speech=atten(s[o:],sp[o:])))
 with (P/'acoustic.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
summary=[]
for snr in SNR_LIST:
 for i,p in enumerate(ps):
  r=[x for x in rows if x['snr']==snr and x['level']==i+1];summary.append(dict(snr=snr,level=i+1,power=p,noise=np.mean([x['noise'] for x in r]),speech=np.mean([x['speech'] for x in r])))
with (P/'acoustic_summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
for snr in SNR_LIST:
 r=[x['noise'] for x in summary if x['snr']==snr];print(snr,'noise increments min/max',np.min(np.diff(r)),np.max(np.diff(r)))
