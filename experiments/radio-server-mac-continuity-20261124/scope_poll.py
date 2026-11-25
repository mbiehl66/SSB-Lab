#!/usr/bin/env python3
"""Connect to the scope WebSocket while local audio clients are active."""
import argparse,asyncio,json,time
from aiohttp import ClientSession,WSMsgType
async def run(url,seconds,out):
 rows=[]; start=time.monotonic(); end=start+seconds
 async with ClientSession() as s:
  async with s.ws_connect(url+'/v1/scope') as ws:
   while time.monotonic()<end:
    try:msg=await ws.receive(timeout=min(1,end-time.monotonic()))
    except asyncio.TimeoutError:continue
    if msg.type==WSMsgType.TEXT:
     try:rows.append({'elapsed_s':round(time.monotonic()-start,3),'scope':json.loads(msg.data)})
     except json.JSONDecodeError:rows.append({'elapsed_s':round(time.monotonic()-start,3),'parse_error':True})
    elif msg.type in (WSMsgType.CLOSED,WSMsgType.ERROR):break
 result={'source':'scope WebSocket; validates connection/data only, not browser UI rendering','duration_s':round(time.monotonic()-start,3),'messages':len(rows),'scope_ok_messages':sum(bool(x.get('scope',{}).get('ok')) for x in rows),'rows':rows}
 with open(out,'w') as f:f.write(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8765');p.add_argument('--seconds',type=int,default=60);p.add_argument('--out',required=True);a=p.parse_args();asyncio.run(run(a.url,a.seconds,a.out))
