import os
os.environ['OMP_NUM_THREADS']='1';os.environ['OPENBLAS_NUM_THREADS']='1'
from characterize import load, sources, ROOT,FS
import scipy.signal as s, scipy.ndimage as nd, scipy.fft as fft, numpy as np, soundfile as sf, pathlib, csv, hashlib, json, re, time
from numba import njit
from concurrent.futures import ProcessPoolExecutor
from faster_whisper import WhisperModel
SNR=[-10,-5,0,5,10]; WEIGHTS=[.10,.325,.325,.20,.05]; METHODS=['off','notch','profile','modulated']
# 250–2950 Hz common speech and noise channel.
BP=s.butter(6,[250,2950],fs=FS,btype='bandpass',output='sos')
def bp(x):return s.sosfiltfilt(BP,x)
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
@njit
def notch_run(x, freqs, widths, depths, hop, fs):
 # archived RxFrontEnd setNotches matching, fading and persistent DF-II states;
 # fixed chosen order by score; 60-slot cap including retiring slots.
 F=np.zeros(60); W=np.zeros(60); D=np.zeros(60); M=np.zeros(60); Z1=np.zeros(60); Z2=np.zeros(60); n=0; out=np.zeros_like(x); alpha=1-np.exp(-1/(fs*.03))
 for j in range(len(freqs)):
  f2=np.zeros(60);w2=np.zeros(60);d2=np.zeros(60);m2=np.zeros(60);z12=np.zeros(60);z22=np.zeros(60);claimed=np.zeros(60,np.bool_);n2=0
  for k in range(freqs.shape[1]):
   f=freqs[j,k];w=widths[j,k];d=depths[j,k]
   if f<=0:break
   match=-1
   for l in range(n):
    if not claimed[l] and abs(F[l]-f)<max(16,min(W[l],w)*.25):match=l;break
   f2[n2]=f;w2[n2]=w;d2[n2]=d
   if match>=0:
    claimed[match]=True;m2[n2]=M[match];z12[n2]=Z1[match];z22[n2]=Z2[match]
   n2+=1
  for l in range(n):
   if not claimed[l] and M[l]>.002 and n2<60:
    f2[n2]=F[l];w2[n2]=W[l];m2[n2]=M[l];z12[n2]=Z1[l];z22[n2]=Z2[l];n2+=1
  F=f2;W=w2;D=d2;M=m2;Z1=z12;Z2=z22;n=n2
  b0=np.zeros(n);b1=np.zeros(n);a2=np.zeros(n)
  for k in range(n):
   ww=2*np.pi*F[k]/fs;a=np.sin(ww)*W[k]/(2*F[k]);b0[k]=1/(1+a);b1[k]=-2*np.cos(ww)/(1+a);a2[k]=(1-a)/(1+a)
  for t in range(j*hop,min((j+1)*hop,len(x))):
   y=x[t]
   for k in range(n):
    M[k]+=alpha*(D[k]-M[k]);ny=b0[k]*y+Z1[k];Z1[k]=b1[k]*y-b1[k]*ny+Z2[k];Z2[k]=b0[k]*y-a2[k]*ny;y+=(ny-y)*.95*M[k]
   out[t]=y
 return out
@njit
def detect(db,hz):
 freq=np.zeros((len(db),48));width=np.zeros_like(freq);depth=np.zeros_like(freq)
 for j in range(len(db)):
  row=db[j]; candidates=np.zeros((len(row),3));nc=0
  for k in range(max(3,int(np.ceil(800/hz))),min(len(row)-3,int(2950/hz))+1):
   v=row[k]
   if v<-110 or v<=row[k-1] or v<row[k+1]:continue
   vals=np.empty(17)
   for l in range(17):vals[l]=row[k+l-8]
   floor=np.median(vals);dep=v-floor
   if dep<4:continue
   half=floor+dep*.5;a=k;b=k;maxb=max(2,round(60/hz))
   while a>1 and a>=k-maxb and row[a-1]>=half:a-=1
   while b<len(row)-2 and b<=k+maxb and row[b+1]>=half:b+=1
   w=max(hz,(b-a+1)*hz)
   if w>60:continue
   den=row[k-1]-2*v+row[k+1];frac=max(-.5,min(.5,.5*(row[k-1]-row[k+1])/den)) if abs(den)>1e-6 else 0
   candidates[nc,0]=(k+frac)*hz;candidates[nc,1]=w;candidates[nc,2]=dep;nc+=1
  order=np.argsort(-candidates[:nc,2]);n=0;chosen=np.zeros(48)
  for k in order:
   f,w,dep=candidates[k];ok=True
   for l in range(n):
    if abs(freq[j,l]-f)<=max(18,chosen[l]*.5,w*.5):ok=False;break
   if ok:
    freq[j,n]=round(f*100)/100;chosen[n]=w;width[j,n]=max(8,min(80,w*2+4));depth[j,n]=max(.35,min(1,dep/8));n+=1
    if n==48:break
 return freq,width,depth

