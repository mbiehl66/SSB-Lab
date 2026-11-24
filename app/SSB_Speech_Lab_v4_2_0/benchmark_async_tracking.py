"""Paced AF replay comparing synchronous and independent tracker scheduling."""
import json, sys, time
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

def run(x,block,tracker,independent):
    d=LegacyDSP('front',block<=256,{tracker:True,'async_tracking':independent,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':.7}})
    times=[];out=[];locks=0;first=None;late=[]
    try:
        start=time.monotonic()
        for i in range(0,len(x),block):
            due=start+i/48000
            time.sleep(max(0,due-time.monotonic()))
            t=time.monotonic();out.append(d.process(x[i:i+block]));end=time.monotonic()
            times.append((end-t)*1000);late.append(max(0,end-(due+block/48000))*1000)
            if d.tracker_status and d.tracker_status['lines']:
                if first is None:first=(i+block)/48000
                locks+=1
        state=d.analysis.state() if d.analysis else None
    finally:d.close()
    y=np.concatenate(out);return dict(blocks=len(times),median_ms=float(np.median(times)),p99_ms=float(np.percentile(times,99)),max_ms=max(times),over_block=int(sum(t>block/48 for t in times)),late_completion_blocks=int(sum(v>0 for v in late)),max_lateness_ms=max(late),first_notch_s=first,active_blocks=locks,analysis=state,rms_reduction_db=float(10*np.log10(np.mean(x*x)/max(np.mean(y*y),1e-20))))

def main():
    tracker,file,seconds=sys.argv[1],sys.argv[2],float(sys.argv[3]);results=[]
    x=np.fromfile(file,dtype='<f4')[:int(seconds*48000)];x=x[:len(x)//256*256]
    for independent in (False,True):
        r=run(x,256,tracker,independent);results.append(dict(tracker=tracker,file=file,seconds=len(x)/48000,independent=independent,**r))
    with open(tracker+'_async_measurements.json','w') as f:json.dump(results,f,indent=2)
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
