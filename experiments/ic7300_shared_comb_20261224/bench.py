import os
os.environ['OMP_NUM_THREADS']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import argparse,csv,io,zipfile,hashlib,json,re,subprocess,pathlib,tempfile,shutil,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import scipy.signal as sig
import soundfile as sf
from faster_whisper import WhisperModel

P=pathlib.Path
HERE=P(__file__).resolve().parent
ANCH=[-10,-5,0,5,10]
WEIGHTS=[.10,.325,.325,.20,.05]
def sha(x):return hashlib.sha256(np.asarray(x,dtype='<f4').tobytes()).hexdigest()
def rms(x):return np.sqrt(np.mean(np.square(x,dtype=np.float64))+1e-20)
def bp(x):return sig.sosfiltfilt(sig.butter(6,[250,2950],fs=48000,btype='bandpass',output='sos'),x)
def res(x,a,b):
 g=np.gcd(a,b)
 return sig.resample_poly(x,b//g,a//g)
def readzip(z,suffix):
 return list(csv.DictReader(io.StringIO(z.read(next(n for n in z.namelist() if n.endswith(suffix))).decode())))
def prepare(args):
 z=zipfile.ZipFile(args.corpus)
 m=readzip(z,'manifest.csv'); bounds=readzip(z,'utterance_boundaries.csv')
 paths={P(n).stem:n for n in z.namelist() if n.endswith('.flac')}
 banned={'260','7021','2830','3570','121','5639','8230','237','4992','5142','2961','4446','1284','61'}
 ids={r['clip_id']:r for r in m if r['split']=='test' and r['speaker_id'] not in banned}
 selected=[];seen=set()
 for r in bounds:
  cid=r['clip_id']
  if cid not in ids or r['scored']!='1':continue
  sp=ids[cid]['speaker_id'];start=float(r['start_s']);end=float(r['end_s'])
  if sp in seen or not 4.5<=end-start<=12 or end>45 or len(r['reference_text'].split())<12:continue
  a,fs=sf.read(io.BytesIO(z.read(paths[cid])),dtype='float32')
  a=bp(res(a[:round(end*fs)],fs,48000)).astype('float32')
  a*=.05/rms(a[round(start*48000):])
  selected.append(dict(speaker=sp,clip=cid,utterance=r['utterance_id'],reference=r['reference_text'],
   start=round(start*48000),end=len(a),speech=a))
  seen.add(sp)
  if len(selected)>=args.speakers:break
 if len(selected)<args.speakers:raise ValueError('Insufficient independent speakers')
 a,fs=sf.read(args.furnace,dtype='float32');f=bp(res(a,fs,48000)).astype('float32')
 raw=subprocess.check_output(['ffmpeg','-v','error','-i',args.solar,'-f','f32le','-ac','1','-ar','48000','pipe:1'])
 so=bp(np.frombuffer(raw,dtype='<f4')).astype('float32')
 return selected,f,so
def solar_segment(x,n,offset):
 # Crossfade consecutive repetitions to avoid discontinuities in the short recording.
 fade=4800
 base=np.roll(x,-offset%len(x));out=base.copy()
 w=np.linspace(0,1,fade,dtype=np.float32)
 while len(out)<n:
  out[-fade:]=out[-fade:]*(1-w)+base[:fade]*w
  out=np.concatenate((out,base[fade:]))
 return out[:n]
def mixjob(speech,furn,solar,idx,condition,snr):
 n=len(speech['speech']);off=round((3+idx*8)*48000)
 if off+n>len(furn):raise ValueError('Furnace segment too short')
 f=furn[off:off+n].copy()
 so=solar_segment(solar,n,idx*5311)
 sl=slice(speech['start'],speech['end'])
 if condition=='furnace':noise=f
 elif condition=='solar':noise=so
 else:noise=f/rms(f[sl])+so/rms(so[sl])
 noise=noise*(rms(speech['speech'][sl])/rms(noise[sl])*10**(-snr/20))
 clean=speech['speech'];x=clean+noise
 gain=min(1,.95/np.max(np.abs(x)));x=(x*gain).astype('float32')
 measured=20*np.log10(rms(clean[sl])/rms(noise[sl]))
 return x,float(measured),float(gain)
def count(ref,hyp):
 a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower())
 prev=[(0,0,j) for j in range(len(b)+1)]
 for i,aa in enumerate(a,1):
  row=[(0,i,0)]
  for j,bb in enumerate(b,1):
   q=prev[j-1];sub=(q[0]+(aa!=bb),q[1],q[2])
   q=prev[j];dele=(q[0],q[1]+1,q[2])
   q=row[j-1];ins=(q[0],q[1],q[2]+1)
   row.append(min([sub,dele,ins],key=sum))
  prev=row
 S,D,I=prev[-1];return len(a),len(a)-S-D,S,D,I
