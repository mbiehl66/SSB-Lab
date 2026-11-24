import time
import unittest
import numpy as np
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.playback import PlaybackBuffer
from ssb.radio_server.capture import Capture
from ssb.radio_server.profiles import PROFILES, RATE, HEADER

class ReceiverTest(unittest.TestCase):
    def test_af_exact(self):
        x = np.random.default_rng(1).normal(size=256).astype('<f4')
        self.assertIs(Receiver('af').process(x), x)

    def test_if_sideband_and_partition(self):
        t = np.arange(RATE//2)/RATE
        x = (np.sin(2*np.pi*12700*t)+np.sin(2*np.pi*11000*t)).astype('<f4')
        for side, wanted, unwanted in [('usb',700,1000), ('lsb',1000,700)]:
            r = Receiver('if', 12000, side)
            y = np.concatenate([r.process(z) for z in np.array_split(x, 103)])
            ref = Receiver('if', 12000, side).process(x)
            np.testing.assert_allclose(y, ref, atol=2e-6)
            y = y[RATE//10:]
            spec = np.abs(np.fft.rfft(y))
            a, b = [spec[round(f*len(y)/RATE)] for f in (wanted, unwanted)]
            self.assertGreater(a/b, 100)

class PlaybackTest(unittest.TestCase):
    def test_priming_gap_and_bound(self):
        b = PlaybackBuffer(12, 25)
        self.assertFalse(b.render(128).any())
        for i in range(3): b.push(i, np.ones(256, dtype=np.float32))
        np.testing.assert_allclose(b.render(128), 1)
        b.push(7, np.ones(256, dtype=np.float32))
        self.assertFalse(b.render(128).any())
        self.assertEqual(b.gaps, 1)
        for i in range(8,30): b.push(i, np.ones(256, dtype=np.float32))
        self.assertLessEqual(b.state()['buffer_ms'], 25)
        self.assertGreater(b.overruns, 0)

    def test_steady_blocks(self):
        b = PlaybackBuffer(12, 25)
        for i in range(3): b.push(i, np.ones(256, dtype=np.float32))
        for i in range(3,3000):
            np.testing.assert_allclose(b.render(128), 1)
            np.testing.assert_allclose(b.render(128), 1)
            b.push(i, np.ones(256, dtype=np.float32))
        self.assertEqual(b.underruns+b.overruns, 0)

class FanoutTest(unittest.IsolatedAsyncioTestCase):
    async def test_raw_and_processed(self):
        c = Capture(PROFILES['contest'], Receiver('if'))
        c.running = True
        raw, af = c.subscribe(), c.subscribe(True)
        t = time.monotonic_ns()
        packet = HEADER.pack(0,0,t,0)+np.ones(256,dtype='<f4').tobytes()
        c.publish(packet,t)
        self.assertEqual(raw.get_nowait()[0], packet)
        cooked = af.get_nowait()[0]
        self.assertEqual(cooked[:HEADER.size], packet[:HEADER.size])
        self.assertNotEqual(cooked, packet)
