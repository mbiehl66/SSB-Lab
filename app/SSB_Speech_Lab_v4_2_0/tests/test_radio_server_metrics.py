import math
import unittest
from ssb.radio_server.metrics import LatencyWindow, SignalLevelWindow


class LatencyWindowTest(unittest.TestCase):
    def test_bounded_percentiles_and_count(self):
        w=LatencyWindow(3)
        for value in (1,2,3,4,float('nan'),-1):w.observe(value)
        self.assertEqual(w.state(),dict(count=4,window_samples=3,p50_ms=3.0,
                                        p95_ms=4.0,p99_ms=4.0,max_ms=4.0))

    def test_empty(self):
        self.assertEqual(LatencyWindow().state(),dict(count=0,window_samples=0,
                             p50_ms=None,p95_ms=None,p99_ms=None,max_ms=None))


class SignalLevelWindowTest(unittest.TestCase):
    def test_signed_dbfs_percentiles_and_bound(self):
        w=SignalLevelWindow(3)
        for value in (-100,-80,-60,-40,float('nan')):w.observe(value)
        self.assertEqual(w.state(),dict(count=4,window_samples=3,p50_dbfs=-60.0,
                         p95_dbfs=-40.0,p99_dbfs=-40.0,min_dbfs=-80.0,max_dbfs=-40.0))

    def test_empty(self):
        self.assertEqual(SignalLevelWindow().state(),dict(count=0,window_samples=0,
                         p50_dbfs=None,p95_dbfs=None,p99_dbfs=None,min_dbfs=None,max_dbfs=None))


if __name__=='__main__':unittest.main()