def notch_settings(x):
 n=4096;h=384;z=np.pad(x,(n,0)); frames=np.lib.stride_tricks.sliding_window_view(z,n)[::h][:int(np.ceil(len(x)/h))];mag=abs(fft.rfft(frames*np.blackman(n),axis=1))/n;mag=s.lfilter([.8],[1,-.2],mag,axis=0);db=20*np.log10(mag+1e-12);return detect(db,FS/n)

def stft(x):
 n=1024;h=128;w=s.windows.hann(n,sym=False);pad=np.pad(x,(n,n));fr=np.lib.stride_tricks.sliding_window_view(pad,n)[::h];return fft.rfft(fr*w,axis=1), (np.arange(len(fr))*h-n/2)/FS,w,h

def inverse(Z,w,h,length):
 fr=fft.irfft(Z,axis=1)*w;out=np.zeros((len(fr)-1)*h+len(w));den=np.zeros_like(out)
 for j,v in enumerate(fr):out[j*h:j*h+len(w)]+=v;den[j*h:j*h+len(w)]+=w*w
 return (out/np.maximum(den,1e-12))[len(w):len(w)+length]

def get_masks(X,t,mod):
 P=abs(X)**2;train=(t>=.1)&(t<=2.85);N=P[train].mean(0);# fixed noise estimate from lead only
 env=np.sqrt(P[:,17:63].sum(1)); et=t[train];e=env[train]; freqs=np.arange(10,25,.025); score=abs(np.exp(-2j*np.pi*freqs[:,None]*et)@(e-e.mean()))**2; freq=freqs[np.argmax(score)];ratio=score.max()/np.median(score)
 phase=(t*freq)%1; # harmonic phase-dependent PSD, circular smoothing, conservative shrinkage
 B=12;ix=np.floor(B*phase).astype(int);bank=np.array([P[train&(ix==i)].mean(0) if np.any(train&(ix==i)) else N for i in range(B)]);bank=nd.gaussian_filter1d(bank,1,axis=0,mode='wrap');pred=bank[ix];pred=.65*pred+.35*N if ratio>=12 else np.broadcast_to(N,P.shape)
 est=pred if mod else N[None,:]; sm=nd.uniform_filter1d(P,size=5,axis=0,mode='nearest');gain=np.clip(1-.85*est/(sm+1e-12),.12,1)**.5;gain=nd.gaussian_filter1d(gain,.7,axis=1);return gain,float(freq),float(ratio)

def counts(ref,hyp):
 a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower());d=[[(0,0,j) for j in range(len(b)+1)]]
 for i,aa in enumerate(a,1):
  row=[(0,i,0)];prev=d[-1]
  for j,bb in enumerate(b,1):
   q=prev[j-1];sub=(q[0]+(aa!=bb),q[1],q[2]);q=prev[j];dele=(q[0],q[1]+1,q[2]);q=row[j-1];ins=(q[0],q[1],q[2]+1);row.append(min([sub,dele,ins],key=sum))
  d.append(row)
 S,D,I=d[-1][-1];return len(a),len(a)-S-D,S,D,I

