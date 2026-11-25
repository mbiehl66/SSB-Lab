#!/usr/bin/env python3
"""Deterministic client-buffer experiment; it models samples, not radio/network hardware."""
import json
from pathlib import Path
import numpy as np
from ssb.radio_server.playback import PlaybackBuffer
from ssb.radio_server.profiles import RATE

def simulate(mode,scenario,seconds=12):
 contest=mode=='contest'; target=12 if contest else 30; limit=25 if contest else 70
 b=PlaybackBuffer(target,limit); packet=256; interval=packet/RATE; frames=128; tick=frames/RATE
 n=int(seconds/interval); events=[]
 for i in range(n):
  if scenario=='single_missing' and i==100:continue
  arrival=i*interval
  if scenario=='jitter_burst':
   # 20-packet batches wait for a 35-ms delivery pause, then arrive together.
   arrival=(i//20)*20*interval + 0.035
  events.append((arrival,i))
 now=0.; next_render=tick; idx=0; silent=0; rendered=0; min_occ=1e9; max_occ=0
 end=max((e[0] for e in events),default=0.0)
 while now<end:
  next_event=events[idx][0] if idx<len(events) else end+1
  if next_event<=next_render and next_event<=end:
   now=next_event
   while idx<len(events) and events[idx][0]<=now:
    _,seq=events[idx]; b.push(seq,np.ones(packet,dtype=np.float32)); idx+=1
   continue
  if next_render<=end:
   now=next_render; out=b.render(frames); silent+=int(np.count_nonzero(out==0)); rendered+=len(out)
   occ=b.state()['buffer_ms']; min_occ=min(min_occ,occ); max_occ=max(max_occ,occ); next_render+=tick
  else:break
 return {'mode':mode,'scenario':scenario,'target_ms':target,'limit_ms':limit,'packets':n,'delivered_packets':len(events),
         'synthetic_silence_ms':round(silent/RATE*1000,3),'rendered_ms':round(rendered/RATE*1000,3),
         'silence_fraction':round(silent/max(1,rendered),5),'buffer_underruns':b.underruns,'buffer_overruns':b.overruns,
         'buffer_gaps':b.gaps,'remaining_buffer_ms':round(b.state()['buffer_ms'],3),'min_observed_occupancy_ms':round(min_occ,3),'max_observed_occupancy_ms':round(max_occ,3),
         'interpretation':'synthetic fixed-size PCM; excludes audio-device timing, actual browser scheduling, RF signal delay and LAN transport'}
if __name__=='__main__':
 rows=[simulate(m,s) for m in ('contest','normal') for s in ('steady','single_missing','jitter_burst')]
 out=Path(__file__).parent/'playback-jitter-simulation.json'; out.write_text(json.dumps(rows,indent=2)+'\n')
 print(json.dumps(rows,indent=2))
