#!/usr/bin/env python3
"""Controlled event-loop/DSP stalls against the real bounded continuity classes.
This is a synthetic PCM scheduler test, not an IC-7300 or neural-model trial.
"""
import argparse, asyncio, json, threading, time
from dataclasses import replace
from pathlib import Path
import numpy as np
from ssb.radio_server.capture import Capture
from ssb.radio_server.continuity import LoopMailbox
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.profiles import HEADER, PROFILES

class Receiver:
    mode='af'
    def __init__(self, stall_kind, stall_ms):
        self.stall_kind, self.stall_ms = stall_kind, stall_ms
        self.calls=[]; self.resets=0; self.stalled=False
    def process(self, x):
        seq=len(self.calls); self.calls.append(seq)
        if self.stall_kind=='dsp' and seq==30 and not self.stalled:
            self.stalled=True; time.sleep(self.stall_ms/1000)
        return x
    def reset(self): self.resets+=1

def packet(i, block):
    at=time.monotonic_ns()
    tone=(.02*np.sin(2*np.pi*750*np.arange(block)/48000)).astype('<f4')
    return HEADER.pack(i,0,at,0)+tone.tobytes(),at

async def run(kind, stall_ms, transport_ms=50, count=180):
    loop=asyncio.get_running_loop()
    p=replace(PROFILES['contest'],max_queue_ms=transport_ms,queue_blocks=max(1,int(transport_ms*48/256)))
    receiver=Receiver(kind,stall_ms); capture=Capture(p,receiver); capture.running=True
    capture.raw_handoff=LoopMailbox(loop,p.queue_blocks,capture.publish_raw)
    capture.worker=DSPWorker(capture,80); capture.worker.start()
    fast=capture.subscribe(True); seen=[]
    async def consume():
        while True:
            data,at=await fast.get(); seen.append(HEADER.unpack_from(data)[0])
    task=asyncio.create_task(consume()); start=time.monotonic()+.05
    def produce():
        for i in range(count):
            time.sleep(max(0,start+i*p.block/48000-time.monotonic()))
            capture.ingest(*packet(i,p.block))
    producer=threading.Thread(target=produce); producer.start()
    if kind=='loop': loop.call_later(max(0,start-time.monotonic())+.12,time.sleep,stall_ms/1000)
    await asyncio.to_thread(producer.join); await asyncio.sleep(.15)
    assert kind!='dsp' or receiver.stalled, 'Requested DSP stall did not execute'
    result={'dsp_stall_executed':receiver.stalled,'kind':kind,'stall_ms':stall_ms,'transport_age_ms':transport_ms,'dsp_backlog_ms':80,
            'input_blocks':count,'receiver_blocks':len(receiver.calls),'receiver_resets':capture.receiver_resets,
            'input_gap_resets':capture.input_gap_resets,'missing_input_packets':capture.input_missing_packets,
            'processed_delivered':len(seen),'processed_missing':count-len(set(seen)),
            'raw_handoff':capture.raw_handoff.state(),'worker':capture.worker.state()}
    capture.running=False; task.cancel(); await asyncio.gather(task,return_exceptions=True)
    capture.raw_handoff.close(); await capture.worker.stop()
    return result

async def main(out, repeats):
    rows=[]
    for kind in ('loop','dsp'):
        for stall in (10,25,45,80):
            for rep in range(repeats):
                row=await run(kind,stall); row['repeat']=rep; rows.append(row)
                Path(out).write_text(json.dumps(rows,indent=2)+'\n')
                print(kind,stall,rep,'reset',row['receiver_resets'],'processed-missing',row['processed_missing'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--out',default='stall-sweep-corrected.json'); p.add_argument('--repeats',type=int,default=3)
    a=p.parse_args(); asyncio.run(main(a.out,a.repeats))
