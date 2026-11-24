"""Native low-latency AF client. Run --help for options."""
import argparse
import asyncio
import json
import os
import time
import numpy as np
from aiohttp import ClientSession, WSMsgType
from .profiles import HEADER, RATE, FLAG_OVERFLOW, FLAG_DISCONTINUITY
from .playback import PlaybackBuffer
from .jitter import AdaptivePlayback

async def listen(url, device, seconds, adaptive_jitter=False, fast_catchup=False):
    import sounddevice as sd
    token = os.environ.get('SSB_RADIO_TOKEN')
    headers = {'Authorization': 'Bearer '+token} if token else {}
    async with ClientSession(headers=headers) as session:
        async with session.get(url+'/v1/state') as r:
            r.raise_for_status()
            state = await r.json()
        p = state['audio']['profile']
        contest = p['mode'] == 'contest'
        buf = AdaptivePlayback(contest, fast_catchup) if adaptive_jitter else PlaybackBuffer(12 if contest else 30, 25 if contest else 70)
        output_underflows = 0
        def callback(outdata, frames, timing, status):
            nonlocal output_underflows
            output_underflows += bool(status.output_underflow)
            outdata[:, 0] = buf.render(frames)
        sd.check_output_settings(device=device, channels=1, samplerate=RATE, dtype='float32')
        async with session.ws_connect(url+'/v1/listen') as ws:
            with sd.OutputStream(device=device, channels=1, samplerate=RATE, dtype='float32',
                                 blocksize=128 if contest else 256, latency='low', callback=callback) as stream:
                start = time.monotonic()
                try:
                    while not seconds or time.monotonic()-start < seconds:
                        try:
                            msg = await ws.receive(timeout=1.)
                        except asyncio.TimeoutError:
                            raise RuntimeError('No audio received for one second')
                        if msg.type != WSMsgType.BINARY:
                            raise RuntimeError('Audio connection closed')
                        if len(msg.data) <= HEADER.size or (len(msg.data)-HEADER.size)%4:
                            raise RuntimeError('Invalid PCM packet')
                        seq, _, _, flags = HEADER.unpack_from(msg.data)
                        samples = np.frombuffer(msg.data, dtype='<f4', offset=HEADER.size)
                        buf.push(seq, samples, bool(flags & (FLAG_OVERFLOW | FLAG_DISCONTINUITY)))
                finally:
                    print(json.dumps(dict(buf.state(), output_underflows=output_underflows,
                          reported_output_latency_ms=stream.latency*1000), indent=2))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('url', nargs='?', default='http://127.0.0.1:8765')
    p.add_argument('--list-devices', action='store_true')
    p.add_argument('--device', type=int, help='Explicit speaker/headphone output (required)')
    p.add_argument('--seconds', type=float, default=0, help='0 = until interrupted')
    p.add_argument('--adaptive-jitter', action='store_true', help='Opt-in bounded adaptive playback')
    p.add_argument('--fast-catchup', action='store_true', help='Experimental faster playback rate correction (requires adaptive jitter)')
    a = p.parse_args()
    if a.fast_catchup and not a.adaptive_jitter:p.error('--fast-catchup requires --adaptive-jitter')
    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if a.device is None or a.seconds < 0:
        p.error('Specify an output device and nonnegative duration; do not select radio USB output')
    import sounddevice as sd
    if 'usb audio codec' in sd.query_devices(a.device, 'output')['name'].lower():
        p.error('Refusing radio USB audio output; select speakers/headphones')
    try:
        asyncio.run(listen(a.url.rstrip('/'), a.device, a.seconds, a.adaptive_jitter, a.fast_catchup))
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()
