import csv,json,pathlib
import numpy as np
P=pathlib.Path(__file__).resolve().parent.parent/'results'
rows=sum([list(csv.DictReader((P/n).open())) for n in ['counts.csv','release_counts.csv','fast_counts.csv']],[])
snrs=[-10,-5,0,5,10];w=np.array([.1,.325,.325,.2,.05])
speakers=sorted({r['speaker'] for r in rows})
modes=['nr','fixed','reacquire','track','tune_reset','track_release','fast']
assert len(rows)==8*5*3*len(modes)
assert len({(r['condition'],r['speaker'],r['snr'],r['method']) for r in rows})==len(rows)
assert all(int(r['N'])==sum(int(r[k]) for k in ['H','S','D']) for r in rows)
rng=np.random.default_rng(20261225);draw=rng.integers(0,8,(10000,8))
summary=[];contrasts=[];latency=[]
for cond in ['stationary','drift','retune']:
 data={}
 for mode in modes:
  a=np.zeros((8,5,3))
  for r in rows:
   if r['condition']==cond and r['method']==mode:
    a[speakers.index(r['speaker']),snrs.index(int(r['snr']))]=[int(r[k]) for k in ['N','H','I']]
  assert (a[:,:,0]>0).all()
  def calc(b):
   z=b.sum(axis=-3);return 100*np.sum(w*z[...,1]/z[...,0],axis=-1)
  val=calc(a);boot=calc(a[draw]);data[mode]=(val,boot)
  z=a.sum(axis=0);summary.append(dict(condition=cond,method=mode,WRR=val,IR=100*np.sum(w*z[:,2]/z[:,0])))
 for m,b in [('reacquire','fixed'),('track','fixed'),('tune_reset','fixed'),('track_release','track'),('fast','track'),('fast','fixed'),('fast','nr'),('tune_reset','nr')]:
  d=data[m][1]-data[b][1];lo,hi=np.quantile(d,[.025,.975])
  contrasts.append(dict(condition=cond,contrast=m+' minus '+b,delta_pp=data[m][0]-data[b][0],low95=lo,high95=hi))
for mode in modes[1:]:
 a=[r for r in rows if r['condition']=='retune' and r['method']==mode]
 for t,off in [(10.812,50),(12.912,31)]:
  ds=[]
  for r in a:
   for tm,typ,f in json.loads(r['events']):
    if tm>=t and typ in ['lock','relock'] and abs((f-off+30)%60-30)<=1 and tm<t+2:
     ds.append(tm-t);break
  q=np.percentile(ds,[50,90,100]) if ds else [None]*3
  latency.append(dict(method=mode,tune_time=t,within_2s=len(ds),total=len(a),median_s=q[0],p90_s=q[1],max_s=q[2]))
for name,rs in [('all_summary.csv',summary),('all_contrasts.csv',contrasts),('latency.csv',latency)]:
 with (P/name).open('w',newline='') as f:
  wri=csv.DictWriter(f,fieldnames=list(rs[0]));wri.writeheader();wri.writerows(rs)
for r in summary:print(r['condition'],r['method'],round(r['WRR'],3),round(r['IR'],2))
for r in contrasts:
 if r['condition']=='retune':print(r)
for r in latency:print(r)
