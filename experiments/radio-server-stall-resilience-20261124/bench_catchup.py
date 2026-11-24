"""Stable delivery following a prefilled buffer. Signal is a synthetic tone."""
import json
import numpy as np
from ssb.radio_server.jitter import AdaptivePlayback

def run(contest,fast):
    b=AdaptivePlayback(contest,fast);step=128 if contest else 256
    initial=2400 if contest else 4800
    seq=0;cursor=0
    def push(n):
        nonlocal seq,cursor
        x=(.1*np.sin(2*np.pi*1000*np.arange(cursor,cursor+n)/48000)).astype('float32')
        b.push(seq,x);seq+=1;cursor+=n
    push(initial);hit=None;max_ratio=1.;rows=[]
    for i in range(1,30*48000//step+1):
        b.render(step);push(step);s=b.state();max_ratio=max(max_ratio,s['ratio'])
        if hit is None and s['buffer_ms']<=s['target_ms']+5:hit=i*step/48000
        if i%(48000//step)==0:rows.append([i*step/48000,s['buffer_ms'],s['target_ms'],s['ratio']])
    return dict(contest=contest,fast=fast,initial_ms=initial/48,first_within_5ms_s=hit,max_ratio=max_ratio,final=b.state(),trace=rows)
if __name__=='__main__':
    rows=[run(c,f) for c in (True,False) for f in (False,True)]
    print(json.dumps(rows,indent=2))
