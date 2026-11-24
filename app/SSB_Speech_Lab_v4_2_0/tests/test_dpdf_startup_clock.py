import os, unittest, shutil
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

class ClockPolicyTest(unittest.TestCase):
    def test_reject_unsupported_options(self):
        for config in ({'reference_buffer_ms':15}, {'reference_buffer_ms':30,'vad':{}}, {'reference_buffer_ms':30,'dpdf_lag_samples':None}, {'reference_buffer_ms':30,'params':{'band_high':2700}}, {'reference_buffer_ms':30,'auto_notch':True}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                LegacyDSP('dpdfnet',True,dict({'dpdf_lag_samples':2654,'dpdf_buffer_ms':16},**config))

@unittest.skipUnless(shutil.which('node') and os.environ.get('SSB_TEST_DPDF_PATH'),'Requires actual trained model')
class ClockEqualityTest(unittest.TestCase):
    def test_exact_shift_and_reset(self):
        x=np.random.default_rng(123).normal(0,.07,76800).astype('<f4')
        for contest,block,base,new in [(True,256,30,16),(False,512,50,25)]:
            cfg=dict(dpdf_path=os.environ['SSB_TEST_DPDF_PATH'],dpdf_profile='dpdfnet8',dpdf_lag_samples=2654,params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False),output={})
            a=LegacyDSP('dpdfnet',contest,dict(cfg,dpdf_packet_ms=20,dpdf_buffer_ms=base));b=LegacyDSP('dpdfnet',contest,dict(cfg,dpdf_packet_ms=10,dpdf_buffer_ms=new,reference_buffer_ms=base))
            def run(d):return np.concatenate([d.process(x[i:i+block]) for i in range(0,len(x),block)])
            try:
                old=run(a);new_audio=run(b);shift=(base-new)*48
                np.testing.assert_array_equal(old[shift:],new_audio[:-shift])
                a.reset();b.reset();np.testing.assert_array_equal(run(a)[shift:],run(b)[:-shift])
            finally:a.close();b.close()
