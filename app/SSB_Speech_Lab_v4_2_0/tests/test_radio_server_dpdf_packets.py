import os
import shutil
import unittest
import numpy as np
from ssb.radio_server.dpdf import DpdfPackets, packet_size, validate_schedule
from ssb.radio_server.legacy import LegacyDSP

class ScheduleTest(unittest.TestCase):
    def test_packet_and_buffer_bounds(self):
        self.assertEqual(packet_size({}),960)
        self.assertEqual(packet_size({'dpdf_packet_ms':10}),480)
        self.assertEqual(validate_schedule({'dpdf_packet_ms':10,'dpdf_buffer_ms':16},True,256),16)
        self.assertEqual(validate_schedule({'dpdf_packet_ms':10,'dpdf_buffer_ms':14},True,128),14)
        for config,block in [({'dpdf_packet_ms':10,'dpdf_buffer_ms':15},256),({'dpdf_packet_ms':20,'dpdf_buffer_ms':20},128),({'dpdf_packet_ms':5},128),({'dpdf_packet_ms':True},128)]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_schedule(config,True,block)

@unittest.skipUnless(shutil.which('node') and os.environ.get('SSB_TEST_DPDF_PATH'),'Set SSB_TEST_DPDF_PATH and SSB_TEST_DPDF_PROFILE')
class PacketTest(unittest.TestCase):
    def config(self):
        return dict(dpdf_path=os.environ['SSB_TEST_DPDF_PATH'],dpdf_profile=os.environ.get('SSB_TEST_DPDF_PROFILE','dpdfnet8'))

    def test_native_backend_partition(self):
        x=np.random.default_rng(7).normal(0,.04,48000*2).astype('<f4');outputs=[];padding=[]
        for ms in (20,10):
            d=DpdfPackets(dict(self.config(),dpdf_packet_ms=ms))
            try:
                outputs.append(np.concatenate([d.process(x[i:i+d.packet_size]) for i in range(0,len(x),d.packet_size)]))
                padding.append(d.startup_padding)
            finally:d.close()
        self.assertEqual(padding,[480,480])
        np.testing.assert_allclose(outputs[0],outputs[1],rtol=1e-6,atol=1e-7)

    def test_short_buffer_and_reset(self):
        cfg=dict(self.config(),dpdf_packet_ms=10,dpdf_buffer_ms=16,params=dict(enable_bandpass=False,enable_blanker=False,enable_notch=False),output=dict(match=False,lufsTarget=False))
        d=LegacyDSP('dpdfnet',True,cfg)
        try:
            x=np.random.default_rng(8).normal(0,.04,256*400).astype('<f4')
            def run():return np.concatenate([d.process(x[i:i+256]) for i in range(0,len(x),256)])
            a=run();self.assertTrue(np.isfinite(a).all());self.assertEqual(d.monitor['missingSamples'],0);self.assertEqual(d.monitor['latePackets'],0)
            d.reset();np.testing.assert_array_equal(a,run())
            with self.assertRaises(ValueError):d.process(np.zeros(512,dtype='<f4'))
        finally:d.close()
