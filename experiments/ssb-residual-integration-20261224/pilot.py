"""Matched offline replay of the old and new SSB front ends.

Requires the project source archives, the base.en model and an old checkout.
Run with --help for paths. Audio is kept in the output working directory.
"""
import os
os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", UCX_LOG_LEVEL="fatal")
import argparse, csv, hashlib, io, json, pathlib, re, subprocess, tarfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import signal
import soundfile as sf
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer

FS=48000
REF={
    "1320-122617-0003":"THERE WAS SOMETHING IN HIS AIR AND MANNER THAT BETRAYED TO THE SCOUT THE UTTER CONFUSION OF THE STATE OF HIS MIND",
    "1995-1836-0001":"AT LAST THE COTTON COMBINE WAS TO ALL APPEARANCES AN ASSURED FACT AND HE WAS SLATED FOR THE SENATE",
}
SNRS=[-10,-5,0,5,10]
WEIGHTS=[.10,.325,.325,.20,.05]
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def digest(x):return hashlib.sha256(np.asarray(x,dtype="<f4").tobytes()).hexdigest()
def bp(x):
    return signal.sosfiltfilt(signal.butter(6,[250,2950],fs=FS,btype="bandpass",output="sos"),x)
def noise(p):
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(p),"-f","f32le","-ac","1","-ar",str(FS),"-"])
    return bp(np.frombuffer(raw,dtype="<f4").astype(float))
