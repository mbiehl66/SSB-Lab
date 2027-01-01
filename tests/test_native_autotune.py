"""Native PSK/RTTY approximate-click acquisition and decoder safety regression."""
import sys
import unittest
from pathlib import Path
import numpy as np
APP=Path(__file__).resolve().parents[1]/'app'/'SSB_Speech_Lab_v4_2_0'
sys.path.insert(0,str(APP))
from ssb.digital import modem_plugin
from ssb.digital.modem_plugin import transmit_audio
from ssb.digital.native_rx import build_receiver,estimate_native_tone

class NativeApproximateTune(unittest.TestCase):
    def test_psk_and_rtty_acquire_near_clicked_frequency(self):
        msg='CQ DE VA3MQS TEST 73'
        cases=[
            ('psk31',1125.0,1055.0),
            ('psk63',1315.0,1235.0),
            ('qpsk31',1240.0,1180.0),
            ('rtty',1477.0,1392.0),  # clicked on MARK, 85 Hz below centre
        ]
        for mode,carrier,clicked in cases:
            with self.subTest(mode=mode):
                audio=transmit_audio(msg,mode,carrier)
                hz,quality,locked=estimate_native_tone(audio[:72000],mode,clicked)
                self.assertTrue(locked,f'{mode}: SNR {quality}, estimate {hz}')
                self.assertLess(abs(hz-carrier),10.0,(mode,hz,carrier))
                rx=build_receiver(mode,clicked,auto_tune=True)
                txt=''.join(rx.process(audio[i:i+6119]) for i in range(0,len(audio),6119))
                txt+=rx.finish()
                self.assertEqual(rx.tune_state,'locked')
                self.assertLess(abs(rx.tone_hz-carrier),10)
                self.assertFalse(rx.diagnostics()['afc_enabled'])
                self.assertIn(msg,txt)

    def test_no_tone_keeps_clicked_frequency(self):
        rng=np.random.default_rng(17)
        audio=rng.normal(0,.001,72000).astype(np.float32)
        rx=build_receiver('psk31',1100,auto_tune=True)
        rx.process(audio)
        self.assertEqual(rx.tune_state,'approximate')
        self.assertEqual(rx.tone_hz,1100)

    def test_short_audio_buffer_is_flushed(self):
        audio=transmit_audio('CQ DE TEST','psk31',1000.0)
        rx=build_receiver('psk31',1000,auto_tune=True)
        rx.process(audio[:12000])
        self.assertEqual(rx.tune_state,'acquiring')
        rx.finish()
        self.assertNotEqual(rx.tune_state,'acquiring')

def tearDownModule():
    modem_plugin.PLUGIN.stop()

if __name__=='__main__':
    unittest.main()
