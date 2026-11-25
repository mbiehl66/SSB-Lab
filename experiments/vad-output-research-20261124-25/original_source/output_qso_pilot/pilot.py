from pathlib import Path
import sys
R=Path('/mnt/data/rfi_vad_screen'); O=Path(__file__).resolve().parent
sys.path.insert(0,str(R));import sweep as sw
import numpy as np,pandas as pd,scipy.signal as sg
from scipy.ndimage import maximum_filter1d
FS=8000;dt=.02

def db(p):return 10*np.log10(max(1e-16,p))
def kp(x):
 y=sg.resample_poly(x,6,1);y=sg.lfilter([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,.73248077421585],y);y=sg.lfilter([1,-2,1],[1,-1.99004745483398,.99007225036621],y);return np.mean(y[:len(y)//960*960].reshape(-1,960)**2,axis=1)
def gate(p):
 h=maximum_filter1d(p,25,origin=12,mode='nearest');f=maximum_filter1d(h,46,origin=-23,mode='nearest');g=[];a=1.
 for v in f:
  z=1. if v>=.35 else 10**(-.5);a+=(z-a)*(1-np.exp(-dt/(.012 if z>a else .2)));g.append(a)
 return np.array(g)
def legacy(p,pr,ref,g):
 # isolated 20 ms approximation of current downstream LUFS logic, not full output worklet
 gain=target=1.;buf=[];powers=[];trace=[];lastvalid=-1000;fast=floor=base=1e-7;hang=0
 for j,(q,v,r,a) in enumerate(zip(p,pr,ref,g)):
  fast+=(r-fast)*(1-np.exp(-dt/.045));base+=(fast-base)*(1-np.exp(-dt/.75));floor+=(fast-floor)*(1-np.exp(-dt/(.3 if fast<floor else 3.)))
  if j>30 and (fast/max(floor,1e-10)>2.2 or db(fast/max(base,1e-10))>.3):hang=12
  else:hang=max(0,hang-1)
  speaking=v>.2 or hang>0
  if j-lastvalid>150:target=1.
  if target<=gain or speaking:gain+=(target-gain)*(1-np.exp(-dt/(1.5 if target>gain else .15)))
  trace.append(gain);powers.append(q*a*a*gain*gain)
  if len(powers)==20:
   ms=np.mean(powers);powers=[];buf=(buf+[ms if db(ms)-.691>-70 else 0.])[-8:];nz=np.array([z for z in buf if z>0]);
   if len(nz) and (v>.2 or ms>1e-5):
    m=nz[nz>=nz.mean()*.1].mean();target=10**(np.clip(20*np.log10(gain)-14-(db(m)-.691),-12,18)/20);lastvalid=j
 return np.array(trace)
def candidate(p,pr,g,oracle=None):
 gain=target=1.;hist=[];trace=[];last=-999
 for j,(q,v,a) in enumerate(zip(p,pr,g)):
  active=(v>=.35 if oracle is None else oracle[j]) and a>.8
  if active:
   if j-last>25:hist=[]
   last=j;hist.append(q);hist=hist[-30:]
   if len(hist)>=6:target=10**(np.clip(-14-(db(np.mean(hist))-.691),-12,18)/20)
   gain+=(target-gain)*(1-np.exp(-dt/(.45 if target>gain else .15)))
  trace.append(gain)
 return np.array(trace)
def one(i,contrast):
 clips=[np.load(f) for f in sorted((R/'speech').glob('*.npy'))];parts=[np.zeros(4*FS)];bounds=[];at=4*FS
 for j,(x,amp) in enumerate(zip(clips,[.05,.05*10**(-contrast/20),.05])):
  x=x/sw.rms(x)*amp;parts.append(x);bounds.append((at,at+len(x)));at+=len(x);gap=[2.,.7,4.][j];parts.append(np.zeros(round(gap*FS)));at+=round(gap*FS)
 clean=np.concatenate(parts).astype('float32');n=np.load(R/'noise'/f'{i:02}.npy');noise=np.tile(np.r_[n,n[::-1]],int(np.ceil(len(clean)/len(n)))+1)[:len(clean)].copy();noise*=.05/sw.rms(noise)*10**(-5/20)
 mix=clean+noise;sw.P=[(70,70)];y=sw.paths(mix)[0];prob=sw.prob(y[None])[0];p=kp(y);r=kp(mix);c=kp(clean);L=min(len(p),len(prob));p,r,c=p[:L],r[:L],c[:L];prob=prob[:L];t=(np.arange(L)*160+256)/FS;g0=gate(prob);lab=np.zeros(L,dtype=bool);turn=[]
 for a,b in bounds:
  m=(t>=a/FS)&(t<b/FS);label=m&(c>max(c[m].max()*10**(-35/10),1e-10));lab|=label;turn.append(label)
 gap=(t>=bounds[0][1]/FS)&(t<bounds[1][0]/FS);midgap=gap&(t>=bounds[0][1]/FS+.25)&(t<bounds[1][0]/FS-.25);q=(t>=bounds[2][1]/FS+1)&(t<bounds[2][1]/FS+3)
 methods={'fixed':np.ones(L),'legacy_lufs_approx':legacy(p,prob,r,g0),'speech_only':candidate(p,prob,g0),'oracle_speech_only':candidate(p,prob,g0,oracle=lab)}
 methods['speech_only_pause_cap']=methods['speech_only'].copy()
 rows=[]
 for name,g in methods.items():
  # Fade out stored positive speech gain only during sustained gate closure.
  # Keep the stored gain unchanged, so the next detected operator can use it.
  weight=np.zeros(L);run=0;w=0.
  if name=='speech_only_pause_cap':
   for k,a in enumerate(g0):
    run=run+1 if a<.5 else 0
    z=1. if run>=25 else 0.
    w+=(z-w)*(1-np.exp(-dt/(.2 if z>w else .012)));weight[k]=w
  effective_gate=g0/np.maximum(1,g)**weight
  out=p*g*g*effective_gate**2;loud=[db(np.mean(out[m]))-.691 for m in turn]
  rows.append(dict(id=i,contrast=contrast,method=name,strong_lufs=loud[0],weak_lufs=loud[1],return_lufs=loud[2],weak_target_error=abs(loud[1]+14),strong_weak_gap=loud[0]-loud[1],pause_gain_rise=max(0,20*np.log10(g[gap].max()/g[np.flatnonzero(gap)[0]])),pause_output_lufs=db(np.mean(out[midgap]))-.691,tail_lufs=db(np.mean(out[q]))-.691,weak_gate_damage_pct=100*np.mean(effective_gate[turn[1]]<10**(-3/20)),weak_detect_pct=100*np.mean(prob[turn[1]]>=.35)))
 return rows
if __name__=='__main__':
 sw.init();rows=[]
 for i in [1,4,8,10,16,27]:
  for contrast in [10,15]:
   rows+=one(i,contrast);pd.DataFrame(rows).to_csv(O/'observations.csv',index=False)
 f=pd.DataFrame(rows);f.groupby(['contrast','method'],as_index=False).mean(numeric_only=True).to_csv(O/'summary.csv',index=False);print(f.groupby(['contrast','method'])[['strong_weak_gap','weak_lufs','weak_target_error','pause_gain_rise','pause_output_lufs','tail_lufs','weak_gate_damage_pct','weak_detect_pct']].mean().round(2).to_string())
