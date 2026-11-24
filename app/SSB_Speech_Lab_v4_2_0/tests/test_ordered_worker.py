import unittest,time
from threading import Event
from ssb.radio_server.ordered_worker import OrderedWorker

class WorkerTest(unittest.TestCase):
    def wait(self,fn):
        deadline=time.monotonic()+2
        while not fn():
            if time.monotonic()>deadline:self.fail('worker timeout')
            time.sleep(.002)

    def test_generation_reset_discards_inflight(self):
        start=Event();release=Event();resets=[]
        def process(x):start.set();release.wait(2);return x+1
        w=OrderedWorker(process,lambda:resets.append(1),capacity=4)
        try:
            self.assertTrue(w.submit(1,10));self.assertTrue(start.wait(1));w.reset();self.assertTrue(w.submit(2,20));release.set();self.wait(lambda:w.state()['ready']==1)
            self.assertEqual([(k,v) for k,v,_ in w.drain()],[(2,21)]);self.assertEqual(len(resets),1);self.assertEqual(w.state()['discarded'],1)
            self.assertEqual(w.state()['processing_ms']['count'],2)
        finally:release.set();w.close()

    def test_overload_latches_until_reset(self):
        entered=Event();release=Event()
        def process(x):entered.set();release.wait(2);return x
        w=OrderedWorker(process,lambda:None,capacity=2)
        try:
            self.assertTrue(w.submit(1,1));self.assertTrue(entered.wait(1));self.assertTrue(w.submit(2,2));self.assertFalse(w.submit(3,3));self.assertFalse(w.submit(4,4));self.assertEqual(w.state()['overflows'],1);release.set();self.wait(lambda:w.state()['pending']==0);self.assertEqual(w.drain(),[])
            w.reset();self.assertTrue(w.submit(5,5));self.wait(lambda:w.state()['ready']==1);self.assertEqual(w.drain()[0][:2],(5,5))
        finally:release.set();w.close()

    def test_exception_latches(self):
        def process(x):raise ValueError('bad model')
        w=OrderedWorker(process,lambda:None)
        try:
            w.submit(1,0);self.wait(lambda:w.state()['error'] is not None);self.assertEqual(w.state()['error'],'bad model');self.assertFalse(w.submit(2,0))
        finally:w.close()
