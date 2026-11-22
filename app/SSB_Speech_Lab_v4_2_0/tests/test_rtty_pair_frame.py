#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent preamble-free RTTY alternative regression (synthetic TX).

This is NOT proof of live crowded-contest performance; see Bryce835 off-air
holdout in experiments/digital/20261122_bryce835_rtty_offair_cf1_decode_results.md.
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.transmit import rtty_encode
from ssb.digital.digital import DIGITAL_MODES, DigitalSession, decoder_for
from ssb.digital.rtty_pair_frame import PairFrameRTTY

SR = 48000
A = 'CQ CQ DE VA3AAA TEST 599 599 K'
B = 'QRZ QRZ DE W6BBB RYRY 599 73 K'


def decode(x, tone=1000.0):
    receiver = PairFrameRTTY(tone_hz=tone)
    text = ""
    stream = np.pad(x.astype(np.float32),
                    (0, int(SR * 1.0)))
    for i in range(0, len(stream), 4096):
        text += receiver.process(stream[i:i+4096])
    return text, receiver.diagnostics()


class PairFrameRTTYTests(unittest.TestCase):
    def test_app_mode_available(self):
        self.assertIn('rtty_pair', DIGITAL_MODES)
        self.assertIn('preamble-free', decoder_for('rtty_pair'))

    def test_clean_and_no_retuning(self):
        got, stat = decode(rtty_encode(A))
        self.assertEqual(got, A)
        self.assertEqual((stat['mark_hz'],stat['space_hz']), (915.0,1085.0))
        self.assertFalse(stat['afc_enabled'])
        self.assertFalse(stat['retune_from_signal'])

    def test_wrong_station_alone_not_attributed_to_selected(self):
        for offset in (20,30,50):
            with self.subTest(offset=offset):
                got,stat = decode(rtty_encode(B,tone_hz=1000+offset))
                self.assertEqual(got,'')
                self.assertEqual(stat['center_hz'],1000)

    def test_handoff_and_return_to_wanted(self):
        a = rtty_encode(A)
        zeros = np.zeros(round(.35*SR),np.float32)
        for offset in (30,50):
            for gain_db in (-6,6):
                with self.subTest(offset=offset,gain_db=gain_db):
                    b=rtty_encode(B,tone_hz=1000+offset)*10**(gain_db/20)
                    x=np.concatenate((a,zeros,b,zeros,a))
                    got,_=decode(x)
                    self.assertEqual(got,A+A)

    def test_start_mid_character_no_mark_preamble(self):
        # A real receiver may begin recording mid-message. The decoder must
        # still acquire after enough valid frames and a coherent tone pair.
        source=rtty_encode(A)
        clipped=source[int(.70*SR):]
        got,stat=decode(clipped)
        self.assertIn('VA3AAA',got)
        self.assertGreater(stat['accepted_chars'],10)

if __name__=='__main__':
    unittest.main()