def loop(x,n,offset):
    x=np.roll(x,-offset%len(x));fade=min(FS//10,len(x)//4)
    out=x.copy()
    while len(out)<n:
        w=np.linspace(0,1,fade)
        out=np.concatenate((out[:-fade],out[-fade:]*(1-w)+x[:fade]*w,x[fade:]))
    return out[:n]
def counts(ref,hyp):
    a=re.findall(r"[A-Z0-9]+",ref.upper());b=re.findall(r"[A-Z0-9]+",hyp.upper())
    # Minimum edit distance, preferring more hits on ties.
    d=[[(0,0,0,0)]*(len(b)+1) for _ in range(len(a)+1)]
    for i in range(1,len(a)+1):d[i][0]=(0,0,i,0)
    for j in range(1,len(b)+1):d[0][j]=(0,0,0,j)
    for i in range(1,len(a)+1):
        for j in range(1,len(b)+1):
            h,s,dd,ins=d[i-1][j-1]
            diag=(h+1,s,dd,ins) if a[i-1]==b[j-1] else (h,s+1,dd,ins)
            h,s,dd,ins=d[i-1][j];delete=(h,s,dd+1,ins)
            h,s,dd,ins=d[i][j-1];insert=(h,s,dd,ins+1)
            d[i][j]=min((diag,delete,insert),key=lambda v:(sum(v[1:]),-v[0]))
    h,s,dd,ins=d[-1][-1]
    assert h+s+dd==len(a)
    return len(a),h,s,dd,ins
def prepare(src,out):
    speech={}
    with tarfile.open(src/"06-test-clean.tar.gz","r|gz") as tar:
        for m in tar:
            uid=pathlib.Path(m.name).stem
            if m.name.endswith(".flac") and uid in REF:
                a,sr=sf.read(io.BytesIO(tar.extractfile(m).read()))
                a=bp(signal.resample_poly(a,FS,sr));speech[uid]=a*.05/rms(a)
            if len(speech)==len(REF):break
    assert set(speech)==set(REF)
    furnace=noise(src/"13-Furnace-Noise-1.mp4");solar=noise(src/"15-Solar-noise-2a.mp4")
    jobs=[]
    for uid,a in sorted(speech.items()):
        for snr in SNRS:
            lead=3*FS;total=lead+len(a)+FS;sl=slice(lead,lead+len(a))
            seed=int(uid.split("-")[0])*2311+(snr+10)*173
            f=loop(furnace,total,seed);so=loop(solar,total,seed*3)
            f/=rms(f[sl]);so/=rms(so[sl])
            carrier=np.sin(2*np.pi*1373*np.arange(total)/FS);carrier/=rms(carrier[sl])
            z=f+so+.75*carrier
            x=np.pad(a,(lead,FS))+z*rms(a)/rms(z[sl])*10**(-snr/20)
            x*=min(1,.95/np.max(abs(x)))
            name=f"{uid}_{snr}";p=out/(name+".f32");x.astype("<f4").tofile(p)
            jobs.append(dict(utterance=uid,snr=snr,reference=REF[uid],input=str(p),name=name,speech_samples=len(a),
                             input_sha256=digest(x)))
    return jobs
def main():
    ap=argparse.ArgumentParser()
    for flag in ["sources","baseline","app","model","out"]:ap.add_argument("--"+flag,type=pathlib.Path,required=True)
    ap.add_argument("--workers",type=int,default=2)
    ap.add_argument("--collective",action="store_true",help="Also test the separate collective solar candidate")
    args=ap.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    jobs=prepare(args.sources.resolve(),out)
    renderer=pathlib.Path(__file__).with_name("render.cjs").resolve()
    def render(task):
        j,method=task;dest=out/(j["name"]+"_"+method+".f32")
        app=args.app if method in ("serial","collective") else args.baseline
        if not dest.exists():
            subprocess.run(["node",str(renderer),str(app.resolve()),j["input"],str(dest)]+([method] if method in ("off","collective") else []),check=True)
        return j,method,dest
    methods=["off","parallel","serial"]+(["collective"] if args.collective else [])
    tasks=[(j,m) for j in jobs for m in methods]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rendered=list(pool.map(render,tasks))
    model=WhisperModel(str(args.model.resolve()),device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
    tok=Tokenizer(model.hf_tokenizer,model.model.is_multilingual,task="transcribe",language="en")
    prompt=model.get_prompt(tok,[],without_timestamps=True)
    previous={}
    if (out/"counts.csv").exists():
        with (out/"counts.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                for k in ["snr","N","H","S","D","I"]:row[k]=int(row[k])
                previous[(row["utterance"],row["snr"],row["method"])]=row
    rows=[]
    for j,method,p in rendered:
        x=np.fromfile(p,dtype="<f4");speech=x[3*FS:3*FS+j["speech_samples"]]
        cached=previous.get((j["utterance"],j["snr"],method))
        if cached and cached["input_sha256"]==j["input_sha256"] and cached["output_sha256"]==digest(x):
            rows.append(cached);continue
        wav=signal.resample_poly(speech,1,3).astype("float32")
        # Same short-context, beam-2, 64-token procedure as the earlier pilot.
        features=model.feature_extractor(wav,padding=0);enc=model.encode(features)
        result=model.model.generate(enc,[prompt],beam_size=2,max_length=64,
            suppress_blank=True,suppress_tokens=[-1],return_no_speech_prob=True)[0]
        hyp=tok.decode(result.sequences_ids[0]).strip()
        N,H,S,D,I=counts(j["reference"],hyp)
        rows.append(dict(utterance=j["utterance"],snr=j["snr"],method=method,reference=j["reference"],
            input_sha256=j["input_sha256"],output_sha256=digest(x),hypothesis=hyp,N=N,H=H,S=S,D=D,I=I))
        print("scored",j["name"],method,H,N,flush=True)
    def save(name,records):
        with (out/name).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    save("counts.csv",rows);per=[];summary=[]
    for method in methods:
        wr=ir=0
        for snr,w in zip(SNRS,WEIGHTS):
            a=[r for r in rows if r["method"]==method and r["snr"]==snr]
            assert len(a)==len(REF)
            n,h,s,d,i=[sum(r[k] for r in a) for k in ["N","H","S","D","I"]]
            per.append(dict(method=method,snr=snr,N=n,H=h,S=s,D=d,I=i,WRR=100*h/n,IR=100*i/n))
            wr+=w*100*h/n;ir+=w*100*i/n
        summary.append(dict(method=method,weighted_WRR=wr,weighted_IR=ir,cases=len(REF)*len(SNRS)))
    save("per_snr.csv",per);save("summary.csv",summary)
    print(json.dumps(summary,indent=2),flush=True)
if __name__=="__main__":main()
