import shutil,unittest
import numpy as np
from ssb.radio_server.tracker_spectrum import SolarSpectrum,FastSolarSpectrum,solar_spectrum_class
from ssb.radio_server.legacy import LegacyDSP

class FastSpectrumTest(unittest.TestCase):
    def test_profiles_and_partition(self):
        self.assertIs(solar_spectrum_class({}),SolarSpectrum)
        self.assertIs(solar_spectrum_class({'solar_profile':'fast60'}),FastSolarSpectrum)
        x=np.random.default_rng(8).normal(size=12000).astype('<f4')
        s=FastSolarSpectrum();a=s.scans(x);s.reset();b=[]
        for i in range(0,len(x),256):b.extend([i+k,d] for k,d in s.scans(x[i:i+256]))
        self.assertEqual(a,b);self.assertEqual([k for k,_ in a],[2400,4800,7200,9600,12000])
        self.assertTrue(all(len(d)==2048 for _,d in a))
    def test_invalid_profile(self):
        with self.assertRaises(ValueError):LegacyDSP('front',True,{'solar':True,'solar_profile':'bad'})

@unittest.skipUnless(shutil.which('node'),'Node required')
class FastSolarTest(unittest.TestCase):
    def run_comb(self,spacing):
        d=LegacyDSP('front',True,{'solar':True,'solar_profile':'fast60','params':{'enable_bandpass':False,'enable_blanker':False,'enable_notch':True}})
        try:
            t=np.arange(48000*2)/48000
            x=sum(np.sin(2*np.pi*(f+22)*t+.7*f) for f in range(360,2821,spacing));x=(.04*x/np.sqrt(np.mean(x*x))).astype('<f4')
            statuses=[]
            for i in range(0,len(x),256):
                y=d.process(x[i:i+256]);self.assertTrue(np.isfinite(y).all())
                if d.tracker_status:statuses.append(d.tracker_status['detectors']['solar'])
            locked=[v for v in statuses if v['mode']=='locked']
            if spacing==60:
                self.assertTrue(locked);self.assertLess(abs(locked[0]['spacing']-60),2);self.assertGreater(d.active_notches,0)
            else:
                self.assertFalse(locked);self.assertTrue(all(not v['notches'] for v in statuses))
            d.reset();self.assertIsNone(d.tracker_status);self.assertEqual(d.active_notches,0)
        finally:d.close()
    def test_60_hz_comb(self):self.run_comb(60)
    def test_reject_120_hz_only(self):self.run_comb(120)

if __name__=='__main__':unittest.main()
