"""Regression tests for low-latency, no-buffer BPSK31/63 Kaiser FIR.

Testing full text always includes Varicode preamble and symbol timing.
State continuity, startup behavior and filter choice must match streaming.
"""
from __future__ import annotations
import re
import unittest
import numpy as np
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode

WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
MESSAGE="CQ DE W1AW 73"


def decode(audio,rate,profile,chunk):
    rx=StreamingPSK(modulation="bpsk",speed=rate,
                    tone_hz=1000.0,filter_profile=profile)
    out=[]
    for i in range(0,len(audio),chunk):
        block=audio[i:i+chunk]
        out.append(rx.process(block))
        # No pre-acquisition buffering: consumed sample count catches
        # any future regression that silently accumulates multi-second audio.
        assert rx.diagnostics()["processed_input_samples"]==min(i+chunk,len(audio))
    return WARN.sub("","".join(out)),rx


class TestRealtimeBPSK(unittest.TestCase):
    def test_filters_and_group_delay(self):
        for rate,delay_ms in ((31,64.0),(63,32.0)):
            with self.subTest(rate=rate):
                rx=StreamingPSK(modulation="bpsk",speed=rate,
                                filter_profile="kaiser055")
                self.assertEqual(len(rx.decoder.fir2_coeffs),65)
                self.assertAlmostEqual(rx.diagnostics()["filter_delay_ms"],delay_ms)
                self.assertEqual(rx.diagnostics()["filter_profile"],"kaiser055")
                self.assertFalse(rx.decoder.afc_enabled)
                self.assertFalse(hasattr(rx,"_pending"))
                self.assertFalse(hasattr(rx,"probe_samples"))

    def test_no_multisecond_startup_buffer(self):
        for rate in (31,63):
            with self.subTest(rate=rate):
                rx=StreamingPSK(modulation="bpsk",speed=rate,
                                filter_profile="kaiser055")
                for n in (256,512,1024,2048,4096,128,511):
                    # Audio is consumed immediately, even before a character
                    # is complete; text is not guaranteed per block.
                    rx.process(np.zeros(n,dtype="float32"))
                    self.assertEqual(rx.diagnostics()["processed_input_samples"],
                                     sum((256,512,1024,2048,4096,128,511)[:(256,512,1024,2048,4096,128,511).index(n)+1]))
                    self.assertFalse(hasattr(rx,"_pending"))

    def test_live_chunking_preserves_entire_message(self):
        for rate in (31,63):
            waveform=psk_encode(MESSAGE,modulation="bpsk",speed=rate)
            for profile in ("baseline","kaiser055"):
                with self.subTest(rate=rate,profile=profile):
                    reference,r0=decode(waveform,rate,profile,len(waveform))
                    self.assertEqual(reference,MESSAGE)
                    for size in (1237,2048):
                        text,rx=decode(waveform,rate,profile,size)
                        self.assertEqual(text,MESSAGE)
                        self.assertEqual(text,reference)
                        self.assertFalse(rx.decoder.afc_enabled)

    def test_app_receiver_defaults_to_fixed_bpsk_without_changing_qpsk(self):
        from ssb.digital.psk import psk_receiver as _psk_receiver
        for name,expected in (("psk31","kaiser055"),
                              ("psk63","kaiser055"),
                              ("qpsk31","baseline"),
                              ("qpsk63","baseline")):
            with self.subTest(name=name):
                rx=_psk_receiver(name,1000)
                self.assertEqual(rx.filter_profile,expected)
                self.assertFalse(rx.decoder.afc_enabled)
                self.assertFalse(hasattr(rx,"probe_samples"))
        # Explicit opt-out must keep original receiver coefficients.
        old=_psk_receiver("psk31",1000,filter_profile="baseline")
        self.assertEqual(old.filter_profile,"baseline")
        self.assertLess(len(old.decoder.fir2_coeffs),65)

    def test_unsupported_or_accidental_qpsk_kaiser_refused(self):
        with self.assertRaises(ValueError):
            StreamingPSK(modulation="qpsk",speed=31,
                         filter_profile="kaiser055")
        with self.assertRaises(ValueError):
            StreamingPSK(modulation="bpsk",speed=31,
                         filter_profile="unknown")

if __name__=="__main__":
    unittest.main()
