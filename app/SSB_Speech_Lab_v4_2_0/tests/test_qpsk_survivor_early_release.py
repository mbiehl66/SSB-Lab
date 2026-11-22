"""Viterbi survivor-convergence early release: bit equivalence and latency.

All survivor paths must agree on a bit before early emission.
The original fixed-depth Viterbi is used as an independent bitstream
comparator, not a simulated oracle that gets injected text/SNR.
"""
from __future__ import annotations
import re,unittest
import numpy as np
from pydigi_vendor.transmit import psk_encode
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from pydigi_vendor.streaming import StreamingPSK

MESSAGE="CQ CQ DE VE3QPS RST 579 K"
WARNING=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")

def collect(x,speed,early,traceback=32,tracking=True,chunk=1024):
    rx=(StreamingQPSKTracker(speed=speed,traceback_symbols=traceback,
                             early_survivor_release=early)
        if tracking else StreamingPSK(modulation="qpsk",speed=speed,
                             qpsk_traceback_symbols=traceback,
                             qpsk_early_survivor_release=early))
    dec=rx.decoder
    bits=[]
    original=dec._rx_bit
    def observe(bit):
        bits.append(int(bool(bit)))
        original(bit)
    dec._rx_bit=observe
    out=[]
    first=None
    for i in range(0,len(x),chunk):
        seg=WARNING.sub("",rx.process(x[i:i+chunk]))
        if seg and first is None:first=min(i+chunk,len(x))/48000
        out.append(seg)
    return dict(chars="".join(out),bits=bits,first=first,diag=rx.diagnostics())

class ViterbiEarlyRelease(unittest.TestCase):
    def test_defaults_and_option_are_explicit(self):
        from digital import _psk_receiver
        a=_psk_receiver("qpsk31",1000)
        b=_psk_receiver("qpsk31",1000,qpsk_streaming_tracking=True)
        c=_psk_receiver("qpsk31",1000,qpsk_streaming_tracking=True,
                        qpsk_early_survivor_release=True)
        for rx in (a,b):
            self.assertFalse(rx.decoder.early_survivor_release)
        self.assertTrue(c.decoder.early_survivor_release)
        self.assertFalse(c.decoder.afc_enabled)
        self.assertFalse(hasattr(c,"_pending"))
        with self.assertRaises(ValueError):
            _psk_receiver("psk31",1000,qpsk_early_survivor_release=True)

    def test_clean_legacy_tx_first_char_is_earlier(self):
        for speed in (31,63):
            with self.subTest(speed=speed):
                x=psk_encode(MESSAGE,modulation="qpsk",speed=speed)
                fixed=collect(x,speed,False)
                early=collect(x,speed,True)
                self.assertEqual(fixed["chars"],MESSAGE)
                self.assertEqual(early["chars"],MESSAGE)
                self.assertLess(early["first"],fixed["first"])
                self.assertEqual(early["bits"][:len(fixed["bits"])],fixed["bits"])
                self.assertGreater(early["diag"]["viterbi_early_released_bits"],0)
                self.assertLess(early["diag"]["viterbi_median_recent_release_symbols"],33)

    def test_same_hard_decisions_on_impaired_audio(self):
        for speed in (31,63):
            for kind in ("clean_offset5","awgn0","qsb12","noise_only"):
                with self.subTest(speed=speed,kind=kind):
                    x=psk_encode(MESSAGE,modulation="qpsk",speed=speed,
                                 tone_hz=1005)
                    if kind in ("awgn0","qsb12"):
                        rng=np.random.default_rng(610+speed)
                        noise=rng.standard_normal(len(x))
                        noise*=np.sqrt(np.mean(x*x)/np.mean(noise*noise))
                        if kind=="qsb12":
                            t=np.arange(len(x))/48000.0
                            attenuation=10**((-6*(1-np.cos(2*np.pi*0.18*t+0.7)))/20.0)
                            x=x*attenuation
                        x=(x+noise).astype("float32")
                    elif kind=="noise_only":
                        x=np.random.default_rng(512+speed).normal(0,0.1,48000*5).astype("float32")
                    a=collect(x,speed,False)
                    b=collect(x,speed,True)
                    self.assertEqual(b["bits"][:len(a["bits"])],a["bits"])
                    self.assertFalse(b["diag"]["afc_enabled"])
                    self.assertLessEqual(b["diag"]["viterbi_max_recent_release_symbols"],33) if b["diag"]["viterbi_max_recent_release_symbols"] is not None else None

    def test_early_mode_chunk_invariance(self):
        for rate in (31,63):
            x=psk_encode(MESSAGE,modulation="qpsk",speed=rate)
            a=collect(x,rate,True,chunk=1237)
            b=collect(x,rate,True,chunk=len(x))
            self.assertEqual(a["chars"],b["chars"])
            self.assertEqual(a["bits"],b["bits"])
            self.assertEqual(a["diag"]["carrier_corrections"],b["diag"]["carrier_corrections"])

if __name__=="__main__":
    unittest.main()
