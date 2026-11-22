"""Real streaming DeepCW smoke tests, including the trained ONNX decoder.

The waveform is synthetic; successful inference is not an on-air accuracy claim.
"""
from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parents[1] / 'app' / 'SSB_Speech_Lab_v4_2_0'
sys.path.insert(0, str(APP))

from ssb.digital.cw_encoder import cw_encode
from ssb.digital.deepcw_constants import MODEL_DIR
from ssb.digital.deepcw_model import (_runtime_meta, _spectrogram, _wide_tensor,
                                      _narrow_tensor, available)
from ssb.digital.session import DigitalSession


class DeepCWLiveTests(unittest.TestCase):
    def test_48k_spectrogram_and_wide_narrow_frequency_tensors(self):
        # Regression: the modular deepcw_model omitted an import of math.
        x = np.sin(2*np.pi*700*np.arange(48000, dtype=np.float64)/48000).astype('float32')
        meta = json.loads((MODEL_DIR/'model.onnx.json').read_text())
        narrow_meta = json.loads((MODEL_DIR/'model_narrow.onnx.json').read_text())
        wide = _wide_tensor(x, _runtime_meta(meta, 48000))
        narrow = _narrow_tensor(x, _runtime_meta(narrow_meta, 48000), 700)
        self.assertEqual(wide.shape[0:2], (1,1))
        self.assertEqual(wide.shape[-1], 65)
        self.assertEqual(narrow.shape[-1], 3)
        self.assertGreater(wide.shape[2], 50)
        self.assertTrue(np.isfinite(wide).all())
        self.assertTrue(np.isfinite(narrow).all())

    @unittest.skipUnless(available(), 'DeepCW model or onnxruntime unavailable')
    def test_live_session_consumes_pcm_and_runs_real_onnx(self):
        # The device-free stream exercises exactly the backend that receives
        # the host browser's live /api/digital/feed blocks.
        msg = 'CQ DE VA3MQS TEST'
        audio = cw_encode(msg, wpm=20, tone_hz=700, sample_rate=48000)
        audio = np.concatenate([audio, np.zeros(48000*2, dtype=np.float32)])
        for mode in ('cw_deepcw','cw_deepcw_multi'):
            with self.subTest(mode=mode):
                session = DigitalSession()
                try:
                    session.start_stream(mode=mode,tone_hz=700,wpm=20,lo=350,hi=1200)
                    for pos in range(0,len(audio),8192):
                        session.feed(audio[pos:pos+8192])
                    deadline = time.monotonic()+35
                    while (time.monotonic()<deadline
                           and session.decoder.total_samples<len(audio)
                           and not session.error):
                        time.sleep(.05)
                    self.assertEqual(session.error, '', 'DeepCW worker exception')
                    self.assertEqual(session.decoder.total_samples, len(audio),
                                     'Live-stream worker did not consume all PCM')
                    self.assertEqual(session.status, 'running')
                    transcript = ''.join(e['text'] for e in session.text_since(0))
                    self.assertTrue(transcript.strip(),
                        f'{mode} emitted no CW text from a clean stream; '
                        + repr(session.decoder.transcript))
                finally:
                    session.stop()

if __name__ == '__main__':
    unittest.main()
