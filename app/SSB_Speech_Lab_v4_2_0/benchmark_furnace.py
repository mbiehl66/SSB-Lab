"""Compare furnace tracker on/off using raw mono 48 kHz float32 recordings."""
import json, sys, time
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

def run(x, block, enabled):
    config={'furnace':enabled,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':.7}}
    d=LegacyDSP('front',block<=256,config); times=[]; output=[]; counts=[]
    try:
        for i in range(0,len(x),block):
            t=time.perf_counter_ns(); output.append(d.process(x[i:i+block]));times.append((time.perf_counter_ns()-t)/1e6)
            if d.tracker_status: counts.append(d.tracker_status['lines'])
    finally:d.close()
    y=np.concatenate(output)
    return y,dict(blocks=len(times),median_ms=float(np.median(times)),p99_ms=float(np.percentile(times,99)),max_ms=max(times),over_block=int(sum(v>block/48 for v in times)),median_lines=float(np.median(counts)) if counts else 0)

def main():
    results=[]
    for file in sys.argv[1:]:
        x=np.fromfile(file,dtype='<f4');x=x[:len(x)//512*512]
        for block in (256,512):
            a,off=run(x,block,False);b,on=run(x,block,True)
            # Whole-waveform RMS after first second: not a speech metric.
            s=slice(48000,None); attenuation=10*np.log10(np.mean(a[s]**2)/max(np.mean(b[s]**2),1e-20))
            results.append(dict(file=file,block=block,seconds=len(x)/48000,off=off,on=on,rms_reduction_db=float(attenuation)))
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
