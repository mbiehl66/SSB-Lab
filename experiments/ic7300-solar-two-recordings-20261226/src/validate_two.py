"""Paired 7300 solar tracking replay on two supplied recordings."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import csv, hashlib, json, pathlib, subprocess, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
from scipy import signal
import run_tracking as r, tracking as tr, phase_detector as pd

ROOT=pathlib.Path(__file__).resolve().parent.parent
SOURCES=ROOT.parent/'project_sources'
WINDOWS=[('solar1a',0),('solar1a',15),('solar2a',0)]
METHODS=['nr','old_fixed','phase_fixed','phase_fast','phase_fade']

def read_noise():
    result={}
    for name,fn in [('solar1a','12-Solar-noise-1a.mp4'),('solar2a','15-Solar-noise-2a.mp4')]:
        raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(SOURCES/fn),'-f','f32le','-ac','1','-ar','8000','pipe:1'])
        x=np.frombuffer(raw,dtype='<f4').astype(float)
        result[name]=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),x)
    return result

def job(args):
    sp,uid,ref,clean,source,start,snr,noise=args
    lead=16000; tail=8000; n=lead+len(clean)+tail
    sl=slice(lead,lead+len(clean))
    if source=='solar2a':
        z=r.loop(noise,n,0)
    else:
        z=noise[start*8000:start*8000+n].copy()
        assert len(z)==n
    z*=r.rms(clean)/r.rms(z[sl])*10**(-snr/20)
    x=np.pad(clean,(lead,tail))+z
    x*=min(1,.95/np.max(abs(x)))
    old=tr.scans(x); new=pd.scans(x,1)
    rows=[]; cache={}
    for method in METHODS:
        if method=='nr':
            filtered=x; events=[]
        else:
            scan=old if method=='old_fixed' else new
            mode={'old_fixed':'fixed','phase_fixed':'fixed','phase_fast':'fast','phase_fade':'fast_fade'}[method]
            filtered,events=tr.process(x,scan,mode)
        y=r.nr(filtered)[sl]
        digest=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest()
        if digest not in cache: cache[digest]=r.score(y,ref)[1]
        N,H,S,D,I=cache[digest]
        rows.append(dict(source=source,start_s=start,speaker=sp,utterance=uid,snr=snr,method=method,N=N,H=H,S=S,D=D,I=I,output_sha=digest,events=json.dumps(events)))
    return rows

def main():
    noise=read_noise(); corpus=r.corpus()
    jobs=[(sp,uid,ref,x,source,start,snr,noise[source])
          for source,start in WINDOWS for sp,uid,ref,x in corpus for snr in r.ANCH]
    out=ROOT/'results';out.mkdir(exist_ok=True)
    rows=[]; t=time.monotonic()
    with ProcessPoolExecutor(max_workers=4,initializer=r.init) as pool:
        futures=[pool.submit(job,j) for j in jobs]
        for f in as_completed(futures):
            rows.extend(f.result())
            if len(rows)%100==0: print(len(rows),'outputs',round(time.monotonic()-t),'s',flush=True)
    rows.sort(key=lambda v:(v['source'],v['start_s'],v['speaker'],v['snr'],v['method']))
    with (out/'counts.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('complete',len(rows),round(time.monotonic()-t),'s',flush=True)

if __name__=='__main__': main()
