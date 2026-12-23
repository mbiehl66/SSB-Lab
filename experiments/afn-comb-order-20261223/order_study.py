"""Matched residual-order experiment; experimental, not production browser replay."""
import os
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',UCX_LOG_LEVEL='fatal')
from run_interaction import *
from itertools import permutations
from numba import njit
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import soundfile as sf
ROOT=pathlib.Path(__file__).resolve().parent
P=ROOT.parent/'project_sources'; IN=ROOT.parent/'input'
HOP=96; NAMES={'F':'furnace','S':'solar','A':'AFN'}
# AFN faithfully ports interface.html candidate and track rules; periodic causal Blackman analyser.
def afn(x):
 n=8192;hop=2400;hz=FS/n;threshold=14
 frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,(n,0)),n)[::hop][:int(np.ceil(len(x)/hop))]
 mag=abs(fft.rfft(frames*np.blackman(n),axis=1))/n
 db=20*np.log10(s.lfilter([.75],[1,-.25],mag,axis=0)+1e-12)
 q=np.zeros((len(db),8,3));tracks=[]
 radius=max(14,round(75/hz));flanks=np.array([j for j in range(-radius,radius+1,3) if abs(j)>4])
 for i,row in enumerate(db):
  ks=np.arange(max(3,int(np.ceil(250/hz))),min(len(row)-3,int(2950/hz)))
  ks=ks[(row[ks]>=-110)&(row[ks]>=row[ks-1])&(row[ks]>=row[ks+1])]
  ref=np.sort(row[ks[:,None]+flanks],axis=1)[:,len(flanks)//2]
  prom=row[ks]-ref;candidates=[]
  for k,floor,p in zip(ks[prom>=threshold],ref[prom>=threshold],prom[prom>=threshold]):
   v=row[k];den=row[k-1]-2*v+row[k+1];frac=np.clip(.5*(row[k-1]-row[k+1])/den,-.5,.5) if abs(den)>1e-6 else 0.
   half=floor+p*.5;a=k;b=k
   while a>k-18 and a>1 and row[a-1]>half:a-=1
   while b<k+18 and b<len(row)-2 and row[b+1]>half:b+=1
   w=min(55,max(3,(b-a+1)*hz));d=max(.2,min(1,(p-threshold+4)/15))
   candidates.append(((k+frac)*hz,p,w,d))
  chosen=[]
  for c in sorted(candidates,key=lambda c:-c[1]):
   if all(abs(v[0]-c[0])>max(14,c[2]) for v in chosen):chosen.append(c)
   if len(chosen)==20:break
  for t in tracks:t['matched']=False
  for f,p,w,d in chosen:
   opts=[t for t in tracks if not t['matched'] and abs(t['f']-f)<max(20,w)]
   if opts:
    t=min(opts,key=lambda z:abs(z['f']-f));t['f']=.7*t['f']+.3*f;t['w']=.7*t['w']+.3*w;t['d']=.75*t['d']+.25*d
    t['count']=1 if t['missed'] else min(15,t['count']+1)
    t['stable']=t['stable']+1 if not t['missed'] and abs(t['f']-f)<=7 and w<=18 and p>=threshold+8 else 0
    t['missed']=0;t['matched']=True
   else:tracks.append(dict(f=f,w=w,d=d,count=1,stable=int(w<=18 and p>=threshold+8),missed=0,matched=True))
  for t in tracks:
   if not t['matched']:t['missed']+=1;t['stable']=0
  tracks=[t for t in tracks if t['missed']<=4][:40]
  ready=sorted([t for t in tracks if (t['count']>=8 or t['stable']>=3) and t['missed']<=2],key=lambda t:-t['count'])[:8]
  for j,t in enumerate(ready):q[i,j]=[t['f'],t['w'],t['d']]
 return q

def detect_for(x,k):
 if k=='F':return np.stack(settings(x,4,8),axis=-1),384,1
 if k=='A':return afn(x),2400,2
 if k=='S':
  f,start,*_=acquire(x);q=np.zeros((2,60,3))
  if len(f):q[1,:len(f),0]=f;q[1,:len(f),1]=8;q[1,:len(f),2]=1
  return q,start or (len(x)+HOP),3

@njit
def build(qf,qa,qs,hs,nframes,mode):
 # Parallel list in app order AFN, solar, furnace, depth-sorted and deduplicated.
 # mode=0 independent stage (no cross dedup); 1 legacy 48; 2 same merger without cap.
 o=np.zeros((nframes,116,4))
 for i in range(nframes):
  rows=np.zeros((116,4));n=0
  for k in range(3):
   if k==0:q=qa;h=2400;kind=2
   elif k==1:q=qs;h=hs;kind=3
   else:q=qf;h=384;kind=1
   for j in range(q.shape[1]):
    v=q[min(len(q)-1,(i*HOP)//h),j]
    if v[0]<=0:break
    rows[n,:3]=v;rows[n,3]=kind;n+=1
  if mode:
   order=np.argsort(-rows[:n,2],kind='mergesort');cnt=0
   for z in order:
    v=rows[z];ok=True
    for j in range(cnt):
     if abs(o[i,j,0]-v[0])<=max(6,min(20,min(o[i,j,1],v[1])*.6)):ok=False;break
    if ok:
     o[i,cnt]=v;cnt+=1
     if mode==1 and cnt==48:break
  else:o[i,:n]=rows[:n]
 return o

@njit
def cascade(x,q):
 # Same engine in every arm, 0.03s wet adaptation, 0.95 strength,
 # 0.05 retire threshold. Exact source-kind identity and generous retirement headroom.
 cap=256;F=np.zeros(cap);W=np.zeros(cap);D=np.zeros(cap);M=np.zeros(cap);Z1=np.zeros(cap);Z2=np.zeros(cap);K=np.zeros(cap);n=0
 out=np.zeros_like(x);alpha=1-np.exp(-1/(FS*.03));peak=0
 for i in range(len(q)):
  f2=np.zeros(cap);w2=np.zeros(cap);d2=np.zeros(cap);m2=np.zeros(cap);z12=np.zeros(cap);z22=np.zeros(cap);k2=np.zeros(cap);claimed=np.zeros(cap,np.bool_);n2=0
  for v in q[i]:
   f,w,d,kind=v
   if f<=0:break
   match=-1;best=1e9
   for l in range(n):
    dist=abs(F[l]-f)
    if not claimed[l] and K[l]==kind and dist< (2 if kind==3 else max(16,min(W[l],w)*.25)) and dist<best:match=l;best=dist
   f2[n2]=f;w2[n2]=w;d2[n2]=d;k2[n2]=kind
   if match>=0:
    claimed[match]=True;m2[n2]=M[match];z12[n2]=Z1[match];z22[n2]=Z2[match]
   n2+=1
  for l in range(n):
   if not claimed[l] and M[l]>.05 and n2<cap:
    f2[n2]=F[l];w2[n2]=W[l];m2[n2]=M[l];z12[n2]=Z1[l];z22[n2]=Z2[l];k2[n2]=K[l];n2+=1
  F=f2;W=w2;D=d2;M=m2;Z1=z12;Z2=z22;K=k2;n=n2;peak=max(peak,n)
  b0=np.zeros(n);b1=np.zeros(n);a2=np.zeros(n)
  for j in range(n):
   ww=2*np.pi*F[j]/FS;a=np.sin(ww)*W[j]/(2*F[j]);b0[j]=1/(1+a);b1[j]=-2*np.cos(ww)/(1+a);a2[j]=(1-a)/(1+a)
  for t in range(i*HOP,min((i+1)*HOP,len(x))):
   y=x[t]
   for j in range(n):
    M[j]+=alpha*(D[j]-M[j]);ny=b0[j]*y+Z1[j];Z1[j]=b1[j]*y-b1[j]*ny+Z2[j];Z2[j]=b0[j]*y-a2[j]*ny;y+=(ny-y)*.95*M[j]
   out[t]=y
 return out,peak

EMPTY=np.zeros((1,1,3))
def filter_bank(x,det,mode=0):
 f=det.get('F',(EMPTY,384,1))[0];a=det.get('A',(EMPTY,2400,2))[0];so,hs,_=det.get('S',(EMPTY,FS,3))
 q=build(f,a,so,hs,int(np.ceil(len(x)/HOP)),mode);y,peak=cascade(x,q)
 return y,dict(mean_requested=float(np.count_nonzero(q[:,:,0])/len(q)),max_requested=int(np.max(np.count_nonzero(q[:,:,0],axis=1))),peak_states=peak,mean_A=float(np.mean(np.sum(q[:,:,3]==2,axis=1))),mean_S=float(np.mean(np.sum(q[:,:,3]==3,axis=1))),mean_F=float(np.mean(np.sum(q[:,:,3]==1,axis=1))))

def load(p):
 z=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','f32le','-ac','1','-ar',str(FS),'-']),dtype='<f4').astype(float)
 return bp(z[4800:-4800])
def clip_noise(z,n,offset):
 if len(z)>=n:return z[offset%(len(z)-n+1):offset%(len(z)-n+1)+n]
 return loop(z,n,offset%len(z))
def digest(x):return hashlib.sha256(x.astype('<f4').tobytes()).hexdigest()
def measure(meta,x,st,sl,pa,arms,asr=True):
 cache={'':(x,[])};dets={};results=[]
 def stage(seq):
  if seq in cache:return cache[seq]
  prev,stats=stage(seq[:-1]);k=seq[-1];q=detect_for(prev,k)
  if len(seq)==1:dets[k]=q
  y,m=filter_bank(prev,{k:q});m['stage']=k
  cache[seq]=(y,stats+[m]);return cache[seq]
 for method in arms:
  if method.startswith('parallel'):
   for k in 'FSA':stage(k)
   y,m=filter_bank(x,dets,1 if method=='parallel48' else 2);stats=[m]
  else:y,stats=stage('' if method=='off' else method)
  r=dict(meta,method=method,input_sha256=digest(x),output_sha256=digest(y),pause_att_db=20*np.log10(rms(x[pa])/rms(y[pa])),peak_states=max([v['peak_states'] for v in stats],default=0),max_requested=max([v['max_requested'] for v in stats],default=0),mean_A=sum(v['mean_A'] for v in stats),mean_S=sum(v['mean_S'] for v in stats),mean_F=sum(v['mean_F'] for v in stats),mean_requested=sum(v['mean_requested'] for v in stats))
  if asr:
   seg,_=run.model.transcribe(s.resample_poly(y[sl],1,3).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en')
   hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp);r.update(hypothesis=hyp,N=N,H=H,S=S,D=D,I=I)
  results.append(r)
 return results

def job(j):
 meta,x,st,sl,pa,arms=j
 p=ROOT/'order_cases'/f"{meta['condition']}_{meta['utterance']}_{meta['snr']}.json"
 if p.exists():return p.name
 rows=measure(meta,x,st,sl,pa,arms)
 p.write_text(json.dumps(rows));return p.name

def generate():
 clips=select()
 # Previously used 1320 and 1995; four other speakers for separate source pairings.
 refs={}
 with tarfile.open(P/'06-test-clean.tar.gz','r:gz') as tar:
  for m in tar:
   if m.name.endswith('.trans.txt'):
    for l in tar.extractfile(m).read().decode().splitlines():
     a,b=l.split(' ',1);refs[a]=b
 files={'solar1':P/'12-Solar-noise-1a.mp4','solar2':P/'15-Solar-noise-2a.mp4','furnace1':P/'13-Furnace-Noise-1.mp4','furnace2':P/'14-Furnace-noise-2a.mp4','furnace_new':next(IN.glob('*AF furnace.wav')),'regular_new':next(IN.glob('*AF noise.wav'))}
 noise={k:load(p) for k,p in files.items()}
 pd.DataFrame([dict(source=k,file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),duration_s=len(noise[k])/FS) for k,p in files.items()]).to_csv(ROOT/'order_sources.csv',index=False)
 arms=['off','F','S','A','FS','SF']+[''.join(v) for v in permutations('FSA')]+['parallel48','parallel_uncapped']
 controls=['off','F','S','A','FSA','SFA','parallel48','parallel_uncapped']
 # two source pairings (each two speakers), each with a known off-grid carrier;
 # no-carrier arms on first pairing to check false AFN activation.
 specs=[('mixed_new_carrier',('furnace_new','solar1','regular_new'),[2,3],True,arms),
        ('mixed_other_carrier',('furnace2','solar2','regular_new'),[4,5],True,arms),
        ('mixed_no_carrier',('furnace_new','solar1','regular_new'),[0,1],False,arms),
        ('regular_only',('regular_new',),[2,3],False,controls),
        ('solar_only',('solar1',),[4,5],False,controls),
        ('furnace_only',('furnace_new',),[0,1],False,controls),
        ('carrier_regular',('regular_new',),[0,1],True,controls)]
 for cond,keys,inds,tone,methods in specs:
  for ii in inds:
   sp,uid,a=clips[ii];st=np.pad(a,(LEAD,FS));sl=slice(LEAD,LEAD+len(a));pa=slice(LEAD+len(a)+FS//4,None);off=int(sp)*2311
   parts=[]
   for k in keys:
    z=clip_noise(noise[k],len(st),off);parts.append(z/rms(z[sl])*(.35 if len(keys)>1 and k=='regular_new' else 1.))
   if tone:
    f=1373.;z=np.sin(2*np.pi*f*np.arange(len(st))/FS);parts.append(z/rms(z[sl])*.75)
   n=sum(parts)
   for snr in SNRS:
    x=st+n*rms(a)/rms(n[sl])*10**(-snr/20);x*=min(1,.95/np.max(abs(x)))
    yield dict(condition=cond,utterance=uid,speaker=sp,snr=snr,reference=refs[uid],sources='+'.join(keys),carrier_hz=1373 if tone else 0),x,st,sl,pa,methods

def summarize():
 d=pd.DataFrame([r for p in sorted((ROOT/'order_cases').glob('*.json')) for r in json.loads(p.read_text())])
 assert (d.H+d.S+d.D==d.N).all();assert d.groupby(['condition','utterance','snr']).input_sha256.nunique().eq(1).all()
 d.to_csv(ROOT/'order_counts.csv',index=False)
 g=d.groupby(['condition','method','snr'])[['N','H','S','D','I']].sum();g['WRR']=100*g.H/g.N;g['IR']=100*g.I/g.N;g.to_csv(ROOT/'order_per_snr.csv')
 rows=[]
 for (cond,method),a in d.groupby(['condition','method']):
  b=g.loc[(cond,method)].reindex(SNRS)
  r=dict(condition=cond,method=method,cases=len(a),WRR=float(b.WRR@WTS),IR=float(b.IR@WTS),max_requested=a.max_requested.max(),peak_states=a.peak_states.max())
  for k in ['pause_att_db','mean_A','mean_F','mean_S']:r[k]=float(a.groupby('snr')[k].mean().reindex(SNRS)@WTS)
  rows.append(r)
 pd.DataFrame(rows).to_csv(ROOT/'order_summary.csv',index=False);print(pd.DataFrame(rows).round(2).to_string(index=False),flush=True)

def main():
 (ROOT/'order_cases').mkdir(exist_ok=True)
 print('compiling',flush=True);x=np.ones(4800)*.01;detect_for(x,'F');filter_bank(x,{'A':(EMPTY,2400,2)},1);print('compiled',flush=True)
 jobs=list(generate());print('jobs',len(jobs),'ASR',sum(len(j[-1]) for j in jobs),flush=True)
 # Submit all mixed conditions interleaved so a partial checkpoint spans conditions.
 with ProcessPoolExecutor(max_workers=7,initializer=init) as pool:
  futures=[pool.submit(job,j) for j in jobs]
  for i,f in enumerate(as_completed(futures),1):
   print('DONE',i,f.result(),flush=True)
   if i%5==0:summarize()
 summarize()
if __name__=='__main__':main()
