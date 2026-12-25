"""Matched 8 kHz factorial replay. Run from any directory; see README."""
import os
os.environ['OMP_NUM_THREADS']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import ctypes, csv, io, json, pathlib, subprocess, zipfile, time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import scipy.signal as s
import soundfile as sf
from faster_whisper import WhisperModel
import dsp as d
import solar_detector as sd
ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parent
CORPUS=pathlib.Path(os.environ.get('SSB_CORPUS',str(BASE/'project_sources/01-SSB_LibriSpeech_FLAC_part_04.zip')))
MODEL=os.environ.get('SSB_MODEL','/tmp/ssb_model')
FURN=os.environ.get('SSB_FURNACE','/tmp/af_furnace.wav')
SOLAR=os.environ.get('SSB_SOLAR','/tmp/solar2.mp4')
ANCH=[-10,-5,0,5,10]
WTS=[.1,.325,.325,.20,.05]
METHODS=['off','F','S','R','FS','FR','SR','FSR','FSR_r5','FSR_r11']
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def sha(x):return d.sha(x)
def bp(x):return d.bp(x,48000)
def audio48(path):
 if path.lower().endswith('.wav'):
  x,fs=sf.read(path);return s.resample_poly(x,48000//np.gcd(fs,48000),fs//np.gcd(fs,48000))
 return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',path,'-f','f32le','-ac','1','-ar','48000','pipe:1']),dtype='<f4').astype(float)
def corpus():
 z=zipfile.ZipFile(CORPUS);names={pathlib.Path(n).stem:n for n in z.namelist() if n.endswith('.flac')}
 rows=csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/utterance_boundaries.csv').decode()))
 ban={'260','7021','2830','3570','121','5639','8230','237','4992','5142','2961','4446','1284','61'}
 out=[];seen=set()
 for r in rows:
  cid=r['clip_id'];sp=cid.split('_')[1];a=float(r['start_s']);b=float(r['end_s'])
  if not cid.startswith('test_') or sp in seen or sp in ban or r['scored']!='1' or not 4.5<=b-a<=12 or b>45 or len(r['reference_text'].split())<12:continue
  x,fs=sf.read(io.BytesIO(z.read(names[cid])));x=x[round(a*fs):round(b*fs)]
  x=bp(s.resample_poly(x,48000//np.gcd(fs,48000),fs//np.gcd(fs,48000)));x=s.resample_poly(x,1,6);x*=.05/rms(x)
  out.append((sp,r['utterance_id'],r['reference_text'],x));seen.add(sp)
  if len(out)==8:break
 assert len(out)==8
 return out
def loop(x,n,offset):
 x=np.roll(x,offset%len(x));out=x.copy();k=4800;w=np.linspace(0,1,k)
 while len(out)<n:out=np.r_[out[:-k],out[-k:]*(1-w)+x[:k]*w,x[k:]]
 return out[:n]
def lock(x):
 streak=0;last=None
 for end in range(4096,len(x)+1,800):
  off,ok,_,teeth,_=sd.detect(x[end-4096:end],4096)
  streak=(streak+1 if last is not None and sd.err(off,last)<=1 else 1) if ok else 0
  last=off
  if streak>=3:return end,teeth
 return None
def solar(x):
 lk=lock(x)
 if lk is None:return x.copy(),-1,0
 end,teeth=lk;y=x.copy();z=sd.bank(x[end:],teeth[:60])
 fade=np.minimum(1,np.arange(len(z))/(.15*8000));y[end:]+=fade*(z-x[end:])
 return y,end/8000,len(teeth)
def furnace(x):
 p=d.settings(x,8000,1024,16)
 return d.run(x,*p,128,8000)
def nr(x,level):
 win=s.windows.hann(256,sym=False)
 _,_,X=s.stft(x,fs=8000,window=win,nperseg=256,noverlap=192,boundary='zeros',padded=True)
 X=np.ascontiguousarray(X.T,dtype=np.complex64);Y=np.empty_like(X)
 lib.batch(X.ctypes.data,Y.ctypes.data,len(X),level)
 _,y=s.istft(Y.T,fs=8000,window=win,nperseg=256,noverlap=192,boundary=True)
 return y[:len(x)].astype(float)
def init():
 global model,lib
 model=WhisperModel(MODEL,device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
 lib=ctypes.CDLL(str(ROOT/'nr.so'));lib.batch.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint]
def score(y,ref):
 seg,_=model.transcribe(s.resample_poly(y.astype('float32'),2,1),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en',without_timestamps=True,max_new_tokens=64)
 hyp=' '.join(v.text.strip() for v in seg);return hyp,d.count(ref,hyp)
def job(args):
 kind,sp,uid,ref,clean,noise_f,noise_s,idx,snr=args
 lead=80000;tail=24000;st=np.pad(clean,(lead,tail));n=len(st);sl=slice(lead,lead+len(clean))
 f=noise_f[(160000+idx*64000):(160000+idx*64000+n)].copy()
 so=s.resample_poly(loop(noise_s,n*6,idx*17771),1,6)[:n]
 if kind=='furnace':noise=f
 elif kind=='solar':noise=so
 else:noise=f/rms(f[sl])+so/rms(so[sl])
 noise*=rms(st[sl])/rms(noise[sl])*10**(-snr/20)
 assert len(noise)==len(st) and len(clean)<12*8000
 x=st+noise;gain=min(1,.95/np.max(abs(x)));x*=gain
 f_only=furnace(x);s_only,sl0,nt0=solar(x);fs,sl1,nt1=solar(f_only)
 bases={'off':x,'F':f_only,'S':s_only,'FS':fs}
 outputs={**bases}
 for a,b in [('R','off'),('FR','F'),('SR','S'),('FSR','FS')]:outputs[a]=nr(bases[b],8)
 outputs['FSR_r5']=nr(fs,5);outputs['FSR_r11']=nr(fs,11)
 rows=[];cache={}
 for method in METHODS:
  y=outputs[method];key=sha(y[sl])
  if key not in cache:cache[key]=score(y[sl],ref)
  hyp,(N,H,S,D,I)=cache[key]
  pause=slice(len(y)-16000,len(y)-1000)
  rows.append(dict(condition=kind,speaker=sp,utterance=uid,snr=snr,method=method,N=N,H=H,S=S,D=D,I=I,hypothesis=hyp,reference=ref,input_sha=sha(x),output_sha=sha(y),pause_att=20*np.log10(rms(x[pause])/rms(y[pause])),solar_lock_raw_s=sl0,solar_lock_after_f_s=sl1,teeth_raw=nt0,teeth_after_f=nt1))
 return rows
def summarize(rows,out):
 assert all(r['N']==r['H']+r['S']+r['D'] for r in rows)
 assert len(rows)==8*5*3*len(METHODS)
 with open(out/'counts.csv','w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda r:(r['condition'],r['speaker'],r['snr'],r['method'])))
 summary=[];anchors=[]
 for kind in ['furnace','solar','mixed']:
  for method in METHODS:
   vals=[];irs=[];pa=[]
   for snr in ANCH:
    g=[r for r in rows if r['condition']==kind and r['method']==method and r['snr']==snr]
    N=sum(r['N'] for r in g);H=sum(r['H'] for r in g);I=sum(r['I'] for r in g)
    vals.append(H/N);irs.append(I/N);pa.append(np.mean([r['pause_att'] for r in g]))
    anchors.append(dict(condition=kind,method=method,snr=snr,N=N,H=H,I=I,WRR=100*H/N,IR=100*I/N))
   summary.append(dict(condition=kind,method=method,WRR=100*np.dot(WTS,vals),IR=100*np.dot(WTS,irs),pause_att=np.dot(WTS,pa)))
 for name,rs in [('summary.csv',summary),('anchors.csv',anchors)]:
  with open(out/name,'w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
 print(json.dumps(summary,indent=2),flush=True)
def main():
 global CORPUS
 out=ROOT/'results_v3';out.mkdir(exist_ok=True)
 c=corpus();f=bp(audio48(FURN));f=s.resample_poly(f,1,6)
 so=bp(audio48(SOLAR))
 print('speakers',[(x[0],x[1]) for x in c],flush=True)
 jobs=[(kind,sp,uid,ref,x,f,so,idx,snr) for idx,(sp,uid,ref,x) in enumerate(c) for kind in ['mixed','furnace','solar'] for snr in ANCH]
 rows=[];start=time.monotonic()
 with ProcessPoolExecutor(max_workers=6,initializer=init) as pool:
  futs={pool.submit(job,j):i for i,j in enumerate(jobs)}
  for fut in as_completed(futs):
   rs=fut.result();rows.extend(rs)
   (out/f'checkpoint_{futs[fut]:03d}.json').write_text(json.dumps(rs))
   print('completed',len(rows)//len(METHODS),len(jobs),'seconds',round(time.monotonic()-start),flush=True)
 summarize(rows,out)
if __name__=='__main__':main()
