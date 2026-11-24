import asyncio
import time
import unittest
from aiohttp import web
from aiohttp.test_utils import TestServer
from ssb.radio_server.probe import run
from ssb.radio_server.profiles import HEADER

class ProbeTest(unittest.IsolatedAsyncioTestCase):
    async def test_stream_selection_and_early_close(self):
        paths=[]
        async def state(request): return web.json_response({})
        async def stream(request):
            paths.append(request.path)
            ws=web.WebSocketResponse(); await ws.prepare(request)
            for i in (0,2):
                at=time.monotonic_ns()
                await ws.send_bytes(HEADER.pack(i,at,at,0)+bytes(1024))
            await ws.close(); return ws
        app=web.Application();app.add_routes([web.get('/v1/state',state),web.get('/v1/audio',stream),web.get('/v1/listen',stream)])
        async with TestServer(app) as server:
            for s in ('raw','processed'):
                r=await run(str(server.make_url('/')).rstrip('/'),1,True,s)
                self.assertEqual(r['stream'],s); self.assertEqual(r['packets'],2)
                self.assertEqual(r['missing_packets'],1);self.assertTrue(r['early_close'])
                self.assertIsNotNone(r['callback_to_client_ms'])
            self.assertEqual(paths,['/v1/audio','/v1/listen'])
