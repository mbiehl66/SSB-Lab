"""Regression tests for QPSK31/63 code-aware carrier detection.

Exercises actual TX->48 kHz streaming RX with seeded AWGN, nearby
bandpass-only noise, a continuous carrier and wrong-mode BPSK.
This is intentionally not a substitute for independent fldigi/on-air
interoperability. The 200--3500 Hz audio SNR is not Eb/N0.

Run from app root:
  python -m unittest discover -s tests -p test_qpsk_survivor_dcd.py -v
"""
from __future__ import annotations

import re
import unittest

import numpy as np
from scipy.signal import butter, sosfiltfilt

from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.transmit import psk_encode


MESSAGE = "CQ CQ TEST DE VA3MQS VA3MQS RST 599 73 K"
CAUTION = re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
SR = 48000


def _decoded(audio, speed=31, modulation="qpsk", chunk=7919):
    receiver = StreamingPSK(tone_hz=1000, modulation=modulation, speed=speed)
    text = "".join(receiver.process(audio[i:i + chunk])
                   for i in range(0, len(audio), chunk))
    return CAUTION.sub("", text), receiver


def _audio_snr_mix(signal, noise, snr_db):
    """RMS ratio over the same 200--3500 Hz audio band for both arrays."""
    sos = butter(4, [200, 3500], fs=SR, btype="bandpass", output="sos")
    power_sig = np.mean(sosfiltfilt(sos, signal).astype("float64")**2)
    power_noise = np.mean(sosfiltfilt(sos, noise).astype("float64")**2)
    gain = np.sqrt(power_sig / max(power_noise, 1e-20) /
                   (10.0 ** (snr_db / 10)))
    mixed = signal.astype("float64") + gain * noise
    peak = np.max(np.abs(mixed))
    if peak > 0.9:
        mixed *= 0.9 / peak
    return mixed.astype("float32")


class TestQPSKViterbiCarrierGate(unittest.TestCase):
    def test_awgn_weak_qpsk31_and_qpsk63(self):
        for speed, snr in ((31, -10), (63, -7.5)):
            with self.subTest(speed=speed):
                tx = psk_encode(MESSAGE, modulation="qpsk", speed=speed)
                noise = np.random.default_rng(103 + speed).standard_normal(len(tx))
                rx = _audio_snr_mix(tx, noise, snr)
                decoded, modem = _decoded(rx, speed=speed)
                self.assertEqual(decoded, MESSAGE)
                stats = modem.diagnostics()
                self.assertEqual(stats["dcd_method"], "qpsk_viterbi_survivor_path_cost")
                self.assertTrue(stats["dcd"])
                self.assertLessEqual(stats["viterbi_path_cost"], 0.43)
                self.assertFalse(stats["viterbi_path_cost_is_calibrated_snr"])

    def test_noise_only_squelch_and_narrow_bpf(self):
        for speed in (31, 63):
            for passband in (None, (925, 1075), (975, 1025)):
                with self.subTest(speed=speed, passband=passband):
                    x = (0.12 * np.random.default_rng(250+speed).standard_normal(
                        SR * 8)).astype("float32")
                    if passband:
                        sos = butter(4, passband, fs=SR, btype="bandpass", output="sos")
                        x = sosfiltfilt(sos, x).astype("float32")
                    decoded, modem = _decoded(x, speed=speed)
                    self.assertEqual(decoded, "")
                    self.assertFalse(modem.diagnostics()["dcd"])

    def test_unmodulated_carrier_is_not_qpsk(self):
        t = np.arange(SR * 4, dtype=np.float64) / SR
        tone = (0.25 * np.sin(2 * np.pi * 1000 * t)).astype("float32")
        for speed in (31, 63):
            with self.subTest(speed=speed):
                decoded, modem = _decoded(tone, speed=speed)
                self.assertEqual(decoded, "")
                self.assertFalse(modem.diagnostics()["dcd"])
                self.assertLess(modem.diagnostics()["phase_transition_activity"], 0.25)

    def test_bpsk_not_spuriously_decoded_as_qpsk(self):
        for speed in (31, 63):
            with self.subTest(speed=speed):
                audio = psk_encode(MESSAGE*2, modulation="bpsk", speed=speed)
                decoded, _ = _decoded(audio, speed=speed)
                self.assertEqual(decoded, "")

    def test_reset_clears_carrier_and_trellis_state(self):
        modem = StreamingPSK(tone_hz=1000, modulation="qpsk", speed=31)
        audio = psk_encode(MESSAGE, modulation="qpsk", speed=31)
        _ = modem.process(audio)
        self.assertGreater(modem.decoder.bits_decoded, 0)
        self.assertTrue(modem.decoder.dcd_active)
        modem.decoder.reset()
        self.assertFalse(modem.decoder.dcd_active)
        self.assertEqual(modem.decoder.bits_decoded, 0)
        self.assertAlmostEqual(modem.decoder._viterbi_error, 1.0)
        self.assertAlmostEqual(modem.decoder._transition_activity, 0.0)


if __name__ == "__main__":
    unittest.main()
