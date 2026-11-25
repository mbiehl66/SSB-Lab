"""Real DPDF/CNN-GRU workers, paced AF replay; not the full server."""
import argparse,json,time,hashlib
from pathlib import Path
import numpy as np
from ssb.radio_server.dpdf import DpdfPackets
from ssb.radio_server.ordered_worker import OrderedWorker
from ssb.suppression.neural.vad_stream import VADStream
FS=48000;H=480

def run(x,model_path,vad_path,threads,capacity,stall):
    import torch
    torch.set_num_threads(threads)
    d=DpdfPackets(dict(dpdf_path=model_path,dpdf_profile='dpdfnet8',dpdf_packet_ms=10));v=VADStream(vad_path)
    ref=[d.process(x[i:i+H]) for i in range(0,len(x),H)];d.reset()
    hook=[];calls=[]
    def infer(item):
        k,y=item
        if stall and k==200:
            t=time.monotonic();time.sleep(stall/1000);hook.append((time.monotonic()-t)*1000)
        z=d.process(y);calls.append(k);return z
    w=OrderedWorker(infer,d.reset,d.close,capacity=capacity);vw=OrderedWorker(v.process,lambda:None,capacity=2)
    N=len(ref);ready={};vready=set();miss=wrong=vmiss=0;valid=0;start=time.monotonic()
    try:
        for k in range(N+5):
            time.sleep(max(0,start+k*.01-time.monotonic()))
            for key,out,_ in w.drain():ready[key]=out
            for key,out,_ in vw.drain():vready.add(key)
            if k>=2 and k-2<N:
                j=k-2;y=ready.pop(j,None)
                if y is None:miss+=1
                else:
                    valid+=1;wrong+=not np.array_equal(y,ref[j])
                for old in [q for q in ready if q<j]:del ready[old]
            if k>=4 and (k-4)%10==9 and k-4<N:
                j=k-4;vmiss+=j not in vready;vready.discard(j)
                vready={q for q in vready if q>j}
            if k<N:
                w.submit(k,(k,x[k*H:(k+1)*H]))
                if k%10==9:vw.submit(k,x[(k-9)*H:(k+1)*H])
        return dict(threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),capacity=capacity,stall_ms=stall,actual_stall_ms=hook,seconds=len(x)/FS,packets=N,deadline_misses=miss,delivered_exact=valid-wrong,delivered_different=wrong,model_calls=len(calls),contiguous=calls==list(range(len(calls))),vad_deadline_misses=vmiss,neural=w.state(),vad=vw.state())
    finally:w.close();vw.close()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('audio');p.add_argument('model');p.add_argument('vad');p.add_argument('--out',default='real-worker-results.json');a=p.parse_args();x=np.fromfile(a.audio,'<f4')[:6*FS];rows=[]
    for threads,capacity,stall in [(1,24,0),(2,24,0),(1,8,80),(1,24,80),(1,8,120),(1,24,120)]:
        r=run(x,a.model,a.vad,threads,capacity,stall);rows.append(r);Path(a.out).write_text(json.dumps(rows,indent=2)+'\n');print(threads,capacity,stall,r['deadline_misses'],r['delivered_different'],r['model_calls'],r['neural']['overflows'],r['vad_deadline_misses'],flush=True)
if __name__=='__main__':main()
