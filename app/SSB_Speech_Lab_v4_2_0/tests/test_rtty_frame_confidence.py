"""Experimental, default-disabled RTTY frame-confidence checks.

Tests the same corrected RTTY decoder with and without an optional
per-frame tone-to-adjacent-energy and sampled contrast check. No true
SNR/EbN0 is claimed; the app's global two-second SNR meter is not used.
"""
import unittest
import numpy as np
from scipy.signal import butter, sosfiltfilt
from test_rtty_fixed import independent_fsk, SHORT, MEDIUM, SAMPLE_RATE, run_decode


class TestRTTYExperimentalFrameConfidence(unittest.TestCase):
    def test_clean_and_unequal_tone_reference_not_degraded(self):
        for msg in (SHORT, MEDIUM):
            for mark_gain in (1.0, 0.65):
                for chunks in (511, 8191):
                    with self.subTest(chars=len(msg),gain=mark_gain,chunk=chunks):
                        audio=independent_fsk(msg, mark_gain=mark_gain)
                        old,_=run_decode(audio,chunk=chunks)
                        new,d=run_decode(
                            audio,chunk=chunks,
                            experimental_frame_gate=True,
                            min_frame_contrast=0.35,
                            min_tone_to_guard_db=2.0)
                        self.assertEqual(old,msg)
                        self.assertEqual(new,msg)
                        self.assertEqual(d.frames_rejected_by_confidence,0)
                        self.assertFalse(d.get_statistics()[
                            "tone_to_guard_is_calibrated_snr"])

    def test_noise_only_rejected(self):
        from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
        for seed in (51,52,53):
            rng=np.random.default_rng(seed)
            noise=rng.normal(0,0.2,SAMPLE_RATE*8).astype("float32")
            for kind in ("wideband","narrowband"):
                with self.subTest(seed=seed,kind=kind):
                    x=noise
                    if kind=="narrowband":
                        sos=butter(4,[810,1190],fs=SAMPLE_RATE,
                                   btype="bandpass",output="sos")
                        x=sosfiltfilt(sos,x).astype("float32")
                    dec=RTTYDecoder(experimental_frame_gate=True,
                                    min_frame_contrast=.20,
                                    min_tone_to_guard_db=2.0)
                    text=dec.demodulate(x)
                    self.assertEqual(text,"")

    def test_tone_control(self):
        t=np.arange(SAMPLE_RATE*10)/SAMPLE_RATE
        for freq in (915,1000,1085):
            with self.subTest(freq=freq):
                audio=(.4*np.sin(2*np.pi*freq*t)).astype("float32")
                got,dec=run_decode(audio,experimental_frame_gate=True)
                self.assertEqual(got,"")

    def test_opt_in_does_not_change_legacy_default(self):
        from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
        baseline=RTTYDecoder()
        self.assertFalse(baseline.experimental_frame_gate)
        stats=baseline.get_statistics()
        self.assertFalse(stats["tone_to_guard_is_calibrated_snr"])

    def test_invalid_gate_thresholds_are_rejected(self):
        from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
        with self.assertRaises(ValueError):
            RTTYDecoder(experimental_frame_gate=True,min_frame_contrast=2)
        with self.assertRaises(ValueError):
            RTTYDecoder(experimental_frame_gate=True,min_tone_to_guard_db=80)


if __name__=="__main__":
    unittest.main()
