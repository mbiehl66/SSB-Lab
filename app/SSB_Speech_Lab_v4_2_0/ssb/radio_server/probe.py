"""Native diagnostic client; measures stream delivery, not acoustic latency."""
import argparse
import asyncio
import json
import os
import statistics
import time
from aiohttp import ClientSession, WSMsgType
from .profiles import HEADER, RATE, FLAG_OVERFLOW

def summary(values):
    if not values:
        return None
    ordered = sorted(values)
    def pct(p):
        return round(ordered[min(len(ordered)-1, int(p*(len(ordered)-1)))], 3)
    return {"median": round(statistics.median(ordered), 3),
            "p95": pct(.95), "p99": pct(.99), "max": round(ordered[-1], 3)}

async def run(url, seconds, same_host=False, stream='raw'):
    if stream not in ('raw', 'processed'):
        raise ValueError('Unknown stream')
    path = '/v1/listen' if stream == 'processed' else '/v1/audio'
    token = os.environ.get("SSB_RADIO_TOKEN")
    headers = {"Authorization": "Bearer " + token} if token else {}
    arrivals, callback_ages, sender_intervals = [], [], []
    delivery_ages, adc_delivery_ages, state_rtts = [], [], []
    last_seq = last_arrival = last_callback = None
    gaps = packets = overflow = samples = unknown_adc = 0
    early_close = False
    started = time.monotonic()
    async with ClientSession(headers=headers) as session:
        async with session.get(url + "/v1/state") as r:
            r.raise_for_status()
            before = await r.json()
        # Warmed HTTP request RTT; no inference about asymmetric one-way delay.
        for _ in range(20):
            t = time.monotonic_ns()
            async with session.get(url + "/v1/state") as r:
                r.raise_for_status()
                await r.read()
            state_rtts.append((time.monotonic_ns()-t)/1e6)
        async with session.ws_connect(url + path) as ws:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                try:
                    msg = await ws.receive(timeout=max(.001, deadline-time.monotonic()))
                except asyncio.TimeoutError:
                    break
                if msg.type != WSMsgType.BINARY:
                    early_close = True
                    break
                now = time.monotonic_ns()
                if len(msg.data) <= HEADER.size or (len(msg.data)-HEADER.size)%4:
                    raise RuntimeError("Malformed audio packet")
                seq, adc, callback, flags = HEADER.unpack_from(msg.data)
                if last_seq is not None:
                    gaps += max(0, seq-last_seq-1)
                    arrivals.append((now-last_arrival)/1e6)
                    sender_intervals.append((callback-last_callback)/1e6)
                if same_host:
                    if now < callback:
                        raise RuntimeError("Invalid same-host clock comparison")
                    delivery_ages.append((now-callback)/1e6)
                    if adc:
                        adc_delivery_ages.append((now-adc)/1e6)
                if adc:
                    callback_ages.append((callback-adc)/1e6)
                else:
                    unknown_adc += 1
                last_seq, last_arrival, last_callback = seq, now, callback
                packets += 1
                samples += (len(msg.data)-HEADER.size)//4
                overflow += bool(flags & FLAG_OVERFLOW)
        async with session.get(url + "/v1/state") as r:
            r.raise_for_status()
            after = await r.json()
    return {"elapsed_s": round(time.monotonic()-started, 3),
            "stream": stream, "requested_s": seconds, "early_close": early_close,
            "packets": packets, "missing_packets": gaps, "overflow_packets": overflow,
            "received_audio_s": samples/RATE, "unknown_adc_packets": unknown_adc,
            "interarrival_ms": summary(arrivals), "sender_interval_ms": summary(sender_intervals),
            "estimated_adc_to_callback_ms": summary(callback_ages),
            "same_host": same_host,
            "callback_to_client_ms": summary(delivery_ages),
            "estimated_adc_to_client_ms": summary(adc_delivery_ages),
            "state_http_rtt_ms": summary(state_rtts),
            "server_before": before, "server_after": after,
            "note": "Same-host delivery ages require shared monotonic clock; remote RTT is not one-way latency. No playback, algorithmic signal delay or RF-to-ADC delay measured."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url", help="e.g. http://127.0.0.1:8765")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--same-host", action="store_true", help="ONLY when server and probe share the same OS monotonic clock")
    p.add_argument('--stream', choices=('raw', 'processed'), default='raw')
    a = p.parse_args()
    if not 0 < a.seconds <= 3600:
        p.error("seconds must be > 0 and <= 3600")
    print(json.dumps(asyncio.run(run(a.url.rstrip("/"), a.seconds, a.same_host, a.stream)), indent=2))

if __name__ == "__main__":
    main()
