"""Regression gate for PSK31 carrier-detect / long QSO defect.

The previous pydigi EnergyDCD estimated the wanted carrier as its own
noise floor and muted text after 100 of 194 clean characters, even
though the symbol/bit/varicode path continued correctly.
"""
from __future__ import annotations

import unittest
import numpy as np

from benchmark_psk31 import (
    MSG77, MSG194, MSG560, synth_bpsk, direct_decode,
    streaming_decode, clean_warning,
)


class TestPSK31CorrectedSquelch(unittest.TestCase):
    def test_194_char_direct_squelch_enabled(self):
        decoded, dec = direct_decode(synth_bpsk(MSG194), squelch=True)
        self.assertEqual(decoded, MSG194)
        self.assertTrue(dec.dcd_active)
        self.assertEqual(dec.get_stats()["dcd_method"], "phase_quality_hysteresis")

    def test_194_char_real_streaming_48k(self):
        decoded, dec = streaming_decode(
            synth_bpsk(MSG194), chunk=17033)
        self.assertEqual(clean_warning(decoded), MSG194)
        self.assertTrue(dec.dcd_active)

    def test_560_char_real_streaming_48k(self):
        decoded, dec = streaming_decode(
            synth_bpsk(MSG560), chunk=17319)
        self.assertEqual(clean_warning(decoded), MSG560)
        self.assertTrue(dec.dcd_active)

    def test_5db_77_char_streaming(self):
        decoded, dec = streaming_decode(
            synth_bpsk(MSG77, snr_db=5), chunk=8197)
        self.assertEqual(clean_warning(decoded), MSG77)

    def test_20_second_noise_only_no_spurious_text(self):
        rng = np.random.default_rng(20261120)
        noise = 0.40*rng.standard_normal(160000).astype(np.float32)
        decoded, dec = direct_decode(noise, squelch=True)
        self.assertEqual(decoded, "")
        self.assertFalse(dec.dcd_active)


if __name__ == "__main__":
    unittest.main()
