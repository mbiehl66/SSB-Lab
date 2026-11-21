"""Backend file/HTTP-feed integration tests for PSK63 and QPSK31.

Generates audio, invokes the real DigitalSession, checks its text event
stream. No sound hardware or PTT is ever used by these tests.
"""
from __future__ import annotations

import os
import tempfile
import time
import unittest

import numpy as np
import soundfile as sf

from digital import DigitalSession, PSK_VARIANTS, decoder_for
from pydigi_vendor.transmit import psk_encode

MSG="CQ DE VA3MQS 73"


class TestPSKDigitalSession(unittest.TestCase):
    def test_mode_registration(self):
        self.assertEqual(PSK_VARIANTS,("psk31","psk63","qpsk31","qpsk63"))
        for mode in PSK_VARIANTS:
            self.assertIn("built-in",decoder_for(mode))

    def test_bpsk63_file_input(self):
        audio=psk_encode(MSG,modulation="bpsk",speed=63)
        with tempfile.TemporaryDirectory() as folder:
            path=os.path.join(folder,"bpsk63.wav")
            sf.write(path,audio,48000)
            session=DigitalSession()
            session.start_file(path,mode="psk63",tone_hz=1000)
            try:
                deadline=time.monotonic()+12
                while session.status=="running" and time.monotonic()<deadline:
                    time.sleep(0.03)
                self.assertEqual(session.error,"")
                self.assertEqual(session.status,"stopped")
                text="".join(e["text"] for e in session.text_since(0))
                self.assertEqual(text,MSG)
            finally:
                session.stop()

    def test_qpsk31_browser_http_feed(self):
        audio=psk_encode(MSG,modulation="qpsk",speed=31)
        session=DigitalSession()
        session.start_stream(mode="qpsk31",tone_hz=1000,reverse=False)
        try:
            for i in range(0,len(audio),8192):
                session.feed(audio[i:i+8192])
            deadline=time.monotonic()+12
            text=""
            while time.monotonic()<deadline:
                text="".join(e["text"] for e in session.text_since(0))
                if len(text)>=len(MSG):break
                time.sleep(0.05)
            self.assertEqual(session.error,"")
            self.assertEqual(text,MSG)
        finally:
            session.stop()


if __name__=="__main__":
    unittest.main()
