import os,time,unittest
from threading import Event
import numpy as np
from ssb.radio_server.gap_inference import GapInference
from ssb.radio_server.ordered_worker import OrderedWorker
from ssb.radio_server.recovery import RecoveringWorker

class Backend:
    native_sr=16000;packet_size=480
    def __init__(self):self.n=0;self.resets=0
    def process(self,x):self.n+=1;return self.n
    def reset(self):self.n=0;self.resets+=1

class GapTest(unittest.TestCase):
    def wait(self,check):
        end=time.monotonic()+3
        while not check():
            if time.monotonic()>end:self.fail('worker timeout')
            time.sleep(.001)

    def test_shedding_only_expired_at_overflow(self):
        b=Backend();g=GapInference(b);entered,release=Event(),Event()
        def process(item):
            if item[0]==0:entered.set();release.wait(2)
            return g.process(item)
        w=RecoveringWorker(OrderedWorker(process,g.reset,capacity=8,packet_samples=480),57600)
        try:
            self.assertTrue(w.submit(0,(0,0),expired_before=-960));self.assertTrue(entered.wait(1))
            for k in range(480,3840,480):self.assertTrue(w.submit(k,(k,0),expired_before=k-960))
            self.assertTrue(w.submit(3840,(3840,0),expired_before=2880))
            self.assertEqual(w.state()['skipped_inputs'],5)
            self.assertEqual(w.state()['soft_overflows'],1);self.assertEqual(w.state()['overflows'],0)
            release.set();self.wait(lambda:w.state()['pending']==0)
            got=w.drain();self.assertEqual([k for k,_,_ in got],[0])
            for k in range(4320,6240,480):
                self.assertTrue(w.submit(k,(k,0),expired_before=k-960));self.wait(lambda:w.state()['pending']==0);got+=w.drain()
            self.assertEqual([k for k,_,_ in got],[0,5760]);self.assertEqual(g.state()['withheld'],6)
            self.assertEqual(g.state()['skipped_samples'],2400);self.assertEqual(b.resets,0)
            self.assertEqual(w.state()['recovery']['attempts'],0)
        finally:release.set();w.close()

    def test_expired_completed_output_does_not_skip_input(self):
        b=Backend();g=GapInference(b);w=OrderedWorker(g.process,g.reset,capacity=2,packet_samples=480)
        try:
            for k in (0,480):
                self.assertTrue(w.submit(k,(k,0)));self.wait(lambda:w.state()['pending']==0)
            self.assertTrue(w.submit(960,(960,0),expired_before=480))
            self.wait(lambda:w.state()['pending']==0)
            self.assertEqual([k for k,_,_ in w.drain()],[480,960]);self.assertEqual(w.state()['expired_results'],1)
            self.assertEqual(w.state()['skipped_inputs'],0);self.assertEqual(g.state()['gaps'],0)
        finally:w.close()

    def test_no_discard_of_timely_input(self):
        entered,release=Event(),Event()
        def f(x):entered.set();release.wait(2);return x
        w=OrderedWorker(f,lambda:None,capacity=2,packet_samples=480)
        try:
            self.assertTrue(w.submit(0,0));self.assertTrue(entered.wait(1));self.assertTrue(w.submit(480,1))
            self.assertFalse(w.submit(960,2,expired_before=479));self.assertEqual(w.state()['skipped_inputs'],0)
            self.assertEqual(w.state()['overflows'],1)
        finally:release.set();w.close()

    def test_bound_and_repeated_gaps(self):
        b=Backend();g=GapInference(b);self.assertEqual(g.process((0,0)),1)
        self.assertIsNone(g.process((480+120*48,0)))
        with self.assertRaises(RuntimeError):g.process((960+250*48,0))
        self.assertEqual(g.state()['rejected_gaps'],1);self.assertEqual(b.resets,0)
        g.reset();self.assertEqual(g.process((0,0)),1);self.assertEqual(b.resets,1)

    def test_invalid_clock_and_nonzero_restart(self):
        b=Backend();g=GapInference(b,restart_warmup_ms=100)
        self.assertIsNone(g.process((4800,0)))
        with self.assertRaises(RuntimeError):g.process((4801,0))

    @unittest.skipUnless(os.environ.get('SSB_TEST_DPDF_PATH'),'Requires actual DPDF checkpoint')
    def test_actual_model_skip_matches_manual_state_preservation(self):
        from ssb.radio_server.dpdf import DpdfPackets
        d=DpdfPackets(dict(dpdf_path=os.environ['SSB_TEST_DPDF_PATH'],dpdf_profile='dpdfnet8',dpdf_packet_ms=10))
        x=np.random.default_rng(8).normal(0,.04,(100,480)).astype('float32')
        keys=[i for i in range(100) if not 60<=i<68]
        try:
            ref={i:d.process(x[i]) for i in keys};d.reset();g=GapInference(d)
            for i in keys:
                y=g.process((480*i,x[i]))
                if 68<=i<74:self.assertIsNone(y)
                else:np.testing.assert_array_equal(y,ref[i])
            self.assertEqual(g.state()['withheld'],6);self.assertEqual(g.state()['gaps'],1)
        finally:d.close()
