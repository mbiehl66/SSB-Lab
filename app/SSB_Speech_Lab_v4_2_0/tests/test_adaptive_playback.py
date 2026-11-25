import unittest
import numpy as np
from ssb.radio_server.jitter import AdaptivePlayback


class AdaptivePlaybackTest(unittest.TestCase):
    def test_small_gap_keeps_valid_audio(self):
        b=AdaptivePlayback(False); x=np.ones(256,dtype=np.float32)
        for i in range(6): b.push(i,x)
        before=b.data.copy(); b.push(7,x*2)
        np.testing.assert_array_equal(b.data[:len(before)],before)
        np.testing.assert_array_equal(b.data[len(before):len(before)+256],0)
        np.testing.assert_array_equal(b.data[-256:],2)
        self.assertEqual(b.concealed_samples,256);self.assertEqual(b.discarded_samples,0)

    def test_partial_underrun_grows_and_bounds(self):
        b=AdaptivePlayback(True); x=np.ones(256,dtype=np.float32)
        for i in range(3): b.push(i,x)
        b.render(512); y=b.render(512)
        self.assertGreater(np.count_nonzero(y),0)
        self.assertLess(np.count_nonzero(y),512)
        self.assertEqual(b.target,960); self.assertEqual(b.underruns,1)
        for i in range(3,100): b.push(i,x)
        self.assertLessEqual(len(b.data),b.limit)
        self.assertGreater(b.overruns,0)
        self.assertGreater(b.discarded_samples,0)

    def test_duplicate_and_hard_discontinuity(self):
        b=AdaptivePlayback(True);x=np.ones(256,dtype=np.float32)
        b.push(1,x);b.push(1,x);self.assertEqual(len(b.data),256)
        b.push(2,x,True);self.assertEqual(b.discarded_samples,256)
        self.assertEqual(b.duplicates,1);self.assertEqual(b.gaps,1)

    def test_stable_target_recovers_gradually(self):
        b=AdaptivePlayback(True);b.target=960;x=np.ones(128,dtype=np.float32)
        for i in range(9):b.push(i,x)
        for i in range(9,2500):
            b.render(128);b.push(i,x)
        self.assertLess(b.target,960);self.assertGreaterEqual(b.target,b.minimum)
        self.assertEqual(b.underruns,0)
