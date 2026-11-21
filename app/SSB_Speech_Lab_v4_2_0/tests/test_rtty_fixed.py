"""Corrected pydigi-derived RTTY decoder, independent FSK waveform tests.

Run: python -m unittest discover -s tests -p 'test_rtty_fixed.py' -v
These are deterministic simulated-signal tests, not on-air validation.
ITA-2 tables come from pydigi; the signal generator is independent of
the decoder's dual-tone filters and character framing.
"""
from __future__ import annotations

import unittest

import numpy as np
from scipy.signal import resample_poly

from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder
from pydigi_vendor.rtty_streaming import StreamingRTTY
from pydigi_vendor.varicode.baudot import BaudotEncoder, BAUDOT_LTRS

SHORT = "CQ CQ DE W1AW TEST 1234 73"
MEDIUM = "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG 1234567890. TEST OF STANDARD RTTY 45 BAUD."
LONG = "CQ CQ DE TESTSTATION 599 599 NAME ALICE QTH TORONTO WEATHER CLEAR 73. " * 8
SAMPLE_RATE = 8000
BAUD = 45.45


def independent_fsk(text: str, *, snr_db=None, offset_hz=0,
                    clock_ppm=0, stop_bits=1.5, mark_hz=915.0,
                    space_hz=1085.0, mark_gain=1.0, space_gain=1.0,
                    use_ita2=True):
    # Independently synthesize continuous-phase FSK with 1 start, 5 LSB
    # data and 1.5 stop. No pydigi modulator is used.
    codes = [BAUDOT_LTRS] * 8 + BaudotEncoder(use_ita2=use_ita2).encode(text) + [BAUDOT_LTRS] * 4
    samples_per_bit = SAMPLE_RATE / (BAUD * (1 + clock_ppm * 1e-6))
    spans = [(1, int(round(10 * samples_per_bit)))]
    for code in codes:
        spans.append((0, int(samples_per_bit)))
        spans.extend(((code >> i) & 1, int(samples_per_bit)) for i in range(5))
        spans.append((1, int(stop_bits * int(samples_per_bit))))
    phase = 0.0
    pieces = []
    for bit, length in spans:
        freq = (mark_hz if bit else space_hz) + offset_hz
        t = np.arange(length)
        pieces.append(0.7*(mark_gain if bit else space_gain)*np.sin(
            phase + 2*np.pi*freq*t/SAMPLE_RATE))
        phase = (phase + 2*np.pi*freq*length/SAMPLE_RATE) % (2*np.pi)
    audio = np.concatenate(pieces).astype(np.float32)
    if snr_db is not None:
        rng = np.random.default_rng(20261120)
        noise = rng.standard_normal(len(audio))
        audio = (audio + noise*np.sqrt(np.mean(audio**2)/10**(snr_db/10))).astype(np.float32)
    return audio


def run_decode(samples, *, chunk=2048, use_ita2=True, frequency=1000.0, **kwargs):
    chars = []
    decoder = RTTYDecoder(
        baud=BAUD, shift=-170.0, bits=5, stop_bits=1.5,
        sample_rate=SAMPLE_RATE, frequency=frequency, use_ita2=use_ita2,
        use_afc=False, use_dcd=False, text_callback=chars.append, **kwargs
    )
    for pos in range(0, len(samples), chunk):
        decoder.process(samples[pos:pos+chunk])
    return "".join(chars), decoder


class TestRTTYFramingFix(unittest.TestCase):
    def test_manual_baudot_reference(self):
        enc = BaudotEncoder(use_ita2=True)
        self.assertEqual(enc.encode("CQ"), [14, 23])
        enc.reset()
        self.assertEqual(enc.encode("3"), [27, 1])  # FIGS then 3

    def test_exact_short_medium_long(self):
        for name, text in (("short", SHORT), ("medium", MEDIUM), ("long", LONG)):
            with self.subTest(message=name):
                decoded, dec = run_decode(independent_fsk(text), chunk=1024)
                self.assertEqual(decoded, text)
                self.assertEqual(dec.get_statistics()["errors"], 0)

    def test_noise_5db_and_zero_db_synthetic(self):
        for snr in (5, 0):
            with self.subTest(snr_db=snr):
                decoded, dec = run_decode(independent_fsk(LONG, snr_db=snr), chunk=4096)
                self.assertEqual(decoded, LONG)
                self.assertEqual(dec.errors, 0)

    def test_fixed_tone_offset_and_clock_drift(self):
        for offset in (-15, 15):
            for ppm in (-1000, 1000):
                with self.subTest(offset_hz=offset, clock_ppm=ppm):
                    decoded, dec = run_decode(
                        independent_fsk(MEDIUM, offset_hz=offset, clock_ppm=ppm),
                        chunk=8191)
                    self.assertEqual(decoded, MEDIUM)
                    self.assertEqual(dec.errors, 0)

    def test_us_tty_apostrophe_and_2210hz_tuning(self):
        # W6IWI's real recordings use US-TTY figures: Baudot code 11
        # denotes apostrophe; ITA-2 interprets code 11 differently.
        text = "THE QUICK BROWN FOX JUMPED OVER THE LAZY DOG'S BACK. TEST DE W6IWI"
        x = independent_fsk(text, mark_hz=2125, space_hz=2295,
                            use_ita2=False)
        decoded, dec = run_decode(x, frequency=2210.0, use_ita2=False,
                                  chunk=1607)
        self.assertEqual(decoded, text)
        self.assertEqual(dec.errors, 0)

    def test_unequal_tone_amplitude(self):
        # Idealized selective fading / transceiver frequency response:
        # mark is 3.7 dB below space. No reference text is supplied
        # to the DSP, and signal synthesis is independent.
        x = independent_fsk(MEDIUM, mark_gain=0.65)
        decoded, dec = run_decode(x, chunk=4099)
        self.assertEqual(decoded, MEDIUM)
        self.assertEqual(dec.errors, 0)

    def test_48khz_streaming_chunk_invariance(self):
        x = resample_poly(independent_fsk(SHORT), 6, 1).astype(np.float32)
        a, b = StreamingRTTY(tone_hz=1000), StreamingRTTY(tone_hz=1000)
        whole = a.process(x)
        chunks = []
        pos = 0
        for step in (13, 1023, 8192, 502, 71, 4000):
            chunks.append(b.process(x[pos:pos+step]))
            pos += step
        while pos < len(x):
            chunks.append(b.process(x[pos:pos+3891]))
            pos += 3891
        self.assertEqual(whole, SHORT)
        self.assertEqual("".join(chunks), whole)
        self.assertEqual(a.decoder.decoded_codes, b.decoder.decoded_codes)
        self.assertEqual(a.decoder.errors, b.decoder.errors)
        self.assertEqual(a.diagnostics()["processed_input_samples"], len(x))

    def test_silence_does_not_generate_characters(self):
        decoded, dec = run_decode(np.zeros(8000*4, dtype=np.float32))
        self.assertEqual(decoded, "")
        self.assertEqual(dec.frames_received, 0)

    def test_unimplemented_afc_not_silently_enabled(self):
        with self.assertRaises(NotImplementedError):
            RTTYDecoder(use_afc=True)
        self.assertFalse(RTTYDecoder().use_afc)


if __name__ == "__main__":
    unittest.main()
