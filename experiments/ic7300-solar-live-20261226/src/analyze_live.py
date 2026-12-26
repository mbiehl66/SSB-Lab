import pathlib,csv,json
import numpy as np
P=pathlib.Path(__file__).resolve().parent.parent.parent/'live7300/results'
rows=list(csv.DictReader((P/'live_counts.csv').open()))
assert len(rows)==640 and all(int(r['N'])==sum(int(r[k]) for k in ['H','S','D']) for r in rows)
sp=sorted({r['speaker'] for r in rows});sn=[-10,-5,0,5,10];w=np.array([.1,.325,.325,.2,.05])
rng=np.random.default_rng(20261226);draw=rng.integers(0,len(sp),(10000,len(sp)))
summary=[];contrasts=[]
for start in [4,15,26,47,'all']:
 data={}
 for m in ['nr','old_fixed','phase_fixed','phase_fast']:
  a=np.zeros((len(sp),5,3))
  for r in rows:
   if r['method']==m and (start=='all' or int(r['start_s'])==start):
    a[sp.index(r['speaker']),sn.index(int(r['snr']))]+=[int(r[k]) for k in ['N','H','I']]
  assert (a[:,:,0]>0).all()
  def calc(v):
   z=v.sum(axis=-3);return 100*np.sum(w*z[...,1]/z[...,0],axis=-1)
  z=a.sum(axis=0)
  data[m]=(calc(a),calc(a[draw]))
  summary.append(dict(start_s=start,method=m,WRR=data[m][0],IR=100*np.dot(w,z[:,2]/z[:,0])))
 for m,b in [('phase_fast','old_fixed'),('phase_fast','phase_fixed'),('phase_fast','nr')]:
  lo,hi=np.quantile(data[m][1]-data[b][1],[.025,.975])
  contrasts.append(dict(start_s=start,contrast=m+' minus '+b,delta_pp=data[m][0]-data[b][0],low95=lo,high95=hi))
for name,rs in [('live_summary.csv',summary),('live_contrasts.csv',contrasts)]:
 with (P/name).open('w',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=list(rs[0]));wr.writeheader();wr.writerows(rs)
for r in summary:print(r['start_s'],r['method'],round(r['WRR'],2),round(r['IR'],2))
for r in contrasts:
 if r['start_s']=='all':print(r)
