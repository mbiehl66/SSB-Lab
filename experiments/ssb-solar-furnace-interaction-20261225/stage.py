"""Stage attribution with frozen mixture-driven controls. Requires validate.py."""
import os
os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_LOG_LEVEL="fatal")
import argparse,csv,json,pathlib,subprocess,tempfile,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import validate as v
P=pathlib.Path
MODES=["current","raw_solar","furnace_raw48"]
WORK=None
def init(model,f,s,old,new,renderer,work):
 global WORK
 WORK=(f,s,new,renderer,work)
 v.init(model,f,s,old,new,renderer,work)
def job(arg):
 sp,idx,snr=arg;f,s,new,renderer,work=WORK
 x,sl,gain=v.mix(sp,idx,"solar",snr,f,s)
 clean=(np.pad(sp["speech"],(sl.start,v.FS//2))*gain).astype("float32")
 noise=(x-clean).astype("float32");rows=[]
 with tempfile.TemporaryDirectory(dir=work) as td:
  p=P(td);x.tofile(p/"in");clean.tofile(p/"stem.clean");noise.tofile(p/"stem.noise")
  for mode in MODES:
   z=subprocess.run(["node",renderer,new,str(p/"in"),str(p/"out"),mode,str(p/"stem")],
    check=True,capture_output=True,text=True)
   info=json.loads(z.stdout);powers=np.array(info["powers"])
   assert powers.shape==(2,4) and np.all(powers>0)
   y=np.fromfile(p/"out",dtype="<f4");yf=np.fromfile(p/"stem.frozen",dtype="<f4")
   for name,out in [(mode,y),(mode+"_furnace_muted_frozen",yf)]:
    hyp,(n,h,sub,d,i)=v.score(out[sl],sp["reference"])
    rows.append(dict(speaker=sp["speaker"],snr=snr,noise_pair=idx%2,mode=name,N=n,H=h,S=sub,D=d,I=i,
     reference=sp["reference"],hypothesis=hyp,output_sha=v.sha(out)))
   # Powers for the unmodified mixture-driven control path. Each stem is
   # filtered separately using the identical notch commands and timings.
   for r in rows[-2:]:
    for k,label in enumerate(["speech","noise"]):
     for j,stage in enumerate(["bandpass","furnace","solar","final"]):
      r[label+"_"+stage+"_gain_db"]=float(10*np.log10(powers[k,j]/powers[k,0]))
 return rows
def save(out,name,rows):
 with (out/name).open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize(rows,out):
 # Stage powers attached to frozen rows describe the normal path used to
 # generate their controls, not the muted output.
 modes=sorted(set(r["mode"] for r in rows));sp=sorted(set(r["speaker"] for r in rows))
 summary=[];anchors=[];paired=[]
 for mode in modes:
  rr=[r for r in rows if r["mode"]==mode];n=sum(r["N"] for r in rr)
  summary.append(dict(mode=mode,WRR=100*sum(r["H"] for r in rr)/n,IR=100*sum(r["I"] for r in rr)/n,
   **{k:float(np.mean([r[k] for r in rr])) for k in rr[0] if k.endswith("_gain_db")}))
  for snr in [-5,0]:
   a=[r for r in rr if r["snr"]==snr];anchors.append(dict(mode=mode,snr=snr,WRR=100*sum(r["H"] for r in a)/sum(r["N"] for r in a)))
  if mode!="current":
   a=[]
   for s in sp:
    m=[r for r in rr if r["speaker"]==s];b=[r for r in rows if r["speaker"]==s and r["mode"]=="current"]
    a.append([sum(r["H"] for r in m)-sum(r["H"] for r in b),sum(r["N"] for r in m)])
   a=np.array(a);rng=np.random.default_rng(20261224);z=a[rng.integers(0,len(a),size=(10000,len(a)))].sum(axis=1)
   lo,hi=np.percentile(100*z[:,0]/z[:,1],[2.5,97.5])
   paired.append(dict(mode=mode,baseline="current",delta_pp=100*a[:,0].sum()/a[:,1].sum(),ci_low=lo,ci_high=hi))
 save(out,"counts.csv",sorted(rows,key=lambda r:(r["speaker"],r["snr"],r["mode"])))
 save(out,"summary.csv",summary);save(out,"anchors.csv",anchors);save(out,"paired.csv",paired)
 print(json.dumps(paired,indent=2),flush=True)
def main():
 p=argparse.ArgumentParser()
 for k in ["sources","old","new","model","out"]:p.add_argument("--"+k,type=P,required=True)
 p.add_argument("--workers",type=int,default=8);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);work=out/"tmp";work.mkdir(exist_ok=True);ck=out/"checkpoints";ck.mkdir(exist_ok=True)
 src=a.sources.resolve();sp=v.select(src,20)
 f=[v.decode(src/n) for n in ["13-Furnace-Noise-1.mp4","14-Furnace-noise-2a.mp4"]]
 s=[v.decode(src/n) for n in ["12-Solar-noise-1a.mp4","15-Solar-noise-2a.mp4"]]
 jobs=[(x,i,snr) for i,x in enumerate(sp) for snr in [-5,0]];rows=[];todo=[]
 for j,x in enumerate(jobs):
  p=ck/(str(j)+".json")
  if p.exists():rows.extend(json.loads(p.read_text()))
  else:todo.append((j,x))
 renderer=str(P(__file__).with_name("render_stage.cjs").resolve());t=time.monotonic()
 with ProcessPoolExecutor(max_workers=a.workers,initializer=init,initargs=(str(a.model.resolve()),f,s,str(a.old.resolve()),str(a.new.resolve()),renderer,str(work))) as pool:
  fs={pool.submit(job,x):j for j,x in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+".json")).write_text(json.dumps(r));rows.extend(r)
   print("completed",len(rows)//(2*len(MODES)),"/",len(jobs),"seconds",round(time.monotonic()-t),flush=True)
 summarize(rows,out)
if __name__=="__main__":main()

