#!/usr/bin/env python3
"""Local client-side pause/burst simulation. Not a LAN path measurement."""
import argparse,asyncio,json,os,time,statistics
from aiohttp import ClientSession,WSMsgType
from ssb.radio_server.profiles import HEADER

def percentiles(xs):
 if not xs:return {'p50':None,'p95':None,'p99':None,'max':None}
 xs=sorted(xs)
 def p(q):return round(xs[min(len(xs)-1,int(q*(len(xs)-1)))],3)
 return {'p50':round(statistics.median(xs),3),'p95':p(.95),'p99':p(.99),'max':round(xs[-1],3)}
async def run(url,seconds,pause_ms,period_ms):
 token=os.environ.get('SSB_RADIO_TOKEN'); headers={'Authorization':'Bearer '+token} if token else {}
 seqs=[]; arrivals=[]; burst=[]; last=None; runlen=0; started=time.monotonic()
 async with ClientSession(headers=headers) as session:
  async with session.ws_connect(url+'/v1/listen') as ws:
   while time.monotonic()-started<seconds:
    phase=(time.monotonic()-started)*1000%period_ms
    if phase<pause_ms: await asyncio.sleep((pause_ms-phase)/1000)
    msg=await ws.receive(timeout=2)
    if msg.type!=WSMsgType.BINARY:break
    now=time.monotonic()
    if len(msg.data)>HEADER.size:
     seq=HEADER.unpack_from(msg.data)[0]; seqs.append(seq)
     if last is not None:
      interval=(now-last)*1000; arrivals.append(interval)
      runlen=runlen+1 if interval<1 else 1
      burst.append(runlen)
     last=now
 async with ClientSession(headers=headers) as session:
  async with session.get(url+'/v1/state') as r: state=await r.json()
 return {'simulation':'client read pauses then drains buffered WebSocket frames','is_lan_measurement':False,'seconds':seconds,'pause_ms':pause_ms,'period_ms':period_ms,'messages':len(seqs),'sequence_gaps':sum(max(0,b-a-1) for a,b in zip(seqs,seqs[1:])),'interarrival_ms':percentiles(arrivals),'burst_run_max_frames_under_1ms':max(burst,default=0),'server_state_after':state}
async def main():
 p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8765');p.add_argument('--seconds',type=float,default=60);p.add_argument('--pause-ms',type=float,default=150);p.add_argument('--period-ms',type=float,default=1000);p.add_argument('--out',required=True);a=p.parse_args()
 result=await run(a.url,a.seconds,a.pause_ms,a.period_ms);open(a.out,'w').write(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':asyncio.run(main())
