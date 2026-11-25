"""One matched warmed-worker replay per invocation. Run in separate processes."""
import argparse,json,time
import numpy as np
from ssb.radio_server.dpdf import DpdfPackets
from ssb.radio_server.ordered_worker import OrderedWorker
from ssb.radio_server.metrics import LatencyWindow
from ssb.suppression.neural.vad_stream import VADStream

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('audio');p.add_argument('model');p.add_argument('vad');p.add_argument('--threads',type=int,choices=[1,2],required=True);a=p.parse_args()
    import torch
    torch.set_num_threads(a.threads)
    pcm=np.fromfile(a.audio,'<f4');prefix=pcm[:3*48000];x=pcm[3*48000:9*48000];assert len(x)==6*48000
    d=DpdfPackets(dict(dpdf_path=a.model,dpdf_profile='dpdfnet8',dpdf_packet_ms=10));v=VADStream(a.vad)
    def warm_d():
        for i in range(0,len(prefix),480):d.process(prefix[i:i+480])
    warm_d();ref=[d.process(x[i:i+480]) for i in range(0,len(x),480)];d.reset()
    def dp(y):
        if y is None:warm_d();return None
        return d.process(y)
    def vad(y):
        if y is None:
            for i in range(0,len(prefix),4800):v.process(prefix[i:i+4800])
            return None
        return v.process(y)
    w=OrderedWorker(dp,d.reset,d.close,capacity=24);vw=OrderedWorker(vad,lambda:None,capacity=2)
    def prime(worker):
        worker.submit(-1,None);limit=time.monotonic()+30
        while not worker.drain():
            if worker.health()[0] or time.monotonic()>limit:raise RuntimeError(worker.state())
            time.sleep(.005)
        while worker.health()[1]:time.sleep(.001)
        before=worker.state()
        worker.processing=LatencyWindow();worker.queue_wait=LatencyWindow();worker.thread_cpu=LatencyWindow();worker.wall_minus_cpu=LatencyWindow();worker.max_processing_ms=0.;worker.high_water=0
        return before
    try:
        warm=[prime(w),prime(vw)];ready={};vready=set();miss=wrong=vmiss=0;start=time.monotonic();N=len(ref)
        for k in range(N+5):
            time.sleep(max(0,start+k*.01-time.monotonic()))
            for key,out,_ in w.drain():ready[key]=out
            for key,out,_ in vw.drain():vready.add(key)
            if k>=2 and k-2<N:
                j=k-2;y=ready.pop(j,None)
                if y is None:miss+=1
                else:wrong+=not np.array_equal(y,ref[j])
                for old in [q for q in ready if q<j]:del ready[old]
            if k>=4 and (k-4)%10==9 and k-4<N:
                j=k-4;vmiss+=j not in vready;vready={q for q in vready if q>j}
            if k<N:
                w.submit(k,x[k*480:(k+1)*480])
                if k%10==9:vw.submit(k,x[(k-9)*480:(k+1)*480])
        print(json.dumps(dict(threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),warmup=warm,packets=N,deadline_misses=miss,delivered_different=wrong,vad_deadline_misses=vmiss,neural=w.state(),vad=vw.state()),indent=2))
    finally:w.close();vw.close()
if __name__=='__main__':main()
