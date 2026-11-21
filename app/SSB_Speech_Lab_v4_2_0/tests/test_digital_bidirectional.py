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

    def test_tx_rejects_no_radio_output_before_keying(self):
        import sys
        import types
        from unittest.mock import Mock, patch
        from digital import Transmitter
        ptt=Mock()
        ptt.status.return_value={"available":True}
        fake_sd=types.SimpleNamespace(
            query_devices=lambda: [
                {"name":"MacBook Pro Speakers","max_output_channels":2,
                 "max_input_channels":0},
                {"name":"BlackHole 2ch","max_output_channels":2,
                 "max_input_channels":2}],
            default=types.SimpleNamespace(device=(0,0)),
            check_output_settings=Mock())
        with patch.dict(sys.modules,{"sounddevice":fake_sd}):
            tx=Transmitter(ptt)
            with self.assertRaisesRegex(RuntimeError,"No IC-7300/USB Audio CODEC"):
                tx.send("CQ",mode="psk31",device_id=None,use_ptt=True)
        ptt.key.assert_not_called()
        fake_sd.check_output_settings.assert_not_called()

    def test_tx_rejects_ambiguous_radio_outputs_unless_system_default_matches(self):
        import sys
        import types
        from unittest.mock import Mock, patch
        from digital import Transmitter, preferred_tx_output
        devices=[
            {"name":"USB Audio CODEC A","max_output_channels":2,"max_input_channels":0},
            {"name":"USB Audio CODEC B","max_output_channels":2,"max_input_channels":0},
            {"name":"MacBook Speakers","max_output_channels":2,"max_input_channels":0}]
        fake_sd=types.SimpleNamespace(query_devices=lambda:devices,
            default=types.SimpleNamespace(device=(2,2)),
            check_output_settings=Mock())
        ptt=Mock()
        ptt.status.return_value={"available":True}
        with patch.dict(sys.modules,{"sounddevice":fake_sd}):
            with self.assertRaisesRegex(RuntimeError,"Multiple radio USB audio outputs"):
                Transmitter(ptt).send("CQ",mode="psk31",use_ptt=True)
            fake_sd.default.device=(2,1)
            self.assertEqual(preferred_tx_output(fake_sd),1)
        ptt.key.assert_not_called()

    def test_transmitter_device_and_ptt_sequence_simulated(self):
        import sys
        import types
        from unittest.mock import Mock, call, patch
        from digital import Transmitter
        class DummyOutput:
            def __init__(self):
                self.blocks=[]
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def write(self, values):
                self.blocks.append(values.copy())
            def stop(self):
                pass
        for mode in ("psk31","qpsk63","rtty"):
            with self.subTest(mode=mode):
                fake_output=DummyOutput()
                output_ids=[]
                fake_sd=types.SimpleNamespace(
                    query_devices=lambda: [
                        {"name":"MacBook Pro Speakers","max_output_channels":2,"max_input_channels":0},
                        {"name":"BlackHole 2ch","max_output_channels":2,"max_input_channels":2},
                        {"name":"Built-in Microphone","max_output_channels":0,"max_input_channels":1},
                        {"name":"USB Audio CODEC","max_output_channels":2,"max_input_channels":2}],
                    default=types.SimpleNamespace(device=(2,0)),
                    check_output_settings=lambda **kw: output_ids.append(("check",kw["device"])),
                    OutputStream=lambda **kw: (output_ids.append(("stream",kw["device"])) or fake_output))
                ptt=Mock()
                ptt.status.return_value={"available":True}
                ptt.key.return_value=True
                with patch.dict(sys.modules,{"sounddevice":fake_sd}):
                    tx=Transmitter(ptt)
                    # Frontend provides no selector; even a legacy
                    # speaker device request cannot redirect keyed audio.
                    tx.send("CQ 73",mode=mode,tone_hz=1000,
                            device_id=0,use_ptt=True)
                    tx._thread.join(timeout=8)
                self.assertFalse(tx.active)
                self.assertEqual(tx.error,"")
                self.assertTrue(fake_output.blocks)
                self.assertGreater(sum(v.shape[0] for v in fake_output.blocks),48000)
                self.assertEqual(ptt.key.call_args_list,[call(True),call(False)])
                self.assertEqual(output_ids,[("check",3),("stream",3)])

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
