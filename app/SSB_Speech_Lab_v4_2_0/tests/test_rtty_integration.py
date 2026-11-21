"""End-to-end Python DigitalSession RTTY file and HTTP-feed backend smoke tests.

Uses the existing public mode ID ('rtty') without UI additions.
"""
import os
import tempfile
import time
import unittest

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from digital import DigitalSession, decoder_for
from test_rtty_fixed import independent_fsk, SHORT


class TestRTTYDigitalSession(unittest.TestCase):
    def test_mode_registration(self):
        self.assertIn("built-in RTTY", decoder_for("rtty"))

    def test_file_decode_to_existing_text_window(self):
        audio = independent_fsk(SHORT)
        with tempfile.TemporaryDirectory() as work:
            path = os.path.join(work, "rtty.wav")
            sf.write(path, audio, 8000, subtype="PCM_16")
            session = DigitalSession()
            session.start_file(path, mode="rtty", tone_hz=1000)
            try:
                deadline = time.monotonic()+10
                while session.status == "running" and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertEqual(session.status, "stopped")
                self.assertEqual(session.error, "")
                text = "".join(row["text"] for row in session.text_since(0))
                self.assertEqual(text, SHORT)
            finally:
                session.stop()

    def test_browser_48k_stream_decode_to_existing_text_window(self):
        audio = resample_poly(independent_fsk(SHORT), 6, 1).astype(np.float32)
        session = DigitalSession()
        session.start_stream(mode="rtty", tone_hz=1000)
        try:
            for i in range(0, len(audio), 8192):
                session.feed(audio[i:i+8192])
            deadline = time.monotonic()+10
            while time.monotonic()<deadline:
                text = "".join(row["text"] for row in session.text_since(0))
                if len(text) >= len(SHORT):
                    break
                time.sleep(0.05)
            self.assertEqual(session.error, "")
            self.assertEqual(text, SHORT)
        finally:
            session.stop()


if __name__ == "__main__":
    unittest.main()
