"""Paced mock inference, 3ms service, 10ms input hop, 20ms after-input deadline."""
import time,json
from pathlib import Path
from ssb.radio_server.ordered_worker import OrderedWorker

def run(capacity,stall_ms):
    calls=[];hook=[]
    def process(k):
        if k==20:
            a=time.monotonic();time.sleep(stall_ms/1000);hook.append((time.monotonic()-a)*1000)
        time.sleep(.003);calls.append(k);return len(calls)
    w=OrderedWorker(process,lambda:None,capacity=capacity)
    ready={};missed=wrong=0;t0=time.monotonic();N=100
    try:
        for k in range(N+3):
            time.sleep(max(0,t0+k*.01-time.monotonic()))
            for key,val,_ in w.drain():ready[key]=val
            if k>=2 and k-2<N:
                j=k-2;val=ready.pop(j,None)
                if val is None:missed+=1
                elif val!=j+1:wrong+=1
                for old in [a for a in ready if a<j]:del ready[old]
            if k<N:w.submit(k,k)
        st=w.state();assert len(hook)==1
        return dict(capacity=capacity,stall_ms=stall_ms,actual_stall_ms=hook[0],missing_packets=missed,wrong_outputs=wrong,processed=len(calls),contiguous=calls==list(range(len(calls))),state=st)
    finally:w.close()
if __name__=='__main__':
    rows=[]
    for stall in [25,80,120]:
        for rep in range(3):
            for capacity in [8,24]:
                r=run(capacity,stall);r['repeat']=rep;rows.append(r);Path('queue-results.json').write_text(json.dumps(rows,indent=2)+'\n');print(stall,rep,capacity,r['missing_packets'],r['processed'],r['state']['overflows'],flush=True)
