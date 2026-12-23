import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
import sys,pathlib,inspect,hashlib,json,tarfile,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'furnace_stability'));sys.path.insert(0,str(ROOT/'furnace_wrr'))
from mixed import *
from run import counts,init
import run
ROOT=pathlib.Path(__file__).resolve().parent
from concurrent.futures import ProcessPoolExecutor
from collections import deque
src=inspect.getsource(notch_run.py_func).replace('def notch_run(', 'def optimized_run(').replace('M[l]>.002','M[l]>.05')
exec(src,globals())
SNRS=[-10,-5,0,5,10];WTS=np.array([.1,.325,.325,.2,.05]);LEAD=3*FS

def solar_source():
 p=ROOT.parent/'Solar noise 2a.mp4';z=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','f32le','-ac','1','-ar',str(FS),'-']),dtype='<f4').astype(float)[4800:-4800];return bp(z)
def loop(z,n,shift=0):
 ov=4800;v=np.roll(z,shift);out=v.copy();r=np.linspace(0,1,ov)
 while len(out)<n:out=np.concatenate((out[:-ov],out[-ov:]*(1-r)+v[:ov]*r,v[ov:]))
 return out[:n]
# Lead-only fixed-bank prototype; based on published collective detector, not exact streaming code.
NFFT=32768;OFF=np.arange(0,60,.5);GRID=OFF[:,None]+np.arange(3,59)[None,:]*60;GRID=np.concatenate([GRID,GRID+24],axis=1);VALID=(GRID>=250)&(GRID<=2950)
HZ=FS/NFFT;K=np.clip(np.rint(GRID/HZ).astype(int),20,NFFT//2-20);FLANKS=np.array([-9,-8,-7,-6,-5,5,6,7,8,9])
def acquire(x):
 hist=None;pending=[]
 for end in range(NFFT,LEAD+1,4800):
  a=np.abs(fft.rfft(x[end-NFFT:end]*np.blackman(NFFT)))/NFFT;hist=a if hist is None else .55*hist+.45*a
  db=20*np.log10(hist+1e-12);peak=np.maximum.reduce([db[K-1],db[K],db[K+1]]);floor=np.median(db[K[:,:,None]+FLANKS],axis=2);prom=peak-floor
  score=np.sum(np.clip(prom,0,16)*VALID,axis=1)/VALID.sum(1);support=np.sum((prom>=7)&VALID,axis=1)/VALID.sum(1)
  i=int(np.argmax(score));freq=GRID[i];good=(prom[i]>=7)&VALID[i];edges=np.linspace(250,2950,6);bands=sum(np.sum(good&(freq>=a)&(freq<b))>=3 for a,b in zip(edges[:-1],edges[1:]))
  if score[i]>=4.5 and support[i]>=.35 and bands>=4:pending=(pending+[float(OFF[i])])[-3:]
  else:pending=[]
  if len(pending)==3 and max(abs((v-pending[-1]+30)%60-30) for v in pending)<=1:
   idx=np.flatnonzero(good);rank=np.argsort(-(10**(peak[i,idx]/10)-10**(floor[i,idx]/10)))[:60];f=[]
   for j in idx[rank]:
    k=K[i,j]+int(np.argmax(db[K[i,j]-1:K[i,j]+2]))-1;den=db[k-1]-2*db[k]+db[k+1];delta=np.clip(.5*(db[k-1]-db[k+1])/den,-.5,.5) if abs(den)>1e-9 else 0.;f.append((k+delta)*HZ)
   return np.array(sorted(f)),end,float(OFF[i]),float(score[i]),float(support[i])
 return np.array([]),None,None,None,None

def solar_apply(x,f,start):
 if not len(f):return x.copy()
 sos=[]
 for hz in f:
  w=2*np.pi*hz/FS;a=np.sin(w)*8/(2*hz);b0=1/(1+a);b1=-2*np.cos(w)/(1+a);sos.append([b0,b1,b0,1,b1,(1-a)/(1+a)])
 y=s.sosfilt(np.asarray(sos),x[start:]);g=np.minimum(1,np.arange(len(y))/(.15*FS));z=x.copy();z[start:]+=g*(y-x[start:]);return z

def acoustic():
 old=pd.read_csv(ROOT/'furnace_wrr'/'counts.csv');refs=old.drop_duplicates('utterance').set_index('utterance').reference.to_dict();clips=select()[:2];fn=noise();sn=solar_source();print('clips',[(a,b) for a,b,c in clips], 'solar duration',len(sn)/FS,flush=True)
 for sp,uid,a in clips:
  st=np.pad(a,(LEAD,FS));sl=slice(LEAD,LEAD+len(a));pa=slice(LEAD+len(a)+FS//4,None);f0=fn[-len(st):];f0=f0/rms(f0[sl]);s0=loop(sn,len(st),int(sp)*31);s0=s0/rms(s0[sl]);
  for mode,n,arms in [('mixed',f0+s0,['off','solar','furnace','solar_then_furnace','furnace_then_solar']),('furnace_only',f0,['off','solar']),('solar_only',s0,['off','furnace'])]:
   for snr in SNRS:
    z=n*rms(a)/rms(n[sl])*10**(-snr/20);x=st+z;x*=min(1,.95/np.max(abs(x)));h=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest()
    f,start,offset,score,support=acquire(x);q=settings(x,4,8);F=lambda v:optimized_run(v,*q,384,FS);S=lambda v:solar_apply(v,f,start) if start is not None else v.copy();sol=S(x);fur=F(x)
    outputs={'off':x,'solar':sol,'furnace':fur,'solar_then_furnace':F(sol),'furnace_then_solar':S(fur)}
    for arm in arms:
     y=outputs[arm];meta=dict(speaker=sp,utterance=uid,condition=mode,snr=snr,method=arm,reference=refs[uid],input_sha256=h,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),solar_teeth=len(f),lock_s=start/FS if start else None,offset_hz=offset,score=score,support=support,mean_furnace_teeth=float(np.count_nonzero(q[0])/len(q[0])),pause_att_db=20*np.log10(rms(x[pa])/rms(y[pa])))
     yield meta,y[sl].astype('float32')

def recognize(job):
 meta,y=job;seg,_=run.model.transcribe(s.resample_poly(y,1,3).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en');hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp);r=dict(meta,hypothesis=hyp,N=N,H=H,S=S,D=D,I=I);p=ROOT/'cases'/f"{meta['utterance']}_{meta['condition']}_{meta['snr']}_{meta['method']}.json";tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(r));tmp.replace(p);return r

def main():
 (ROOT/'cases').mkdir(exist_ok=True)
 with ProcessPoolExecutor(max_workers=3,initializer=init) as pool:
  pending=deque();it=iter(acoustic());k=0
  for _ in range(6):
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
  while pending:
   r=pending.popleft().result();k+=1
   if k%5==0:print('done',k,r['utterance'],r['condition'],r['snr'],flush=True)
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
 d=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'cases').glob('*.json'))]);assert len(d)==90 and (d.H+d.S+d.D==d.N).all();assert d.groupby(['utterance','condition','snr']).input_sha256.nunique().eq(1).all();d.to_csv(ROOT/'counts.csv',index=False);g=d.groupby(['condition','method','snr'])[['N','H','S','D','I']].sum();g['WRR']=100*g.H/g.N;g['IR']=100*g.I/g.N;g.to_csv(ROOT/'per_snr.csv');rows=[]
 for (cond,arm),a in d.groupby(['condition','method']):
  b=g.loc[(cond,arm)].reindex(SNRS);rows.append(dict(condition=cond,method=arm,cases=len(a),WRR=float(b.WRR@WTS),IR=float(b.IR@WTS),pause_att_db=float(a.groupby('snr').pause_att_db.mean().reindex(SNRS)@WTS),solar_locks=int(a.lock_s.notna().sum()),avg_solar_teeth=a.solar_teeth.mean()))
 pd.DataFrame(rows).to_csv(ROOT/'summary.csv',index=False);print(pd.DataFrame(rows).to_string(index=False),flush=True)
if __name__=='__main__':main()
