import asyncio
import shutil
import time
import unittest
import numpy as np
from ssb.radio_server.legacy import LegacyDSP, LegacyPipeline
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.profiles import PROFILES, HEADER

@unittest.skipUnless(shutil.which('node'), 'Node required')
class LegacyTest(unittest.TestCase):
    def test_delay_and_reset(self):
        for contest,n in [(True,1024),(False,2048)]:
            d=LegacyDSP('conventional',contest,{'params':dict(enable_nr=False,enable_bandpass=False,enable_blanker=False,enable_notch=False)})
            try:
                x=np.zeros(8192,dtype='<f4');x[4096]=.5
                def run(): return np.concatenate([d.process(z) for z in np.array_split(x,32)])
                y=run(); self.assertEqual(np.argmax(abs(y)),4096+n-1)
                self.assertAlmostEqual(float(np.max(y)),.5,places=5)
                d.reset();np.testing.assert_array_equal(y,run())
            finally:d.close()
    def test_front_passthrough(self):
        d=LegacyDSP('front',True,{'params':dict(enable_bandpass=False,enable_blanker=False,enable_notch=False)})
        try:
            x=np.random.default_rng(5).normal(size=256).astype('<f4');np.testing.assert_array_equal(d.process(x),x)
        finally:d.close()

@unittest.skipUnless(shutil.which('node'), 'Node required')
class WorkerTest(unittest.IsolatedAsyncioTestCase):
    async def test_independent_streams(self):
        p=LegacyPipeline(Receiver('af'),'front',True)
        c=Capture(PROFILES['contest'],p);c.running=True;c.worker=DSPWorker(c);c.worker.start()
        try:
            raw,af=c.subscribe(),c.subscribe(True)
            now=time.monotonic_ns();pkt=HEADER.pack(0,0,now,0)+np.ones(256,dtype='<f4').tobytes()
            c.publish(pkt,now);self.assertEqual(raw.get_nowait()[0],pkt)
            # Worker timeout here is not a latency assertion; cold JS/JIT may expire.
            for i in range(1,20):
                await asyncio.sleep(.005)
                now=time.monotonic_ns();c.publish(HEADER.pack(i,0,now,0)+pkt[HEADER.size:],now)
                if not af.empty():break
            self.assertIsNone(c.worker.error);self.assertFalse(af.empty())
        finally:
            await c.worker.stop();p.close()
