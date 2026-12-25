"""Matched SSB Lab front-end ablations with frozen-control speech/noise stems."""
import os
os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_LOG_LEVEL="fatal")
import argparse,csv,json,pathlib,subprocess,tempfile,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import validate as v
P=pathlib.Path
MODES=["parallel","current","raw_solar","raw_afn","raw_both","pre_solar","solar_half","solar_off","afn_off","furnace_off"]
INIT=None
def init(model,f,s,old,new,renderer,work):
 global INIT
 INIT=(f,s,old,new,renderer,work)
 v.init(model,f,s,old,new,renderer,work)
def selected_metrics(trace,clean,noise,sl):
 # Windowed input energy near each selected solar notch. This is a descriptive
 # overlap measure, not the exact transfer function of a time-varying biquad.
 n=32768;win=np.blackman(n);freq=np.fft.rfftfreq(n,1/v.FS)
 speech_dominant=total=0;cs=ns=0.;scans=[]
 for t in trace:
  end=t["sample"]
  if not sl.start<=end<sl.stop:continue
  a=max(0,end-n)
  c=np.pad(clean[a:end],(max(0,n-end),0))*win
  z=np.pad(noise[a:end],(max(0,n-end),0))*win
  pc=abs(np.fft.rfft(c))**2;pn=abs(np.fft.rfft(z))**2
  scans.append((len(t["solar"]),t["furnace"],t["tone"]))
  for f,w,d in t["solar"]:
   mask=abs(freq-f)<=max(v.FS/n/2,w/2)
   ec=float(pc[mask].sum());en=float(pn[mask].sum())
   cs+=ec;ns+=en;total+=1;speech_dominant+=ec>en
 mean=np.mean(scans,axis=0) if scans else [0,0,0]
 return dict(mean_solar=float(mean[0]),mean_furnace=float(mean[1]),mean_tone=float(mean[2]),
  solar_speech_dominant_pct=100*speech_dominant/total if total else 0,
  solar_band_speech_fraction=cs/(cs+ns) if cs+ns else 0)
