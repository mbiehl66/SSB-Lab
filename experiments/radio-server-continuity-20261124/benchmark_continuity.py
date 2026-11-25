"""Controlled mock scheduling experiment; not a hardware or neural DSP test.
Use the baseline capture/dsp_worker/profiles/metrics in ./old and new app on PYTHONPATH.
"""
import asyncio, argparse, json, threading, time
from pathlib import Path
from dataclasses import replace
import numpy as np
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.continuity import LoopMailbox
from ssb.radio_server.profiles import PROFILES, HEADER
from old.capture import Capture as OldCapture
from old.dsp_worker import DSPWorker as OldWorker

class Receiver:
    mode = 'mock'
    def __init__(self, scenario):
        self.scenario, self.calls, self.resets = scenario, [], 0
    def process(self, x):
        i = int(x[0]); self.calls.append(i)
        time.sleep(.045 if self.scenario == 'dsp_stall' and i == 23 else .0003)
        return x
    def reset(self): self.resets += 1

async def run(policy, scenario, count=80):
    loop = asyncio.get_running_loop(); p = PROFILES['contest']
    if policy == 'new_grace50':
        p = replace(p, max_queue_ms=50, queue_blocks=int(50*48/p.block))
    r = Receiver(scenario); baseline = policy == 'old'
    c = (OldCapture if baseline else Capture)(p, r); c.running = True
    c.worker = (OldWorker if baseline else DSPWorker)(c)
    if not baseline: c.raw_handoff = LoopMailbox(loop, p.queue_blocks, c.publish_raw)
    c.worker.start(); raw, processed = c.subscribe(), c.subscribe(True)
    seen = {'raw': [], 'processed': []}; ages = []
    async def consume(q, name):
        while True:
            packet, at = await q.get()
            if (time.monotonic_ns()-at)/1e6 > p.max_queue_ms: continue
            seen[name].append(HEADER.unpack_from(packet)[0])
            if name == 'processed': ages.append((time.monotonic_ns()-at)/1e6)
    tasks = [asyncio.create_task(consume(raw, 'raw')), asyncio.create_task(consume(processed, 'processed'))]
    start = time.monotonic()+.02
    def produce():
        for i in range(count):
            due = start+i*p.block/48000; time.sleep(max(0, due-time.monotonic()))
            at = time.monotonic_ns(); packet = HEADER.pack(i,0,at,0)+np.full(p.block,i,dtype='<f4').tobytes()
            if baseline: loop.call_soon_threadsafe(c.publish, packet, at)
            else: c.ingest(packet, at)
    t = threading.Thread(target=produce); t.start()
    if scenario == 'loop_stall': loop.call_later(max(0, start-time.monotonic())+.12, time.sleep, .045)
    try:
        await asyncio.to_thread(t.join); await asyncio.sleep(.12)
        return dict(policy=policy, scenario=scenario, sent=count, processed=len(r.calls), resets=r.resets,
                    raw_missing=count-len(set(seen['raw'])), processed_missing=count-len(set(seen['processed'])),
                    processed_age_p99_ms=float(np.percentile(ages,99)) if ages else None,
                    processed_age_max_ms=max(ages) if ages else None, worker=c.worker.state(),
                    raw_handoff=c.raw_handoff.state() if not baseline else None)
    finally:
        c.running = False
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True); await c.worker.stop()
        if not baseline: c.raw_handoff.close()

async def main(out, repeats):
    rows = []
    for scenario in ('steady', 'loop_stall', 'dsp_stall'):
        for trial in range(repeats):
            for policy in ('old', 'new', 'new_grace50'):
                row = await run(policy, scenario); row['trial'] = trial; rows.append(row)
                Path(out).write_text(json.dumps(rows, indent=2)+'\n')
                print(scenario, trial, policy, row['processed'], row['resets'], row['processed_missing'], flush=True)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--out', default='measurements.json'); p.add_argument('--repeats', type=int, default=3)
    a = p.parse_args(); asyncio.run(main(a.out, a.repeats))
