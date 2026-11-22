"""Safety and clean-signal invariants for a zero-buffer QPSK carrier tracker."""
from __future__ import annotations
import re
import unittest
import numpy as np
from pydigi_vendor.transmit import psk_encode
from experimental_qpsk_streaming_tracker import StreamingQPSKTracker
from pydigi_vendor.streaming import StreamingPSK

MSG="CQ DE VE3ABC TEST 599 73 K"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")

def render(rx,x,step):
    out=[]
    for i in range(0,len(x),step):
        block=x[i:i+step]
        out.append(rx.process(block))
        assert rx.diagnostics()["processed_input_samples"]==min(i+step,len(x))
    return WARN.sub("","".join(out)),rx.diagnostics()

class TestStreamingQPSKTracker(unittest.TestCase):
    def test_fast_window_nco_and_no_buffer(self):
        for rate in (31,63):
            rx=StreamingQPSKTracker(speed=rate)
            self.assertFalse(hasattr(rx,"_pending"))
            self.assertFalse(hasattr(rx,"acquire_samples"))
            self.assertTrue(rx.diagnostics()["tracker_no_audio_buffer"])
            self.assertFalse(rx.diagnostics()["afc_enabled"])
            self.assertLess(rx.diagnostics()["acquisition_window_s"],0.8)

    def test_unshifted_clean_and_chunk_invariance(self):
        for speed in (31,63):
            with self.subTest(speed=speed):
                audio=psk_encode(MSG,modulation="qpsk",speed=speed)
                direct,d0=render(StreamingQPSKTracker(speed=speed),audio,len(audio))
                streaming,d1=render(StreamingQPSKTracker(speed=speed),audio,1237)
                self.assertEqual(direct,streaming)
                self.assertEqual(direct,MSG)
                self.assertEqual(d0["carrier_corrections"],d1["carrier_corrections"])
                self.assertEqual(d0["carrier_correction_count"],0)

    def test_true_offset_in_clean_signal(self):
        for speed in (31,63):
            for off in (-5,5):
                with self.subTest(speed=speed,offset=off):
                    x=psk_encode(MSG,modulation="qpsk",speed=speed,
                                 tone_hz=1000+off)
                    s,d=render(StreamingQPSKTracker(speed=speed),x,2048)
                    self.assertEqual(s,MSG)
                    self.assertGreaterEqual(d["carrier_correction_count"],1)
                    self.assertLess(abs(d["carrier_tone_now_hz"]-(1000+off)),1.5)
                    self.assertFalse(d["afc_enabled"])

    def test_no_integration_runaway_on_noise(self):
        rng=np.random.default_rng(3267)
        x=rng.normal(0,0.1,48000*6).astype("float32")
        for speed in (31,63):
            with self.subTest(speed=speed):
                text,d=render(StreamingQPSKTracker(speed=speed),x,2048)
                self.assertEqual(text,"")
                self.assertEqual(d["carrier_correction_count"],0)
                self.assertLessEqual(abs(d["carrier_tone_now_hz"]-1000),1e-8)

    def test_app_factory_opt_in_without_default_change(self):
        from digital import _psk_receiver
        for speed in (31,63):
            name=f"qpsk{speed}"
            regular=_psk_receiver(name,1000)
            self.assertIsInstance(regular,StreamingPSK)
            self.assertNotIsInstance(regular,StreamingQPSKTracker)
            experimental=_psk_receiver(name,1000,
                                       qpsk_streaming_tracking=True)
            self.assertIsInstance(experimental,StreamingQPSKTracker)
            self.assertFalse(hasattr(experimental,"_pending"))
            self.assertFalse(experimental.decoder.afc_enabled)
        with self.assertRaises(ValueError):
            _psk_receiver("psk31",1000,qpsk_streaming_tracking=True)

    def test_not_an_audio_buffer_and_delay_means_symbols(self):
        rx=StreamingQPSKTracker(speed=31)
        short=np.zeros(1024,dtype=np.float32)
        self.assertEqual(rx.process(short),"")
        self.assertEqual(rx.diagnostics()["processed_input_samples"],1024)
        self.assertEqual(rx.diagnostics()["acquisition_window_s"],0.768)
        self.assertIsNone(rx.diagnostics()["last_code_comparison"])

if __name__=="__main__":unittest.main()
