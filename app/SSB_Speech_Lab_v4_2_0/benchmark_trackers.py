"""Solar tracker benchmark on real mono 48 kHz little-endian float32 AF."""
import json,sys,time
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

def run(x,block,enabled):
    d=LegacyDSP('front',block<=256,{'solar':enabled,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':.7}})
    y=[];times=[];first=None;locks=None;counts=[]
    try:
        for i in range(0,len(x),block):
            t=time.perf_counter_ns();y.append(d.process(x[i:i+block]));times.append((time.perf_counter_ns()-t)/1e6)
            status=d.tracker_status
            if status:
                counts.append(status['lines'])
                if first is None and status['lines']:first=(i+block)/48000
                if locks is None and status['detectors']['solar']['mode']=='locked':locks=(i+block)/48000
    finally:d.close()
    return np.concatenate(y),dict(blocks=len(times),median_ms=float(np.median(times)),p99_ms=float(np.percentile(times,99)),max_ms=max(times),over_block=sum(v>block/48 for v in times),first_notch_s=first,first_lock_s=locks,median_lines=float(np.median(counts)) if counts else 0)

def main():
    results=[]
    for file in sys.argv[1:]:
        x=np.fromfile(file,dtype='<f4');x=x[:len(x)//512*512]
        for block in (256,512):
            a,off=run(x,block,False);b,on=run(x,block,True)
            rms=lambda z:float(np.mean(z**2))
            tail=slice(480000,None) if len(x)>480000 else None
            results.append(dict(file=file,block=block,seconds=len(x)/48000,off=off,on=on,rms_reduction_db=10*np.log10(rms(a)/max(rms(b),1e-20)),settled_rms_reduction_db=10*np.log10(rms(a[tail])/max(rms(b[tail]),1e-20)) if tail else None))
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
