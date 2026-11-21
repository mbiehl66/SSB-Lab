"""RTTY soft-bit integration and bounded timing recovery regressions.

Baseline behaviour is unchanged unless explicit experimental options are set.
Synthetic waveforms are generated independently from the RTTY demodulator.
"""
from __future__ import annotations
import unittest
import numpy as np
from scipy.signal import resample_poly
from test_rtty_fixed import (independent_fsk, run_decode, SHORT, MEDIUM,
                             LONG, SAMPLE_RATE)
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder


class TestRTTYBitRecovery(unittest.TestCase):
    def test_baseline_unchanged(self):
        original, old = run_decode(independent_fsk(MEDIUM), chunk=257)
        candidate, new = run_decode(independent_fsk(MEDIUM), chunk=257,
                                    soft_bit_window=0,edge_timing_gain=0)
        self.assertEqual(original, MEDIUM)
        self.assertEqual(original,candidate)
        self.assertEqual(old.decoded_codes,new.decoded_codes)
        self.assertEqual(new.get_statistics()["soft_bit_samples"],1)
        self.assertEqual(new.get_statistics()["timing_adjustments"],0)

    def test_exact_clean_and_unequal_mark_amplitude(self):
        for msg in (SHORT,MEDIUM):
            for weak in (0.65,1.0):
                for win in (0.35,0.55,0.75):
                    for timing in (0.0,0.12):
                        with self.subTest(n=len(msg),gain=weak,window=win,timing=timing):
                            x=independent_fsk(msg,mark_gain=weak)
                            txt,d=run_decode(x,chunk=1023,
                                soft_bit_window=win,edge_timing_gain=timing)
                            self.assertEqual(txt,msg)
                            self.assertEqual(d.errors,0)

    def test_chunk_invariance_and_restart(self):
        x=independent_fsk(MEDIUM,snr_db=0)
        for win,timing in ((0.55,0.0),(0.55,0.12)):
            with self.subTest(win=win,timing=timing):
                whole,d1=run_decode(x,chunk=len(x),soft_bit_window=win,
                                    edge_timing_gain=timing)
                chunks,d2=run_decode(x,chunk=311,soft_bit_window=win,
                                    edge_timing_gain=timing)
                self.assertEqual(whole,chunks)
                self.assertEqual(d1.decoded_codes,d2.decoded_codes)
                self.assertEqual(d1._timing_adjustments,d2._timing_adjustments)

    def test_raw_tone_and_adaptive_fallback_are_chunk_invariant(self):
        x=independent_fsk(MEDIUM,mark_gain=0.65,snr_db=0)
        for source,fallback in (("raw",0),("smoothed",0.5),("raw",0.5)):
            with self.subTest(source=source,threshold=fallback):
                kwargs=dict(soft_bit_window=0.35,
                            bit_evidence_source=source,
                            adaptive_decision_threshold=fallback)
                whole,d1=run_decode(x,chunk=len(x),**kwargs)
                chunks,d2=run_decode(x,chunk=277,**kwargs)
                self.assertEqual(whole,chunks)
                self.assertEqual(d1.decoded_codes,d2.decoded_codes)

    def test_silence(self):
        for win in (0.0,0.35,0.55,0.75):
            dec=RTTYDecoder(soft_bit_window=win,edge_timing_gain=0.12)
            text=dec.demodulate(np.zeros(40000,np.float32))
            self.assertEqual(text,"")
            self.assertEqual(dec.total_chars,0)

    def test_invalid_parameters(self):
        for kw in ({"soft_bit_window":-0.1},
                   {"soft_bit_window":0.99},
                   {"edge_timing_gain":-0.01},
                   {"edge_timing_gain":0.4},
                   {"bit_evidence_source":"invalid"},
                   {"adaptive_decision_threshold":1.2}):
            with self.subTest(kw=kw):
                with self.assertRaises(ValueError):
                    RTTYDecoder(**kw)


if __name__=="__main__":
    unittest.main()
