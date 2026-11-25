#!/usr/bin/env python3
"""Measure live CoreAudio USB callback cadence and reported ADC age."""
import argparse, json, time
from pathlib import Path
import numpy as np
import sounddevice as sd


def summary(values):
    if not values:
        return None
    return {k: round(float(v), 4) for k, v in zip(
        ("min", "p50", "p95", "p99", "max"),
        (np.min(values), np.percentile(values,50), np.percentile(values,95), np.percentile(values,99), np.max(values)))}


def measure(device, rate, block, seconds):
    rows = []
    overruns = 0
    callback_errors = []
    def callback(indata, frames, timing, status):
        nonlocal overruns
        now = time.monotonic_ns()
        rows.append((now, timing.currentTime-timing.inputBufferAdcTime if timing.inputBufferAdcTime > 0 else None,
                     frames, float(np.sqrt(np.mean(np.square(indata[:,0],dtype=np.float64)))), bool(status.input_overflow)))
        overruns += bool(status.input_overflow)
    stream = sd.InputStream(device=device, channels=1, samplerate=rate, blocksize=block,
                            dtype="float32", latency="low", callback=callback)
    stream.start()
    reported_latency = stream.latency*1000
    start = time.monotonic()
    while time.monotonic()-start < seconds:
        time.sleep(.1)
    stream.stop()
    stream.close()
    intervals = [(rows[i][0]-rows[i-1][0])/1e6 for i in range(1,len(rows))]
    ages = [r[1]*1000 for r in rows if r[1] is not None and 0 <= r[1] <= 2]
    rms = [r[3] for r in rows]
    return {"block_samples":block,"block_ms":block/rate*1000,"requested_seconds":seconds,
            "callback_count":len(rows),"expected_callback_count":seconds*rate/block,
            "reported_input_latency_ms":reported_latency,"callback_interval_ms":summary(intervals),
            "estimated_adc_to_callback_ms":summary(ages),"input_rms_dbfs":summary([20*np.log10(max(x,1e-7)) for x in rms]),
            "input_overflows":overruns,"frame_counts":sorted(set(r[2] for r in rows)),
            "limitations":"CoreAudio ADC-to-callback estimate from PortAudio timing; no RF transmitted; input level depends on current receiver band and activity"}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--device",type=int,required=True);p.add_argument("--rate",type=int,default=48000)
    p.add_argument("--seconds",type=float,default=10);p.add_argument("--blocks",type=int,nargs="+",default=[64,128,256,512,1024]);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    results=[]
    for block in a.blocks:
        results.append(measure(a.device,a.rate,block,a.seconds))
    result={"device":sd.query_devices(a.device)["name"],"device_index":a.device,"sample_rate_hz":a.rate,"runs":results}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))


if __name__=="__main__":main()
