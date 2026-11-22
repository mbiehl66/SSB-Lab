"""Fast, no-radio unit tests for experimental QPSK startup-latency configuration."""
from __future__ import annotations

import re,unittest
import numpy as np
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from pydigi_vendor.modems.qpsk_decoder import QPSKDecoder
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
MESSAGE="TEST CQ 599 73"

def collect(rx,x,chunk=1024):
    out=[];first=None
    for k in range(0,len(x),chunk):
        txt=WARN.sub("",rx.process(x[k:k+chunk]))
        if txt and first is None:first=min(k+chunk,len(x))/48000
        out.append(txt)
    return "".join(out),first,rx.diagnostics()

class LowLatencyQPSK(unittest.TestCase):
    def test_default_and_param_validation(self):
        for rate in (31,63):
            default=StreamingPSK(modulation="qpsk",speed=rate)
            self.assertEqual(default.decoder.TRACEBACK,32)
            selected=StreamingPSK(modulation="qpsk",speed=rate,
                                  qpsk_traceback_symbols=16)
            self.assertEqual(selected.decoder.TRACEBACK,16)
            self.assertFalse(selected.decoder.afc_enabled)
            self.assertFalse(hasattr(selected,"_pending"))
        for invalid in (0,7,65,9.5,True):
            with self.assertRaises(ValueError):
                QPSKDecoder(traceback_symbols=invalid)
        with self.assertRaises(ValueError):
            StreamingPSK(modulation="bpsk",qpsk_traceback_symbols=16)

    def test_tx_preamble_opt_in_and_unchanged_default(self):
        base=psk_encode(MESSAGE,modulation="qpsk",speed=31)
        explicit=psk_encode(MESSAGE,modulation="qpsk",speed=31,
                            qpsk_preamble_symbols=64)
        short=psk_encode(MESSAGE,modulation="qpsk",speed=31,
                         qpsk_preamble_symbols=16)
        self.assertTrue(np.array_equal(base,explicit))
        self.assertEqual(len(base)-len(short),48*1536)
        with self.assertRaises(ValueError):
            psk_encode(MESSAGE,modulation="bpsk",qpsk_preamble_symbols=16)

    def test_app_factory_no_mode_change_until_explicit_opt_in(self):
        from digital import _psk_receiver
        rx=_psk_receiver("qpsk31",1000)
        self.assertIsInstance(rx,StreamingPSK)
        self.assertNotIsInstance(rx,StreamingQPSKTracker)
        self.assertEqual(rx.decoder.TRACEBACK,32)
        short=_psk_receiver("qpsk31",1000,
                           qpsk_streaming_tracking=True,
                           qpsk_traceback_symbols=16)
        self.assertIsInstance(short,StreamingQPSKTracker)
        self.assertEqual(short.decoder.TRACEBACK,16)
        self.assertFalse(hasattr(short,"_pending"))
        with self.assertRaises(ValueError):
            _psk_receiver("psk31",1000,qpsk_traceback_symbols=16)

    def test_shorter_traceback_on_legacy_tx_cuts_first_char_delay(self):
        for rate in (31,63):
            with self.subTest(rate=rate):
                x=psk_encode(MESSAGE,modulation="qpsk",speed=rate)
                slow=StreamingQPSKTracker(speed=rate,traceback_symbols=32)
                fast=StreamingQPSKTracker(speed=rate,traceback_symbols=16)
                text32,t32,d32=collect(slow,x)
                text16,t16,d16=collect(fast,x)
                self.assertEqual(text32,MESSAGE)
                self.assertEqual(text16,MESSAGE)
                self.assertLess(t16,t32)
                self.assertAlmostEqual(
                    d16["viterbi_traceback_delay_ms"],16000/(31.25 if rate==31 else 62.5))
                self.assertFalse(d16["afc_enabled"])

    def test_chunk_invariance_for_short_settings(self):
        for rate in (31,63):
            with self.subTest(rate=rate):
                x=psk_encode(MESSAGE,modulation="qpsk",speed=rate,
                             qpsk_preamble_symbols=24)
                a,_,_=collect(StreamingQPSKTracker(speed=rate,
                              traceback_symbols=16),x,1237)
                b,_,_=collect(StreamingQPSKTracker(speed=rate,
                              traceback_symbols=16),x,len(x))
                self.assertEqual(a,b)

if __name__=="__main__":unittest.main()
