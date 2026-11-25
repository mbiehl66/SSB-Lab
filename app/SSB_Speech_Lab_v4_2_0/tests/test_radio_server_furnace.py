import shutil
import unittest
import numpy as np
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.tracker_spectrum import FurnaceSpectrum

class SpectrumTest(unittest.TestCase):
    def test_sample_clock(self):
        x = np.random.default_rng(13).normal(size=5000).astype('<f4')
        a = FurnaceSpectrum().scans(x)
        b = FurnaceSpectrum(); updates=[]
        for start in range(0,len(x),128):
            updates.extend((start+at,db) for at,db in b.scans(x[start:start+128]))
        self.assertEqual([(at,db) for at,db in a],updates)
        self.assertEqual([at for at,_ in a],list(range(384,len(x)+1,384)))

@unittest.skipUnless(shutil.which('node'), 'Node required')
class FurnaceTest(unittest.TestCase):
    def test_actual_tracker_and_protection(self):
        t=np.arange(48000)/48000
        x=(.05*np.sin(2*np.pi*600*t)+.12*np.sin(2*np.pi*1500*t)).astype('<f4')
        config={'furnace':True,'params':{'enable_bandpass':False,'enable_blanker':False,'notch':1}}
        d=LegacyDSP('front',True,config)
        try:
            def run(block): return np.concatenate([d.process(x[i:i+block]) for i in range(0,len(x),block)])
            y=run(256)
            self.assertTrue(any(abs(n['freq']-1500)<15 for n in d.tracker_status['notches']))
            self.assertTrue(all(n['freq']>=790 for n in d.tracker_status['notches']))
            spec=np.abs(np.fft.rfft(y[24000:]))
            self.assertGreater(spec[300]/spec[750],5)
            d.reset(); np.testing.assert_allclose(y,run(128),atol=1e-7)
        finally: d.close()

    def test_incompatible_static_notches(self):
        with self.assertRaises(ValueError): LegacyDSP('front',True,{'furnace':True,'notches':[1500]})