def select_speech():
 out=[]
 for split,ids in [('dev-clean',['2277','1462']),('test-clean',['6930','121'])]:
  for sp in ids:
   folder=ROOT/'speech'/'LibriSpeech'/split/sp
   for p in sorted(folder.rglob('*.trans.txt')):
    for line in p.read_text().splitlines():
     uid,ref=line.split(' ',1);f=p.parent/(uid+'.flac');info=sf.info(f)
     if 4.5<=info.duration<=6.5 and len(ref.split())>=12:
      a,sr=sf.read(f);a=bp(s.resample_poly(a,FS//sr,1));a=a*.05/rms(a);out.append((split,sp,uid,ref,a));break
    else:continue
    break
 return out

def initialize():
 global model;model=WhisperModel(str(ROOT/'model'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
def score(job):
 meta,y=job;seg,_=model.transcribe(s.resample_poly(y,1,3).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en');hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp);return dict(meta,hypothesis=hyp,N=N,H=H,S=S,D=D,I=I)

def main():
 import pandas as pd
 prior=pd.read_csv(ROOT/'counts_corrupt.csv',keep_default_na=False);ac=pd.read_csv(ROOT/'acoustic_original.csv',keep_default_na=False)
 key=lambda r:(str(r['speaker']),int(r['recording']),int(r['snr']),r['method'])
 old={};acmap={key(r):r for r in ac.to_dict('records')}
 for r in prior.to_dict('records'):
  try:
   a=acmap[key(r)]
   if all(str(r[k])==str(a[k]) for k in ['utterance','reference','input_sha256','output_sha256','cohort']) and tuple(int(r[z]) for z in ['N','H','S','D','I'])==counts(r['reference'],r['hypothesis']):old[key(r)]=dict(a,**{k:r[k] for k in ['hypothesis','N','H','S','D','I']})
  except Exception:pass
 spwant=os.environ['SP'];niwant=int(os.environ['REC']);recovered={k:v for k,v in old.items() if k[0]==spwant and k[1]==niwant}
 jobs=[];noise=[bp(load(name)[4800:-4800]) for name in sources];speakers=select_speech();print('speakers',[(a,b,c,len(e)/FS) for a,b,c,d,e in speakers],flush=True)
 # 3 s lead, no looping; validation uses temporally different portions of each capture.
 for split,sp,uid,ref,a in speakers:
  if sp!=spwant:continue
  lead=3*FS;tail=FS;size=lead+len(a)+tail;target=np.pad(a,(lead,tail));cohort='dev' if split=='dev-clean' else 'validation'
  for ni,src in enumerate(noise,1):
   if ni!=niwant:continue
   start=0 if cohort=='dev' else len(src)-size;v=src[start:start+size].copy();assert len(v)==size
   for snr in SNR:
    if all((sp,ni,snr,m) in recovered for m in METHODS):continue
    b=v*(rms(a)/rms(v[lead:lead+len(a)]))*10**(-snr/20);x=target+b;scale=min(1,.95/np.max(abs(x)));x*=scale;st=target*scale;bn=b*scale
    z,t,w,h=stft(x);zs,*_=stft(st);zn,*_=stft(bn);params=notch_settings(x)
    results={'off':(x,st,bn,0,0),'notch':tuple(notch_run(vv,*params,384,FS) for vv in (x,st,bn))+(0,0)}
    for method in ['profile','modulated']:
     g,f,q=get_masks(z,t,method=='modulated');results[method]=tuple(inverse(zz*g,w,h,len(x)) for zz in (z,zs,zn))+(f,q)
    for method,(y,sy,ny,f,q) in results.items():
     if (sp,ni,snr,method) in recovered:continue
     sl=slice(lead,lead+len(a));pause=slice(lead+len(a)+int(.25*FS),len(x));ratio=10*np.log10((rms(sy[sl])/rms(ny[sl]))**2);meta=dict(cohort=cohort,speaker=sp,utterance=uid,reference=ref,recording=ni,source_start_s=start/FS,snr=snr,method=method,input_sha256=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest(),output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),pause_att=20*np.log10(rms(x[pause])/rms(y[pause])),speech_att=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain=ratio-snr,modulation_hz=f,modulation_peak_ratio=q);jobs.append((meta,y[sl]));
    print(cohort,sp,ni,snr,flush=True)
 print('cached',len(recovered),'rerun',len(jobs),flush=True)
 if jobs:
  with ProcessPoolExecutor(max_workers=4,initializer=initialize) as pool:
   for r in pool.map(score,jobs,chunksize=1):
    assert r['input_sha256']==acmap[key(r)]['input_sha256'] and r['output_sha256']==acmap[key(r)]['output_sha256']
    recovered[key(r)]=r
 assert len(recovered)==20 and all(r['N']==r['H']+r['S']+r['D'] for r in recovered.values())
 with_write(ROOT/f'block_{spwant}_{niwant}.csv',[recovered[k] for k in sorted(recovered)])
 print('VERIFIED',spwant,niwant,len(recovered),flush=True)

def with_write(p,rows):
 with open(p,'w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize():
 import pandas as pd
 d=pd.read_csv(ROOT/'counts.csv');rows=[]
 for (cohort,rec,method),g in d.groupby(['cohort','recording','method']):
  gg=g.groupby('snr');a=gg[['N','H']].sum();w=np.array([WEIGHTS[SNR.index(k)] for k in a.index]);rows.append(dict(cohort=cohort,recording=rec,method=method,cases=len(g),weighted_WRR=100*np.dot(w,a.H/a.N),pause_att=np.dot(w,gg.pause_att.mean()),speech_att=np.dot(w,gg.speech_att.mean()),snr_gain=np.dot(w,gg.snr_gain.mean())))
 with_write(ROOT/'summary.csv',rows);print(pd.DataFrame(rows).to_string(index=False))
if __name__=='__main__':main()
