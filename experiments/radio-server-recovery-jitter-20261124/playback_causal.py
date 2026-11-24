"""Causal deterministic delivery simulation; constant PCM is not speech quality evidence."""
import json
import numpy as np
from ssb.radio_server.playback import PlaybackBuffer
from ssb.radio_server.jitter import AdaptivePlayback


def simulate(contest, scenario, adaptive, seconds=20):
    b=AdaptivePlayback(contest) if adaptive else PlaybackBuffer(12 if contest else 30,25 if contest else 70)
    packet=256 if contest else 512
    render=128 if contest else 256
    rate=48000; events=[]; last=0
    for seq, generated in enumerate(range(packet,seconds*rate+1,packet)):
        if scenario=='single_missing' and seq==int(2.5*rate/packet):continue
        # Pause each second, beginning at 250ms, for 35ms; hold only packets
        # actually generated within that interval, preserve TCP ordering.
        phase=generated%rate
        arrival=generated
        if scenario=='pause35' and 12000<=phase<13680:arrival=generated-phase+13680
        if scenario=='pause80' and 12000<=phase<15840:arrival=generated-phase+15840
        arrival=max(last,arrival);last=arrival;assert arrival>=generated
        events.append((arrival,seq))
    i=0;silence=0;poststartup=0;occupancy=[];targets=[]
    x=np.ones(packet,dtype=np.float32)
    for tick in range(render,seconds*rate+1,render):
        while i<len(events) and events[i][0]<=tick:
            b.push(events[i][1],x);i+=1
        y=b.render(render)
        if tick>rate:
            silence+=np.count_nonzero(y==0);poststartup+=len(y)
            occupancy.append(b.state()['buffer_ms']);targets.append(b.target/48)
    return dict(mode='contest' if contest else 'normal',scenario=scenario,adaptive=adaptive,seconds=seconds,silence_ms=round(silence/rate*1000,3),silence_fraction=silence/poststartup,occupancy_p50_ms=float(np.median(occupancy)),occupancy_p99_ms=float(np.percentile(occupancy,99)),max_target_ms=max(targets),**b.state())

if __name__=='__main__':
    rows=[simulate(c,s,a) for c in (True,False) for s in ('steady','single_missing','pause35','pause80') for a in (False,True)]
    print(json.dumps(rows,indent=2))
