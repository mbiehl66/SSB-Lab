import os
import shutil
import time
import unittest
from unittest.mock import patch
from threading import Event
import numpy as np
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.vad import VadAnalysis

@unittest.skipUnless(shutil.which('node'),'Node required')
class OutputTest(unittest.TestCase):
    def test_aligned_reference_and_no_lookahead(self):
        # Conventional STFT reconstruction of the delayed reference must not
        # create an artificial RMS mismatch. Output stage has no fixed delay.
        config={'params':dict(enable_bandpass=False,enable_blanker=False,enable_notch=False,enable_nr=False),
                'output':dict(lufsTarget=False,match=True)}
        d=LegacyDSP('conventional',True,config)
        try:
            x=np.zeros(48000,dtype='<f4');x[12000]=.2
            def run(block):return np.concatenate([d.process(x[i:i+block]) for i in range(0,len(x),block)])
            y=run(256);self.assertEqual(np.argmax(abs(y)),13023)
            self.assertAlmostEqual(float(y[13023]),.2,places=5)
            d.reset();np.testing.assert_array_equal(y,run(128))
        finally:d.close()

    def test_output_bounded_and_meter(self):
        d=LegacyDSP('front',True,{'params':dict(enable_bandpass=False,enable_blanker=False,enable_notch=False),
                                  'output':dict(gain=4,lufsTarget=True)})
        try:
            t=np.arange(48000)/48000;x=(3*np.sin(2*np.pi*700*t)).astype('<f4')
            y=np.concatenate([d.process(x[i:i+256]) for i in range(0,len(x),256)])
            self.assertTrue(np.isfinite(y).all());self.assertLessEqual(np.max(abs(y)),.985)
            self.assertEqual(d.output_meter['clipped_samples'],0);self.assertIsNotNone(d.output_meter['lufs_db'])
            d.set_signal_mode('digital');np.testing.assert_array_equal(d.process(x[:256]),x[:256])
        finally:d.close()

    def test_vad_nonblocking_and_stale(self):
        entered=Event();release=Event()
        class Model:
            def process(self,x):entered.set();release.wait(2);return {'speech_fraction':1.}
        with patch.object(VadAnalysis,'make_model',return_value=Model()):
            d=LegacyDSP('front',True,{'vad':{'mode':'webrtc'},'params':dict(enable_bandpass=False,enable_blanker=False)})
        try:
            x=np.ones(256,dtype='<f4')*.05
            for _ in range(20):d.process(x)
            self.assertTrue(entered.wait(1))
            for _ in range(70):self.assertEqual(d.process(x).shape,x.shape)
            self.assertGreater(d.vad.state()['dropped'],0);self.assertFalse(release.is_set())
            d.set_signal_mode('digital');d.process(x);release.set()
            self.assertIsNone(d.vad.snapshot()[1])
        finally:release.set();d.close()

@unittest.skipUnless(shutil.which('node') and os.environ.get('SSB_TEST_DPDF_PATH'),'Set SSB_TEST_DPDF_PATH and SSB_TEST_DPDF_PROFILE')
class ActualDpdfTest(unittest.TestCase):
    def test_packets_and_discontinuity(self):
        config={'dpdf_path':os.environ['SSB_TEST_DPDF_PATH'],'dpdf_profile':os.environ.get('SSB_TEST_DPDF_PROFILE','dpdfnet8'),
                'params':dict(enable_bandpass=False,enable_blanker=False,enable_notch=False),
                'output':dict(lufsTarget=False,match=False)}
        d=LegacyDSP('dpdfnet',True,config)
        try:
            t=np.arange(48000*2)/48000;x=(.1*np.sin(2*np.pi*700*t)+.01*np.random.default_rng(1).normal(size=len(t))).astype('<f4')
            def run():return np.concatenate([d.process(x[i:i+256]) for i in range(0,len(x),256)])
            a=run();self.assertEqual(len(a),len(x));self.assertTrue(np.isfinite(a).all());self.assertGreater(np.max(abs(a)),0)
            self.assertEqual(d.monitor['missingSamples'],0);self.assertEqual(d.monitor['latePackets'],0)
            d.reset();np.testing.assert_array_equal(a,run())
            d.set_signal_mode('digital');np.testing.assert_array_equal(d.process(x[:256]),x[:256]);self.assertEqual(d.results,[])
            d.set_signal_mode('ssb');np.testing.assert_array_equal(d.process(x[:256]),np.zeros(256,dtype='<f4'))
        finally:d.close()
