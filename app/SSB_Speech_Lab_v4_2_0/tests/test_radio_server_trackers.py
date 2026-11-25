import shutil
import unittest
import numpy as np
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.tracker_spectrum import SolarSpectrum, AutoNotchSpectrum

class ScanTest(unittest.TestCase):
    def test_cadence_and_partition(self):
        x=np.random.default_rng(12).normal(size=12000).astype('<f4')
        for cls in (SolarSpectrum, AutoNotchSpectrum):
            a=cls().scans(x); b=cls(); out=[]
            for i in range(0,len(x),256):
                out.extend([i+k,d] for k,d in b.scans(x[i:i+256]))
            self.assertEqual(a,out)
            self.assertEqual([i for i,_ in a],[4800,9600])

@unittest.skipUnless(shutil.which('node'), 'Node required')
class TrackerTest(unittest.TestCase):
    def test_auto_detects_and_retires(self):
        d=LegacyDSP('front',True,{'auto_notch':True,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':1}})
        try:
            t=np.arange(96000)/48000
            x=(.2*np.sin(2*np.pi*1500*t)).astype('<f4')
            y=np.concatenate([d.process(x[i:i+256]) for i in range(0,len(x),256)])
            self.assertTrue(any(abs(n['freq']-1500)<5 for n in d.tracker_status['notches']))
            self.assertLess(np.sqrt(np.mean(y[-24000:]**2)),.03)
            z=np.zeros(256,dtype='<f4')
            for _ in range(1500):d.process(z)
            self.assertEqual(d.tracker_status['lines'],0)
        finally:d.close()
    def test_solar_comb_and_reset(self):
        d=LegacyDSP('front',True,{'solar':True,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':1}})
        try:
            t=np.arange(48000*6)/48000
            x=((1+.25*np.sin(2*np.pi*.9*t))*sum(.025*np.sin(2*np.pi*f*t) for f in range(600,1801,120))).astype('<f4')
            for i in range(0,len(x),256):d.process(x[i:i+256])
            self.assertGreaterEqual(d.tracker_status['lines'],6)
            self.assertEqual(d.tracker_status['detectors']['solar']['mode'],'locked')
            d.reset();self.assertIsNone(d.tracker_status)
        finally:d.close()
    def test_comb_coexistence(self):
        d=LegacyDSP('front',False,{'solar':True,'furnace':True})
        try:
            for _ in range(60):d.process(np.zeros(512,dtype='<f4'))
            self.assertEqual(set(d.tracker_status['detectors']),{'solar','furnace'})
        finally:d.close()
    def test_conflicting_modes(self):
        with self.assertRaises(ValueError):LegacyDSP('front',True,{'auto_notch':True,'solar':True})
