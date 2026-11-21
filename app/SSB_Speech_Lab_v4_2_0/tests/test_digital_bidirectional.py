"""Bidirectional digital mode unit checks; never keys PTT.

Run from app root:
  python -m unittest discover -s tests -p 'test_digital_bidirectional.py' -v

TX waveforms are independently demodulated by the existing streaming
receivers. This is a *same-project* end-to-end test, not independent
interoperability or proof of clean on-air spectral occupancy.
"""
from __future__ import annotations

import re
import unittest

import numpy as np

from pydigi_vendor.transmit import (
    QPSK_PHASE_DEGREES, psk_encode, rtty_encode,
)
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.rtty_streaming import StreamingRTTY

MSG = "CQ DE W1AW 599 73"
WARNING = re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^]]+\]\n")


def stream_decode(audio, decoder, chunk=12341):
    pieces = []
    for pos in range(0,len(audio),chunk):
        pieces.append(decoder.process(audio[pos:pos+chunk]))
    return WARNING.sub("", "".join(pieces))


class TestTransmitReceive(unittest.TestCase):
    def test_arrl_qpsk_phase_mapping(self):
        self.assertEqual(len(QPSK_PHASE_DEGREES),32)
        self.assertEqual(QPSK_PHASE_DEGREES[0],180)
        self.assertEqual(QPSK_PHASE_DEGREES[1],90)
        self.assertEqual(QPSK_PHASE_DEGREES[2],-90)
        self.assertEqual(QPSK_PHASE_DEGREES[3],0)
        self.assertEqual(QPSK_PHASE_DEGREES[8],0)
        self.assertEqual(QPSK_PHASE_DEGREES[16],90)
        self.assertEqual(QPSK_PHASE_DEGREES[31],0)

    def test_four_psk_transmit_receive(self):
        for modulation in ("bpsk","qpsk"):
            for rate in (31,63):
                with self.subTest(modulation=modulation,rate=rate):
                    audio = psk_encode(MSG, modulation=modulation,
                                       speed=rate,tone_hz=1000)
                    self.assertLessEqual(float(np.max(np.abs(audio))),0.55)
                    decoder = StreamingPSK(tone_hz=1000,
                                           modulation=modulation,speed=rate)
                    decoded = stream_decode(audio, decoder)
                    self.assertEqual(decoded,MSG)
                    self.assertFalse(decoder.decoder.afc_enabled)

    def test_qpsk_packet_boundaries_are_invariant(self):
        x = psk_encode("TEST DE VA3MQS 73", modulation="qpsk",speed=31)
        a=StreamingPSK(modulation="qpsk",speed=31)
        b=StreamingPSK(modulation="qpsk",speed=31)
        whole = WARNING.sub("",a.process(x))
        chunked=stream_decode(x,b,chunk=997)
        self.assertEqual(whole,chunked)
        self.assertEqual(whole,"TEST DE VA3MQS 73")
        self.assertEqual(a.decoder.bits_decoded,b.decoder.bits_decoded)

    def test_rtty_us_tty_45baud_transmit_receive(self):
        audio = rtty_encode("CQ DE W6IWI 599 73?")
        self.assertLessEqual(float(np.max(np.abs(audio))),0.55)
        decoder=StreamingRTTY(tone_hz=1000,use_ita2=False)
        text=stream_decode(audio,decoder,chunk=2107)
        self.assertEqual(text,"CQ DE W6IWI 599 73?")
        self.assertEqual(decoder.decoder.errors,0)

    def test_qpsk_reverse_polarity_supported_in_receiver_api(self):
        from digital import _psk_receiver
        for name,speed in (("qpsk31",31),("qpsk63",63)):
            dec=_psk_receiver(name,1000,reverse=True)
            self.assertTrue(dec.decoder.reverse)
            self.assertEqual(dec.decoder.baud,31.25 if speed==31 else 62.5)
        self.assertFalse(_psk_receiver("psk31",1000,reverse=True).decoder.afc_enabled)

    def test_tx_ptt_needs_explicit_output_no_radio_key(self):
        import sys
        from unittest.mock import Mock, patch
        from digital import Transmitter
        ptt=Mock()
        ptt.status.return_value={"available":True}
        stub=Mock()
        with patch.dict(sys.modules,{"sounddevice":stub}):
            tx=Transmitter(ptt)
            with self.assertRaisesRegex(ValueError,"Select the radio TX audio output"):
                tx.send("CQ",mode="psk31",device_id=None,use_ptt=True)
        ptt.key.assert_not_called()

    def test_reject_unsupported_tx_modes_and_overlong_message(self):
        with self.assertRaises(ValueError):
            psk_encode("Hello",modulation="8psk")
        with self.assertRaises(ValueError):
            psk_encode("Hello",speed=62)
        with self.assertRaises(ValueError):
            psk_encode("🚀")
        with self.assertRaises(ValueError):
            psk_encode("X"*1200,max_seconds=10)
        with self.assertRaises(ValueError):
            rtty_encode("Hello 🚀")
        with self.assertRaises(ValueError):
            rtty_encode("Long"*1000,max_seconds=10)


if __name__ == "__main__":
    unittest.main()
