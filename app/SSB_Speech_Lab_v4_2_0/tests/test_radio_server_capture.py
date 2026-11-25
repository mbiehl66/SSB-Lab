"""Hardware-independent tests: python -m unittest discover -s tests -p 'test_radio_server*.py'."""
import time
import unittest
import numpy as np
from ssb.radio_server.capture import Capture
from ssb.radio_server.profiles import PROFILES, HEADER

class CaptureTest(unittest.IsolatedAsyncioTestCase):
    async def test_latest_audio_wins_independently(self):
        c = Capture(PROFILES["contest"])
        c.running = True
        slow, fast = c.subscribe(), c.subscribe()
        for i in range(5):
            now = time.monotonic_ns()
            c.publish(bytes([i]), now)
            self.assertEqual(fast.get_nowait()[0], bytes([i]))
        self.assertEqual(slow.qsize(), 2)
        self.assertEqual(slow.get_nowait()[0], b"\x03")
        self.assertEqual(slow.get_nowait()[0], b"\x04")
        self.assertEqual(c.evictions, 3)
        c.unsubscribe(slow)
        self.assertEqual(len(c.clients), 1)

    async def test_expired_callback_is_not_replayed(self):
        c = Capture(PROFILES["contest"])
        c.running = True
        q = c.subscribe()
        c.publish(b"x", time.monotonic_ns()-100_000_000)
        self.assertTrue(q.empty())
        self.assertEqual(c.expired, 1)

    def test_contract(self):
        self.assertEqual(PROFILES["contest"].limit_ms, 60)
        self.assertEqual(PROFILES["normal"].limit_ms, 150)
        self.assertEqual(PROFILES["contest"].mode, "contest")
        self.assertEqual(PROFILES["normal"].mode, "normal")
        self.assertEqual(HEADER.unpack(HEADER.pack(1, 2, 3, 4)), (1, 2, 3, 4))

    def test_signal_levels_measure_demodulated_audio_without_changing_output(self):
        class PassThrough:
            mode='af'
            def process(self, samples): return samples.copy()
            def reset(self): pass
        c=Capture(PROFILES['contest'], PassThrough())
        samples=np.array([0.0,.25,-.5,1.0],dtype='<f4')
        packet=HEADER.pack(0,0,time.monotonic_ns(),0)+samples.tobytes()
        cooked=c.process_packet(packet)
        np.testing.assert_array_equal(np.frombuffer(cooked,dtype='<f4',offset=HEADER.size),samples)
        self.assertEqual(c.input_rms_dbfs.state()['count'],1)
        self.assertAlmostEqual(c.input_peak_dbfs.state()['max_dbfs'],0.0,places=3)
        self.assertEqual(c.capture_rms_dbfs.state()['count'],1)
        self.assertAlmostEqual(c.capture_peak_dbfs.state()['max_dbfs'],0.0,places=3)

    def test_digital_tap_receives_demodulated_audio_before_legacy_dsp(self):
        class Receiver:
            mode = 'if'
            def process(self, samples):
                return samples + 1
            def reset(self):
                pass
        class Pipeline:
            receiver = Receiver()
            legacy = object()
            def process_demodulated(self, samples):
                return samples + 100
        class Decoder:
            status = 'running'
            def __init__(self): self.blocks = []
            def feed(self, samples): self.blocks.append(np.array(samples, copy=True))

        c = Capture(PROFILES['contest'], Pipeline())
        decoder = Decoder()
        c.digital_decoder = decoder
        samples = np.asarray([0.25, -0.5], dtype='<f4')
        packet = HEADER.pack(0, 0, 0, 0) + samples.tobytes()
        cooked = c.process_packet(packet)
        np.testing.assert_array_equal(decoder.blocks[0], samples + 1)
        np.testing.assert_array_equal(np.frombuffer(cooked, dtype='<f4', offset=HEADER.size), samples + 101)
