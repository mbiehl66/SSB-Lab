import csv,json,sys,time
from pathlib import Path
import numpy as np
from optimize import BASE,apply,analyze,atten
from eval_lib import *
P=Path(__file__).parent
# Fixed monotone family. Anchor SNRs at 5 dB intervals; interpolate exponent on a linear dial-SNR axis.
anchor_snr=np.array([-10,-5,0,5,10,15]); anchor_power=np.array([2.2,1.5,1.1,.75,.4,.15]); levels=np.arange(1,16); snrs=np.linspace(15,-10,15); powers=np.interp(snrs,anchor_snr,anchor_power)
profiles=[dict(level=int(l),calibration_snr=float(z),power=float(p),**{k:v for k,v in BASE.items() if k!='power'}) for l,z,p in zip(levels,snrs,powers)]
(P/'profile.json').write_text(json.dumps(dict(status='provisional acoustic calibration',anchor_snr=anchor_snr.tolist(),anchor_power=anchor_power.tolist(),levels=profiles),indent=2))
cs=build_cases('/mnt/data','dev',8)[4:]; rows=[]
# Compare each setting across all 6 fixed anchors and at its own intended input SNR.
for c in cs:
 o=c['offset'];
 for snr in SNR_LIST:
  s,n=mixture(c,snr,1); a=analyze(s,n,256)
  for q in profiles:
   ps,pn=apply(s,n,q,a); rows.append(dict(case=c['id'],speaker=c['speaker'],seed=1,level=q['level'],snr=snr,power=q['power'],noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:])))
 for q in profiles:
  s,n=mixture(c,q['calibration_snr'],1);ps,pn=apply(s,n,q);rows.append(dict(case=c['id'],speaker=c['speaker'],seed=1,level=q['level'],snr=q['calibration_snr'],power=q['power'],noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:])))
 # Avoid duplicates at endpoints from two sets by labelling first as grid and latter diagonal.
 print('speaker',c['speaker'],len(rows),flush=True)
 # write incrementally
 with (P/'observations.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
summary=[]
for q in profiles:
 def m(snr,k):return float(np.mean([r[k] for r in rows if r['level']==q['level'] and abs(r['snr']-snr)<1e-9]))
 summary.append(dict(level=q['level'],calibration_snr=q['calibration_snr'],power=q['power'],noise_at_0=m(0,'noise_att_db'),speech_at_0=m(0,'speech_att_db'),noise_at_target=m(q['calibration_snr'],'noise_att_db'),speech_at_target=m(q['calibration_snr'],'speech_att_db')))
with (P/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0].keys());w.writeheader();w.writerows(summary)
print('finished',len(rows))
