"""Confirm raw detector taps on the other noise conditions at -5 and 0 dB."""
import os
os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",UCX_LOG_LEVEL="fatal")
import argparse,csv,json,pathlib,subprocess,tempfile,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import validate as v
P=pathlib.Path
CAND=["raw_solar","raw_both"]
WORK=None
def init(model,f,s,old,new,renderer,work):
 global WORK
 WORK=f,s,new,renderer,work
 v.init(model,f,s,old,new,renderer,work)
def job(arg):
 sp,idx,cond,snr=arg;f,s,new,renderer,work=WORK
 x,sl,_=v.mix(sp,idx,cond,snr,f,s);rows=[]
 with tempfile.TemporaryDirectory(dir=work) as td:
  p=P(td);x.tofile(p/"in")
  for mode in CAND:
   subprocess.run(["node",renderer,new,str(p/"in"),str(p/"out"),mode],check=True,stdout=subprocess.DEVNULL)
   y=np.fromfile(p/"out",dtype="<f4");assert len(y)==len(x) and np.isfinite(y).all()
   hyp,(n,h,sub,d,i)=v.score(y[sl],sp["reference"])
   rows.append(dict(speaker=sp["speaker"],condition=cond,snr=snr,mode=mode,N=n,H=h,S=sub,D=d,I=i,
    reference=sp["reference"],hypothesis=hyp,input_sha=v.sha(x),output_sha=v.sha(y)))
 return rows
def save(out,name,rows):
 with (out/name).open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def summarize(rows,out):
 summary=[];paired=[];anchors=[]
 for cond in ["furnace","solar","mixed","gaussian"]:
  for mode in ["input","parallel","current"]+CAND:
   rr=[r for r in rows if r["condition"]==cond and r["mode"]==mode];n=sum(r["N"] for r in rr)
   summary.append(dict(condition=cond,mode=mode,WRR=100*sum(r["H"] for r in rr)/n,IR=100*sum(r["I"] for r in rr)/n))
   for snr in [-5,0]:
    a=[r for r in rr if r["snr"]==snr]
    anchors.append(dict(condition=cond,mode=mode,snr=snr,WRR=100*sum(r["H"] for r in a)/sum(r["N"] for r in a)))
   if mode not in CAND:continue
   a=[]
   for sp in sorted(set(r["speaker"] for r in rr)):
    m=[r for r in rr if r["speaker"]==sp]
    b=[r for r in rows if r["condition"]==cond and r["mode"]=="current" and r["speaker"]==sp]
    a.append([sum(r["H"] for r in m)-sum(r["H"] for r in b),sum(r["N"] for r in m)])
   a=np.array(a);rng=np.random.default_rng(20261224);z=a[rng.integers(0,len(a),size=(10000,len(a)))].sum(axis=1)
   lo,hi=np.percentile(100*z[:,0]/z[:,1],[2.5,97.5])
   paired.append(dict(condition=cond,mode=mode,baseline="current",delta_pp=100*a[:,0].sum()/a[:,1].sum(),ci_low=lo,ci_high=hi))
 save(out,"counts.csv",sorted(rows,key=lambda r:(r["condition"],r["speaker"],r["snr"],r["mode"])))
 save(out,"summary.csv",summary);save(out,"anchors.csv",anchors);save(out,"paired.csv",paired)
 print(json.dumps(paired,indent=2),flush=True)
def main():
 p=argparse.ArgumentParser()
 for k in ["sources","old","new","model","out","prior","probe"]:p.add_argument("--"+k,type=P,required=True)
 p.add_argument("--workers",type=int,default=8);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);work=out/"tmp";work.mkdir(exist_ok=True);ck=out/"checkpoints";ck.mkdir(exist_ok=True)
 src=a.sources.resolve();sp=v.select(src,20)
 f=[v.decode(src/n) for n in ["13-Furnace-Noise-1.mp4","14-Furnace-noise-2a.mp4"]]
 s=[v.decode(src/n) for n in ["12-Solar-noise-1a.mp4","15-Solar-noise-2a.mp4"]]
 rows=[]
 def add(r,cond,mode):
  rows.append(dict(speaker=r["speaker"],condition=cond,snr=int(r["snr"]),mode=mode,
   **{k:int(r[k]) for k in ["N","H","S","D","I"]},reference=r["reference"],hypothesis=r["hypothesis"],
   input_sha=r["input_sha"],output_sha=r["output_sha"]))
 for r in csv.DictReader(a.prior.open()):
  if int(r["snr"]) in [-5,0]:
   add(r,r["condition"],{"input":"input","parallel":"parallel","sequential":"current"}[r["method"]])
 for r in csv.DictReader(a.probe.open()):
  if r["mode"] in CAND:add(r,"solar",r["mode"])
 jobs=[(x,i,c,snr) for i,x in enumerate(sp) for c in ["furnace","mixed","gaussian"] for snr in [-5,0]];todo=[]
 for j,x in enumerate(jobs):
  p=ck/(str(j)+".json")
  if p.exists():rows.extend(json.loads(p.read_text()))
  else:todo.append((j,x))
 renderer=str(P(__file__).with_name("render_probe.cjs").resolve());t=time.monotonic()
 with ProcessPoolExecutor(max_workers=a.workers,initializer=init,initargs=(str(a.model.resolve()),f,s,str(a.old.resolve()),str(a.new.resolve()),renderer,str(work))) as pool:
  fs={pool.submit(job,x):j for j,x in todo}
  for fut in as_completed(fs):
   j=fs[fut];r=fut.result();(ck/(str(j)+".json")).write_text(json.dumps(r));rows.extend(r)
   if len(rows)%40==0:print("rows",len(rows),"seconds",round(time.monotonic()-t),flush=True)
 summarize(rows,out)
if __name__=="__main__":main()

