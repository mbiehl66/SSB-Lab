"""Paired SSB Lab residual filter validation. See README.md."""
import os
os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_LOG_LEVEL="fatal")
import argparse,csv,hashlib,io,json,pathlib,random,re,subprocess,tempfile,time,zipfile
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from scipy import signal
import soundfile as sf
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer
P=pathlib.Path
FS=48000
SNRS=[-15,-10,-5,0,5,10]
WEIGHTS=[.05,.10,.30,.30,.20,.05]
CONDITIONS=["furnace","solar","mixed","gaussian"]
EXCLUDE=set("260 7021 2830 3570 121 5639 8230 237 4992 5142 2961 4446 1284 61 1320 1995 3729 4077 4970 5105 7127 8455 8463".split())
def rms(x):return np.sqrt(np.mean(np.square(x,dtype=np.float64))+1e-20)
def sha(x):return hashlib.sha256(np.asarray(x,dtype="<f4").tobytes()).hexdigest()
def bp(x):return signal.sosfiltfilt(signal.butter(6,[250,2950],fs=FS,btype="bandpass",output="sos"),x).astype("float32")
def res(x,a,b):
 g=np.gcd(a,b);return signal.resample_poly(x,b//g,a//g)
def decode(path):
 b=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-f","f32le","-ac","1","-ar",str(FS),"-"])
 return bp(np.frombuffer(b,dtype="<f4"))
def readcsv(z,suffix):
 return list(csv.DictReader(io.StringIO(z.read(next(n for n in z.namelist() if n.endswith(suffix))).decode())))
def select(src,n):
 candidates=[];archives={}
 for p in sorted(src.glob("*SSB_LibriSpeech_FLAC_part_*.zip")):
  z=zipfile.ZipFile(p); m=readcsv(z,"manifest.csv"); b=readcsv(z,"utterance_boundaries.csv")
  paths={P(x).stem:x for x in z.namelist() if x.endswith(".flac")}
  ids={r["clip_id"]:r for r in m if r["split"] in ("test","dev") and r["speaker_id"] not in EXCLUDE}
  for r in b:
   if r["clip_id"] not in ids or r["clip_id"] not in paths or r["scored"]!="1":continue
   start,end=float(r["start_s"]),float(r["end_s"])
   if 4.5<=end-start<=8.5 and len(r["reference_text"].split())>=12:
    candidates.append((ids[r["clip_id"]]["speaker_id"],p.name,paths[r["clip_id"]],r,ids[r["clip_id"]]["split"]))
  archives[p.name]=(p,paths)
 random.Random(20261224).shuffle(candidates)
 candidates.sort(key=lambda x:x[4]!="test")
 chosen=[];seen=set()
 for sp,p,name,r,split in candidates:
  if sp in seen:continue
  chosen.append((sp,p,name,r,split));seen.add(sp)
  if len(chosen)==n:break
 if len(chosen)!=n:raise ValueError(f"Only {len(chosen)} eligible speakers")
 out=[]
 for sp,p,name,r,split in chosen:
  with zipfile.ZipFile(src/p) as z:a,fs=sf.read(io.BytesIO(z.read(name)),dtype="float32")
  if a.ndim>1:a=a.mean(axis=1)
  a=a[round(float(r["start_s"])*fs):round(float(r["end_s"])*fs)]
  a=bp(res(a,fs,FS));a*=.05/rms(a)
  out.append(dict(speaker=sp,split=split,archive=p,clip=r["clip_id"],utterance=r["utterance_id"],reference=r["reference_text"],speech=a))
 return out
def loop(x,n,offset):
 x=np.roll(x,-offset%len(x));out=x.copy();fade=min(4800,len(x)//4)
 w=np.linspace(0,1,fade,dtype="float32")
 while len(out)<n:
  out=np.concatenate((out[:-fade],out[-fade:]*(1-w)+x[:fade]*w,x[fade:]))
 return out[:n]
def mix(sp,idx,cond,snr,fsrc,ssrc):
 a=sp["speech"];lead=3*FS;n=lead+len(a)+FS//2
 f=loop(fsrc[idx%len(fsrc)],n,idx*7919)
 s=loop(ssrc[idx%len(ssrc)],n,idx*5311)
 sl=slice(lead,lead+len(a))
 f=f/rms(f[sl]);s=s/rms(s[sl])
 if cond=="furnace":z=f
 elif cond=="solar":z=s
 elif cond=="mixed":z=f+s
 else:
  rng=np.random.default_rng(20261224+idx);z=bp(rng.standard_normal(n).astype("float32"))
 z=z*(rms(a)/rms(z[sl])*10**(-snr/20))
 x=np.pad(a,(lead,FS//2))+z
 gain=min(1,.95/np.max(abs(x)));x=(x*gain).astype("float32")
 return x,sl,float(gain)
def counts(ref,hyp):
 a=re.findall(r"[A-Z0-9]+",ref.upper());b=re.findall(r"[A-Z0-9]+",hyp.upper())
 prev=[(0,0,0,0)]*(len(b)+1)
 for j in range(len(b)+1):prev[j]=(0,0,0,j)
 for i,aa in enumerate(a,1):
  row=[(0,0,i,0)]
  for j,bb in enumerate(b,1):
   h,s,d,t=prev[j-1];diag=(h+1,s,d,t) if aa==bb else (h,s+1,d,t)
   h,s,d,t=prev[j];dele=(h,s,d+1,t)
   h,s,d,t=row[-1];ins=(h,s,d,t+1)
   row.append(min((diag,dele,ins),key=lambda v:(sum(v[1:]),-v[0])))
  prev=row
 h,s,d,i=prev[-1];return len(a),h,s,d,i
MODEL=TOK=PROMPT=None
FNOISE=SNOISE=OLD=NEW=RENDERER=WORK=None
def init(model,f,s,old,new,renderer,work):
 global MODEL,TOK,PROMPT,FNOISE,SNOISE,OLD,NEW,RENDERER,WORK
 FNOISE,SNOISE,OLD,NEW,RENDERER,WORK=f,s,old,new,renderer,work
 MODEL=WhisperModel(model,device="cpu",compute_type="int8",cpu_threads=1,num_workers=1)
 TOK=Tokenizer(MODEL.hf_tokenizer,MODEL.model.is_multilingual,task="transcribe",language="en")
 PROMPT=MODEL.get_prompt(TOK,[],without_timestamps=True)
def score(x,ref):
 wav=res(x,FS,16000).astype("float32")
 features=MODEL.feature_extractor(wav,padding=0);enc=MODEL.encode(features)
 result=MODEL.model.generate(enc,[PROMPT],beam_size=2,max_length=64,suppress_blank=True,suppress_tokens=[-1])[0]
 hyp=TOK.decode(result.sequences_ids[0]).strip()
 return hyp,counts(ref,hyp)
def job(arg):
 sp,idx,cond,snr=arg
 x,sl,gain=mix(sp,idx,cond,snr,FNOISE,SNOISE)
 rows=[]
 with tempfile.TemporaryDirectory(dir=WORK) as td:
  p=P(td);x.tofile(p/"in.f32")
  for method,app in [("input",None),("parallel",OLD),("sequential",NEW)]:
   if app:
    subprocess.run(["node",RENDERER,app,str(p/"in.f32"),str(p/"out.f32")],check=True,stdout=subprocess.DEVNULL)
    y=np.fromfile(p/"out.f32",dtype="<f4")
   else:y=x
   assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,d,i)=score(y[sl],sp["reference"])
   rows.append(dict(speaker=sp["speaker"],split=sp["split"],clip=sp["clip"],archive=sp["archive"],utterance=sp["utterance"],
    condition=cond,snr=snr,noise_pair=idx%2,method=method,N=n,H=h,S=sub,D=d,I=i,
    reference=sp["reference"],hypothesis=hyp,input_sha=sha(x),output_sha=sha(y),peak_gain=gain))
 return rows
def writecsv(p,rows):
 with open(p,"w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize(rows,out):
 anchors=[];summary=[];paired=[]
 speakers=sorted(set(r["speaker"] for r in rows))
 for cond in CONDITIONS:
  vals={}
  for method in ["input","parallel","sequential"]:
   q=[r for r in rows if r["condition"]==cond and r["method"]==method]
   scores=[];irs=[]
   for snr in SNRS:
    a=[r for r in q if r["snr"]==snr];n,h,s,d,i=[sum(r[k] for r in a) for k in ["N","H","S","D","I"]]
    scores.append(h/n);irs.append(i/n)
    anchors.append(dict(condition=cond,method=method,snr=snr,N=n,H=h,S=s,D=d,I=i,WRR=100*h/n,IR=100*i/n))
   vals[method]=100*np.dot(WEIGHTS,scores)
   summary.append(dict(condition=cond,method=method,weighted_WRR=vals[method],weighted_IR=100*np.dot(WEIGHTS,irs)))
  # Resample speakers jointly across all SNRs and methods.
  arr=np.zeros((len(speakers),len(SNRS),3))
  for j,sp in enumerate(speakers):
   for k,snr in enumerate(SNRS):
    for m,method in enumerate(["parallel","sequential"]):
     r=next(r for r in rows if r["speaker"]==sp and r["snr"]==snr and r["condition"]==cond and r["method"]==method)
     arr[j,k,m]=r["H"]
    arr[j,k,2]=r["N"]
  rng=np.random.default_rng(20261224);diff=[]
  for _ in range(10000):
   a=arr[rng.integers(0,len(speakers),len(speakers))].sum(axis=0)
   diff.append(100*np.dot(WEIGHTS,(a[:,1]-a[:,0])/a[:,2]))
  lo,hi=np.percentile(diff,[2.5,97.5])
  paired.append(dict(condition=cond,delta_pp=vals["sequential"]-vals["parallel"],ci_low=lo,ci_high=hi,speakers=len(speakers)))
 writecsv(out/"counts.csv",sorted(rows,key=lambda r:(r["speaker"],r["condition"],r["snr"],r["method"])))
 writecsv(out/"anchors.csv",anchors);writecsv(out/"summary.csv",summary);writecsv(out/"paired.csv",paired)
 print(json.dumps(paired,indent=2),flush=True)
def main():
 p=argparse.ArgumentParser()
 for k in ["sources","old","new","model","out"]:p.add_argument("--"+k,type=P,required=True)
 p.add_argument("--speakers",type=int,default=20);p.add_argument("--workers",type=int,default=6)
 args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True);work=out/"tmp";work.mkdir(exist_ok=True)
 src=args.sources.resolve();sp=select(src,args.speakers)
 f=[decode(src/n) for n in ["13-Furnace-Noise-1.mp4","14-Furnace-noise-2a.mp4"]]
 s=[decode(src/n) for n in ["12-Solar-noise-1a.mp4","15-Solar-noise-2a.mp4"]]
 renderer=str(P(__file__).with_name("render.cjs").resolve())
 jobs=[(a,j,c,snr) for j,a in enumerate(sp) for c in CONDITIONS for snr in SNRS]
 ck=out/"checkpoints";ck.mkdir(exist_ok=True)
 rows=[];todo=[]
 for j,jobarg in enumerate(jobs):
  path=ck/(str(j)+".json")
  if path.exists():rows.extend(json.loads(path.read_text()))
  else:todo.append((j,jobarg))
 print("cases",len(jobs),"cached",len(rows)//3,flush=True);t=time.monotonic()
 with ProcessPoolExecutor(max_workers=args.workers,initializer=init,initargs=(str(args.model.resolve()),f,s,str(args.old.resolve()),str(args.new.resolve()),renderer,str(work))) as pool:
  futures={pool.submit(job,a):j for j,a in todo}
  for fut in as_completed(futures):
   j=futures[fut];r=fut.result();(ck/(str(j)+".json")).write_text(json.dumps(r));rows.extend(r)
   if len(rows)//3%20==0:print("completed",len(rows)//3,"/",len(jobs),"seconds",round(time.monotonic()-t),flush=True)
 assert len(rows)==len(jobs)*3
 summarize(rows,out)
if __name__=="__main__":main()



