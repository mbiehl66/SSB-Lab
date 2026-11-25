import base64
import shutil
import time
import unittest
import numpy as np
from ssb.radio_server.legacy import LegacyDSP

@unittest.skipUnless(shutil.which('node'), 'Node required')
class NotchPolicyTest(unittest.TestCase):
    def test_single_notch_and_digital_switch(self):
        for engine in ('front','conventional'):
            with self.subTest(engine=engine):
                d=LegacyDSP(engine,True,{'auto_notch':True,'params':dict(enable_bandpass=False,enable_blanker=False,notch=1,fast_path=True)})
                try:
                    t=np.arange(96000)/48000
                    x=(.2*np.sin(2*np.pi*1500*t)+.1*np.sin(2*np.pi*2100*t)).astype('<f4')
                    for i in range(0,len(x),256):
                        d.process(x[i:i+256]);self.assertLessEqual(d.active_notches,1)
                    self.assertEqual(d.tracker_status['lines'],1)
                    self.assertEqual(d.active_notches,1)
                    d.set_signal_mode('digital')
                    np.testing.assert_array_equal(d.process(x[:256]),x[:256])
                    self.assertEqual(d.active_notches,0)
                    for i in range(0,48000,256):
                        block=x[i:i+256];np.testing.assert_array_equal(d.process(block),block)
                    self.assertIsNone(d.tracker_status)
                    d.set_signal_mode('ssb');d.process(x[:256]);self.assertEqual(d.active_notches,0)
                    for i in range(0,len(x),256):d.process(x[i:i+256])
                    self.assertEqual(d.active_notches,1)
                finally:d.close()
    def test_handover_and_stale_update(self):
        d=LegacyDSP('front',True,{'auto_notch':True,'params':dict(enable_bandpass=False,enable_blanker=False)})
        try:
            x=np.zeros(256,dtype='<f4');pcm=base64.b64encode(x.tobytes()).decode()
            def update(freq,mode):
                return d.request(dict(op='audio',pcm=pcm,signal_mode=mode,tracker_update={'notches':[dict(freq=freq,width=8,depth=1)],'lines':1}))
            for _ in range(20):update(1500,'ssb')
            self.assertEqual(update(2200,'ssb')['active_notches'],1)
            self.assertEqual(update(2200,'digital')['active_notches'],0)
            self.assertEqual(update(1500,'digital')['active_notches'],0)
        finally:d.close()
    def test_async_switch(self):
        d=LegacyDSP('front',True,{'auto_notch':True,'async_tracking':True,'params':dict(enable_bandpass=False,enable_blanker=False,notch=1)})
        try:
            t=np.arange(96000)/48000;x=(.2*np.sin(2*np.pi*1500*t)).astype('<f4');start=time.monotonic()
            for i in range(0,len(x),256):
                d.process(x[i:i+256]);time.sleep(max(0,start+(i+256)/48000-time.monotonic()))
            self.assertEqual(d.active_notches,1)
            d.set_signal_mode('digital')
            for _ in range(10):
                np.testing.assert_array_equal(d.process(x[:256]),x[:256]);self.assertEqual(d.active_notches,0)
            d.set_signal_mode('ssb');d.process(x[:256]);self.assertEqual(d.active_notches,0)
        finally:d.close()
    def test_manual_notch_stays_available(self):
        d=LegacyDSP('front',True,{'signal_mode':'digital','notches':[1500]})
        try:d.process(np.zeros(256,dtype='<f4'));self.assertEqual(d.active_notches,1)
        finally:d.close()
