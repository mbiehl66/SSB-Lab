import queue
import unittest

import numpy as np

from ssb.digital.digital import DigitalSession


class DecoderStub:
    def __init__(self):
        self.finished = False

    def feed(self, samples, timestamp_ms):
        pass

    def finish(self):
        self.finished = True


class DigitalStreamTest(unittest.TestCase):
    def test_stream_queue_is_bounded_and_configurable(self):
        session = DigitalSession()
        decoder = DecoderStub()
        session._deepcw_decoder = lambda mode, tone_hz, wpm, lo=None, hi=None: decoder
        session.start_stream(queue_blocks=2)
        try:
            self.assertEqual(session._feed_q.maxsize, 2)
            self.assertEqual(session.feed_dropped, 0)
        finally:
            session.stop()
        self.assertTrue(decoder.finished)

    def test_full_stream_queue_counts_dropped_blocks(self):
        session = DigitalSession()
        session._feed_q = queue.Queue(maxsize=1)
        session._feed_q.put_nowait(np.zeros(8, dtype=np.float32))
        session.feed(np.zeros(8, dtype=np.float32))
        self.assertEqual(session.feed_dropped, 1)

    def test_stream_rejects_unbounded_or_invalid_capacity(self):
        session = DigitalSession()
        with self.assertRaises(ValueError):
            session.start_stream(queue_blocks=0)
        self.assertEqual(session.status, 'stopped')


if __name__ == '__main__':
    unittest.main()
