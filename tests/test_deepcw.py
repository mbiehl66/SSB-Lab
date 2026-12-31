"""Decode synthetic CW with the bundled models.

CI also runs this file with ONNX Runtime 1.16.3, the version installed on macOS 10.15.
"""
import time
import unittest
from unittest.mock import patch
import numpy as np
from ssb.digital.cw_encoder import cw_encode
from ssb.digital import deepcw
from ssb.digital.deepcw import DeepCwDecoder
from ssb.digital.session import DigitalSession

RATE = 48000
FIRST = 'CQ CQ DE VA3MQS VA3MQS K'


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

    def test_unfinished_text_appears_early_and_ends_empty(self):
        for mode in ('single', 'multi'):
            with self.subTest(mode=mode):
                final = []
                decoder = DeepCwDecoder(mode=mode, input_rate=RATE, auto_tone=mode == 'single',
                                        on_text=final.append,
                                        on_channel_text=lambda hz, text: final.append(text))
                audio = keyed(FIRST, 700).astype(np.float32)
                ahead = 0
                for start in range(0, audio.size, 2048):
                    decoder.feed(audio[start:start + 2048], start * 1000 / RATE)
                    pending = ''.join(text for _, text in decoder.pending())
                    shown = ''.join(final) + pending
                    # Everything except the last two letters is already right.
                    self.assertTrue((FIRST + '     ').startswith(shown[:-2]), shown)
                    ahead = max(ahead, len(pending.strip()))
                self.assertGreaterEqual(ahead, 3)
                decoder.finish()
                self.assertEqual(''.join(final).strip(), FIRST)
                self.assertEqual(decoder.pending(), [])

    def test_a_decoder_that_fell_behind_catches_up(self):
        run = deepcw._run

        def slow(*args):
            time.sleep(0.3)
            return run(*args)

        session = DigitalSession()
        audio = keyed(FIRST, 700).astype(np.float32)[:15 * RATE]
        with patch.object(deepcw, '_run', slow):
            session.start_stream('cw_deepcw_multi')
            try:
                started = time.monotonic()
                for start in range(0, audio.size, 2048):
                    session.feed(audio[start:start + 2048])
                while session.audio_status()['samples_processed'] < audio.size:
                    self.assertLess(time.monotonic() - started, 6)
                    time.sleep(0.02)
                rows = session.channels()
            finally:
                session.stop()
        self.assertEqual(len(rows), 1)
        # The first letters can be lost when this much audio arrives at once.
        self.assertIn('DE VA3MQS', rows[0]['text'] + rows[0]['pending'])


if __name__ == '__main__':
    unittest.main()
