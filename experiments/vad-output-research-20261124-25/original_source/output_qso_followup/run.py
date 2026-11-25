from pathlib import Path
import sys
R=Path('/mnt/data/rfi_vad_screen'); O=Path(__file__).parent
sys.path.insert(0,str(R));import sweep as sw, neural
sys.path.insert(0,'/mnt/data/output_qso_pilot');from pilot import kp,legacy
import numpy as np,pandas as pd,scipy.signal as sg,soundfile as sf
from numba import njit
FS=8000;dt=.02;sw.P=[(70,70)]
N=['furnace',0,4,10,27,16]
def prep(task):
 n,contrast=task;dest=O/f'frames_{n}_{contrast}.npz'
 if dest.exists():return str(dest)
 clips=[np.load(f) for f in sorted((R/'speech').glob('*.npy'))];parts=[np.zeros(4*FS)];bounds=[];at=4*FS
 for j,(x,amp) in enumerate(zip(clips,[.05,.05*10**(-contrast/20),.05])):
  x=x/sw.rms(x)*amp;parts.append(x);bounds.append((at,at+len(x)));at+=len(x);gap=[2.,.7,6.][j];parts.append(np.zeros(round(gap*FS)));at+=round(gap*FS)
 clean=np.concatenate(parts).astype('float32')
 if n=='furnace':
  a,s=sf.read('/mnt/data/LiveAudio_2026-11-15_15-01-25_AF(1).wav',dtype='float32');a=sw.bp(sg.resample_poly(a,FS,s))
 else:a=np.load(R/'noise'/f'{n:02}.npy')
 a=np.tile(np.r_[a,a[::-1]],int(np.ceil(len(clean)/len(a)))+1)[:len(clean)].copy();a*=.05/sw.rms(a)*10**(-5/20)
 x=(clean+a)*10**(3/20);cf=sw.paths(x)[0];neural.df.reset();z=neural.df.process(np.pad(x,(0,800)),FS);z=z[320:320+len(x)];z=np.pad(z,(0,max(0,len(x)-len(z))));probs=sw.prob(np.stack([cf,z]));p=np.stack([kp(cf),kp(z),kp(x),kp(clean)]);L=min(p.shape[1],probs.shape[1]);p=p[:,:L];probs=probs[:,:L];t=(np.arange(L)*160+256)/FS;turn=[];ons=[]
 for a,b in bounds:
  m=(t>=a/FS)&(t<b/FS);l=m&(p[3]>max(p[3,m].max()*10**(-35/10),1e-10));turn.append(l);ons.append(l&(t<t[l][0]+.2))
 np.savez_compressed(dest,p=p,prob=probs,t=t,turn=turn,on=ons,bounds=bounds);return str(dest)
@njit
def ctrl(power,prob,protect,th,win,up,delay,depth,progressive):
 L=len(power);g=1.;target=1.;hist=np.zeros(win);i=0;count=0;total=0.;last=-10000;quiet=0;pause=0.;gs=np.ones(L);pg=np.ones(L)
 for j in range(L):
  if prob[j]>=th:
   if j-last>25:i=0;count=0;total=0.;hist[:]=0
   last=j;total+=power[j]-hist[i];hist[i]=power[j];i=(i+1)%win;count=min(count+1,win)
   if count>=5:target=10**(max(-12.,min(18.,-14+.691-10*np.log10(max(total/count,1e-20))))/20)
   g+=(target-g)*(1-np.exp(-.02/(up if target>g else .12)))
  quiet=0 if protect[j] else quiet+1
  if quiet<=delay:wanted=0.
  else:
   extra=depth*min(1.,(quiet-delay)*.02/1.5) if progressive else depth
   wanted=max(0.,20*np.log10(max(g,1e-10)))+extra
  pause+=(wanted-pause)*(1-np.exp(-.02/(.012 if wanted<pause else .20)));gs[j]=g;pg[j]=10**(-pause/20)
 return gs,pg
def db(x):return 10*np.log10(max(float(x),1e-20))-.691
def metrics(p,t,turn,on,bounds,g,pg):
 out=p*g*g*pg*pg;loud=[db(np.mean(out[m])) for m in turn];q=(t>=bounds[0,1]/FS+.25)&(t<bounds[1,0]/FS-.1);tail=(t>=bounds[2,1]/FS+2)&(t<bounds[2,1]/FS+5);early=turn[1]&(t<t[turn[1]][0]+1);gap=(t>=bounds[0,1]/FS)&(t<bounds[1,0]/FS)
 return dict(strong_lufs=loud[0],weak_lufs=loud[1],return_lufs=loud[2],weak_target_error=abs(loud[1]+14),operator_gap=abs(loud[0]-loud[1]),early_weak_lufs=db(np.mean(out[early])),pause_lufs=db(np.mean(out[q])),tail_lufs=db(np.mean(out[tail])),pause_gain_rise=max(0,20*np.log10(np.max(g[gap])/g[np.flatnonzero(gap)[0]])),weak_affected=100*np.mean(pg[turn[1]]<10**(-3/20)),onset_affected=100*np.mean(pg[on.any(axis=0)]<10**(-3/20)))
def analyze(dest):
 d=np.load(dest);n,co=Path(dest).stem.split('_')[1:];co=int(co);p,probs,t,turn,on,bounds=[d[k] for k in ['p','prob','t','turn','on','bounds']];rows=[]
 for a,b in [(0,0),(0,1),(1,1)]:
  pw=p[a];pr=probs[b];an=['CF','DPDF'][a];bn=['CF','DPDF'][b];th0=[.35,.5][b];base=dict(noise=n,contrast=co,audio=an,analysis=bn)
  def protection(th,buf,hold):
   hits=np.flatnonzero(pr>=th);v=np.zeros(len(pr)+1,dtype=np.int64);np.add.at(v,np.maximum(0,hits-buf),1);np.add.at(v,np.minimum(len(pr),hits+hold+1),-1);return np.cumsum(v[:-1])>0
  prot=protection(th0,50,25);g0=np.where(prot,1.,10**(-.5));ga=np.ones(len(pr))
  for j in range(1,len(pr)):ga[j]=ga[j-1]+(g0[j]-ga[j-1])*(1-np.exp(-dt/(.012 if g0[j]>ga[j-1] else .2)))
  g=legacy(pw,pr,p[2],ga);rows.append(dict(**base,method='legacy_approx',**metrics(pw,t,turn,on,bounds,g,ga)))
  for th in ([.2,.35,.5] if b==0 else [.35,.5,.65]):
   for buf in [25,50]:
    for hold in [10,25]:
     prot=protection(th,buf,hold)
     for win in [15,30]:
      for up in [.15,.45]:
       for delay in [0,15]:
        for dep in [10,20,30]:
         for prog in [False,True]:
          g,pg=ctrl(pw,pr,prot,th,win,up,delay,dep,prog);rows.append(dict(**base,method='candidate',th=th,buffer_ms=buf*20,hold_ms=hold*20,window_ms=win*20,up_ms=up*1000,delay_ms=delay*20,depth=dep,progressive=prog,**metrics(pw,t,turn,on,bounds,g,pg)))
 return rows
if __name__=='__main__':
 import concurrent.futures as f
 tasks=[(n,c) for n in N for c in [10,15]];rows=[]
 with f.ProcessPoolExecutor(max_workers=4,initializer=neural.setup) as ex:
  for k,x in enumerate(ex.map(prep,tasks),1):
   print('prepared',k,x,flush=True);rows+=analyze(x);pd.DataFrame(rows).to_csv(O/'observations.csv',index=False);print('evaluated',k,flush=True)
