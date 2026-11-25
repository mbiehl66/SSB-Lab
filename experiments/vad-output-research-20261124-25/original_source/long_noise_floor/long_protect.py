from pathlib import Path
import sys,itertools
import numpy as np,pandas as pd
from scipy.ndimage import maximum_filter1d,uniform_filter1d
from numba import njit
O=Path(__file__).parent; G=O.parent/'qso_gap_experiment';sys.path.insert(0,str(G));from replay import speechgain,gate
DT=.02;FS=8000
@njit
def track(raw,cf,prob,ratio,tc):
 n=len(raw); r=np.zeros(n); c=np.zeros(n); valid=np.zeros(n,np.bool_); count=0;ready=False; r0=0.;c0=0.
 for j in range(n):
  quiet=prob[j]<.1 and ratio[j]<-70
  count=count+1 if quiet else 0
  if count>=15:
   if not ready:r0=raw[j];c0=cf[j];ready=True
   else:
    a=1-np.exp(-DT/tc);r0+=a*(raw[j]-r0);c0+=a*(cf[j]-c0)
  r[j]=r0;c[j]=c0;valid[j]=ready
 return r,c,valid
@njit
def longgain(g,base,cf,guard,noise,valid,wait,target,maxextra,pre,tc):
 n=len(g);future=np.zeros(n,np.int64);nxt=n+1000
 for j in range(n-1,-1,-1):
  if guard[j]:nxt=j
  future[j]=nxt-j
 extra=0.;quiet=0;out=np.ones(n)
 for j in range(n):
  if guard[j] or not valid[j]:quiet=0
  elif noise[j]:quiet+=1
  else:quiet=max(0,quiet-2)
  want=0.
  if quiet*DT>=wait and future[j]>pre:
   estimate=10*np.log10(max(cf[j]*g[j]**2*base[j]**2,1e-20))-.691
   want=min(maxextra,max(0.,estimate-target))
  extra+=(want-extra)*(1-np.exp(-DT/(.012 if want<extra else tc)))
  out[j]=base[j]*10**(-extra/20)
 return out

def run(f,split,splice=False):
 d=np.load(f);p,pr,t,turn,on,b=[d[k] for k in ['p','prob','t','turn','on','bounds']];noise,contrast=f.stem.split('_')[1:];
 if splice:
  j=np.searchsorted(t,b[1,0]/FS); ix=np.where((t>=b[2,1]/FS+1)&(t<b[2,1]/FS+5.5))[0]; idx=np.r_[np.arange(j),ix,np.arange(j,len(t))];p=p[:,idx];pr=pr[:,idx];turn=turn[:,idx];on=on[:,idx];t=t[0]+np.arange(len(idx))*DT;b=b.copy();b[1:]+=len(ix)*160
 raw=uniform_filter1d(p[2],5,origin=2,mode='nearest');cf=uniform_filter1d(p[0],5,origin=2,mode='nearest');ratio=maximum_filter1d(10*np.log10(np.maximum(p[1],1e-20)/np.maximum(p[2],1e-20)),3,origin=1,mode='nearest');g=speechgain(p[0],pr[0]);rdb=10*np.log10(np.maximum(raw,1e-20));static=np.median(rdb[(t>=2)&(t<3.9)])
 q=(t>=b[0,1]/FS+.25)&(t<b[1,0]/FS-.1);short=(t>=b[1,1]/FS+.1)&(t<b[2,0]/FS-.1);tail=(t>=b[2,1]/FS+2)&(t<b[2,1]/FS+5);weak=turn[1];speech=turn.any(axis=0);onset=on.any(axis=0)
 db=lambda a:10*np.log10(max(float(np.mean(a)),1e-20))-.691
 rows=[]
 def record(pg,profile,tc=0,wait=0,target=0,cap=0,margin=0):
  out=p[0]*g*g*pg*pg; rows.append(dict(split=split,splice=splice,noise=noise,contrast=int(contrast),profile=profile,tc=tc,wait=wait,target=target,cap=cap,margin=margin,pause=db(out[q]),short=db(out[short]),tail=db(out[tail]),weak=db(out[weak]),weak_affected=100*np.mean(pg[weak]<10**(-3/20)),speech_affected=100*np.mean(pg[speech]<10**(-3/20)),onset_affected=100*np.mean(pg[onset]<10**(-3/20)),weak_onset_affected=100*np.mean(pg[on[1]]<10**(-3/20)),weak_loss=-10*np.log10(np.mean(pg[weak]**2)),tail_peak=db(np.array([np.quantile(out[tail],.95)]))))
 def hybrid(guard):return np.minimum(gate(g,guard,35,5,15,20,0),np.maximum(gate(g,guard,15,5,15,20,3),10**(-2.5/20)))
 prev=(pr[0]>=.2)|(pr[1]>=.2);record(gate(g,prev,50,10,40,20,3,True),'legacy');staticguard=(pr[1]>=.2)|(ratio>=-65)|((pr[0]>=.2)&(rdb-static>=1));base=hybrid(staticguard);record(base,'hybrid_static')
 for tc in [1.,3.,6.]:
  rf,cfloor,valid=track(raw,cf,pr[1],ratio,tc);excess=10*np.log10(np.maximum(raw,1e-20)/np.maximum(rf,1e-20));adaptive=(pr[1]>=.2)|(ratio>=-65)|((pr[0]>=.2)&((excess>=1)|~valid));ab=hybrid(adaptive);record(ab,'hybrid_adaptive',tc)
  for margin in [1.,3.,6.]:
   for persistence in [5,8]:
    # Short residual spikes need corroboration; neural VAD remains immediate.
    rr=(ratio>=-65).astype(float); persistent=uniform_filter1d(rr,10,origin=4,mode='nearest')>=persistence/10-1e-8
    guard=(pr[1]>=.2)|persistent|((pr[0]>=.35)&((excess>=margin)|~valid));quiet=(pr[1]<.1)&~persistent&(excess<margin)
    for wait,target,cap,pre in itertools.product([1.5,2.,2.5],[-50.,-55.],[25.,35.],[40,45,48]):
     # independent ceiling: does not follow the short-gap gate as it opens and closes
     independent=longgain(g,np.ones_like(ab),cfloor,guard,quiet,valid,wait,target,cap,pre,.25)
     pg=np.minimum(ab,independent);record(pg,f'robust{persistence}_pre{pre*20}',tc,wait,target,cap,margin)
 return rows
if __name__=='__main__':
 rows=[]
 for split,src in [('development',G/'development_frames'),('validation',G/'holdout')]:
  for f in sorted(src.glob('frames_*.npz')):
   for splice in [False,True]:rows+=run(f,split,splice)
   print(split,f.name,len(rows),flush=True)
  pd.DataFrame(rows).to_csv(O/'protected_observations.csv',index=False)
 a=pd.DataFrame(rows);keys=['split','splice','profile','tc','wait','target','cap','margin'];s=a.groupby(keys,as_index=False).mean(numeric_only=True);s.to_csv(O/'protected_summary.csv',index=False)
