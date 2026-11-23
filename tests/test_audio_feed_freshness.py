"""Audio-feed backlog must favour newest speech and never block PortAudio."""
import queue
import sys
import unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]/"app"/"SSB_Speech_Lab_v4_2_0"
sys.path.insert(0,str(APP))
from ssb.audio.feed import AudioFeed

class FeedQueueFreshnessTests(unittest.TestCase):
    def test_bounded_queue_drops_old_speech_not_new_speech(self):
        feed=AudioFeed()
        sid,q=feed.subscribe()
        self.assertEqual(q.maxsize,6)
        for i in range(20):
            feed._enqueue_fresh(q,bytes([i]),1024)
        self.assertEqual([q.get_nowait()[0] for _ in range(6)],list(range(14,20)))
        self.assertEqual(feed.dropped,14*1024)
        feed.unsubscribe(sid)

    def test_not_full_queue_preserves_order_without_loss(self):
        feed=AudioFeed()
        _,q=feed.subscribe()
        for i in range(4):
            feed._enqueue_fresh(q,bytes([i]),1024)
        self.assertEqual([q.get_nowait()[0] for _ in range(4)],list(range(4)))
        self.assertEqual(feed.dropped,0)

if __name__=="__main__":
    unittest.main()
