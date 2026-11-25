import unittest
import time
from threading import Event
from ssb.radio_server.ordered_worker import OrderedWorker
from ssb.radio_server.recovery import RecoveringWorker


class RecoveryTest(unittest.TestCase):
    def wait(self, check):
        end = time.monotonic()+2
        while not check():
            if time.monotonic()>end: self.fail('worker timeout')
            time.sleep(.001)

    def test_overflow_then_resume_on_new_contiguous_input(self):
        entered, release = Event(), Event()
        resets, seen = [], []
        now = [0.]
        def process(x):
            seen.append(x)
            if x == 0:
                entered.set(); release.wait(2)
            return x
        worker = OrderedWorker(process, lambda: resets.append(1), capacity=2)
        w = RecoveringWorker(worker, 20, clock=lambda:now[0])
        try:
            self.assertTrue(w.submit(0,0)); self.assertTrue(entered.wait(1))
            self.assertTrue(w.submit(10,10)); self.assertFalse(w.submit(20,20))
            self.assertFalse(w.submit(30,30)); now[0]=1
            self.assertFalse(w.submit(40,40))  # in-flight call must return first
            release.set(); self.wait(lambda:not worker.health()[1])
            self.assertEqual(w.drain(),[])
            for k in (50,60,70,80):
                self.assertTrue(w.submit(k,k)); self.wait(lambda:worker.state()['ready']==1)
                out=w.drain()
                self.assertEqual([x[0] for x in out],[] if k<70 else [k])
            self.assertEqual(seen,[0,50,60,70,80]); self.assertEqual(resets,[1])
            self.assertEqual(w.state()['recovery']['recovered'],1)
            self.assertEqual(w.state()['recovery']['withheld'],2)
        finally: release.set(); w.close()

    def test_persistent_fault_backoff(self):
        now=[0.]; attempts=[]
        def fail(x): raise ValueError('model failed')
        w=RecoveringWorker(OrderedWorker(fail,lambda:attempts.append(1)),20,clock=lambda:now[0])
        try:
            w.submit(0,0); self.wait(lambda:w.worker.health()[0] is not None and not w.worker.health()[1])
            w.drain(); now[0]=.2; self.assertFalse(w.submit(10,10))
            now[0]=.3; self.assertTrue(w.submit(20,20)); self.wait(lambda:w.worker.health()[0] is not None and not w.worker.health()[1])
            w.drain(); now[0]=.7; self.assertFalse(w.submit(30,30))
            now[0]=.9; self.assertTrue(w.submit(40,40)); self.wait(lambda:w.worker.health()[0] is not None and not w.worker.health()[1])
            self.assertEqual(len(attempts),2); self.assertEqual(w.drain(),[])
        finally: w.close()
