import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import csv,io,json,pathlib,zipfile,ctypes,subprocess,time,hashlib
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from scipy import signal as s
import soundfile as sf
from faster_whisper import WhisperModel
import dsp as d,tracking as tr,solar_detector as sd
ROOT=pathlib.Path(__file__).resolve().parent
P=ROOT.parent
CORPUS=P.parent/'project_sources/20-SSB_LibriSpeech_FLAC_part_04.zip'
ANCH=[-10,-5,0,5,10];W=[.1,.325,.325,.20,.05]
MODES=['nr','fixed','reacquire','track','tune_reset']
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def audio(name):
 return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(P/name),'-f','f32le','-ac','1','-ar','48000','pipe:1']),dtype='<f4').astype(float)
def corpus():
 z=zipfile.ZipFile(CORPUS);names={pathlib.Path(n).stem:n for n in z.namelist() if n.endswith('.flac')}
 rs=csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/utterance_boundaries.csv').decode()))
 ban={'260','7021','2830','3570','121','5639','8230','237','4992','5142','2961','4446','1284','61'}
 seen=set()
 out=[]
 for r in rs:
  cid=r['clip_id'];sp=cid.split('_')[1];a=float(r['start_s']);b=float(r['end_s'])
  if cid not in names:continue
  if not cid.startswith('dev_') or sp in seen or sp in ban or r['scored']!='1' or not 4.5<=b-a<=12 or b>45 or len(r['reference_text'].split())<12:continue
  seen.add(sp)
  x,fs=sf.read(io.BytesIO(z.read(names[cid])));x=x[round(a*fs):round(b*fs)]
  x=d.bp(s.resample_poly(x,48000//np.gcd(fs,48000),fs//np.gcd(fs,48000)),48000);x=s.resample_poly(x,1,6);x*=.05/rms(x)
  out.append((sp,r['utterance_id'],r['reference_text'],x))
  if len(out)==8:break
 assert len(out)==8
 return out
def loop(x,n,offset):
 x=np.roll(x,offset%len(x));out=x.copy();k=4800;w=np.linspace(0,1,k)
 while len(out)<n:out=np.r_[out[:-k],out[-k:]*(1-w)+x[:k]*w,x[k:]]
 return out[:n]
def nr(x):
 win=s.windows.hann(256,sym=False)
 _,_,X=s.stft(x,fs=8000,window=win,nperseg=256,noverlap=192,boundary='zeros',padded=True)
 X=np.ascontiguousarray(X.T,dtype=np.complex64);Y=np.empty_like(X)
 lib.batch(X.ctypes.data,Y.ctypes.data,len(X),8)
 _,y=s.istft(Y.T,fs=8000,window=win,nperseg=256,noverlap=192,boundary=True)
 return y[:len(x)].astype(float)
def init():
 global model,lib
 model=WhisperModel(str(P/'model'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
 lib=ctypes.CDLL(str(ROOT/'nr.so'));lib.batch.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint]
def score(y,ref):
 seg,_=model.transcribe(s.resample_poly(y.astype('float32'),2,1),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en',without_timestamps=True,max_new_tokens=64)
 hyp=' '.join(v.text.strip() for v in seg)
 return hyp,d.count(ref,hyp)
def job(args):
 kind,sp,uid,ref,clean,noise48,idx,snr=args
 lead=80000;tail=24000;n=lead+len(clean)+tail;sl=slice(lead,lead+len(clean))
 noise=s.resample_poly(loop(noise48,n*6,idx*17771),1,6)[:n]
 events=[tr.N+103*tr.H,tr.N+124*tr.H] # 10.812 and 12.912 s
 if kind!='stationary':
  shifts=np.zeros(n)
  if kind=='retune':
   shifts[events[0]:events[1]]=8;shifts[events[1]:]=-11
  elif kind=='drift':
   t=np.maximum(0,np.arange(n)-lead)/8000;shifts=2*np.sin(2*np.pi*t/8)
  noise=np.real(s.hilbert(noise)*np.exp(2j*np.pi*np.cumsum(shifts)/8000))
 st=np.pad(clean,(lead,tail));noise*=rms(st[sl])/rms(noise[sl])*10**(-snr/20)
 x=st+noise;x*=min(1,.95/np.max(abs(x)))
 scan=tr.scans(x);rows=[];cache={}
 for mode in MODES:
  if mode=='nr':z=x;logs=[]
  else:z,logs=tr.process(x,scan,mode,events if kind=='retune' else ())
  y=nr(z)
  key=hashlib.sha256(y[sl].astype('<f4').tobytes()).hexdigest()
  if key not in cache:cache[key]=score(y[sl],ref)
  hyp,(N,H,S,D,I)=cache[key]
  rows.append(dict(condition=kind,speaker=sp,utterance=uid,snr=snr,method=mode,N=N,H=H,S=S,D=D,I=I,reference=ref,hypothesis=hyp,output_sha=key,events=json.dumps(logs),pause_att=20*np.log10(rms(x[-16000:-1000])/rms(y[-16000:-1000]))))
 return rows
def main():
 c=corpus();print('speakers',[(v[0],v[1]) for v in c],flush=True)
 noise=d.bp(audio('solar2.mp4'),48000)
 jobs=[(kind,sp,uid,ref,x,noise,idx,snr) for idx,(sp,uid,ref,x) in enumerate(c) for kind in ['stationary','retune','drift'] for snr in ANCH]
 rows=[];start=time.monotonic()
 with ProcessPoolExecutor(max_workers=6,initializer=init) as p:
  futures=[p.submit(job,j) for j in jobs]
  for f in as_completed(futures):
   rows.extend(f.result())
   if len(rows)%50==0:print('done',len(rows),'seconds',round(time.monotonic()-start),flush=True)
 out=P/'results';out.mkdir(exist_ok=True)
 with (out/'counts.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda r:(r['condition'],r['speaker'],r['snr'],r['method'])))
 print('complete',len(rows),flush=True)
if __name__=='__main__':main()
