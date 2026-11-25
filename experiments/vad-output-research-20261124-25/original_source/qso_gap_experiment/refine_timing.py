from pathlib import Path
import numpy as np,pandas as pd
from scipy.ndimage import maximum_filter1d,uniform_filter1d
from numba import njit
O=Path(__file__).parent;S=O.parent/'output_qso_followup';DT=.02;FS=8000
@njit
def speechgain(power,prob):
 n=len(power);g=1.;target=1.;hist=np.zeros(15);i=0;count=0;total=0.;last=-10000;gs=np.ones(n)
 for j in range(n):
  if prob[j]>=.35:
   if j-last>25:i=0;count=0;total=0.;hist[:]=0
   last=j;total+=power[j]-hist[i];hist[i]=power[j];i=(i+1)%15;count=min(count+1,15)
   if count>=5:target=10**(max(-12.,min(18.,-14+.691-10*np.log10(max(total/count,1e-20))))/20)
   g+=(target-g)*(1-np.exp(-.02/(.15 if target>g else .12)))
  gs[j]=g
 return gs
@njit
def gate(g,guard,pre,hold,confirm,depth,cap,legacy=False):
 n=len(g);a=np.zeros(n);b=np.zeros(n);k=-100000
 for j in range(n):
  if guard[j]:k=j
  a[j]=j-k
 k=n+100000
 for j in range(n-1,-1,-1):
  if guard[j]:k=j
  b[j]=k-j
 pause=0.;pg=np.ones(n);quiet=0
 for j in range(n):
  boost=max(0.,20*np.log10(max(g[j],1e-10)));q=a[j]-hold
  if legacy:
   quiet=0 if q<=0 or b[j]<=pre else quiet+1;sec=quiet*.02
   wanted=min(3.,boost+depth)*min(1.,sec/.2)+(boost+depth-min(3.,boost+depth))*min(1.,max(0.,sec-.8)/1.5)
  elif q<=0 or b[j]<=pre:wanted=0.
  else:
   enough=q+min(b[j]-pre,confirm)>=confirm
   wanted=min(cap,boost+depth)*min(1.,q*DT/.12)
   if enough:wanted+=(boost+depth-wanted)*min(1.,q*DT/.25)
  pause+=(wanted-pause)*(1-np.exp(-DT/(.012 if wanted<pause else .12)));pg[j]=10**(-pause/20)
 return pg

def guards(pr,r,e):
 for th in [.1,.2,.35]:
  union=(pr[0]>=th)|(pr[1]>=th);yield f'union{th}',union
  for rt in [-75,-65,-55]:
   residual=r>=rt;yield f'union{th}+df{rt}',union|residual
   yield f'corrob{th}_df{rt}',(pr[1]>=th)|residual|((pr[0]>=th)&(e>=1))
 for rt in [-75,-65,-55]:yield f'df{rt}',r>=rt

def evaluate(f):
 d=np.load(f);p,pr,t,turn,on,b=[d[k] for k in ['p','prob','t','turn','on','bounds']];noise,contrast=f.stem.split('_')[1:];base=dict(noise=noise,contrast=int(contrast));rows=[]
 r=10*np.log10(np.maximum(p[1],1e-20)/np.maximum(p[2],1e-20));r=maximum_filter1d(r,3,origin=1,mode='nearest')
 raw=10*np.log10(np.maximum(uniform_filter1d(p[2],5,origin=2,mode='nearest'),1e-20));e=raw-np.median(raw[(t>=2)&(t<3.9)])
 q=(t>=b[0,1]/FS+.25)&(t<b[1,0]/FS-.1);q2=(t>=b[1,1]/FS+.1)&(t<b[2,0]/FS-.1);tail=(t>=b[2,1]/FS+2)&(t<b[2,1]/FS+5);weak=turn[1];db=lambda x:10*np.log10(max(float(x),1e-20))-.691
 g=speechgain(p[0],pr[0]);out0=p[0]*g*g
 def rec(pg,guard,rule,pre,hold,confirm,depth,cap):
  out=out0*pg*pg;strong=db(out[turn[0]].mean());wl=db(out[weak].mean())
  rows.append(dict(**base,rule=rule,pre=pre,hold=hold,confirm=confirm,depth=depth,cap=cap,pause_lufs=db(out[q].mean()),short07_lufs=db(out[q2].mean()),tail_lufs=db(out[tail].mean()),weak_lufs=wl,operator_gap=abs(strong-wl),gap_reject=100*np.mean(~guard[q]),weak_guard=100*np.mean(guard[weak]),weak_affected=100*np.mean(pg[weak]<10**(-3/20)),weak_10=100*np.mean(pg[weak]<10**(-10/20)),weak_loss_db=-10*np.log10(np.mean(pg[weak]**2)),onset_affected=100*np.mean(pg[on.any(axis=0)]<10**(-3/20)),weak_onset_affected=100*np.mean(pg[on[1]]<10**(-3/20))))
 guard=(pr[0]>=.2)|(pr[1]>=.2);rec(gate(g,guard,50,10,40,20,3,True),guard,'previous',1000,200,800,20,3)
 for rule,guard in guards(pr,r,e):
  for pre in [20,25,30,35]:
   for hold in [5,10]:
    for conf in [10,15,20]:
     if pre+conf>50:continue
     for dep in [10,20]:
      for cap in [0,3]:
       rec(gate(g,guard,pre,hold,conf,dep,cap),guard,rule,pre*20,hold*20,conf*20,dep,cap)
 return rows
if __name__=='__main__':
 import sys
 rows=[];src=O/'holdout' if '--holdout' in sys.argv else S;sf='_timing_holdout' if '--holdout' in sys.argv else '_timing'
 for f in sorted(src.glob('frames_*.npz')):
  rows+=evaluate(f);print(f.name,len(rows),flush=True)
  pd.DataFrame(rows).to_csv(O/f'observations{sf}.csv',index=False)
 df=pd.DataFrame(rows);df.groupby(['rule','pre','hold','confirm','depth','cap'],as_index=False).mean(numeric_only=True).to_csv(O/f'summary{sf}.csv',index=False)
