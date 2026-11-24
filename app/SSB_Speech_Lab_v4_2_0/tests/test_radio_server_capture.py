"""Hardware-independent tests: python -m unittest discover -s tests -p 'test_radio_server*.py'."""
import time
import unittest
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
