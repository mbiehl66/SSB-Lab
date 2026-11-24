import unittest,time
from threading import Event
from ssb.radio_server.ordered_worker import OrderedWorker

class StrideTest(unittest.TestCase):
    def wait(self,fn):
        end=time.monotonic()+2
        while not fn():
            if time.monotonic()>end:self.fail('worker timeout')
            time.sleep(.001)

    def test_distributed_expired_only(self):
        for stride in (3,4):
            with self.subTest(stride=stride):
                entered,release=Event(),Event();calls=[]
                def process(k):
                    if k==0:entered.set();release.wait(2)
                    calls.append(k);return k
                w=OrderedWorker(process,lambda:None,capacity=8,packet_samples=480,shed_stride=stride)
                try:
                    w.submit(0,0);self.assertTrue(entered.wait(1))
                    for i in range(1,8):self.assertTrue(w.submit(i*480,i))
                    self.assertTrue(w.submit(8*480,8,expired_before=6*480))
                    expected=[i for i in range(9) if not (1<=i<=5 and (i+1)%stride==0)]
                    release.set();self.wait(lambda:w.state()['pending']==0)
                    self.assertEqual(calls,expected);self.assertEqual(w.state()['overflows'],0)
                    self.assertEqual(w.state()['skipped_inputs'],9-len(expected));self.assertEqual(w.state()['stride_fallbacks'],0)
                finally:release.set();w.close()

    def test_no_phase_candidate_uses_only_expired_fallback(self):
        entered,release=Event(),Event();calls=[]
        def process(k):
            if k==0:entered.set();release.wait(2)
            calls.append(k);return k
        w=OrderedWorker(process,lambda:None,capacity=3,packet_samples=480,shed_stride=4)
        try:
            w.submit(0,0);self.assertTrue(entered.wait(1));w.submit(480,1);w.submit(960,2)
            self.assertTrue(w.submit(1440,3,expired_before=960));release.set();self.wait(lambda:w.state()['pending']==0)
            self.assertEqual(calls,[0,2,3]);self.assertEqual(w.state()['stride_fallbacks'],1);self.assertEqual(w.state()['overflows'],0)
        finally:release.set();w.close()

if __name__=='__main__':unittest.main()
