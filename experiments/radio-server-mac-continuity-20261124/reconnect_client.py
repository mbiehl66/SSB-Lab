#!/usr/bin/env python3
"""Repeated local WebSocket client interruptions/reconnections; no radio changes."""
import argparse,asyncio,json,os,time
from aiohttp import ClientSession,WSMsgType
from ssb.radio_server.profiles import HEADER
async def main():
 p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8765');p.add_argument('--cycles',type=int,default=4);p.add_argument('--connected-s',type=float,default=12);p.add_argument('--pause-s',type=float,default=3);p.add_argument('--out',required=True);a=p.parse_args(); token=os.environ.get('SSB_RADIO_TOKEN'); h={'Authorization':'Bearer '+token} if token else {}; rows=[]
 async with ClientSession(headers=h) as s:
  for i in range(a.cycles):
   start=time.monotonic(); n=0; last=None; gaps=0
   try:
    async with s.ws_connect(a.url+'/v1/listen') as ws:
     until=start+a.connected_s
     while time.monotonic()<until:
      remaining=until-time.monotonic()
      if remaining<=0:break
      try:msg=await ws.receive(timeout=remaining)
      except asyncio.TimeoutError:
       if time.monotonic()>=until:break
       raise
      if msg.type!=WSMsgType.BINARY:break
      seq=HEADER.unpack_from(msg.data)[0]
      if last is not None:gaps+=max(0,seq-last-1)
      last=seq;n+=1
   except Exception as e:rows.append({'cycle':i,'error':repr(e),'messages':n,'gaps':gaps})
   else:rows.append({'cycle':i,'connected_s':round(time.monotonic()-start,3),'messages':n,'gaps':gaps})
   if i+1<a.cycles:await asyncio.sleep(a.pause_s)
  async with s.get(a.url+'/v1/state') as r:state=await r.json()
 out={'simulation':'localhost close and reconnect; no LAN measurement','cycles':rows,'server_state_after':state};open(a.out,'w').write(json.dumps(out,indent=2)+'\n');print(json.dumps({'cycles':rows},indent=2))
if __name__=='__main__':asyncio.run(main())
