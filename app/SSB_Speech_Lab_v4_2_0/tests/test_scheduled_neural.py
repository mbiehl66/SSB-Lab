import os,unittest,shutil,time
import numpy as np
from ssb.radio_server.scheduled_neural import ScheduledNeural

@unittest.skipUnless(shutil.which('node') and os.environ.get('SSB_TEST_DPDF_PATH'),'Requires model and Node')
class ScheduledTest(unittest.TestCase):
    def test_mode_and_reset(self):
        d=ScheduledNeural('dpdfnet',True,dict(dpdf_path=os.environ['SSB_TEST_DPDF_PATH'],dpdf_profile='dpdfnet8',dpdf_packet_ms=10,dpdf_buffer_ms=30,dpdf_lag_samples=2654,reference_buffer_ms=30,params=dict(enable_bandpass=False,enable_blanker=False,enable_notch=False)))
        try:
            x=np.random.default_rng(1).normal(0,.04,256).astype('<f4')
            for _ in range(8):d.process(x);time.sleep(.006)
            self.assertGreater(d.schedule_state()['neural']['submitted'],0)
            d.set_signal_mode('digital');y=d.process(x);np.testing.assert_array_equal(y,x);self.assertEqual(d.cursor,256)
            n=d.schedule_state()['neural']['submitted'];d.process(x);self.assertEqual(d.schedule_state()['neural']['submitted'],n)
            d.set_signal_mode('ssb');d.process(x);self.assertEqual(d.cursor,256);self.assertEqual(d.schedule_state()['neural']['generation'],2)
        finally:d.close()
