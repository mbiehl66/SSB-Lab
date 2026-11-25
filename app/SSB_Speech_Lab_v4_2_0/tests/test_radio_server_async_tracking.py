import shutil
import time
import unittest
from threading import Event
import numpy as np
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.async_tracking import AsyncTracking

@unittest.skipUnless(shutil.which('node'), 'Node required')
class AsyncTrackingTest(unittest.TestCase):
    def test_bounded_and_old_generation_rejected(self):
        a=AsyncTracking({'furnace':True,'furnace_floor':800,'params':{}},max_blocks=2)
        entered=Event();release=Event();original=a.ipc.request
        def delayed(m):
            if m['op']=='scans':
                entered.set();release.wait(2)
                return {'ok':True,'tracker':{'notches':[{'freq':1500}],'lines':1}}
            return original(m)
        a.ipc.request=delayed
        try:
            x=np.zeros(512,dtype='<f4');a.submit(x)
            self.assertTrue(entered.wait(1))
            for _ in range(20):a.submit(x)
            self.assertLessEqual(a.state()['queued'],2)
            self.assertGreater(a.state()['dropped'],0)
            a.reset();release.set()
            end=time.monotonic()+1
            while a.state()['dropped']<21 and time.monotonic()<end:time.sleep(.005)
            self.assertIsNone(a.snapshot()[1])
            self.assertIsNone(a.state()['error'])
        finally:release.set();a.close()
    def test_expired_notches_are_removed(self):
        a=AsyncTracking({'furnace':True,'furnace_floor':800,'params':{}},max_age_ms=20)
        try:
            with a.cv:a.latest=(time.monotonic()-.03,{'lines':1});v=a.version
            version,result=a.snapshot();self.assertIsNone(result);self.assertGreater(version,v)
            self.assertEqual(a.snapshot()[0],version)
        finally:a.close()
    def test_audio_remains_live_with_blocked_tracker(self):
        d=LegacyDSP('front',True,{'furnace':True,'async_tracking':True,'params':{'enable_bandpass':False,'enable_blanker':False}})
        entered=Event();release=Event();original=d.analysis.ipc.request
        def delayed(m):
            if m['op']=='scans':entered.set();release.wait(2)
            return original(m)
        d.analysis.ipc.request=delayed
        try:
            x=np.ones(256,dtype='<f4')*.05
            for _ in range(2):np.testing.assert_array_equal(d.process(x),x)
            self.assertTrue(entered.wait(1))
            # Audio must complete while the analysis worker remains blocked.
            for _ in range(20):np.testing.assert_array_equal(d.process(x),x)
            self.assertFalse(release.is_set());self.assertGreater(d.analysis.state()['dropped'],0)
        finally:release.set();d.close()
    def test_real_detector_publishes(self):
        d=LegacyDSP('front',True,{'furnace':True,'async_tracking':True,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':1}})
        try:
            t=np.arange(48000//2)/48000;x=(.2*np.sin(2*np.pi*1500*t)).astype('<f4')
            start=time.monotonic()
            for i in range(0,len(x),256):
                d.process(x[i:i+256]);time.sleep(max(0,start+(i+256)/48000-time.monotonic()))
            self.assertIsNone(d.analysis.state()['error'])
            self.assertIsNotNone(d.tracker_status)
            self.assertTrue(any(abs(n['freq']-1500)<15 for n in d.tracker_status['notches']))
        finally:d.close()