def db(a,b):return 20*np.log10(v.rms(a)/v.rms(b))
def job(arg):
 sp,idx,snr=arg;f,s,old,new,renderer,work=INIT
 x,sl,gain=v.mix(sp,idx,"solar",snr,f,s)
 clean=(np.pad(sp["speech"],(sl.start,v.FS//2))*gain).astype("float32")
 noise=(x-clean).astype("float32");rows=[]
 with tempfile.TemporaryDirectory(dir=work) as td:
  p=P(td);x.tofile(p/"in");clean.tofile(p/"stem.clean");noise.tofile(p/"stem.noise")
  for mode in ["input"]+MODES:
   if mode=="input":
    y=x;yc=clean;yn=noise;trace=[]
   else:
    app=old if mode=="parallel" else new
    proc=subprocess.run(["node",renderer,app,str(p/"in"),str(p/"out"),mode,str(p/"stem")],
      check=True,capture_output=True,text=True)
    trace=json.loads(proc.stdout)
    y=np.fromfile(p/"out",dtype="<f4")
    yc=np.fromfile(p/"stem.outclean",dtype="<f4");yn=np.fromfile(p/"stem.outnoise",dtype="<f4")
   assert len(y)==len(x) and np.isfinite(y).all()
   err=v.rms((y-yc-yn)[sl])/v.rms(y[sl])
   if err>2e-4:raise ValueError(f"nonlinear stem error {mode} {err}")
   hyp,(n,h,sub,d,i)=v.score(y[sl],sp["reference"])
   metrics=selected_metrics(trace,clean,noise,sl)
   rows.append(dict(speaker=sp["speaker"],utterance=sp["utterance"],snr=snr,mode=mode,N=n,H=h,S=sub,D=d,I=i,
    reference=sp["reference"],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y),
    speech_gain_db=db(yc[sl],clean[sl]),noise_gain_db=db(yn[sl],noise[sl]),
    stem_relative_error=err,**metrics))
 return rows
def save(out,name,rows):
 with (out/name).open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize(rows,out):
 modes=["input"]+MODES;sp=sorted(set(r["speaker"] for r in rows));summary=[];anchors=[];paired=[]
 for mode in modes:
  rr=[r for r in rows if r["mode"]==mode];n=sum(r["N"] for r in rr);h=sum(r["H"] for r in rr)
  summary.append(dict(mode=mode,WRR=100*h/n,IR=100*sum(r["I"] for r in rr)/n,
   **{k:float(np.mean([r[k] for r in rr])) for k in ["speech_gain_db","noise_gain_db","mean_solar","mean_furnace","mean_tone","solar_speech_dominant_pct","solar_band_speech_fraction"]}))
  for snr in [-5,0]:
   q=[r for r in rr if r["snr"]==snr];n=sum(r["N"] for r in q)
   anchors.append(dict(mode=mode,snr=snr,N=n,H=sum(r["H"] for r in q),WRR=100*sum(r["H"] for r in q)/n))
  for base in ["current","parallel"]:
   if mode==base:continue
   arr=[]
   for s in sp:
    a=[r for r in rr if r["speaker"]==s]
    b=[r for r in rows if r["speaker"]==s and r["mode"]==base]
    arr.append([sum(r["H"] for r in a)-sum(r["H"] for r in b),sum(r["N"] for r in a)])
   arr=np.array(arr);rng=np.random.default_rng(20261224)
   z=arr[rng.integers(0,len(arr),size=(10000,len(arr)))].sum(axis=1)
   lo,hi=np.percentile(100*z[:,0]/z[:,1],[2.5,97.5])
   paired.append(dict(mode=mode,baseline=base,delta_pp=100*arr[:,0].sum()/arr[:,1].sum(),ci_low=lo,ci_high=hi))
 save(out,"counts.csv",sorted(rows,key=lambda r:(r["speaker"],r["snr"],r["mode"])))
 save(out,"summary.csv",summary);save(out,"anchors.csv",anchors);save(out,"paired.csv",paired)
 print(json.dumps(summary,indent=2),flush=True)
def main():
 p=argparse.ArgumentParser()
 for k in ["sources","old","new","model","out"]:p.add_argument("--"+k,type=P,required=True)
 p.add_argument("--workers",type=int,default=8);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);work=out/"tmp";work.mkdir(exist_ok=True);ck=out/"checkpoints";ck.mkdir(exist_ok=True)
 sp=v.select(a.sources.resolve(),20);src=a.sources.resolve()
 f=[v.decode(src/n) for n in ["13-Furnace-Noise-1.mp4","14-Furnace-noise-2a.mp4"]]
 s=[v.decode(src/n) for n in ["12-Solar-noise-1a.mp4","15-Solar-noise-2a.mp4"]]
 jobs=[(x,i,snr) for i,x in enumerate(sp) for snr in [-5,0]]
 rows=[];todo=[]
 for j,jobarg in enumerate(jobs):
  path=ck/(str(j)+".json")
  if path.exists():rows.extend(json.loads(path.read_text()))
  else:todo.append((j,jobarg))
 renderer=str(P(__file__).with_name("render_probe.cjs").resolve());t=time.monotonic()
 with ProcessPoolExecutor(max_workers=a.workers,initializer=init,initargs=(str(a.model.resolve()),f,s,str(a.old.resolve()),str(a.new.resolve()),renderer,str(work))) as pool:
  fs={pool.submit(job,x):j for j,x in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+".json")).write_text(json.dumps(r));rows.extend(r)
   print("completed",len(rows)//(len(MODES)+1),"/",len(jobs),"seconds",round(time.monotonic()-t),flush=True)
 summarize(rows,out)
if __name__=="__main__":main()

