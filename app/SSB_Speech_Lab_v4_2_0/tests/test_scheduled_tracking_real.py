"""Real model/worklet tracker smoke tests; require local weights and Node."""
import os,shutil,time,unittest
from threading import Event
import numpy as np
from ssb.radio_server.scheduled_neural import ScheduledNeural

@unittest.skipUnless(shutil.which('node') and os.environ.get('SSB_TEST_DPDF_PATH'),'Requires Node and DPDF weights')
class RealTrackingTest(unittest.TestCase):
    def make(self,**tracking):
        cfg=dict(dpdf_path=os.environ['SSB_TEST_DPDF_PATH'],dpdf_profile='dpdfnet8',dpdf_packet_ms=10,
                 dpdf_buffer_ms=30,dpdf_lag_samples=2654,dpdf_state_queue_packets=8,
                 recover_inference=True,dpdf_gap_policy='stride3',vad_control_ms=40,
                 params=dict(enable_bandpass=False,enable_blanker=False,enable_notch=True))
        if os.environ.get('SSB_TEST_VAD_PATH'):
            import torch
            torch.set_num_threads(1)
            cfg['vad']=dict(mode='cnn_gru',model_path=os.environ['SSB_TEST_VAD_PATH'])
        cfg.update(tracking);d=ScheduledNeural('dpdfnet',True,cfg);self.addCleanup(d.close);return d
    def test_real_tracking_and_digital_transition(self):
        d=self.make(furnace=True,solar=True)
        t=np.arange(24000)/48000;x=(.1*np.sin(2*np.pi*1500*t)).astype('<f4');start=time.monotonic()
        for i in range(0,len(x),256):
            z=x[i:i+256];y=d.process(z);self.assertEqual(y.shape,z.shape);self.assertTrue(np.isfinite(y).all())
            time.sleep(max(0,start+(i+len(z))/48000-time.monotonic()))
        # Give the independent worker a bounded chance to publish both scans;
        # do not assert wall-time deadlines in a functional test.
        end=time.monotonic()+1
        while (not d.tracker_status or 'solar' not in d.tracker_status['detectors']) and time.monotonic()<end:
            d.process(x[:256]);time.sleep(.006)
        self.assertIsNone(d.analysis.state()['error']);self.assertIsNotNone(d.tracker_status)
        self.assertEqual(set(d.tracker_status['detectors']),{'furnace','solar'})
        self.assertTrue(any(abs(n['freq']-1500)<15 for n in d.tracker_status['detectors']['furnace']['notches']))
        self.assertGreater(d.active_notches,0)
        d.set_signal_mode('digital');y=d.process(x[:256]);np.testing.assert_array_equal(y,x[:256])
        self.assertEqual(d.active_notches,0);self.assertIsNone(d.tracker_status)
        submitted=d.schedule_state()['neural']['submitted'];d.process(x[256:512]);self.assertEqual(d.schedule_state()['neural']['submitted'],submitted)
        d.set_signal_mode('ssb');d.process(x[:256]);self.assertIsNone(d.tracker_status);self.assertEqual(d.active_notches,0)
    def test_blocked_tracker_does_not_block_audio_or_restore_old_generation(self):
        d=self.make(furnace=True);entered=Event();release=Event();original=d.analysis.ipc.request
        def blocked(m):
            if m['op']=='scans':entered.set();release.wait(3)
            return original(m)
        d.analysis.ipc.request=blocked
        try:
            x=np.full(256,.05,dtype='<f4');d.process(x);d.process(x);self.assertTrue(entered.wait(1))
            for _ in range(20):self.assertEqual(d.process(x).shape,x.shape)
            self.assertFalse(release.is_set());self.assertGreater(d.analysis.state()['dropped'],0)
            d.set_signal_mode('digital');np.testing.assert_array_equal(d.process(x),x);release.set()
            end=time.monotonic()+1
            while d.analysis.state()['queued'] and time.monotonic()<end:time.sleep(.005)
            self.assertIsNone(d.analysis.snapshot()[1]);self.assertEqual(d.active_notches,0)
        finally:release.set()

if __name__=='__main__':unittest.main()
