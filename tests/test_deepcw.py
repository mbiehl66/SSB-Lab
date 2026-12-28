"""Decode synthetic CW with the bundled models.

CI also runs this file with ONNX Runtime 1.16.3, the version installed on macOS 10.15.
"""
import unittest
import numpy as np
from ssb.digital.cw_encoder import cw_encode
from ssb.digital.deepcw import DeepCwDecoder

RATE = 48000
FIRST = 'CQ CQ DE VA3MQS VA3MQS K'
SECOND = 'TEST DE K1ABC K1ABC'


def keyed(text, tone_hz, wpm=20):
    quiet = np.zeros(RATE, dtype=np.float32)
    return np.concatenate([quiet, cw_encode(text, wpm, tone_hz, RATE), 2 * [0.0] * RATE]) * 0.1


def decode(audio, mode):
    noise = np.random.default_rng(1).normal(0, 0.01, audio.size)
    audio = (audio + noise).astype(np.float32)
    single, channels = [], {}
    decoder = DeepCwDecoder(
        mode=mode, input_rate=RATE, auto_tone=mode == 'single', on_text=single.append,
        on_channel_text=lambda hz, text: channels.__setitem__(hz, channels.get(hz, '') + text))
    for start in range(0, audio.size, 2048):
        decoder.feed(audio[start:start + 2048], start * 1000 / RATE)
    decoder.finish()
    return ''.join(single) if mode == 'single' else channels


class DeepCwTests(unittest.TestCase):
    def test_multi_decodes(self):
        channels = decode(keyed(FIRST, 700), 'multi')
        self.assertEqual(list(channels.values()), [FIRST])
        self.assertAlmostEqual(next(iter(channels)), 700, delta=10)

    def test_single_decodes_inside_and_outside_wide_model(self):
        for tone in (700, 1500):
            with self.subTest(tone=tone):
                self.assertIn(FIRST, decode(keyed(FIRST, tone), 'single'))

    def test_single_follows_a_new_tone(self):
        for before, after in ((700, 1500), (1500, 600)):
            with self.subTest(before=before, after=after):
                audio = np.concatenate([keyed(FIRST, before), keyed(SECOND, after)])
                text = decode(audio, 'single')
                self.assertIn(FIRST, text)
                self.assertIn(SECOND, text)

    def test_single_recovers_from_an_early_whistle(self):
        whistle = 0.05 * np.sin(2 * np.pi * 2000 * np.arange(3 * RATE) / RATE)
        self.assertIn(FIRST, decode(np.concatenate([whistle, keyed(FIRST, 700)]), 'single'))


if __name__ == '__main__':
    unittest.main()
