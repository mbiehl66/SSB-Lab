"""Benchmark unchanged server DSP, given a mono 48 kHz float32 raw audio file."""
import json,sys,time
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

def run(x,engine,contest,config,block):
    d=LegacyDSP(engine,contest,config);y=[];times=[]
    try:
        for i in range(0,len(x),block):
            t=time.perf_counter_ns();y.append(d.process(x[i:i+block]));times.append((time.perf_counter_ns()-t)/1e6)
    finally:d.close()
    return np.concatenate(y), times

def main():
    x=np.fromfile(sys.argv[1],dtype='<f4');x=x[:len(x)//512*512];results=[]
    cases=[('front classic','front',True,{},256),('front v3','front',False,{'params':{'blanker_mode':'v3'}},512)]
    for c,b in [(True,256),(False,512)]:
        cases.extend([('spectral','conventional',c,{},b),('three-stage','conventional',c,{'params':{'chain_enabled':dict(spectral=True,multi=True,mask=True)}},b)])
    for label,e,c,p,b in cases:
        y,t=run(x,e,c,p,b);n=min(4*48000,len(x));ref,_=run(x[:n],e,c,p,128)
        results.append(dict(case=label,mode='contest' if c else 'normal',block=b,blocks=len(t),audio_s=len(x)/48000,p50_ms=float(np.median(t)),p95_ms=float(np.percentile(t,95)),p99_ms=float(np.percentile(t,99)),max_ms=max(t),over_block=sum(v>b/48 for v in t),partition_max_abs_error=float(np.max(abs(y[:n]-ref))),finite=bool(np.isfinite(y).all())))
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
