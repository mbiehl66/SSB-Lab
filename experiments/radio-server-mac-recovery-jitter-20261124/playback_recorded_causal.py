#!/usr/bin/env python3
"""Replay recorded AF through causal native playback under packet-delay faults."""
import argparse, json
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from ssb.radio_server.jitter import AdaptivePlayback
from ssb.radio_server.playback import PlaybackBuffer

RATE = 48000


class CountedFixedPlayback(PlaybackBuffer):
    def __init__(self, *args):
        super().__init__(*args)
        self.discarded_samples = self.unfilled_gap_samples = self.last_size = 0

    def push(self, seq, samples, discontinuity=False):
        before = len(self.data)
        missing = 0 if self.last_seq is None else max(0, seq-self.last_seq-1)
        reset = discontinuity or missing > 0
        if reset:
            self.discarded_samples += before
            if not discontinuity:
                self.unfilled_gap_samples += missing*self.last_size
        queued = (0 if reset else before) + len(samples)
        if queued > self.limit:
            self.discarded_samples += queued-self.target
        super().push(seq, samples, discontinuity)
        self.last_size = len(samples)


def simulate(audio, mode, scenario, adaptive, seconds=12):
    contest = mode == "contest"
    packet = 256 if contest else 512
    render = 128 if contest else 256
    buf = AdaptivePlayback(contest) if adaptive else CountedFixedPlayback(12 if contest else 30, 25 if contest else 70)
    audio = audio[:seconds*RATE]
    events = []
    last_arrival = 0
    missing_count = 1 if scenario == "missing1" else (3 if scenario == "missing3" else 0)
    source_lost_samples = missing_count*packet
    gap_start = int(2*RATE/packet)
    for seq, start in enumerate(range(0, len(audio)-packet+1, packet)):
        if gap_start <= seq < gap_start + missing_count:
            continue
        delay_ms = int(scenario[5:]) if scenario.startswith("delay") and 2*RATE <= start < 3*RATE else 0
        generated_ns = (start+packet)*1_000_000_000//RATE
        arrival_ns = max(last_arrival, generated_ns + delay_ms*1_000_000)
        assert arrival_ns >= generated_ns
        last_arrival = arrival_ns
        events.append((arrival_ns, seq, audio[start:start+packet]))
    out_samples = 0
    zero_samples = 0
    occupancy = []
    targets = []
    target_history = []
    i = 0
    for tick in range(render, seconds*RATE+1, render):
        t_ns = tick*1_000_000_000//RATE
        while i < len(events) and events[i][0] <= t_ns:
            _, seq, samples = events[i]
            buf.push(seq, samples)
            i += 1
        y = buf.render(render)
        if tick > RATE:
            out_samples += len(y)
            zero_samples += int(np.count_nonzero(np.abs(y) < 1e-12))
            st = buf.state()
            occupancy.append(st["buffer_ms"])
            targets.append(st.get("target_ms", 12 if contest else 30))
            if tick % RATE < render:
                target_history.append({"elapsed_s":tick/RATE,"target_ms":st.get("target_ms",12 if contest else 30),"occupancy_ms":st["buffer_ms"]})
    st = buf.state()
    return {"mode": mode, "scenario": scenario, "adaptive": adaptive, "seconds": seconds,
            "source_samples": len(audio), "source_rms": float(np.sqrt(np.mean(audio.astype(np.float64)**2))),
            "source_lost_packets":missing_count,"source_lost_samples":source_lost_samples,
            "discarded_samples":st.get("discarded_samples",getattr(buf,"discarded_samples",0)),
            "concealed_samples":st.get("concealed_samples",0),
            "unfilled_gap_samples":st.get("unfilled_gap_samples",getattr(buf,"unfilled_gap_samples",0)),
            "output_samples_post_warmup": out_samples, "zero_output_samples_post_warmup": zero_samples,
            "zero_output_ms_post_warmup": zero_samples*1000/RATE,
            "occupancy_p50_ms": float(np.percentile(occupancy, 50)),
            "occupancy_p99_ms": float(np.percentile(occupancy, 99)), "max_target_ms": max(targets),
            "target_history_1s":target_history, **st}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sample", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--seconds",type=int,default=12)
    a = p.parse_args()
    x, rate = sf.read(str(a.sample), dtype="float32", always_2d=True)
    x = x[:, 0]
    if rate != RATE:
        x = resample_poly(x, RATE, int(rate)).astype(np.float32)
    scenarios = ["steady", "missing1", "missing3"] + [f"delay{x}" for x in (10,25,35,80)]
    rows = [simulate(x, mode, scenario, adaptive,a.seconds)
            for mode in ("contest", "normal")
            for scenario in scenarios
            for adaptive in (False, True)]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"source": str(a.sample), "source_rate_hz": rate,
                                 "source_channel": 0, "sample_rate_hz": RATE,
                                 "delivery_model": "causal ordered packet arrival; fixed added delay during 2–3 seconds; no RF/network socket",
                                 "rows": rows}, indent=2)+"\n")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
