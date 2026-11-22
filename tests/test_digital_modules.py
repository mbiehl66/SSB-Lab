"""Public API and behavioural smoke checks for digital-mode modularization."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "SSB_Speech_Lab_v4_2_0"))

from ssb.digital import digital, modes, cw_encoder, cw_scan, session, fldigi
from ssb.digital import transmit, qso_log, psk, rtty, deepcw, deepcw_model
from ssb.digital import deepcw_ctc, deepcw_detect, deepcw_tracking
import numpy as np


class DigitalModuleTests(unittest.TestCase):
    def test_compatibility_facade(self):
        self.assertIs(digital.DigitalSession, session.DigitalSession)
        self.assertIs(digital.Transmitter, transmit.Transmitter)
        self.assertIs(digital.FldigiAdapter, fldigi.FldigiAdapter)
        self.assertIs(digital.FLDIGI, fldigi.FLDIGI)
        self.assertIs(digital.cw_encode, cw_encoder.cw_encode)
        self.assertIs(digital.find_cw_note, cw_scan.find_cw_note)
        self.assertIs(digital.log_rumlog, qso_log.log_rumlog)
        self.assertIs(digital.DeepCwDecoder, deepcw.DeepCwDecoder)

    def test_native_modem_registry_and_external_fldigi_separation(self):
        self.assertEqual(psk.PSK_VARIANTS,
                         ('psk31', 'psk63', 'qpsk31', 'qpsk63'))
        self.assertIn('rtty', modes.NATIVE_RX_MODES)
        for mode in (*psk.PSK_VARIANTS, 'rtty'):
            self.assertNotIn(mode, modes.FLDIGI_MODES)
            self.assertIn('Built-in', modes.decoder_for(mode))
        self.assertIn('psk', modes.DIGITAL_MODES)
        self.assertIn('cw_deepcw_multi', modes.DIGITAL_MODES)
        self.assertEqual(modes.FLDIGI_MODE_NAMES['cw'], 'CW')

    def test_cw_encoder_remains_independent(self):
        a = digital.cw_encode("E", wpm=20, sample_rate=16000)
        self.assertIsInstance(a, np.ndarray)
        self.assertEqual(a.dtype, np.float32)
        self.assertGreater(len(a), 0)
        self.assertLessEqual(np.max(np.abs(a)), 1.0)

    def test_deepcw_components_are_delegated(self):
        self.assertIs(deepcw.PosteriorStitcher, deepcw_ctc.PosteriorStitcher)
        self.assertIs(deepcw.MultiCwTracker, deepcw_tracking.MultiCwTracker)
        self.assertIs(deepcw._detect_candidates, deepcw_detect._detect_candidates)
        self.assertIs(deepcw._runtime_meta, deepcw_model._runtime_meta)
        c = [{"frequency": 700., "snr_db": 30.},
             {"frequency": 725., "snr_db": 29.},
             {"frequency": 800., "snr_db": 27.}]
        self.assertEqual(len(deepcw_detect._select_separated(c)), 2)


if __name__ == "__main__":
    unittest.main()
