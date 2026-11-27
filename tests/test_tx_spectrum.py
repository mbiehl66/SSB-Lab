import unittest
import numpy as np
from ssb.audio import tx_spectrum as tap

class TestTxSpectrum(unittest.TestCase):
    def setUp(self):
        tap._frames.clear()
    def test_tone_and_expiry(self):
        x=np.sin(2*np.pi*700*np.arange(1024)/48000)
        tap.observe_tx(x,'CW TX')
        ts=tap._frames[-1][0]
        r=tap.tx_spectrum(ts)
        self.assertEqual(r['source'],'CW TX')
        self.assertEqual(len(r['points']),351)
        self.assertLessEqual(abs(np.argmax(r['points'])*10-700),10)
        self.assertIsNone(tap.tx_spectrum(ts+.23)['points'])
    def test_silence_and_invalid(self):
        tap.observe_tx(np.zeros(1024),'Voice TX')
        ts=tap._frames[-1][0]
        self.assertTrue(all(p==-120 for p in tap.tx_spectrum(ts)['points']))
        tap._frames.clear()
        tap.observe_tx(np.full(1024,np.nan),'Voice TX')
        self.assertIsNone(tap.tx_spectrum(tap._frames[-1][0])['points'])