MODEL=None
def init(model):
 global MODEL
 MODEL=WhisperModel(model,device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
def score(x,ref):
 seg,_=MODEL.transcribe(res(x,48000,16000).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en')
 hyp=' '.join(v.text.strip() for v in seg)
 return hyp,count(ref,hyp)
def job(data):
 sp,x,measured,gain,condition,snr,app,work=data
 with tempfile.TemporaryDirectory(dir=work) as d:
  p=P(d);x.tofile(p/'input.f32')
  proc=subprocess.run(['node',str(HERE/'render.cjs'),app,str(p/'input.f32'),str(p/'o'),condition],capture_output=True,text=True,check=True)
  scans=json.loads(proc.stdout);sl=slice(sp['start'],sp['end']);rows=[]
  for method in ['input','shared','separate']:
   y=x if method=='input' else np.fromfile(p/('o.'+method+'.f32'),dtype='<f4')
   assert len(y)==len(x) and np.all(np.isfinite(y))
   hyp,(N,H,S,D,I)=score(y[sl],sp['reference'])
   rows.append(dict(speaker=sp['speaker'],clip=sp['clip'],utterance=sp['utterance'],condition=condition,snr=snr,
    measured_snr=measured,peak_gain=gain,method=method,N=N,H=H,S=S,D=D,I=I,reference=sp['reference'],hypothesis=hyp,
    input_sha=sha(x),output_sha=sha(y),**scans))
  return rows
def writecsv(path,rows):
 with open(path,'w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize(rows,out):
 anchors=[];summary=[]
 for condition in sorted(set(r['condition'] for r in rows)):
  group=[r for r in rows if r['condition']==condition]
  for method in ['input','shared','separate']:
   rr=[r for r in group if r['method']==method];vals=[]
   for snr in ANCH:
    q=[r for r in rr if r['snr']==snr];N=sum(r['N'] for r in q);H=sum(r['H'] for r in q);I=sum(r['I'] for r in q)
    v=H/N;vals.append(v)
    anchors.append(dict(condition=condition,method=method,snr=snr,N=N,H=H,I=I,WRR=100*v))
   summary.append(dict(condition=condition,method=method,weighted_WRR=100*np.dot(WEIGHTS,vals)))
 writecsv(out/'anchors.csv',anchors);writecsv(out/'summary.csv',summary)
 writecsv(out/'counts.csv',sorted(rows,key=lambda r:(r['condition'],r['speaker'],r['snr'],r['method'])))
 print(json.dumps(summary,indent=2),flush=True)
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--corpus',required=True);p.add_argument('--furnace',default='/tmp/bench_furnace.wav');p.add_argument('--solar',default='/tmp/bench_solar.mp4')
 p.add_argument('--app',required=True);p.add_argument('--model',default='/tmp/ssb_model');p.add_argument('--out',default='bench_results')
 p.add_argument('--speakers',type=int,default=8);p.add_argument('--workers',type=int,default=4)
 p.add_argument('--conditions',default='solar,furnace,mixed');p.add_argument('--snrs',default='-10,-5,0,5,10')
 args=p.parse_args();out=P(args.out).resolve();out.mkdir(parents=True,exist_ok=True);work=out/'tmp';work.mkdir(exist_ok=True)
 speakers,furn,solar=prepare(args)
 print('speakers',[(s['speaker'],s['utterance'],round((s['end']-s['start'])/48000,2)) for s in speakers],flush=True)
 jobs=[]
 for idx,sp in enumerate(speakers):
  for condition in args.conditions.split(','):
   for snr in map(int,args.snrs.split(',')):
    x,meas,gain=mixjob(sp,furn,solar,idx,condition,snr)
    jobs.append(({k:v for k,v in sp.items() if k!='speech'},x,meas,gain,condition,snr,str(P(args.app).resolve()),str(work)))
 rows=[];start=time.monotonic()
 with ProcessPoolExecutor(max_workers=args.workers,initializer=init,initargs=(args.model,)) as pool:
  futs={pool.submit(job,j):i for i,j in enumerate(jobs)}
  ck=out/'checkpoints';ck.mkdir(exist_ok=True)
  for fut in as_completed(futs):
   result=fut.result();rows.extend(result)
   (ck/('%03d.json'%futs[fut])).write_text(json.dumps(result))
   print('completed',len(rows)//3,'/',len(jobs),'seconds',round(time.monotonic()-start),flush=True)
 summarize(rows,out)
 shutil.rmtree(work)
if __name__=='__main__':main()
