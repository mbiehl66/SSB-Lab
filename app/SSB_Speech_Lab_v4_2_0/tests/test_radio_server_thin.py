import unittest
import queue
from unittest.mock import patch
import numpy as np
from aiohttp.test_utils import TestServer, TestClient
from ssb.radio_server.filters import AFFilters
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.server import make_app
from ssb.radio_server.capture import Capture
from ssb.radio_server.profiles import PROFILES, RATE

class FilterTest(unittest.TestCase):
    def test_filter_and_partition(self):
        f = AFFilters()
        t = np.arange(RATE)/RATE
        x = (np.sin(2*np.pi*700*t)+np.sin(2*np.pi*1000*t)+np.sin(2*np.pi*7000*t)).astype('<f4')
        self.assertIs(f.process(x), x)
        f.configure(dict(f.settings, bandpass=True, notch=True, width=80))
        y = np.concatenate([f.process(z) for z in np.array_split(x, 193)])
        f.reset()
        np.testing.assert_allclose(y, f.process(x), atol=2e-6)
        spec = np.abs(np.fft.rfft(y[RATE//2:]))
        self.assertGreater(spec[350]/spec[500], 100)
        self.assertGreater(spec[350]/spec[3500], 20)
    def test_invalid_settings_atomic(self):
        f=AFFilters(); before=f.settings.copy()
        with self.assertRaises(ValueError): f.configure(dict(before, low=3000))
        self.assertEqual(f.settings,before)

class BrowserTest(unittest.IsolatedAsyncioTestCase):
    async def test_auth_and_controls(self):
        token='long-example-token-for-test'
        class DigitalStub:
            status='stopped';mode='cw_deepcw';error='';feed_dropped=0;seq=0
            _feed_q=None
            def start_stream(self,mode,tone_hz,wpm,queue_blocks):
                self.mode=mode;self.status='running';self._feed_q=queue.Queue(queue_blocks)
            def stop(self): self.status='stopped';self._feed_q=None
            def text_since(self,since): return [{'seq':1,'text':'CQ'}] if since < 1 else []
            def feed(self,samples): pass
            def stream_state(self):
                q=self._feed_q
                return dict(status=self.status,mode=self.mode,error=self.error,
                            feed_dropped=self.feed_dropped,
                            queue_depth=q.qsize() if q else 0,
                            queue_capacity=q.maxsize if q else 0,text_seq=self.seq)
        digital=DigitalStub()
        with patch.object(Capture,'start',lambda self,device:None):
            async with TestClient(TestServer(make_app(PROFILES['contest'],0,None,token,receiver=Receiver('af'),digital_session=digital))) as c:
                self.assertEqual((await c.get('/')).status,200)
                page=await (await c.get('/')).text()
                self.assertIn('id="digitalMode"',page)
                client_js=await (await c.get('/client.js')).text()
                self.assertIn('/v1/digital/start',client_js)
                self.assertIn('/v1/digital/text',client_js)
                self.assertEqual((await c.get('/v1/state')).status,401)
                headers={'Authorization':'Bearer '+token}
                self.assertEqual((await c.get('/v1/state',headers=headers)).status,200)
                self.assertEqual((await c.post('/v1/login',headers=dict(headers,Origin='https://other.invalid'))).status,403)
                r=await c.post('/v1/login',headers=headers)
                self.assertEqual(r.status,200)
                cookie=r.cookies['ssb_radio_session'].value
                h={'Cookie':'ssb_radio_session='+cookie}
                state=await (await c.get('/v1/state',headers=h)).json()
                self.assertFalse(state['filters']['bandpass'])
                self.assertTrue(state['digital_decoder']['available'])
                r=await c.post('/v1/digital/start',headers=h,json={'mode':'cw_deepcw_multi','wpm':20})
                self.assertEqual(r.status,200)
                self.assertEqual((await r.json())['queue_capacity'],128)
                r=await c.get('/v1/digital/text?since=0',headers=h)
                self.assertEqual((await r.json())['entries'][0]['text'],'CQ')
                self.assertEqual((await c.post('/v1/digital/start',headers=h,json={'mode':'rtty'})).status,400)
                self.assertEqual((await c.post('/v1/digital/stop',headers=h,json={})).status,200)
                r=await c.post('/v1/filters',headers=h,json=dict(state['filters'],bandpass=True))
                self.assertEqual(r.status,200)
                self.assertTrue((await r.json())['bandpass'])
                self.assertEqual((await c.post('/v1/tune',headers=h,json={'hz':14074000})).status,403)
                async with c.ws_connect('/v1/listen',headers=h): pass
