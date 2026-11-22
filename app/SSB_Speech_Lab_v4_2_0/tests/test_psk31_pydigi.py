"""Executable BPSK31 port regression checks, no radio required.

Run from the application root:
    python -m unittest discover -s tests -p 'test_psk31_pydigi.py'

Upstream pydigi: https://github.com/ckoval7/pydigi at 99646af8.
GPLv3-or-later applies to the derived decoder (see pydigi_vendor/LICENSE).
"""
import unittest

import numpy as np

from pydigi_vendor.core.afc import PhaseAFC
from pydigi_vendor.modems.psk_decoder import PSKDecoder
from pydigi_vendor.streaming import StreamingPSK31


class TestPSK31Port(unittest.TestCase):
    def test_afc_off_by_default(self):
        decoder = PSKDecoder(baud=31.25, sample_rate=8000, frequency=1000)
        self.assertFalse(decoder.afc_enabled)
        stream = StreamingPSK31(tone_hz=1000)
        self.assertFalse(stream.decoder.afc_enabled)

    def test_phase_outlier_does_not_enter_integrator(self):
        afc = PhaseAFC(alpha=0.01, max_offset=62.5)
        good = afc.update(0.3, 31.25)
        self.assertAlmostEqual(afc.update(np.pi, 31.25), good)
        self.assertAlmostEqual(afc.update(-np.pi/2 - 0.001, 31.25), good)
        self.assertAlmostEqual(afc.update(float('nan'), 31.25), good)
        self.assertLess(afc.update(-0.3, 31.25), good)

    def test_streaming_chunks_preserve_bitclk_phase_and_text(self):
        fs = 48000
        rng = np.random.default_rng(20261120)
        n = fs * 2
        t = np.arange(n) / fs
        audio = (0.45 * np.sin(2*np.pi*1000*t) +
                 0.015 * rng.standard_normal(n)).astype(np.float32)
        whole = StreamingPSK31(tone_hz=1000)
        split = StreamingPSK31(tone_hz=1000)
        got_whole = whole.process(audio)
        parts = []
        pos = 0
        for chunk_size in [257, 4093, 29, 2048, 8197, 37, 512]:
            if pos >= n:
                break
            parts.append(split.process(audio[pos:pos+chunk_size]))
            pos += chunk_size
        while pos < n:
            parts.append(split.process(audio[pos:pos+1023]))
            pos += 1023
        self.assertEqual(got_whole, ''.join(parts))
        self.assertEqual(whole.decoder.symbols_received, split.decoder.symbols_received)
        self.assertEqual(whole.decoder.shreg, split.decoder.shreg)
        self.assertAlmostEqual(whole.decoder.bitclk, split.decoder.bitclk, places=8)
        self.assertAlmostEqual(whole.decoder.metric, split.decoder.metric, places=8)
        self.assertEqual(whole.diagnostics()['processed_input_samples'], n)

    def test_long_message_warning_not_called_probability(self):
        stream = StreamingPSK31()
        stream._reported_chars = 79  # diagnostic trigger only
        stream.decoder.get_stats()
        # We intentionally do not reset bitclk/phase every 80 chars:
        # the cause of the reported 194-character failure is unresolved.
        self.assertFalse(stream.diagnostics()['long_message_verified'])
        self.assertFalse(stream.diagnostics()['quality_metric_is_probability'])


if __name__ == '__main__':
    unittest.main()
